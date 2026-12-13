# Architecture

Read before any model, router, auth, permission or database change. Moved from `CLAUDE.md` as is.

## Two router layers over one model set

`app/routers/` is the JSON API (`/challenges`, `/users`, `/enrollments`, `/groups`, `/invites`, `/roadmaps`, `/roadmap-invites`, `/auth`, `/checkins`, `/today`). `app/routers/views/` is the SSR layer (`/views/...`). Both mounted in `app/main.py`, both hitting the same models. `/` redirects to `/views/today/`.

They are **not** independent: query/visibility logic belongs in the API router and is imported by the view (`views/challenge.py` imports `challenge_visibility_filter`, `fetch_challenge_page` and the page-size constants from `routers/challenge.py`). Only presentation lives in `views/`.

`app/routers/group` is a **package** for size alone: `queries.py` holds shared queries with no routes, `members.py`/`invites.py`/`participants.py` hold handlers, and `__init__.py` re-exports every name imported from `app.routers.group` elsewhere.

Challenge creation goes through one `create_challenge_record` in `routers/challenge.py` (it does everything short of the commit; each caller commits and shapes its own response). The two copies had already drifted — the SSR half omitted `is_anonymous=False`, so an anonymous challenge could hide its own author. Some create/auth logic is still duplicated across the layers; when changing it, check the parallel handler.

**The layers are not meant to mirror each other.** Only `create` has a `/views/` twin (it answers JSON `{id}` to a `fetch()`); every other mutation is called from page JS against the JSON API. `GET /challenges/{id}/stats`, `GET /enrollments/{id}/history` and `GET /today/` are API-only (the SSR pages compute the same numbers inline). The `/views/*/fragment` routes return card markup for infinite scroll and are deliberately not JSON. What *is* a gap is a JSON endpoint no page can reach.

## Auth (`app/auth.py`)

Hand-rolled — no passlib, no JWT, no session store:

- Passwords: `pbkdf2_sha256$<iterations>$<salt_b64>$<digest_b64>`, 260k iterations, verified with `hmac.compare_digest`.
- Sessions: a stateless cookie `base64(user_id:expires_at).HMAC-SHA256` keyed on `settings.secret_key`, 7-day expiry. Nothing server-side, so **rotating `secret_key` logs everyone out** and there is no revocation.
- Dependencies: `get_current_user_id` (401s), `get_optional_user_id` (`None`), `get_current_user`, `get_page_user`.

`POST /auth/login` and `POST /users/` set the cookie; `POST /auth/logout` clears it. The HTML login page is `/views/auth/`; protected view routes redirect there with `?next=<path>`, and it bounces an already-signed-in visitor straight to `next`.

## Page auth vs API auth — the 303/401 split

- **`get_page_user`** is for full-page SSR routes. It raises `LoginRequired` — deliberately not an `HTTPException` — which `app/main.py` turns into a `303` to `/views/auth/?next=<path+query>`, clearing the cookie. Query strings are preserved.
- **`get_current_user_id`** stays on `/views/*/fragment` routes and the whole JSON API, where a real `401` is load-bearing: `createInfiniteScroller()` reads that status to redirect, and a `fetch()` would silently follow a `303` and append the login page as cards.

`get_page_user` returns the **`User` row**, not the id: a cookie signed for a since-deleted account still verifies, so the row lookup is the only thing that fails it closed.

**Gated pages** (`tests/test_page_authorization.py` is the list): `/views/today/`, `/views/home/`, `/views/challenges/create`, `/views/users/{id}`. Challenge **discovery stays open** — `/views/challenges/` and `/views/challenges/{id}` run on `challenge_visibility_filter(None)`, which already narrows an anonymous visitor to public challenges.

## Ownership and visibility — the rule to preserve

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

## Roles — four axes, one `can()`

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

## List ordering — one rule, newest first

Every paginated list orders by `newest_first(Model)` in `app/models/audit_base.py` = `(created_at.desc(), id.desc())`. A member and an operator read the same list in the same order.

`created_at` is the key because it is what the ordering *means*, and it is immutable (routers only write `updated_at`), so a scroller cannot re-show a row. **The `id` tie-break is not decoration**: `server_default=func.now()` has second granularity on SQLite, so a seed run writes blocks of rows sharing a timestamp and a page boundary inside such a block drops or repeats one. `?sort=velocity` and `?sort=members` keep their own leading key and fall back to this pair.

**One list reads the other way**: a group's *pending* membership requests are a queue, so `fetch_request_page` orders oldest-first (still falling through to the id tie-break).

## Deleting a challenge — archive is the normal exit

`DELETE /challenges/{id}` is for a challenge that should never have existed. It cascades through every enrollment, check-in and the stats row, so it is refused with **409 once any non-owner has enrolled** — the same `count_non_owner_enrollments` threshold that locks `cadence`/`goal_*`/`identity_mode`. The supported exit from a live challenge is `PATCH lifecycle_status="archived"`.

The cascades on `Challenge.enrollments` / `.stats` / `.checkins` are **load-bearing**: every child FK is NOT NULL and `ChallengeStats.challenge_id` is a PK, so without them SQLAlchemy's de-association raises and *every* delete is a 500. `DELETE /users/{id}` does the opposite: no cascades, and it catches the `IntegrityError` to answer 409.

## Models (`app/models/`)

- `AuditBase` is an abstract `Base` subclass adding `created_at` / `updated_at` / `last_modifier_user_id`. Routers set the latter two by hand on every mutation — there is no ORM event hook.
- `Challenge` is a flat table (the old single-table-inheritance split is gone). Recurrence lives in `cadence_kind` (`once` | `schedule` | `recurring_days` | `recurring_quota`) and `cadence` (JSON, shaped by `CadenceUnion`). `visibility` and `lifecycle_status` are plain `String`. `goal_amount`/`goal_unit` describe an optional collective target; a check-in's `amount` is required iff `goal_unit is not None`. `legacy_cadence` is a verbatim JSON snapshot of pre-migration recurrence columns — preserved user data, never read by application code, not scaffolding to clean up.
- `Enrollment` joins `User`↔`Challenge`, unique on `(user_id, challenge_id)`. Per-enrollment `timezone` (IANA, default `Asia/Tehran`), `start_date`, `current_streak`/`longest_streak`, `last_checkin_local_date` feed the occurrence engine. `legacy_completed_count` is read-only and is never converted into `CheckIn` rows.
- `CheckIn` (table `CheckIns`) is one row per recorded occurrence: `enrollment_id` + a denormalized `challenge_id` (so the velocity query needs no join), `occurrence_key`, `state` (`completed`/`skipped` only — `pending`/`missed` are derived at read time), the local date and UTC instant, a `timezone` snapshot, optional `amount`/`unit`/`note`/`photo_url`. `UniqueConstraint(enrollment_id, occurrence_key)` is the idempotency guarantee.
- `ChallengeStats` (PK = `challenge_id`) holds **monotonic counters only**. There is no refresh job — Discover's 7-day velocity is computed live from `CheckIns` via `ix_checkins_challenge_created`.
- `User.avatar` and `Group.emblem` hold an **id from a fixed catalogue**, never a path. `NULL` is permanent and legitimate.
- **Table names are capitalized** (`Users`, `Challenges`, …) and must be quoted in raw SQL on Postgres.
- **`ChallengeCategory` is the one enum keeping Farsi values**; every enum from the cadence migration uses English codes. `ChallengeCategory.FITNESS == "سلامت جسمانی"` travels to the browser — JS payloads and `data-cat` attributes contain the literal Farsi, so renaming a *value* is a data migration plus template/JS changes. `Visibility`, `LifecycleStatus`, `CadenceKind`, `EnrollmentStatus` are English codes with no shared Farsi display map; each template/script inlines its own label (D7 — the per-surface pattern).

## Schemas (`app/schemas/`)

`schemas/challenge.py` is flat — `ChallengeCreate`/`Read`/`Update` each carry one `cadence: CadenceUnion`. The discriminated union lives in `app/schemas/cadence.py` (`OnceCadence` / `ScheduleCadence` / `RecurringDaysCadence` / `RecurringQuotaCadence`, keyed on `Field(discriminator="kind")`). Adding a cadence kind means a member there plus branches in `app/occurrences.py` and `build_cadence_plan` — not conditional fields on one flat schema.

`UserRead` vs `UserPublicRead` matters: the public variant drops `email` and is what `/users/` returns. `UserUpdate` overrides `name` to optional (so the avatar picker can PATCH `avatar` alone) with a validator rejecting an explicit `{"name": null}`, since that column is NOT NULL.

## Logging

`app/logging_config.py` (setup, context, `log_event`) + `app/middleware.py` (the access log). Everything goes to **stdout** — human-readable lines in development, one JSON object per line elsewhere (`LOG_LEVEL`/`LOG_FORMAT` in `.env`).

**A domain event stores a name and fields, never a sentence** — `log_event(logger, "challenge.created", challenge_id=…)`. Same trade as `app/notifications.py`: rewording never breaks a search. `challenge.created` sits inside `create_challenge_record`, the funnel both front doors share, so a create cannot happen without a line.

**Correlation is ambient.** `RequestLogMiddleware` stamps `request_id` (honouring an inbound `X-Request-ID`, echoed on the response) and `user_id` (read from the session cookie — HMAC only, no I/O) into two `ContextVar`s, and a filter puts them on every record. That is why a router logs an event without taking a `request` argument.

**Levels mean urgency, not verbosity.** INFO = it happened as designed; WARNING = a refusal a member can cause (bad password, rate limit, any 4xx, a request slower than `SLOW_REQUEST_MS`); ERROR = 5xx and unhandled exceptions. Nothing routine is ERROR, or alerts get muted. Irreversible acts (`*.deleted`, `user.role_changed`) are WARNING so they stay findable.

**No secrets, no bare PII** — ids are the join key; an email or mobile a human must recognise is masked (`mask_email`, `mask_mobile`). Performance: one line per request, `/static/` unlogged, `uvicorn.access` disabled as a duplicate, `sqlalchemy.engine`/`httpx` pinned to WARNING.

**There is no `ActionLog` table, on purpose.** Every request is already logged, and `AuditBase` (`updated_at` + `last_modifier_user_id`) records who last changed each row. A DB audit trail is worth adding only once the admin panel needs to *show* history — and then it is those ~20 `log_event` sites gaining a row, not a second mechanism.

## Async DB access

`app/database.py` builds the async engine and `AsyncSessionLocal`, defines `Base`, and imports `app.models` at the bottom so every model registers with `Base.metadata`. All routes depend on `get_db`.

Because sessions are async, **any relationship touched after the query must be eagerly loaded** — view routes use `selectinload(...)` (e.g. `selectinload(Challenge.enrollments).selectinload(Enrollment.user)`). A missing `selectinload` shows up as `MissingGreenlet` during template rendering, not as a query error.

`alembic/env.py` imports each model module explicitly for `target_metadata` — add new model modules there too.

