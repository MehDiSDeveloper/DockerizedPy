<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### The admin panel

`/views/admin/` + `templates/admin/index.html` is the member roster; it is a page of its own rather than admin-only branches inside member screens. `get_admin_page_user` answers a signed-in member **404**; `get_admin_user` answers a JSON caller **403**.

The roster is searched (name *and* email), role-filtered and lazily paged with the challenge list's machinery: a `.search-bar`, a three-option `.seg`, `createInfiniteScroller()` over `GET /views/admin/fragment` (which `{% include %}`s `admin/_member_rows.html` for page one and re-serves it bare with `X-Has-More`), state mirrored into the query string. Two load-bearing details: the fragment takes **`get_admin_user`**, not the page dependency (a `fetch()` needs a real 401); and a row carries its own `data-member-name` / `data-member-role` with one delegated listener, because a page-level JSON array cannot describe rows arriving on page two. A row whose role no longer matches the active filter is **repainted, never dropped** — the scroller's `offset` counts server-returned rows, so removing one skips a member.

**The profile is the panel's member screen**, not a second one: a roster row is a plain `<a>` into `/views/users/{id}`. That page branches on three flags from `routers/views/user.py`: `is_own_profile` (logout, settings, history), `can_administer` (the banner and the role row; false on your own profile, since the server refuses self-demotion), and `can_edit`, their union — the *only* flag the avatar picker and account sheet read, so an operator's edit is the same `PATCH /users/{id}` a member's is.

**The moderation roster** is `/views/admin/challenges` + `admin/_challenge_rows.html`: the public challenge list's own screen, served with `fetch_challenge_page(..., scope_all=True)` — the one caller allowed to skip `listing_visibility_filter` — with each row actionable. `scope_all` is a parameter on the shared query, not a second query builder.

A row shows the derived **status pill** *and* a hint spelling out the two stored fields moderation writes (lifecycle, visibility), because the derived badge cannot tell a draft from a not-yet-started challenge. The sheet PATCHes only changed fields and every action ends in `scroller.reset()` rather than a hand-patched row — the pill is derived. Delete refuses client-side with the reason when others have joined, matching the server's 409.

The panel index reaches it through a `.setting-row` plus three «یک نگاه» counts that link into the list each counts: «عضو» is an in-page anchor, «چالش» opens the roster, «عضویت» opens it with `?sort=members`.

**«عضویت» is a sort, not a fourth screen** — `fetch_challenge_page(sort=SORT_MEMBERS)` and a two-button `.seg`. The rank is counted live off `Enrollments` (`_member_count()`), **not** `ChallengeStats.participant_count`, which is monotonic and would rank an abandoned challenge above a live one. The roster does not offer `velocity` (a discovery question) and refuses it rather than ignoring it.

**The participant roster is the drill-down, and it is operator-only.** `/views/admin/challenges/{id}/members` (fragment `admin/_participant_rows.html`, query `fetch_participant_page` in `routers/enrollment.py`) is the one screen answering *who is in this* — exactly what `profile_visibility_filter` withholds from a member, which is why challenge-detail renders initials and never a roster. Page 404s a member, fragment 403s a `fetch()`, and there is **no JSON endpoint**. Rows link to profiles (an operator passes that filter) and carry **no actions** — removing someone from a challenge is not a power `permissions.py` grants. A member-facing participant list means loosening that one function, not opening this route. Search reuses `apply_member_filters`.

The way in is the moderation row's «N عضو» line, a real `<a>` in a `.sr-foot`; the row's delegated click handler bails on any `<a>` it contains. That count is *every* enrollment, while `data-challenge-others` is the non-owner count the delete guard uses — two different numbers on purpose.

Two entry points to the panel, both rendered only when `viewer_is_admin` and both pointing at a self-gating route: a `.setting-row` on `/views/settings/`, and a `.menu-item` on the profile. The profile one reads `viewer`, never the profile's own user. Neither is a fifth bottom-nav tab.
