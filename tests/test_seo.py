"""The sitemap must list only what a signed-out visitor can open: a private,
unlisted or draft challenge reaching it would hand a crawler its URL."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.group_helpers import make_user
from tests.roadmap_helpers import make_challenge


async def test_sitemap_lists_only_public_published_challenges(
    client: AsyncClient, db: AsyncSession
):
    owner = await make_user(db, "Owner")
    public = await make_challenge(db, owner, visibility="public")
    private = await make_challenge(db, owner, visibility="private")
    unlisted = await make_challenge(db, owner, visibility="unlisted")
    draft = await make_challenge(db, owner, visibility="public", lifecycle="draft")
    await db.commit()

    r = await client.get("/sitemap.xml")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert f"/views/challenges/{public.id}</loc>" in r.text
    for hidden in (private, unlisted, draft):
        assert f"/views/challenges/{hidden.id}</loc>" not in r.text


async def test_robots_points_at_the_sitemap(client: AsyncClient):
    r = await client.get("/robots.txt")
    assert r.status_code == 200
    assert "Sitemap: " in r.text and r.text.rstrip().endswith("/sitemap.xml")
