import base64
from types import SimpleNamespace
from typing import Any

import pytest
from openai import OpenAIError

from app.core.config import settings
from app.modules.presentations import llm
from app.modules.presentations.llm import GenerationError, RefusedError, create_deck

LAYOUTS = [
    "0: Title Slide (center_title, subtitle)",
    "1: Title and Content (title, object)",
]


def use_provider(
    monkeypatch: pytest.MonkeyPatch,
    *,
    content: str | None = None,
    error: Exception | None = None,
) -> list[dict[str, Any]]:
    """Replace the OpenAI client. Return the list that records each request."""
    calls: list[dict[str, Any]] = []

    def create(**kwargs: Any) -> SimpleNamespace:
        calls.append(kwargs)
        if error is not None:
            raise error
        message = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )
    monkeypatch.setattr(llm, "OpenAI", lambda **_: client)
    return calls


def test_sends_photos_as_data_urls_and_asks_for_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = use_provider(
        monkeypatch,
        content='{"title": "Lesson 3", "slides": [{"layout": 1, "title": "Warm-up"}]}',
    )

    deck = create_deck([b"photo"], LAYOUTS, "8 slides")

    assert deck.slides[0].title == "Warm-up"
    request = calls[0]
    assert request["model"] == settings.llm_model
    assert request["response_format"] == {"type": "json_object"}
    user_parts = request["messages"][1]["content"]
    assert user_parts[0]["text"].startswith("Template layouts")
    assert "8 slides" in user_parts[0]["text"]
    encoded = base64.b64encode(b"photo").decode()
    assert user_parts[2]["image_url"]["url"] == f"data:image/jpeg;base64,{encoded}"


def test_refusal_raises_with_the_models_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    use_provider(
        monkeypatch,
        content='{"refused": true, "refusal": "These are not lesson pages."}',
    )

    with pytest.raises(RefusedError, match="These are not lesson pages."):
        create_deck([b"photo"], LAYOUTS, "")


def test_refusal_without_a_reason_gets_a_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_provider(monkeypatch, content='{"refused": true}')

    with pytest.raises(RefusedError, match="only makes lesson presentations"):
        create_deck([b"photo"], LAYOUTS, "")


@pytest.mark.parametrize(
    "content",
    [
        None,
        "not json",
        '{"slides": []}',
        '{"slides": [{"layout": 0, "title": "x"}] * 41}',
    ],
)
def test_unusable_answers_are_generation_errors(
    monkeypatch: pytest.MonkeyPatch, content: str | None
) -> None:
    use_provider(monkeypatch, content=content)

    with pytest.raises(GenerationError):
        create_deck([b"photo"], LAYOUTS, "")


def test_provider_failure_is_a_generation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    use_provider(monkeypatch, error=OpenAIError("service down"))

    with pytest.raises(GenerationError, match="did not answer"):
        create_deck([b"photo"], LAYOUTS, "")
