<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### Derived challenge status — the badge and the filter are one rule

A `Challenge` has no start/end column, so the status (`شروع نشده` / `در حال اجرا` / `تمام شده`) is **derived** in `routers/challenge.py` from `lifecycle_status`, `due_date`, and two keys of the cadence JSON:

- **finished** — archived, or `due_date` / `cadence.end_date` past
- **upcoming** — not finished, and either still a draft or `cadence.datetimes[0]` is ahead
- **active** — everything else

It is written twice on purpose: `challenge_status(challenge)` renders a card, `status_filter(status)` is the SQL behind `?status=` (the list pages server-side, so a Python-side filter could not page). **Both are restricted to the same four inputs so a card and the filter can never disagree** — which is why a `schedule` challenge whose sessions have all passed still reads *active* until `due_date` passes: only element `[0]` of `cadence.datetimes` is reachable portably from SQL (SQLite's `json_extract` has no negative index). Adding an input means adding it to both halves.

`?status=` is accepted by `GET /challenges/`, `/views/challenges/` **and its `/fragment`** — or the other statuses leak back in on scroll. Farsi labels and icons live in `STATUS_META` in `views/challenge.py`, reaching templates as the `status_meta` global plus a `challenge_status` filter. Colours are the `--st-*` tokens, shared by the card stripe, its pill and the matching filter button. The pill always spells the status out.

On the list page status and search stay on-screen; category and the "my challenges" scope live in a `createSheet` filter sheet (`type: "chips"`) with a count badge and removable chips, so a filter can never be left on invisibly.

### «ریل» و «لیست» — the challenge list's two shapes

`/views/challenges/` draws the **same cards** two ways, and the shape is the only state there is. `.rail` on `#clList` (the default) makes each card a full-width cover; `.is-immersive` on that same element turns the feed into a fixed, scroll-snapped reader. Everything lives in `challenge/_challenge_cards.html`, the «ریل» section of `styles.css`, and one block at the foot of `challenge-list.html`'s script.

**One markup, not two partials.** A second card template is a second thing to keep in step — and, more importantly, it would make the mode a *server* parameter, so switching would be a refetch. Because it is a class toggle, search, `?status=`, the filter sheet, the query-string mirroring and `createInfiniteScroller` all carry on untouched in both modes, and switching costs nothing and loses no position. `_challenge_cards.html` is rendered by the group router's Jinja env too, which registers a smaller filter set — a filter added here that only `views/challenge.py` registers is a 500 on the group page and a green suite everywhere else (`tests/test_challenge_view_modes.py` pins it).

**The cover is a placeholder with one seam.** There is no image field yet. `.explore-thumb` — the same element the list mode draws as a 52px thumb, painted from the same `[data-cat]` hue — becomes the cover: the category's gradient run deeper, its glyph at cover size, and the app's own `--tile-url` texture. When the field lands, an `{% if c.image_url %}<img …>{% endif %}` **inside that div** is the whole change, and every challenge without a picture keeps exactly what it has now. Colour adds no channel: status keeps its `--st-*` edge and pill, category keeps `--cat-*`.

**The card stays one real `<a>`.** «لیست» is therefore unchanged — the tap navigates and no handler has an opinion. «ریل» preventDefaults and opens the reader instead — but only the tap that *opens* it: the social controls stop their own event, and once the reader is open the listener returns before the preventDefault, so a tap on the card is the anchor navigating as it always did. There is no separate «صفحه چالش» control, because *not* preventing the default is the whole action.

**The reader is the list itself, gone `position:fixed`.** No panels are built, so a card from page two of the infinite scroll behaves exactly like one the page rendered; `.rail-extra` (the cadence in words, the collapsible description) ships inside every card and is `display:none` until then. Three things are load-bearing: `scroll-snap-type:y mandatory` **plus** `scroll-snap-stop:always`, so the reader is never parked between two challenges and a fling cannot skip one; the section's `min-height` is frozen to the list's rendered height before it leaves the flow, or the page behind collapses and the browser clamps away the scroll offset the member came from; and the reader asks `scroller.loadMore()` from its own scroll handler, because the page's sentinel is behind a fixed overlay and can never intersect again. It closes on ✕, Esc and `popstate` — a `pushState` on open is what makes the phone's back gesture close the reader rather than leave the page.

**The choice is remembered per device**, under `localStorage["chalesh-challenge-view"]`, read by a small inline script **immediately after** the container — «ریل» ships in the markup so only a member who chose «لیست» needs correcting, and from `{% block scripts %}` that correction would repaint a frame in. Same trade `layout.html` makes for the theme. The switch is a two-button `.seg` on a row of its own: it changes *how* results are drawn, not which, so it sits below the filters rather than among them, and the status row is already at the width a 360px phone can hold.

### The home dashboard

`/views/home/` is a dashboard over the member's own activity; `build_dashboard` in `views/home.py` is the only place reading a member's *whole* run. Four questions in order: «نبض امروز» (a ring of today's completions plus streak/week/lifetime tiles), «روند فعالیت» (the twelve-week grid), «تمرکز تو» (categories of the last 30 days), then the enrollment list.

Everything is **read live off `CheckIns`**: the only per-member stored numbers are the two streaks (recomputed, never incremented), and `legacy_completed_count` is frozen pre-migration data that must never surface as a live figure. The exception is the remaining-today count, which comes from `get_today_items` so the ring and the امروز tab cannot disagree.

Three load-bearing facts about the grid:

- **Columns are Saturday-aligned weeks** (`week_start`), not rolling 7-day chunks, so each *row* is one weekday — a habit that always breaks on the same day shows as a pale row. Losing the alignment leaves the grid rendering perfectly while meaning nothing.
- **Cells are keyed on the stored `occurrence_local_date`**, never re-derived, so a backfilled occurrence lands on the day it was *for*. Only "which day is today" needs a zone, and that takes `DEFAULT_TIMEZONE`.
- **Levels are capped, not normalised** (`HEATMAP_MAX_LEVEL`), or one heavy day repaints an unchanged past.

The ring reuses the `.mine-card`/`.ring-*` primitive and its legend carries **only the ring's own two slices**; month labels are ISO dates with a `month-only` hint converted by `renderDates()`; «تمرکز تو» rows read `--cat` from their own `data-cat` (with the accent fallback). Unenrolling ends in `window.location.reload()` — it moves the ring, both streaks, the week counter and the tab count at once.

**The «تمام‌شده» bucket is the challenge's derived status, not `Enrollments.status`.** No route ever writes anything but `active` onto that column (only the mock seed does), so a branch on `Enrollment.status == COMPLETED` was always empty. `_fetch_enrollment_page` and the `stat_active`/`stat_done` counts in `home()` (and their twins in `views/user.py`) join `Challenge` and filter with `status_filter(STATUS_FINISHED)`. The admin roster still shows the raw column, which answers a different question.
