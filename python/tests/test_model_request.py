"""Check both RAG entry points against a fake Chat Completions endpoint."""

import json
from unittest.mock import Mock, patch

import httpx
import pytest
from langchain_core.documents import Document
from langchain_core.runnables import RunnableLambda
from langchain_openai import ChatOpenAI

from ragdemo.rag_chain import create_rag_chain, create_rag_chain_with_sources


@pytest.mark.parametrize("with_sources", [False, True])
def test_default_model_in_chat_request(with_sources):
    document = Document(page_content="The fictional observatory opens at 7 p.m.")
    question = "When does the observatory open?"
    store = Mock()
    store.as_retriever.return_value = RunnableLambda(lambda _: [document])
    store.similarity_search_with_score.return_value = [(document, 0.9)]
    requests = []

    def chat_completion(request):
        assert request.url.path == "/v1/chat/completions"
        payload = json.loads(request.content)
        requests.append(payload)
        return httpx.Response(200, json={
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "created": 1,
            "model": payload["model"],
            "choices": [{
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": "7 p.m."},
            }],
        })

    with httpx.Client(transport=httpx.MockTransport(chat_completion)) as client:
        with patch("ragdemo.rag_chain.ChatOpenAI", side_effect=lambda **options: ChatOpenAI(
            **options, api_key="unused-test-key", base_url="https://example.invalid/v1",
            http_client=client, max_retries=0,
        )):
            factory = create_rag_chain_with_sources if with_sources else create_rag_chain
            result = factory(store).invoke(question)

    if with_sources:
        assert result["answer"] == "7 p.m."
        assert result["source_documents"] == [document]
    else:
        assert result == "7 p.m."

    [request] = requests
    assert request["model"] == "gpt-6.1-terra"
    assert request["reasoning_effort"] == "none"
    assert document.page_content in request["messages"][0]["content"]
    assert question in request["messages"][0]["content"]
