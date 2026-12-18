from io import BytesIO

import pytest
from pptx import Presentation

from app.modules.presentations.builder import (
    TemplateError,
    build_presentation,
    describe_layouts,
)
from app.modules.presentations.deck import Deck, DeckSlide


def make_template(*sample_titles: str) -> bytes:
    """A template with the default python-pptx layouts and optional sample slides."""
    prs = Presentation()
    for title in sample_titles:
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = title
    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def open_output(data: bytes) -> Presentation:
    return Presentation(BytesIO(data))


def test_describe_layouts_lists_index_name_and_text_placeholders() -> None:
    lines = describe_layouts(make_template())

    assert lines[0] == "0: Title Slide (center_title, subtitle)"
    assert lines[1] == "1: Title and Content (title, object)"


def test_build_fills_titles_and_bullets_in_the_chosen_layouts() -> None:
    deck = Deck(
        title="Lesson 3",
        slides=[
            DeckSlide(layout=0, title="Lesson 3: Food", bullets=["Unit 3"]),
            DeckSlide(layout=1, title="Warm-up", bullets=["Say hello", "Count to ten"]),
        ],
    )

    prs = open_output(build_presentation(make_template(), deck))

    title_slide, content_slide = prs.slides
    assert title_slide.slide_layout.name == "Title Slide"
    assert title_slide.shapes.title.text_frame.text == "Lesson 3: Food"
    assert content_slide.slide_layout.name == "Title and Content"
    assert content_slide.shapes.title.text_frame.text == "Warm-up"
    body = content_slide.placeholders[1].text_frame
    assert [p.text for p in body.paragraphs] == ["Say hello", "Count to ten"]


def test_build_drops_the_sample_slides_of_the_template() -> None:
    template = make_template("Sample slide to remove")
    deck = Deck(slides=[DeckSlide(layout=5, title="Only slide")])

    prs = open_output(build_presentation(template, deck))

    assert len(prs.slides) == 1
    assert prs.slides[0].shapes.title.text_frame.text == "Only slide"


def test_build_removes_placeholders_that_stay_empty() -> None:
    deck = Deck(slides=[DeckSlide(layout=1, title="Only a title")])

    prs = open_output(build_presentation(make_template(), deck))

    assert [ph.has_text_frame for ph in prs.slides[0].placeholders] == [True]
    assert prs.slides[0].shapes.title.text_frame.text == "Only a title"


def test_bullets_move_to_a_layout_that_has_a_body() -> None:
    # Layout 5 is "Title Only", which has no body for the bullets.
    deck = Deck(slides=[DeckSlide(layout=5, title="Title", bullets=["A point"])])

    prs = open_output(build_presentation(make_template(), deck))

    assert prs.slides[0].slide_layout.name == "Title and Content"
    assert prs.slides[0].placeholders[1].text_frame.text == "A point"


@pytest.mark.parametrize("layout", [99, -1])
def test_an_unknown_layout_index_uses_the_content_layout(layout: int) -> None:
    deck = Deck(slides=[DeckSlide(layout=layout, title="Slide", bullets=["A"])])

    prs = open_output(build_presentation(make_template(), deck))

    assert prs.slides[0].slide_layout.name == "Title and Content"


def test_a_file_that_is_not_a_deck_is_a_template_error() -> None:
    with pytest.raises(TemplateError):
        describe_layouts(b"not a deck")
