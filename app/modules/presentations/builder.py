from io import BytesIO

from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.presentation import Presentation as PptxDeck
from pptx.shapes.placeholder import SlidePlaceholder
from pptx.slide import Slide, SlideLayout

from app.modules.presentations.deck import Deck

TITLE_KINDS = {PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE}
CONTENT_KINDS = {PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT}
BODY_KINDS = CONTENT_KINDS | {PP_PLACEHOLDER.SUBTITLE}


class TemplateError(Exception):
    """The uploaded file is not a deck that can be used as a template."""


def open_template(data: bytes) -> PptxDeck:
    try:
        return Presentation(BytesIO(data))
    # python-pptx raises many exception types for a file that is not a deck.
    except Exception as exc:
        raise TemplateError("The template is not a valid .pptx file.") from exc


def describe_layouts(data: bytes) -> list[str]:
    """One line per layout for the model: index, name, and text placeholders."""
    prs = open_template(data)
    return [
        f"{index}: {layout.name} ({_text_kinds(layout) or 'no text placeholders'})"
        for index, layout in enumerate(prs.slide_layouts)
    ]


def build_presentation(template: bytes, deck: Deck) -> bytes:
    """Return a new deck in the template's design, with one slide per planned slide."""
    prs = open_template(template)
    _remove_slides(prs)
    layouts = list(prs.slide_layouts)
    # A title slide also has a body placeholder (its subtitle), so the fallback
    # looks for a content placeholder.
    fallback = next((lay for lay in layouts if _has(lay, CONTENT_KINDS)), layouts[0])
    for planned in deck.slides:
        layout = (
            layouts[planned.layout] if 0 <= planned.layout < len(layouts) else fallback
        )
        # Bullets need a body placeholder, or they would be lost.
        if planned.bullets and not _has(layout, BODY_KINDS):
            layout = fallback
        _fill(prs.slides.add_slide(layout), planned.title, planned.bullets)
    out = BytesIO()
    prs.save(out)
    return out.getvalue()


def _remove_slides(prs: PptxDeck) -> None:
    # python-pptx has no public API for deleting slides. The part is dropped with its
    # relationship, so the sample slides are not written to the output.
    slide_ids = prs.slides._sldIdLst
    for slide_id in list(slide_ids):
        prs.part.drop_rel(slide_id.rId)
        slide_ids.remove(slide_id)


def _fill(slide: Slide, title: str, bullets: list[str]) -> None:
    title_ph = _first(slide, TITLE_KINDS)
    body_ph = _first(slide, BODY_KINDS)
    keep: set[int] = set()
    if title_ph is not None and title:
        title_ph.text_frame.text = title
        keep.add(title_ph.shape_id)
    if body_ph is not None and bullets:
        body_ph.text_frame.text = "\n".join(bullets)
        keep.add(body_ph.shape_id)
    # An empty placeholder would show "Click to add text" in the presentation.
    for placeholder in list(slide.placeholders):
        if placeholder.shape_id not in keep:
            element = placeholder._element
            element.getparent().remove(element)


def _first(slide: Slide, kinds: set[PP_PLACEHOLDER]) -> SlidePlaceholder | None:
    return next(
        (ph for ph in slide.placeholders if ph.placeholder_format.type in kinds), None
    )


def _text_kinds(layout: SlideLayout) -> str:
    return ", ".join(
        ph.placeholder_format.type.name.lower()
        for ph in layout.iter_cloneable_placeholders()
        if ph.placeholder_format.type in TITLE_KINDS | BODY_KINDS
    )


def _has(layout: SlideLayout, kinds: set[PP_PLACEHOLDER]) -> bool:
    return any(
        ph.placeholder_format.type in kinds
        for ph in layout.iter_cloneable_placeholders()
    )
