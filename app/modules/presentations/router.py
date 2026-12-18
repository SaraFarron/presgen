import secrets
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from app.core.config import settings
from app.core.templates import templates
from app.modules.auth.deps import CurrentUser, DbSession
from app.modules.auth.models import User
from app.modules.presentations import builder, llm, service, uploads

router = APIRouter()

PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
VISITOR_COOKIE = "presentations_visitor"
MAX_INSTRUCTIONS = 500
COOKIE_SECONDS = 365 * 24 * 60 * 60


@router.get("/presentations", response_class=HTMLResponse)
def presentations_page(
    request: Request, db: DbSession, user: CurrentUser
) -> HTMLResponse:
    owner = service.owner_for(user.id if user else None, _visitor(request))
    return _page(request, db, user, owner)


@router.post("/presentations", response_class=HTMLResponse, response_model=None)
def create_presentation(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    images: Annotated[list[UploadFile], File()],
    template: Annotated[UploadFile, File()],
    instructions: Annotated[str, Form()] = "",
) -> Response:
    owner = service.owner_for(user.id if user else None, _visitor(request))
    instructions = instructions.strip()[:MAX_INSTRUCTIONS]
    if service.used_count(db, owner) >= service.limit_for(owner):
        return _page(
            request,
            db,
            user,
            owner,
            error=_limit_message(owner),
            status_code=403,
            instructions=instructions,
        )
    try:
        template_bytes = uploads.read_template(template)
        photos = uploads.read_photos([photo for photo in images if photo.filename])
        layouts = builder.describe_layouts(template_bytes)
        deck = llm.create_deck(photos, layouts, instructions)
        data = builder.build_presentation(template_bytes, deck)
    except (uploads.UploadError, builder.TemplateError) as exc:
        return _page(
            request,
            db,
            user,
            owner,
            error=str(exc),
            status_code=400,
            instructions=instructions,
        )
    except llm.RefusedError as exc:
        return _page(
            request,
            db,
            user,
            owner,
            error=str(exc),
            status_code=422,
            instructions=instructions,
        )
    except llm.GenerationError as exc:
        return _page(
            request,
            db,
            user,
            owner,
            error=str(exc),
            status_code=502,
            instructions=instructions,
        )

    response: Response = RedirectResponse("/presentations", status_code=303)
    if user is None and owner.visitor_hash is None:
        # The first presentation of a visitor starts their anonymous quota.
        token = secrets.token_urlsafe(32)
        owner = service.owner_for(None, token)
        response.set_cookie(
            VISITOR_COOKIE,
            token,
            max_age=COOKIE_SECONDS,
            httponly=True,
            secure=settings.auth_cookie_secure,
            samesite="lax",
        )
    service.save(db, owner, deck.title or "Lesson", data)
    return response


@router.get("/presentations/{presentation_id}/download")
def download_presentation(
    presentation_id: int, request: Request, db: DbSession, user: CurrentUser
) -> Response:
    owner = service.owner_for(user.id if user else None, _visitor(request))
    presentation = service.get_for(db, owner, presentation_id)
    if presentation is None:
        raise HTTPException(status_code=404)
    name = quote(service.download_name(presentation.title))
    return Response(
        content=presentation.data,
        media_type=PPTX_TYPE,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}"},
    )


def _visitor(request: Request) -> str | None:
    return request.cookies.get(VISITOR_COOKIE)


def _limit_message(owner: service.Owner) -> str:
    limit = service.limit_for(owner)
    if owner.user_id is not None:
        return f"You have made all {limit} presentations your account allows."
    return (
        f"You have made all {limit} free presentations. "
        f"Sign up to make up to {settings.presentations_user_limit}."
    )


def _page(
    request: Request,
    db: DbSession,
    user: User | None,
    owner: service.Owner,
    *,
    error: str | None = None,
    status_code: int = 200,
    instructions: str = "",
) -> HTMLResponse:
    context = {
        "user": user,
        "error": error,
        "instructions": instructions,
        "used": service.used_count(db, owner),
        "limit": service.limit_for(owner),
        "user_limit": settings.presentations_user_limit,
        "presentations": service.list_for(db, owner),
    }
    return templates.TemplateResponse(
        request, "presentations/index.html", context, status_code=status_code
    )
