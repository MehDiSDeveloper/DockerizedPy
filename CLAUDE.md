# CLAUDE.md

> **Silent («مسکوت») since 2026-12-28 (owner).** Nothing of this project runs. Work here only when the owner asks for this project by name; no reminders, deploys, services or scheduled tasks. Rule: `G:ReposCLAUDE.md` → "Silent projects".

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

**Public demo (paused since 2026-12-28):** the same seed ran at `https://actpact-demo.geekware.ir` (server app `actpact-demo`, own Postgres, noindex) so people can try the app with data; same login as above. Deploy it with `devops/safe-deploy.ps1 actpact-demo`; to re-seed, on the server in `/srv/actpact-demo`: `docker compose down`, `sudo rm -rf data/postgres data/media`, deploy again, then `docker compose exec -T app python -m app.scripts.seed_demo`. The seed's in-process client uses `https://demo` because production cookies are `Secure`. Details: `devops/RUNBOOK.md` Apps table.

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

- **Now off:** the `actpact.ir` app container is stopped on purpose since 2026-11-29 (owner's choice, `restart=no`;
  RUNBOOK row marked `(off)`). A deploy starts it, so no deploy (and no restart) until the owner asks. Its database and the demo `actpact-demo.geekware.ir` are stopped too since 2026-12-28 (`devops/RUNBOOK.md` "Paused apps").
- **actpact.ir runs on the shared VPS since 2026-10-08** (moved off Liara: its app there was down with a 502). Server-wide details: `G:\Repos\devops\RUNBOOK.md`.
  Folder `/srv/dockerizedpy`, compose project `actpact`, app on `127.0.0.1:8010`, Caddy in front. `liara.json` is left over from Liara and unused.
  Live on **https://actpact.ir** since 2026-10-11 (Arvan A records → 91.207.18.218, cloud off; Caddy gets the Let's Encrypt cert).
- **`docker-compose.prod.yml` is standalone**, not an overlay: `docker-compose.yml` is the dev setup (debugpy, `--reload`, source mount, public 5432).
  The server `.env` has `COMPOSE_FILE=docker-compose.prod.yml`, so a plain `docker compose ...` in `/srv/dockerizedpy` uses it. It sets `ENVIRONMENT=production` and builds `DATABASE_URL` from `POSTGRES_*`.
- Postgres is `postgres:17-alpine` in the same compose (data in `data/postgres`, uid 70; the Debian image's uid 999 is the host's `caddy` user). Uploads in `data/media`.
- Deploy an update yourself, never ask: `G:/Repos/devops/safe-deploy.ps1 dockerizedpy`, alone in PowerShell (snapshot, uploads the working copy without `.env*`, `data/`, `mobile/`; rebuilds; waits for 200 on `/manifest.webmanifest`). `start.sh` runs the migrations and `seed_admin` on every boot.
- The server `.env` was made by `devops/make-env.sh dockerizedpy` (fresh `SECRET_KEY`, DB password, `SEED_ADMIN_PASSWORD`; admin email copied from the local `.env`). VAPID keys were generated on the server: never rotate them. Change a key with `devops/env-set.sh dockerizedpy`.
- **Sign-in codes go through Bale Safir** (keys set in the server `.env` 2026-12-14; `docs/agents/sms-signin.md`). The Kavenegar fallback still has no `KAVENEGAR_OTP_TEMPLATE`, so a phone without Bale gets an error. Email + password login works.
- Started with a **fresh database** (the Liara data was not moved). To import a Liara dump: `pg_restore` it into the `db` container while the app is stopped (see RUNBOOK).
- **`/sitemap.xml` + `/robots.txt`** (`app/routers/seo.py`) are submitted to Google Search Console. The sitemap lists only what a signed-out visitor can open: the challenge list, `/views/auth/`, and non-draft challenges passing `listing_visibility_filter(None)` (`tests/test_seo.py`). Absolute URLs come from the request, so they need uvicorn's `--proxy-headers`.
- Nightly server backup runs `deploy/backup-db.sh` (pg_dump into `data/backups/`) before archiving `data/` (without `data/postgres`).

## Detailed docs (read only the one your task touches)

Details live in `docs/agents/`. Before changing an area, read its file; after changing it, update that file in the same commit.

- `docs/agents/architecture.md`: two router layers, auth (page 303 vs API 401), ownership and visibility, roles and `can()`,
  list order, archive-not-delete, models, schemas, logging, async DB. Read before any backend change.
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

