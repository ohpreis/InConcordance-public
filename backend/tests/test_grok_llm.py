from backend.app.services.llm import (
    _grok_responses_url,
    extract_grok_response_text,
    is_grok_connection,
)


def test_is_grok_connection_by_provider():
    assert is_grok_connection({"provider": "grok", "base_url": "https://api.x.ai/v1"})


def test_is_grok_connection_by_base_url():
    assert is_grok_connection({"provider": "openai_compatible", "base_url": "https://api.x.ai/v1"})


def test_grok_responses_url():
    assert _grok_responses_url("https://api.x.ai/v1") == "https://api.x.ai/v1/responses"
    assert _grok_responses_url("https://api.x.ai/v1/") == "https://api.x.ai/v1/responses"


def test_extract_grok_response_text_from_responses_api():
    payload = {
        "output": [
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "Hello from Grok."}],
            }
        ]
    }
    assert extract_grok_response_text(payload) == "Hello from Grok."


def test_extract_grok_response_text_from_chat_completions():
    payload = {
        "choices": [{"message": {"content": "Legacy chat completion."}}]
    }
    assert extract_grok_response_text(payload) == "Legacy chat completion."
