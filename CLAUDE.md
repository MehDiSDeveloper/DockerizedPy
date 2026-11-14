# CLAUDE.md

Guidance for Claude Code (claude.ai/code) working in this repository.

## Project overview

«چالش» / Challenge Manager — a FastAPI app where users create fitness/habit **challenges** (cadence-based: one-time, scheduled, recurring-days, recurring-quota) and **enroll** in each other's, then log progress as **check-ins** against a **Today** feed. A challenge is one shape of a more general **commitment** — three settable axes (who vouches, what counts as evidence, what became of a report), of which today's challenge is the all-defaults case. Two front doors over one model set: a JSON CRUD API and server-rendered Jinja2 pages (Farsi, RTL). Auth is hand-rolled cookie sessions. Groups let an organisation gather its people and hand out challenges.

Source code: GitHub `MehDiSDeveloper/DockerizedPy` (public). A `.env` file was committed once in early history and stays readable there: treat any secret it held as leaked and never reuse it.

## Commands

Everything runs through the venv at `.venv/` (`.venv/Scripts/` on Windows).

```powershell
uvicorn app.main:app --reload          # local dev
docker-compose up                      # app + debugpy on :5678
ruff check .                           # lint (no config file — ruff defaults)
alembic upgrade head                   # schema (start.sh runs it on boot)
alembic revision --autogenerate -m "…" # after a model change; review it, then `alembic check`
python -m app.scripts.copy_sqlite_to_postgres data/challenges.db  # one-shot move of old SQLite data
python -m app.scripts.generate_mock_data          # seed 10 users / 30 challenges / 60 enrollments
python -m app.scripts.set_user_role EMAIL admin   # make the first admin (--list to see roles)
python -m app.scripts.seed_admin                  # ensure the SEED_ADMIN_* account exists
python -m app.scripts.generate_vapid_keys          # the Web Push key pair, once per deploy
python -m app.scripts.bump_version patch            # cut a release (patch|minor|major, --dry-run)
.venv\Scripts\python -m pytest tests\ -q          # throwaway SQLite file; set TEST_DATABASE_URL to run on Postgres
```

**Promo demo** (for the Reels/Story recordings in `G:\Repos\promo\actpact\`): a separate stack in `demo/` -- its own Postgres and app container on `http://127.0.0.1:8020`, data only in Docker volumes, nothing shared with the dev db or production. `app/scripts/seed_demo.py` fills it (10 members with Persian names, ~22 challenges with months of check-ins, groups, a subgroup, roadmaps, a pact, comments, likes, notifications; the demo login is in that file). It reuses `generate_test_user.build()` for the histories and drives the JSON API in-process for everything social, so notifications are real. It refuses a non-empty database.

```bash
bash demo/up.sh            # create/start the demo and seed it if empty
bash demo/up.sh --fresh    # wipe the demo data and seed again (do this before re-recording)
bash demo/down.sh          # remove the demo completely: containers, image, volumes
```

**Public demo:** the same seed runs at `https://actpact-demo.geekware.ir` (server app `actpact-demo`, own Postgres, noindex) so people can try the app with data; same login as above. Deploy it with `devops/safe-deploy.ps1 actpact-demo`; to re-seed, on the server in `/srv/actpact-demo`: `docker compose down`, `sudo rm -rf data/postgres data/media`, deploy again, then `docker compose exec -T app python -m app.scripts.seed_demo`. The seed's in-process client uses `https://demo` because production cookies are `Secure`. Details: `devops/RUNBOOK.md` Apps table.

Dependency gotchas:

- **`requirements.txt` is UTF-16 encoded.** Writing it with a plain-text tool corrupts it — use `pip freeze > requirements.txt` and verify the BOM after editing.
- It pins `starlette<1.0.0`. The venv can drift ahead of that pin, which breaks **every** `TemplateResponse` call with a confusing signature error. If all HTML pages suddenly 500, check `pip show starlette` first.
- `generate_mock_data.py` imports `faker`, which is in the local venv but **missing from `requirements.txt`**, so the seed script fails inside the Docker image.

Debugging in Docker: `.vscode/launch.json` → "Docker: Attach to FastAPI" (`localhost:5678`, `${workspaceFolder}` → `/app`). The compose `command` already wraps uvicorn in debugpy, so leave `debugpy.listen(...)` commented in `app/main.py`.

## Versioning

**Read this before you change anything.** The version this app is on is
`__version__` in `app/version.py`, and it is the *released* number -- what is
deployed right now, not what you are about to add. Your change belongs to the
version *after* it.

So every change owes the repository one line, and it is the only thing an
agent has to remember here:

**Add a line under `## [Unreleased]` in `CHANGELOG.md`.** Written for the
reader of a release note, not the reviewer of a diff -- what changed for a
member, under **Added** / **Changed** / **Fixed** / **Removed** / **Security**.
A pure refactor with no visible consequence needs no line; anything a member,
an operator or an integrator could notice does.

**Never hand-edit a version number.** Four files carry one, and one script
writes all four:

| File | What it holds | Written by |
|---|---|---|
| `app/version.py` | `__version__`, the source | `bump_version` |
| `mobile/app.config.json` | APK `versionName` + `versionCode` | `bump_version` |
| `app/static/js/sw.js` | `CACHE_VERSION` | `bump_version` |
| `CHANGELOG.md` | the dated heading | `bump_version` |

`python -m app.scripts.bump_version patch|minor|major` bumps the number,
propagates it, promotes `## [Unreleased]` into a dated section, and stops --
committing and tagging (`git tag v<x.y.z>`) stay the operator's. It refuses a
release with an empty `Unreleased`. `tests/test_version.py` fails the moment
the four disagree, which is the only reason the three derived copies are safe
to have.

**What the number means** (SemVer read as a product -- nobody imports this
app): **major** = a contract broken or a migration that cannot be rolled back,
**minor** = a feature somebody can see, **patch** = a fix, a copy change, a
style tweak. Bumped once per *release*, never per commit.

Two versions are deliberately **not** this one and must not be tied to it:
`TOUR_VERSION` in `tour.js` means "show the onboarding again", and an Alembic
revision is a database's own position. `CACHE_VERSION` *is* tied, because the
thing it retires is exactly what a release replaces -- which is what stops a
deploy from serving the previous release's CSS.

The running version is visible in three places, so a deploy that silently
served the previous build can be told from one that shipped a broken change:
the `app.started` log line, FastAPI's own metadata (`/docs`), and the note at
the foot of `/views/settings/`.

## Testing

`tests/conftest.py` spins up a per-test SQLite file (fast, no server), creates the schema with `Base.metadata.create_all`, overrides `get_db`, and drives the real app through `httpx.AsyncClient` (`ASGITransport`). `pytest.ini` sets `asyncio_mode = auto`. The app itself runs only on Postgres; `TEST_DATABASE_URL=postgresql+asyncpg://…/<empty disposable db>` runs the same suite there (each test drops and recreates the schema) — do that when a change touches SQL that could behave differently between the two.

SQLite-in-tests only works because enum-shaped columns are plain `VARCHAR` — SQLite cannot represent a PG enum, so an enum-shaped test failure means a native PG enum crept back onto one of those columns. For the same reason a Boolean `server_default` is `false()`/`true()`, never `text("0")` (which Postgres rejects).

**Don't test everything either.** A test earns its place by pinning a rule that could silently regress. Skip UI and wording changes unless the behaviour itself matters.

**Don't run the suite for every small edit.** Run tests when a change touches a rule documented here (occurrences, auth/visibility, cadence keys, roles) or when something plausibly broke — not after a copy tweak, a style change, or a one-line template edit. Prefer the one relevant test file over the whole suite.

Test files are named after what they pin; read the relevant one before changing a rule below or in `docs/agents/`. Nearly every invariant documented here has a test: occurrences, jalali, timezone boundaries, check-in idempotency, challenge lifecycle/status, page & object authorization, roles, admin panel/challenges/participants/profile, home dashboard, list ordering, notifications, anonymity, leaderboard, OTP auth, explainers, tour anchors, the group subsystem (groups, invites, challenges, visibility, privacy, notifications, requests, leaving), the roadmap subsystem (step gating, all six completion rules, the two refusals, the archive skip, the structural lock, both scope filters, invite capacity under concurrency), and the act layer (referee approve/reject, an act with no referee, self-ruling, the proof claim's four rules, group distribution and its dashboard, the commitment score, the log).

## Configuration

`app/config.py` (`pydantic-settings`) reads `database_url`, `environment`, `secret_key` from `.env`. Two env files: `.env` (local, gitignored) and `.env.docker` (used by `docker-compose.yml`); `.env.example` documents the shape. `secret_key` signs session cookies. `environment != "development"` flips the session cookie to `secure=True`.

**Every environment runs on Postgres — local (the compose `db` service), compose, and production (its own `db` service on the VPS, see «Production» below).** `DATABASE_URL` is `postgresql+asyncpg://…`; `DEFAULT_DATABASE_URL` points at the compose db from the host. The engine uses `pool_pre_ping` because a managed Postgres drops idle connections. `alembic.ini`'s `sqlalchemy.url` is dead — `alembic/env.py` overwrites it with `settings.database_url`. `data/` holds only uploaded media locally; on the server it also holds `postgres/` and `backups/`.

**A schema change is a model change plus a migration.** `app/scripts/bootstrap_db.py` (run by `start.sh`) runs `alembic upgrade head`, then the idempotent `backfill_enrollment_roles`. After editing a model: `alembic revision --autogenerate`, read the file (autogenerate misses the server default a populated table needs for a new NOT NULL column), `alembic upgrade head`, and `alembic check` must say "No new upgrade operations detected". Revision `bfb2303d362b` is the catch-up for everything added while the app ran on SQLite. Old SQLite data moves once with `app/scripts/copy_sqlite_to_postgres.py` (target at head and empty; ids copied, sequences reset).

**The operator account is seeded on every boot.** A deploy's database is a different database and the first admin cannot be made through the app, so `start.sh` runs `app/scripts/seed_admin.py`: creates `SEED_ADMIN_EMAIL`/`SEED_ADMIN_PASSWORD` with `role=admin` if unknown, promotes an existing member, does nothing if already admin, does nothing at all when `SEED_ADMIN_EMAIL` is empty (the default). **It never rewrites an existing account's password** — otherwise the env var is a way to take over any account whose email is put in it. `SEED_ADMIN_RESET_PASSWORD=true` forces it for one boot (the locked-out escape hatch). Both env files are gitignored *and* in `.dockerignore`; production reads these from `/srv/dockerizedpy/.env` on the server.

## Production: where and how this app is live

- **actpact.ir runs on the shared VPS since 2026-10-08** (moved off Liara: its app there was down with a 502). Server-wide details: `G:\Repos\devops\RUNBOOK.md`.
  Folder `/srv/dockerizedpy`, compose project `actpact`, app on `127.0.0.1:8010`, Caddy in front. `liara.json` is left over from Liara and unused.
  Live on **https://actpact.ir** since 2026-10-11 (Arvan A records → 91.207.18.218, cloud off; Caddy gets the Let's Encrypt cert).
- **`docker-compose.prod.yml` is standalone**, not an overlay: `docker-compose.yml` is the dev setup (debugpy, `--reload`, source mount, public 5432).
  The server `.env` has `COMPOSE_FILE=docker-compose.prod.yml`, so a plain `docker compose ...` in `/srv/dockerizedpy` uses it. It sets `ENVIRONMENT=production` and builds `DATABASE_URL` from `POSTGRES_*`.
- Postgres is `postgres:17-alpine` in the same compose (data in `data/postgres`, uid 70; the Debian image's uid 999 is the host's `caddy` user). Uploads in `data/media`.
- Deploy an update from Windows: `G:\Repos\devops\deploy.ps1 dockerizedpy` (uploads the working copy without `.env*`, `data/`, `mobile/`; rebuilds; waits for 200 on `/manifest.webmanifest`). `start.sh` runs the migrations and `seed_admin` on every boot.
- The server `.env` was made by `devops/make-env.sh dockerizedpy` (fresh `SECRET_KEY`, DB password, `SEED_ADMIN_PASSWORD`; admin email copied from the local `.env`). VAPID keys were generated on the server: never rotate them. Change a key with `devops/env-set.sh dockerizedpy`.
- **SMS sign-in does not work yet**: `KAVENEGAR_API_KEY` is set but `KAVENEGAR_OTP_TEMPLATE` (or `KAVENEGAR_SENDER`) is empty, which is a hard error outside development. Email + password login works.
- Started with a **fresh database** (the Liara data was not moved). To import a Liara dump: `pg_restore` it into the `db` container while the app is stopped (see RUNBOOK).
- **`/sitemap.xml` + `/robots.txt`** (`app/routers/seo.py`) are submitted to Google Search Console. The sitemap lists only what a signed-out visitor can open: the challenge list, `/views/auth/`, and non-draft challenges passing `listing_visibility_filter(None)` (`tests/test_seo.py`). Absolute URLs come from the request, so they need uvicorn's `--proxy-headers`.
- Nightly server backup runs `deploy/backup-db.sh` (pg_dump into `data/backups/`) before archiving `data/` (without `data/postgres`).

## Detailed docs (read only the one your task touches)

Details live in `docs/agents/`. Before changing an area, read its file; after changing it, update that file in the same commit.

- `docs/agents/frontend.md`: templates, CSS/JS, front-end conventions, dates and times in the UI. Read before any template or UI change.
- `docs/agents/admin.md`: the admin panel.
- `docs/agents/challenge-list.md`: derived challenge status (badge + filter), the «ریل»/«لیست» list shapes, the home dashboard.
- `docs/agents/checkins.md`: cadence, occurrences, check-ins, anonymous participation.
- `docs/agents/notifications.md`: stored notification events, their sentences, and web push to devices.
- `docs/agents/leaderboard.md`: the leaderboard.
- `docs/agents/sms-signin.md`: signing in by SMS (codes, Safir/SMS sending).
- `docs/agents/groups.md`: groups and membership visibility.
- `docs/agents/path.md`: «مسیر» (course of challenges): scope filters, engine, step states, editing, roles, screens.
- `docs/agents/act.md`: «تعهد» (Act): check-in states, proof, referees, log, score, screens.
- `docs/agents/reactions-comments.md`: reactions and comments (polymorphic subject, threading).
- `docs/agents/uploads-avatars.md`: uploaded pictures and avatars.
- `docs/agents/onboarding.md`: «راهنمای درجا» explainer, «فضای من», the onboarding tour.
- `docs/agents/brand.md`: «نشان»: logo, wordmark, launch screen.
- `docs/agents/pwa-android.md`: PWA layer and the Capacitor Android shell (also see `docs/ANDROID.md`, `docs/BAZAAR.md`).

## Architecture

### Two router layers over one model set

`app/routers/` is the JSON API (`/challenges`, `/users`, `/enrollments`, `/groups`, `/invites`, `/roadmaps`, `/roadmap-invites`, `/auth`, `/checkins`, `/today`). `app/routers/views/` is the SSR layer (`/views/...`). Both mounted in `app/main.py`, both hitting the same models. `/` redirects to `/views/today/`.

They are **not** independent: query/visibility logic belongs in the API router and is imported by the view (`views/challenge.py` imports `challenge_visibility_filter`, `fetch_challenge_page` and the page-size constants from `routers/challenge.py`). Only presentation lives in `views/`.

`app/routers/group` is a **package** for size alone: `queries.py` holds shared queries with no routes, `members.py`/`invites.py`/`participants.py` hold handlers, and `__init__.py` re-exports every name imported from `app.routers.group` elsewhere.

Challenge creation goes through one `create_challenge_record` in `routers/challenge.py` (it does everything short of the commit; each caller commits and shapes its own response). The two copies had already drifted — the SSR half omitted `is_anonymous=False`, so an anonymous challenge could hide its own author. Some create/auth logic is still duplicated across the layers; when changing it, check the parallel handler.

**The layers are not meant to mirror each other.** Only `create` has a `/views/` twin (it answers JSON `{id}` to a `fetch()`); every other mutation is called from page JS against the JSON API. `GET /challenges/{id}/stats`, `GET /enrollments/{id}/history` and `GET /today/` are API-only (the SSR pages compute the same numbers inline). The `/views/*/fragment` routes return card markup for infinite scroll and are deliberately not JSON. What *is* a gap is a JSON endpoint no page can reach.

### Auth (`app/auth.py`)

Hand-rolled — no passlib, no JWT, no session store:

- Passwords: `pbkdf2_sha256$<iterations>$<salt_b64>$<digest_b64>`, 260k iterations, verified with `hmac.compare_digest`.
- Sessions: a stateless cookie `base64(user_id:expires_at).HMAC-SHA256` keyed on `settings.secret_key`, 7-day expiry. Nothing server-side, so **rotating `secret_key` logs everyone out** and there is no revocation.
- Dependencies: `get_current_user_id` (401s), `get_optional_user_id` (`None`), `get_current_user`, `get_page_user`.

`POST /auth/login` and `POST /users/` set the cookie; `POST /auth/logout` clears it. The HTML login page is `/views/auth/`; protected view routes redirect there with `?next=<path>`, and it bounces an already-signed-in visitor straight to `next`.

### Page auth vs API auth — the 303/401 split

- **`get_page_user`** is for full-page SSR routes. It raises `LoginRequired` — deliberately not an `HTTPException` — which `app/main.py` turns into a `303` to `/views/auth/?next=<path+query>`, clearing the cookie. Query strings are preserved.
- **`get_current_user_id`** stays on `/views/*/fragment` routes and the whole JSON API, where a real `401` is load-bearing: `createInfiniteScroller()` reads that status to redirect, and a `fetch()` would silently follow a `303` and append the login page as cards.

`get_page_user` returns the **`User` row**, not the id: a cookie signed for a since-deleted account still verifies, so the row lookup is the only thing that fails it closed.

**Gated pages** (`tests/test_page_authorization.py` is the list): `/views/today/`, `/views/home/`, `/views/challenges/create`, `/views/users/{id}`. Challenge **discovery stays open** — `/views/challenges/` and `/views/challenges/{id}` run on `challenge_visibility_filter(None)`, which already narrows an anonymous visitor to public challenges.

### Ownership and visibility — the rule to preserve

Routers derive the acting user from the session, **never** from a path/query/body param. Mutating a challenge or user requires ownership (403 otherwise). Enrollment routes are keyed on `challenge_id` + the session user; there is no client-supplied `user_id` in `routers/enrollment.py`.

**Object-level access is a composed SQL predicate, not a post-load `if`.** There are four such filters and no permissions framework: `challenge_visibility_filter` (`routers/challenge.py`) — visible if public, owned, enrolled, or a step of a roadmap you are walking; `profile_visibility_filter` (`routers/user.py`); `group_visibility_filter` (`app/groups.py`); `roadmap_visibility_filter` (`app/roadmaps.py`). Each is `.where()`-ed in so a miss falls out as "no such row", and each is shared by both front doors. Loosening a rule means editing one function.

**Profiles are own-only for members, reachable by an operator.** `profile_visibility_filter(viewer)` answers `true()` for a holder of `Perm.USER_VIEW_ANY` and `User.id == viewer.id` otherwise. Both `GET /views/users/{id}` and `GET /users/{id}` compose it. Nothing links a member to another profile and ids are sequential, so a miss is a **404** on both doors. The admin read still answers `UserPublicRead`; the wider `UserAdminRead` is confined to the `Perm.USER_LIST` roster route.

**403 vs 404.** Where the caller could already see the resource, 403 is honest. Where a 403 would answer the only question an enumerator is asking, it is a 404:

| Route | Not yours | Why |
|---|---|---|
| `/views/users/{id}`, `GET /users/{id}` | **404** | sequential ids, no in-app link to another profile |
| `PATCH`/`DELETE /checkins/{id}` | **404** | a 403 maps every member's logged history. The 403s left on these routes are *backfill-window* refusals about your own row |
| `PATCH`/`DELETE /challenges/{id}` | **404** if invisible, **403** if visible | the mutation selects through `challenge_visibility_filter` too |

Pages fail *authentication* with a 303 and *authorization* with 404/403; `get_page_user` running first keeps a signed-out visitor from getting the forbidden answer.

**`GET /users/` is the admin panel's roster** — the one read that ignores `profile_visibility_filter`, gated on `Perm.USER_LIST`, answering `UserAdminRead`. Paginated and filterable (`q`, `role`, `offset`, `limit`) through `fetch_member_page` / `apply_member_filters`, so the panel and the API cannot disagree about what a search matches.

### Roles — four axes, one `can()`

`app/permissions.py` is the only place a role becomes an answer. Callers ask for a permission, never a role: `can(user, Perm.CHALLENGE_DELETE, challenge=c)`. Policy is the grant maps there, so a new role is a row in a map instead of a sweep for `role == "admin"`. `can()` runs *after* a row is in hand — it does not replace the visibility filters, or the 404-vs-403 split collapses.

Four role sources, **deliberately never merged**:

- **`Users.role`** (`member` | `admin`) — app-wide, "may you run the place". Default `member`.
- **`Enrollments.role`** (`participant` | `owner`) — one challenge. The creator's auto-enrolment is `owner`.
- **`GroupMembership.role`** (`member` | `admin` | `owner`) — one group.
- **`Roadmap.owner_id`** (`owner` | nothing) — one course. The narrowest axis: one role and no membership table of roles to reconcile, and an axis anyway, because an `owner_id ==` comparison spread across a router is precisely what `can()` replaces.

Merging them makes an admin the silent owner of everything. **No app-wide role grants a per-challenge, `GROUP_*` or `ROADMAP_*` permission, and no group role grants a `CHALLENGE_*` one**; `tests/test_user_roles.py` and `tests/test_groups.py` parametrize that over both global roles.

`Challenge.owner_id` / `Group.owner_id` stay the record of ownership; `challenge_role(...)` and `group_role(...)` resolve the column against the membership row — an owner may unenrol from their own challenge, deleting the only row carrying `owner`. The membership handed in is checked to belong to the asker.

**Moderation is not ownership.** Admin grants `CHALLENGE_LIST_ALL`, `CHALLENGE_MODERATE`, `CHALLENGE_DELETE_ANY` and deliberately **not** `CHALLENGE_EDIT`. Changing what state a challenge is in is moderation; changing what it says is authorship. Two mechanics in `routers/challenge.py` enforce it: `reachable_for(user)` is the clause every challenge *mutation* selects through (the visibility filter for everyone, `true()` for `CHALLENGE_LIST_ALL`), and `MODERATABLE_FIELDS = {lifecycle_status, visibility}` is a whole-body rule — a non-owner's PATCH passes only when *every* key is moderatable, so one request that renames and archives is refused entire. Deletion buys nothing extra: the 409 protecting logged history applies to operator and owner alike.

**Support is the one place an admin may edit rather than moderate.** `USER_VIEW_ANY` / `USER_EDIT_ANY` let an operator open and correct any member's profile — the opposite call from `CHALLENGE_EDIT`, because an account's fields are the member's own record rather than authored content. Every such write goes through `update_user`, which stamps `last_modifier_user_id` with the **acting** user. Three things stay out: the **password** (no route sets someone else's; `seed_admin.py` is the reset), the **role** (`PATCH /users/{id}/role`), and **deletion** (`DELETE /users/{id}` is own-only and 409s once history exists).

**Writing a role.** `PATCH /users/{id}/role` (`UserRoleUpdate`, admin-only) is the only door, kept off `UserUpdate` so the profile PATCH can never be a side channel. Self-demotion is a 400. The *first* admin is made with `python -m app.scripts.set_user_role <email> admin`, not by a "first signup wins" rule.

**Migration** is models-only: both role columns carry a default so a migration can add them to a populated table, and `bootstrap_db.backfill_enrollment_roles` marks each creator's own enrolment `owner` (idempotent, every boot).

### List ordering — one rule, newest first

Every paginated list orders by `newest_first(Model)` in `app/models/audit_base.py` = `(created_at.desc(), id.desc())`. A member and an operator read the same list in the same order.

`created_at` is the key because it is what the ordering *means*, and it is immutable (routers only write `updated_at`), so a scroller cannot re-show a row. **The `id` tie-break is not decoration**: `server_default=func.now()` has second granularity on SQLite, so a seed run writes blocks of rows sharing a timestamp and a page boundary inside such a block drops or repeats one. `?sort=velocity` and `?sort=members` keep their own leading key and fall back to this pair.

**One list reads the other way**: a group's *pending* membership requests are a queue, so `fetch_request_page` orders oldest-first (still falling through to the id tie-break).

### Deleting a challenge — archive is the normal exit

`DELETE /challenges/{id}` is for a challenge that should never have existed. It cascades through every enrollment, check-in and the stats row, so it is refused with **409 once any non-owner has enrolled** — the same `count_non_owner_enrollments` threshold that locks `cadence`/`goal_*`/`identity_mode`. The supported exit from a live challenge is `PATCH lifecycle_status="archived"`.

The cascades on `Challenge.enrollments` / `.stats` / `.checkins` are **load-bearing**: every child FK is NOT NULL and `ChallengeStats.challenge_id` is a PK, so without them SQLAlchemy's de-association raises and *every* delete is a 500. `DELETE /users/{id}` does the opposite: no cascades, and it catches the `IntegrityError` to answer 409.

### Models (`app/models/`)

- `AuditBase` is an abstract `Base` subclass adding `created_at` / `updated_at` / `last_modifier_user_id`. Routers set the latter two by hand on every mutation — there is no ORM event hook.
- `Challenge` is a flat table (the old single-table-inheritance split is gone). Recurrence lives in `cadence_kind` (`once` | `schedule` | `recurring_days` | `recurring_quota`) and `cadence` (JSON, shaped by `CadenceUnion`). `visibility` and `lifecycle_status` are plain `String`. `goal_amount`/`goal_unit` describe an optional collective target; a check-in's `amount` is required iff `goal_unit is not None`. `legacy_cadence` is a verbatim JSON snapshot of pre-migration recurrence columns — preserved user data, never read by application code, not scaffolding to clean up.
- `Enrollment` joins `User`↔`Challenge`, unique on `(user_id, challenge_id)`. Per-enrollment `timezone` (IANA, default `Asia/Tehran`), `start_date`, `current_streak`/`longest_streak`, `last_checkin_local_date` feed the occurrence engine. `legacy_completed_count` is read-only and is never converted into `CheckIn` rows.
- `CheckIn` (table `CheckIns`) is one row per recorded occurrence: `enrollment_id` + a denormalized `challenge_id` (so the velocity query needs no join), `occurrence_key`, `state` (`completed`/`skipped` only — `pending`/`missed` are derived at read time), the local date and UTC instant, a `timezone` snapshot, optional `amount`/`unit`/`note`/`photo_url`. `UniqueConstraint(enrollment_id, occurrence_key)` is the idempotency guarantee.
- `ChallengeStats` (PK = `challenge_id`) holds **monotonic counters only**. There is no refresh job — Discover's 7-day velocity is computed live from `CheckIns` via `ix_checkins_challenge_created`.
- `User.avatar` and `Group.emblem` hold an **id from a fixed catalogue**, never a path. `NULL` is permanent and legitimate.
- **Table names are capitalized** (`Users`, `Challenges`, …) and must be quoted in raw SQL on Postgres.
- **`ChallengeCategory` is the one enum keeping Farsi values**; every enum from the cadence migration uses English codes. `ChallengeCategory.FITNESS == "سلامت جسمانی"` travels to the browser — JS payloads and `data-cat` attributes contain the literal Farsi, so renaming a *value* is a data migration plus template/JS changes. `Visibility`, `LifecycleStatus`, `CadenceKind`, `EnrollmentStatus` are English codes with no shared Farsi display map; each template/script inlines its own label (D7 — the per-surface pattern).

### Schemas (`app/schemas/`)

`schemas/challenge.py` is flat — `ChallengeCreate`/`Read`/`Update` each carry one `cadence: CadenceUnion`. The discriminated union lives in `app/schemas/cadence.py` (`OnceCadence` / `ScheduleCadence` / `RecurringDaysCadence` / `RecurringQuotaCadence`, keyed on `Field(discriminator="kind")`). Adding a cadence kind means a member there plus branches in `app/occurrences.py` and `build_cadence_plan` — not conditional fields on one flat schema.

`UserRead` vs `UserPublicRead` matters: the public variant drops `email` and is what `/users/` returns. `UserUpdate` overrides `name` to optional (so the avatar picker can PATCH `avatar` alone) with a validator rejecting an explicit `{"name": null}`, since that column is NOT NULL.

### Logging

`app/logging_config.py` (setup, context, `log_event`) + `app/middleware.py` (the access log). Everything goes to **stdout** — human-readable lines in development, one JSON object per line elsewhere (`LOG_LEVEL`/`LOG_FORMAT` in `.env`).

**A domain event stores a name and fields, never a sentence** — `log_event(logger, "challenge.created", challenge_id=…)`. Same trade as `app/notifications.py`: rewording never breaks a search. `challenge.created` sits inside `create_challenge_record`, the funnel both front doors share, so a create cannot happen without a line.

**Correlation is ambient.** `RequestLogMiddleware` stamps `request_id` (honouring an inbound `X-Request-ID`, echoed on the response) and `user_id` (read from the session cookie — HMAC only, no I/O) into two `ContextVar`s, and a filter puts them on every record. That is why a router logs an event without taking a `request` argument.

**Levels mean urgency, not verbosity.** INFO = it happened as designed; WARNING = a refusal a member can cause (bad password, rate limit, any 4xx, a request slower than `SLOW_REQUEST_MS`); ERROR = 5xx and unhandled exceptions. Nothing routine is ERROR, or alerts get muted. Irreversible acts (`*.deleted`, `user.role_changed`) are WARNING so they stay findable.

**No secrets, no bare PII** — ids are the join key; an email or mobile a human must recognise is masked (`mask_email`, `mask_mobile`). Performance: one line per request, `/static/` unlogged, `uvicorn.access` disabled as a duplicate, `sqlalchemy.engine`/`httpx` pinned to WARNING.

**There is no `ActionLog` table, on purpose.** Every request is already logged, and `AuditBase` (`updated_at` + `last_modifier_user_id`) records who last changed each row. A DB audit trail is worth adding only once the admin panel needs to *show* history — and then it is those ~20 `log_event` sites gaining a row, not a second mechanism.

### Async DB access

`app/database.py` builds the async engine and `AsyncSessionLocal`, defines `Base`, and imports `app.models` at the bottom so every model registers with `Base.metadata`. All routes depend on `get_db`.

Because sessions are async, **any relationship touched after the query must be eagerly loaded** — view routes use `selectinload(...)` (e.g. `selectinload(Challenge.enrollments).selectinload(Enrollment.user)`). A missing `selectinload` shows up as `MissingGreenlet` during template rendering, not as a query error.

`alembic/env.py` imports each model module explicitly for `target_metadata` — add new model modules there too.

