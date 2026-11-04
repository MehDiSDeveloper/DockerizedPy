<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### Cadence, occurrences, and check-ins

`app/occurrences.py` is pure logic — no DB, no routes — turning a `CadenceUnion` plus an enrollment's `start_date`/`timezone` into today's due occurrences, streaks, the writability of a key, and the occurrences ahead (`upcoming_occurrences` / `count_occurrences_between`). Read it before touching `routers/checkin.py`, `routers/today.py`, or the challenge-detail heatmap.

**`occurrence_key` contract** — the letter prefix keeps keys from colliding if a cadence changes mid-life:

| Cadence | Key format | Example |
|---|---|---|
| `once` | `single` | `single` |
| `schedule` | `S` + ISO-8601 UTC instant | `S2026-09-14T06:00:00+00:00` |
| `recurring_days` | `D` + local ISO date | `D2026-09-14` |
| `recurring_quota` (week) | `W` + local Saturday ISO date + `#` + seq | `W2026-09-12#1` |
| `recurring_quota` (month) | `M` + **Jalali** `YYYY-MM` + `#` + seq | `M1405-06#3` |

**Weekdays are Iranian-indexed everywhere: `0 = Saturday … 6 = Friday`**, not Python's Monday-0. Convert with `(d.weekday() + 2) % 7` (`to_ir_weekday`). Weeks start Saturday — `week_key()` returns `W<local Saturday date>`, not an ISO year-week.

**Months are Jalali.** `month_key()` emits `M1405-06`, `period_bounds(d, "month")` returns that month's real span, and `is_occurrence_day`'s `every_n_months` steps Jalali months. This is not cosmetic — a Gregorian month reset mid-Shahrivar split a user's quota across two buckets. Migration `e91c47d2f0a3` rewrote the old `M2026-08`-style keys, re-deriving each row's period from its own `occurrence_local_date` (a Gregorian month straddles two Jalali months, so the old key alone is ambiguous). `_parse_period_key` rejects Jalali years outside `PLAUSIBLE_JALALI_YEARS` so an un-migrated key fails closed.

Conversion lives in **`app/jalali.py`** — pure arithmetic, no dependency. `tests/test_jalali.py` checks all ~44,000 days from 1300 to 1420 against ICU's Persian calendar, the same authority the browser formats with, so the server cannot bucket a date into a month the UI labels differently.

**Backfill window**: a key is writable only within `BACKFILL_DAYS = 2` of its occurrence closing (`once` never closes). `is_key_writable()` is the security boundary for `POST /checkins` — it re-derives whether a client-supplied key is legal for the cadence and enrollment; never trust the key as given. Outside the window, create/edit/delete return 403.

**Idempotency**: a duplicate `POST /checkins` is a success — on `IntegrityError` the router rolls back, re-selects the existing row and returns it with `200`. For `recurring_quota` keys a `#seq` collision is retried once with `seq + 1` before that 200 path; a second collision returns 409.

**Streaks are always recomputed, never incremented.** `compute_streaks()` walks `expected_keys_desc()` backwards from today and is the only writer of `current_streak`/`longest_streak` — there is no `+= 1` anywhere. Bounded by `MAX_STREAK_WALK = 400`.

The single most important edge case: two enrollments on one challenge in different timezones, fed the identical UTC instant, derive different `occurrence_key`s — anything computing "today" from a shared clock instead of each enrollment's own `timezone` breaks this.

**Challenge-detail is three tab panels, not one scroll.** `challenge-detail.html` splits by *question*: «من» (personal ring, streak tiles, run strip, timeline/quota history, membership facts), «برنامه» (the plan card, upcoming occurrences, `due_date`), «درباره» (description, rules, collective progress with participant avatars, and a details grid holding only what the other two don't). A visitor with no enrollment gets no «من» and lands on «برنامه». The selected panel lives in the URL hash, which makes a shared link land where it was shared from *and* survives the reload a check-in triggers. A figure appears in exactly one place — the hero's three stats swap with the viewer.

`build_cadence_plan` in `views/challenge.py` is the one place a cadence is described to a human, rendered for non-participants too. It branches per `CadenceKind` (`schedule` → sessions-passed plus first/last dates; `recurring_days` → a Saturday-first weekday strip and a 30-day count; `recurring_quota` → the current Jalali period's bounds; `once` → no calendar), reads in the viewer's own enrollment timezone (falling back to `DEFAULT_TIMEZONE`), and emits **ISO dates plus a `format` hint, never formatted text**.

The panel builders return dicts, not tuples: `build_history_timeline` → `items`/`summary`/`has_more`/`strip`/`today_key`; `build_quota_period_rows` → `rows`/`summary`/`today_key`. `summary` carries the full four-state tally because the ring shows a *share* and `missed` is derived at read time. `today_key` is the occurrence the sticky CTA offers to record.

**Every check-in mutation on this page ends in `window.location.reload()`** — one check-in moves the ring, the legend, both streak tiles, the run strip, the week counter and the CTA at once.

### Anonymous participation — the policy decides, the answer is stored

A challenge carries `identity_mode` (`named` | `anonymous` | `member_choice`), an enrollment carries `is_anonymous`, and `app/identity.py` is the only place the first becomes the second.

**The policy decides; the request is consulted only where the policy defers to it.** `resolve_anonymity(identity_mode, requested)` runs at the write boundary in `routers/enrollment.py`. A body asking to hide inside a `named` challenge gets a *named* enrolment and a 201, not a 422. An unrecognised mode falls back to the column default rather than raising.

**The answer is stored, not re-derived on every read.** Recomputing from the challenge's *current* mode is what makes a mode change retroactive and silently unmasks people. So `identity_mode` is in `locked_fields` (`update_challenge`), frozen by `count_non_owner_enrollments` — before anyone joins there is nothing to break.

**The owner is never anonymous.** The creator's auto-enrolment is `is_anonymous=False` in every mode and `resolve_anonymity` is not consulted for it; challenge-detail names them «سازنده». Anonymity is about participation; authorship is separate.

**Two surfaces hide something, one deliberately does not.** Participant avatars go through the `participant_avatar` filter, which answers `None` for an anonymous member so `avatar_url` renders `_default.svg` (their own avatar is recognisable elsewhere). The owner's join/leave notifications are raised with `anonymous_actor=True`, so the row is stored with **no** `actor_user_id` and the sentence falls back to `UNKNOWN_ACTOR` («یکی از اعضا»), indistinguishable from a deleted account — a wording reserved for anonymity would announce that someone chose it. That drop happens at the *write*, after the self-drop rule has run against the real actor: `ENROLLMENT_LEFT` outlives the enrollment row that carried the choice. The operator's participant roster is the exception (moderating abuse it cannot attribute is not moderation) and marks the row «ناشناس برای بقیه».

**`EnrollmentUpdate` deliberately does not carry `is_anonymous`** — `update_my_enrollment` writes its body onto the row with a blind `setattr`, so the field there would be a way around the resolution. Changing one's mind goes through `PATCH /enrollments/{challenge_id}/anonymity`, which runs the answer back through `resolve_anonymity` and answers **409** in a challenge that decides for everyone.

The choice is asked once, in the join sheet, and only when `asks_the_joiner(identity_mode)`. That sheet is why `createSheet` grew `onClose` (a sheet that *asks* must hear about a dismissal) and per-field `hint`. Farsi labels follow the per-surface pattern (D7): `IDENTITY_LABELS`/`HINTS`/`ICONS` in `views/challenge.py`, plus the create wizard's own client-side copy — adding a mode means editing both.

**A second write boundary, defaulting the other way.** `resolve_assigned_anonymity` is `resolve_anonymity` for somebody *put into* a challenge, differing in one case: `member_choice` resolves to **anonymous**. Somebody who was never asked is not named.
