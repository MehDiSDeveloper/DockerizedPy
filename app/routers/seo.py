"""`/robots.txt` and `/sitemap.xml` -- what a search engine may read.

The sitemap lists only what a signed-out visitor can open: the challenge
list, the sign-in page, and every challenge `listing_visibility_filter(None)`
admits -- the same clause the public list runs, so a private, unlisted or
group challenge can never reach a crawler through here. Drafts are left out:
they are not finished yet. Every other page is gated and would only redirect
a crawler to the login screen.

URLs are absolute from the request's own base URL, which is the https origin
because `start.sh` runs uvicorn with `--proxy-headers`.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Request
from fastapi.responses import PlainTextResponse, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.challenge import Challenge, LifecycleStatus
from app.routers.challenge import listing_visibility_filter

router = APIRouter(tags=["seo"])

#: A ceiling far under the protocol's 50,000, so the query stays cheap.
MAX_SITEMAP_URLS = 5000


def _origin(request: Request) -> str:
    return str(request.base_url).rstrip("/")


@router.get("/robots.txt", include_in_schema=False)
async def robots(request: Request) -> PlainTextResponse:
    body = (
        "User-agent: *\n"
        "Disallow: /views/admin/\n"
        "Disallow: /media/proof\n"
        f"Sitemap: {_origin(request)}/sitemap.xml\n"
    )
    return PlainTextResponse(body, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/sitemap.xml", include_in_schema=False)
async def sitemap(request: Request, db: AsyncSession = Depends(get_db)) -> Response:
    origin = _origin(request)
    rows = await db.execute(
        select(Challenge.id, Challenge.updated_at, Challenge.created_at)
        .where(listing_visibility_filter(None))
        .where(Challenge.lifecycle_status != LifecycleStatus.DRAFT.value)
        .order_by(Challenge.id.desc())
        .limit(MAX_SITEMAP_URLS)
    )

    entries = [f"<url><loc>{origin}/views/challenges/</loc></url>",
               f"<url><loc>{origin}/views/auth/</loc></url>",
               f"<url><loc>{origin}/views/settings/privacy</loc></url>"]
    for cid, updated_at, created_at in rows:
        stamp = updated_at or created_at
        lastmod = f"<lastmod>{stamp.date().isoformat()}</lastmod>" if stamp else ""
        entries.append(
            f"<url><loc>{escape(f'{origin}/views/challenges/{cid}')}</loc>{lastmod}</url>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    return Response(
        xml,
        media_type="application/xml",
        headers={"Cache-Control": "public, max-age=3600"},
    )
