<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### The leaderboard

`/views/challenges/{id}/leaderboard` (+ `/fragment`) ranks one challenge's participants. Pieces: `fetch_leaderboard_page` / `leaderboard_rank` / `assign_ranks` / `leaderboard_standing` in `routers/enrollment.py`, `participant_display` in `app/identity.py`, `build_leaderboard_rows` in `views/challenge.py`, and `challenge/leaderboard.html` + `_leaderboard_rows.html`.

**It does not widen `profile_visibility_filter`.** A row is a `<div>`, not an `<a>`; the admin participant roster stays the only screen linking a participant to a profile.

**What it widens is membership.** `_leaderboard_challenge` gates in two steps and the order matters: `challenge_visibility_filter` composed into the query first (a challenge you cannot see is a plain **404**), then `challenge_role(...) is not None` (a member who has not joined a challenge they *can* see is a **403** — joining is the thing they need to be told). Asking through `challenge_role` lets an owner who unenrolled still reach it. Page/fragment follow the 303/401 split.

**Anonymity is honoured by `participant_display`**, the name-half of `participant_avatar` and deliberately in the same module. An anonymous participant keeps their score and loses their name and picture («عضو ناشناس»). They are **not** dropped — removing the row would let everyone derive who is missing. Your own row is always you.

**Ranks are counted live off `CheckIns`, and ties share a rank.** Volume is `COUNT(CheckIns) WHERE state='completed'` as a correlated subquery — never `ChallengeStats.total_completions` (challenge-wide *and* monotonic) or `legacy_completed_count`. Streaks come from `Enrollments.current_streak`, legitimate because `compute_streaks` recomputes it. Ranking reads **one** leading key, with the other metric shown beside it as the tie-break. `leaderboard_rank` is `1 + count(score > mine)` (competition ranking); `assign_ranks` extends that across a page — the first row's rank is that query and the rest is arithmetic — so a tie straddling a page boundary is still shared, which a bare `offset + i + 1` would break. «رتبه تو» is `leaderboard_standing`, calling the same two functions.

**`?sort=` is two options** (`completions` | `streak`), mirrored into the query string; an unrecognised value is **refused** by the pattern, not silently defaulted. Ordering falls through to `newest_first(Enrollment)`.

It is a page of its own because it is ordered and lazily paged. There is exactly **one** way in — a `.lb-entry` row in challenge-detail's «من» panel, rendered only when `participant_count > 1` — and it is in «من» rather than «درباره» because a link a non-participant could tap would lead to a 403. Colour means *rank* and borrows `--gold`; the podium is `[data-podium]` tinting the top three rank badges rather than a raised trio, so a four-way tie at rank 1 tints four badges instead of breaking a three-slot frame.
