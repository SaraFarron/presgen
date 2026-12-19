import io
import re
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from PIL import Image
from pptx import Presentation as load_deck

from app.core.config import settings
from app.main import app
from app.modules.auth import mail
from app.modules.presentations import llm
from app.modules.presentations.deck import Deck, DeckSlide
from app.modules.presentations.llm import GenerationError, RefusedError

PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def photo() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (200, 300), "white").save(buffer, format="JPEG")
    return buffer.getvalue()


def template() -> bytes:
    prs = load_deck()
    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def post(
    client: TestClient,
    *,
    photos: int = 1,
    template_bytes: bytes | None = None,
    name: str = "deck.pptx",
    instructions: str = "",
) -> Response:
    files = [("images", (f"page{i}.jpg", photo(), "image/jpeg")) for i in range(photos)]
    files.append(("template", (name, template_bytes or template(), PPTX_TYPE)))
    return client.post(
        "/presentations",
        files=files,
        data={"instructions": instructions},
        follow_redirects=False,
    )


def presentation_ids(client: TestClient) -> list[str]:
    page = client.get("/presentations").text
    return re.findall(r"/presentations/(\d+)/download", page)


@pytest.fixture
def fake_llm(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    """Replace the provider with a one-slide deck. Return the list of calls."""
    calls: list[dict[str, object]] = []

    def create_deck(photos: list[bytes], layouts: list[str], instructions: str) -> Deck:
        calls.append(
            {"photos": len(photos), "layouts": layouts, "instructions": instructions}
        )
        return Deck(
            title="Lesson 3",
            slides=[DeckSlide(layout=1, title="Warm-up", bullets=["Say hello"])],
        )

    monkeypatch.setattr(llm, "create_deck", create_deck)
    return calls


def test_page_shows_the_form_and_the_quota(client: TestClient) -> None:
    response = client.get("/presentations")

    assert response.status_code == 200
    assert 'name="images"' in response.text
    assert f"{settings.presentations_anonymous_limit} of" in response.text


def test_visitor_makes_a_presentation_and_downloads_it(
    client: TestClient, fake_llm: list[dict[str, object]]
) -> None:
    response = post(client, photos=2, instructions="  8 slides  ")

    assert response.status_code == 303
    assert response.headers["location"] == "/presentations"
    assert fake_llm[0]["photos"] == 2
    assert fake_llm[0]["instructions"] == "8 slides"
    assert "Title and Content" in fake_llm[0]["layouts"][1]

    [presentation_id] = presentation_ids(client)
    download = client.get(f"/presentations/{presentation_id}/download")

    assert download.status_code == 200
    assert download.headers["content-type"] == PPTX_TYPE
    assert "attachment" in download.headers["content-disposition"]
    assert "Lesson-3.pptx" in download.headers["content-disposition"]
    deck = load_deck(BytesIO(download.content))
    assert deck.slides[0].shapes.title.text_frame.text == "Warm-up"


def test_visitor_limit_stops_the_next_presentation(
    client: TestClient, fake_llm: list[dict[str, object]]
) -> None:
    limit = settings.presentations_anonymous_limit
    for _ in range(limit):
        assert post(client).status_code == 303

    response = post(client)

    assert response.status_code == 403
    assert "free presentations" in response.text
    assert len(fake_llm) == limit


def test_a_refusal_is_shown_and_not_counted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(photos: list[bytes], layouts: list[str], instructions: str) -> Deck:
        raise RefusedError("These pages are not from a lesson.")

    monkeypatch.setattr(llm, "create_deck", refuse)

    response = post(client)

    assert response.status_code == 422
    assert "These pages are not from a lesson." in response.text
    assert presentation_ids(client) == []


def test_a_provider_failure_is_shown_and_not_counted(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(photos: list[bytes], layouts: list[str], instructions: str) -> Deck:
        raise GenerationError("The AI service did not answer. Try again.")

    monkeypatch.setattr(llm, "create_deck", fail)

    response = post(client)

    assert response.status_code == 502
    assert presentation_ids(client) == []


def test_a_file_that_is_not_a_deck_is_rejected_before_the_model_runs(
    client: TestClient, fake_llm: list[dict[str, object]]
) -> None:
    response = post(client, template_bytes=b"not a deck")

    assert response.status_code == 400
    assert "not a valid .pptx" in response.text
    assert fake_llm == []


def test_signed_in_user_has_their_own_limit(
    client: TestClient,
    fake_llm: list[dict[str, object]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "presentations_anonymous_limit", 1)
    sent: list[str] = []
    monkeypatch.setattr(mail, "send_email", lambda to, subject, body: sent.append(body))
    assert post(client).status_code == 303
    assert post(client).status_code == 403
    client.post(
        "/api/auth/signup", json={"email": "ada@example.com", "password": "hunter22"}
    )
    code = re.search(r"\b(\d{6})\b", sent[-1])
    assert code is not None
    client.post(
        "/api/auth/verify-email",
        json={"email": "ada@example.com", "code": code.group(1)},
    )
    client.post("/sign-in", data={"email": "ada@example.com", "password": "hunter22"})

    response = post(client)

    assert response.status_code == 303
    assert "9 of 10 presentations left." in client.get("/presentations").text
    assert len(presentation_ids(client)) == 1


def test_another_visitor_cannot_download_a_presentation(
    client: TestClient, fake_llm: list[dict[str, object]]
) -> None:
    post(client)
    [presentation_id] = presentation_ids(client)
    stranger = TestClient(app, base_url="https://testserver")

    response = stranger.get(f"/presentations/{presentation_id}/download")

    assert response.status_code == 404


def test_download_of_a_missing_presentation_is_404(client: TestClient) -> None:
    assert client.get("/presentations/999/download").status_code == 404
