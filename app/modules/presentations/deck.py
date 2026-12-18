from pydantic import BaseModel, Field

MAX_SLIDES = 40


class DeckSlide(BaseModel):
    layout: int
    title: str = ""
    bullets: list[str] = Field(default_factory=list)


class Deck(BaseModel):
    """The model's answer: a refusal, or the slides of one lesson presentation."""

    refused: bool = False
    refusal: str = ""
    title: str = ""
    slides: list[DeckSlide] = Field(default_factory=list, max_length=MAX_SLIDES)
