import logging
from contextlib import asynccontextmanager
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.auth import LoginRequired, clear_session_cookie
from app.config import BASE_DIR, MEDIA_ROOT, settings
from app.date_filters import register_date_filters
from app.explainers import register_explainer_filters
from app.logging_config import configure_logging, log_event
from app.middleware import RequestLogMiddleware
from app.routers import (
    auth,
    challenge,
    checkin,
    comment,
    enrollment,
    group,
    media,
    notification,
    otp,
    push,
    pwa,
    reaction,
    referee,
    roadmap,
    seo,
    today,
    user,
    verification,
)
from app.routers.views import admin as admin_views
from app.routers.views import auth as auth_views
from app.routers.views import challenge as challenge_views
from app.routers.views import group as group_views
from app.routers.views import home as home_views
from app.routers.views import notification as notification_views
from app.routers.views import roadmap as roadmap_views
from app.routers.views import settings as settings_views
from app.routers.views import space as space_views
from app.routers.views import today as today_views
from app.routers.views import user as user_views
from app.routers.views import verification as verification_views
from app.version import __version__

# Before anything else can log. Handlers installed after the first record is
# written would silently drop it.
configure_logging()
logger = logging.getLogger("app.lifecycle")


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Boot and shutdown, each one line.

    The boot line names the three facts an operator checks first when a
    deploy behaves unlike the last one: which version is actually running,
    which environment it thinks it is in, and which database it opened.
    `database` is the backend, never the URL -- that string can carry a
    password.

    `version` is here because a deploy that silently served the previous
    build is indistinguishable from one that shipped a broken change, and
    this line is the cheapest place to tell the two apart.
    """
    log_event(
        logger,
        "app.started",
        version=__version__,
        environment=settings.environment,
        database="postgres",
    )
    yield
    log_event(logger, "app.stopped")


app = FastAPI(title="Challenge Manager API", version=__version__, lifespan=lifespan)
app.add_middleware(RequestLogMiddleware)

templates = Jinja2Templates(directory=BASE_DIR / "templates")
register_date_filters(templates.env)
register_explainer_filters(templates.env)


class RevalidatedStaticFiles(StaticFiles):
    """Force browsers to revalidate static assets instead of serving a
    stale copy from disk cache.

    There is no cache-busting hash in the asset URLs, so without this a
    browser can hold on to an old ``styles.css``/``app.js`` after an edit
    and render the new markup against the old stylesheet -- which looks
    exactly like a broken template rather than a caching problem. The
    ETag/Last-Modified handling StaticFiles already does makes each
    revalidation a cheap 304, so this costs a conditional request, not a
    re-download.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


class ImmutableStaticFiles(StaticFiles):
    """The opposite trade from the class above, for the opposite kind of file.

    A media key is generated per upload and never reused, so a URL under
    `/media/` names one immutable set of bytes: replacing a picture mints a
    new key and the old URL stops being referenced. That makes a long
    `immutable` cache exactly right -- and it is what keeps a roster of forty
    photographs from costing forty conditional requests on every page.
    """

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return response


@app.exception_handler(LoginRequired)
async def login_required_page(request: Request, exc: LoginRequired):
    """Send an anonymous visitor to the login page, then back where they were.

    ``next`` carries the full path *and* query so a deep link survives the
    round trip -- landing back on a bare ``/views/home/`` after logging in
    would silently drop whatever filter or challenge they were opening.
    ``views/auth.py`` re-clamps it to a same-site path on the way out, so a
    crafted URL cannot turn this into an open redirect.

    The cookie is cleared on the way out: reaching here with one at all means
    it was expired, forged, or signed for an account that no longer exists, so
    leaving it in place would only re-fail the same way on the next page.
    """
    target = request.url.path
    if request.url.query:
        target = f"{target}?{request.url.query}"
    response = RedirectResponse(
        url=f"/views/auth/?next={quote(target, safe='')}", status_code=303
    )
    clear_session_cookie(response)
    return response


@app.exception_handler(StarletteHTTPException)
async def http_exception_page(request: Request, exc: StarletteHTTPException):
    """Render SSR errors as HTML instead of the API's JSON ``{"detail": ...}``.

    The view routers raise the same ``HTTPException`` as the JSON API, so
    without this a bad ``/views/...`` URL (or an unknown one) dumps raw JSON
    into the browser. Everything outside ``/views/`` keeps the JSON shape.
    """
    if request.url.path.startswith("/views/"):
        # exc.detail is English and internal -- show a Farsi message instead.
        message = (
            "چالش یا کاربر مورد نظر پیدا نشد."
            if exc.status_code == 404
            else "مشکلی پیش آمد."
        )
        return templates.TemplateResponse(
            "common/error.html",
            {"request": request, "title": "خطا", "error": message},
            status_code=exc.status_code,
            headers=getattr(exc, "headers", None),
        )
    return await http_exception_handler(request, exc)


@app.get("/")
async def root():
    return RedirectResponse(url="/views/today/", status_code=307)


app.include_router(auth.router)
app.include_router(otp.router)
app.include_router(challenge.router)
app.include_router(user.router)
app.include_router(enrollment.router)
app.include_router(group.router)
# The invite landing is its own prefix: whoever holds a code must not need
# the group's id, which is the whole reason a code exists.
app.include_router(group.invite_router)
app.include_router(checkin.router)
app.include_router(notification.router)
app.include_router(reaction.router)
app.include_router(comment.router)
app.include_router(roadmap.router)
# The invite landing is its own prefix: whoever holds a code must not need
# the roadmap's id, which is the whole reason a code exists.
app.include_router(roadmap.invite_router)
app.include_router(today.router)
# The act layer: who vouches for an act, and the loop they close.
# `referee.router` shares the /challenges prefix with the challenge router
# on purpose -- these routes *are* about one challenge, and a second prefix
# would say they were about something else.
app.include_router(referee.router)
app.include_router(verification.router)
app.include_router(media.router)
# The manifest and the service worker, both at addresses the /static mount
# cannot serve: one needs a media type Python does not know, the other needs
# the origin's root for its scope.
app.include_router(pwa.router)
# robots.txt and sitemap.xml: only what a signed-out visitor can open.
app.include_router(seo.router)
# The three routes a device uses to ask to be woken. No page of its own -- the
# notification settings screen drives them.
app.include_router(push.router)

app.include_router(admin_views.router)
app.include_router(auth_views.router)
app.include_router(challenge_views.router)
app.include_router(group_views.router)
app.include_router(group_views.invite_router)
app.include_router(home_views.router)
app.include_router(notification_views.router)
app.include_router(roadmap_views.router)
app.include_router(roadmap_views.invite_router)
app.include_router(settings_views.router)
# «فضای من» owns /views/space/ *and* the two old list addresses, which now
# render the same page on their own segment.
app.include_router(space_views.router)
app.include_router(today_views.router)
app.include_router(user_views.router)
# «تأییدها» -- the referee's cross-act queue. Not a bottom-nav tab: the way
# in is a row on «فضای من», rendered only when something is waiting.
app.include_router(verification_views.router)
app.mount("/static", RevalidatedStaticFiles(directory=BASE_DIR / "static"), name="static")
app.mount("/media", ImmutableStaticFiles(directory=MEDIA_ROOT), name="media")
# Uncommenting the line below also requires re-adding `import debugpy` above.
# debugpy.listen(("0.0.0.0", 5678))
