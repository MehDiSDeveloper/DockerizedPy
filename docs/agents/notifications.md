<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### Notifications — the event is stored, the sentence is derived

`app/models/notification.py` (the row), `app/notifications.py` (the wording and the only way one is created), `app/routers/notification.py` (queries + three JSON endpoints), `views/notification.py` + `templates/notification/` (the page and its `/fragment`). The bell in `layout.html` is the only entrance.

**A notification stores the event, never the text.** There is no `title`/`body` column — `kind` + `actor_user_id` + `challenge_id` + `group_id`, and `NOTIFICATION_META` is the single place a kind becomes Farsi (reaching templates as the `notification_title` / `notification_text` / `notification_icon` filters via `register_notification_filters`). Rewording is a code change rather than a migration over every row. `NotificationRead` keeps that outward: it answers `kind`/`actor_name`/`challenge_title` structured.

**`notify()` / `notify_many()` are the only door in**, holding four invariants a call site would forget:

1. **You are never told about your own action** — a notification whose recipient is its actor is dropped. Every emitting site has a case where the two coincide.
2. **It lands in the event's own transaction** — they `db.add()` and never `commit()`; the caller commits once.
3. **The recipient's mute list is honoured** — `Users.muted_notification_kinds` is a JSON list of codes (NULL and `[]` both mean nothing muted), checked here rather than at each site. This is why they are async: they read the recipients' column once per call (`_mute_map`), so a broadcast stays one query. A *mute* list rather than a subscribe list, so a new kind is on for everyone with no backfill.
4. **`anonymous_actor=True` drops the actor** (see anonymity above).

**Kinds.** Someone joined or left a challenge you own (both halves — a feed that only announces growth flatters); a challenge you are enrolled in changed lifecycle state; and six group kinds.

**The membership pair fires only for a non-public challenge** (`membership_is_announced` in `routers/enrollment.py`, asked by both halves). A public challenge is a noticeboard — its owner invited nobody — so an arrival is a roster number rather than an event; private and unlisted took a link the owner handed out. The two `hint`s say «خصوصی» for that reason. The lifecycle broadcast (`notify_lifecycle_change`) is deliberately *not* narrowed and is keyed on the **new state alone, only on a real transition**: an archived challenge stops producing occurrences, so an untold member just watches their streak stop. Moderation is the case it matters most for.

**Access is one clause**: every statement in `routers/notification.py` carries `Notification.user_id == <session user>`; there is no client-supplied recipient. The page takes `get_page_user`, the `/fragment` takes `get_current_user_id`.

**Marking read is a POST the page sends**, not a side effect of the GET. `POST /notifications/read` stamps every unread row of the caller's (`read_at.is_(None)` in the UPDATE, so re-reading never rewrites when it was first seen), fired once the rows are on screen and repainting nothing — so what was new keeps its «تازه» mark for that view while the bell goes quiet next page. Hence no per-row `PATCH`, no `DELETE`, no «خوانده‌نشده» tab.

**The switches are `/views/settings/notifications`** — one row per kind, built server-side from `NOTIFICATION_META` (which carries `hint` beside `title`/`text`/`icon`), so a kind cannot ship without a switch. The control is a native checkbox inside `.switch` wrapped by the `.sr-head` label. `initNotificationPrefs()` saves on tap through `GET`/`PUT /notifications/prefs` — **one kind per body**, not the whole map, so two devices cannot undo each other — moving optimistically and snapping back with a toast on failure.

**The bell's count is client-side on purpose.** `initNotificationBell()` asks `GET /notifications/unread-count` once the page is up; doing it server-side would mean every view router running one more COUNT and a route that forgot showing a wrong badge. It renders only for a signed-in visitor, uses plain `fetch` rather than `apiFetch` (a background count must not bounce someone out on a stale cookie), and `data-icon` sits on an **inner** span, because `renderIcons()` replaces its element's whole innerHTML.

Colour here means exactly one thing: **unread**. `Challenge.notifications` and `Group.notifications` cascade.

### Push — the notification, delivered to the device

`app/webpush.py` (the protocol and nothing else), `app/push.py` (the queue, the dispatcher, the table's writes), `app/models/push.py`, `app/schemas/push.py`, `app/routers/push.py` (three routes, no page), the `push` / `notificationclick` half of `app/static/js/sw.js`, and `initPushSwitch()` / `resyncPushSubscription()` in `app.js`. `python -m app.scripts.generate_vapid_keys` mints the one credential it needs.

**It is a consequence of `notify()`, never a second way to reach a member.** `push.queue()` is called from `notifications._add` — the one door — *after* the four invariants have run, so a push cannot say something the bell does not, cannot report your own action back to you, cannot carry a name an anonymous participant dropped, and cannot arrive for a kind that was muted. A new emitting site gets push for free and has nothing to remember. That is invariant five, and it is enforced in the same three lines as the rest.

**Nothing is sent before the transaction commits.** `notify()` adds and does not commit; there is no un-sending a notification from a lock screen. So the row is *queued* into a list `RequestLogMiddleware` created before the handler ran, and `push.dispatch()` reads that list after the handler returned — the first moment the transaction is known to have ended, and off the path of the response the member is waiting on. Two mechanics carry it:

- **The queue is a mutable list in a `ContextVar`, not a var each caller rebinds.** Starlette's `BaseHTTPMiddleware` runs the endpoint in a task of its own, so a `ContextVar` *set* downstream is invisible upstream — while a list the middleware created and the endpoint appended to is the same object on both sides. Outside a request (a script, a boot task, a test) the var is unset and `queue()` does nothing, so nothing anywhere branches on "are we in a request".
- **Whether a queued row committed is read from the identity map** (`inspect(obj).identity`), never by touching `notification.id`: a rolled-back pending object goes back to transient and loses its identity, a committed one keeps it with no refresh and no I/O. That is why a refused enrolment silently pushes nothing.

**One row per device, and the endpoint is its identity.** `PushSubscriptions` is a table rather than a column on `Users` because a member reads on a phone and a laptop and switching one off must not switch the other. The endpoint is UNIQUE and `save_subscription` upserts on it, so re-subscribing — a browser refreshing its own handle, a member re-granting permission, the page's once-per-session re-post — updates rather than accumulates. **A dead subscription is deleted, never flagged**: 404/410 from a push service is the only reliable signal, and every send is therefore also the sweep (there is no job runner; see `purge_expired_codes`).

**The protocol is hand-rolled, and that is a smaller dependency than the alternative.** RFC 8291 (encrypt to the device), RFC 8188 (the aes128gcm container) and RFC 8292 (the VAPID assertion) come to about a hundred lines together, they cannot change under us, and `pywebpush`/`py-vapid` are wrappers over `cryptography` — which is now the one new pin. `app/webpush.py` knows nothing about this app, the way `app/sms.py` knows nothing about OTP policy; the two easy things to get wrong are both commented there (ES256 wants the raw `r||s` pair, not `cryptography`'s DER; the `\x02` delimiter is plaintext, not framing).

**No keys means the feature does not exist.** `settings.push_enabled` is the whole switch: `GET /push/key` answers `{"enabled": false}`, the settings row never un-hides, `subscribe` stores nothing and `dispatch` returns before doing any work. That is the default, and unlike the SMS gateway there is no development fallback — a code can be read out of a log, a lock screen cannot. Rotating the pair invalidates every existing subscription, the same class of decision as rotating `secret_key`.

**The switch is device state, so the server does not decide it.** «روی این دستگاه» ships `hidden` on `/views/settings/notifications` and `initPushSwitch()` un-hides whichever row applies — the install row's own trade. It reads its state from the browser's own `getSubscription()` rather than from anything stored, so a member who revoked permission in the system settings sees an off switch instead of a lie; a `denied` permission disables the row and says only the browser can undo it. It sits **above** the kind switches because it answers *where* an allowed notification lands while they answer *which*, and the two are one rule read twice.

Permission is asked **only on the tap**. A prompt on page load is the fastest way to be denied forever — the browser remembers the answer and there is no second chance to explain first.

**Where it does not work, and why the screen says so.** iOS has Web Push from 16.4 and **only inside an installed app**: Safari in a tab has no `PushManager` at all, so an iPhone that has not added «چالش» to the home screen gets an explanation and a pointer at the install steps rather than a switch. The **Android Capacitor shell is the same case** and deliberately unaddressed: an Android WebView implements no Push API, so the row simply does not render there — the installed PWA is the way to get push on Android today, and the native gateway `docs/ANDROID.md` names is the other half, unbuilt.

**The worker holds the only code a push can reach**, since a message arrives with no tab open. It words nothing: `build_payload` builds the title and the sentence from `NOTIFICATION_META` through the same `notification_title`/`notification_text` the feed renders with, so rewording a kind moves the bell, its switch and the lock screen together. `tag` is `kind:challenge_id`, so a second comment on one challenge replaces the first rather than stacking — a phone is not where a list is read. A tap navigates a window that is already open (`clients.matchAll` → `focus()` → `navigate()`) instead of launching a second copy of the app, and `target_url` falls back to the feed, which is always a real page.

**Where it grows.** The dispatcher is one background task doing bounded-concurrency HTTP (`MAX_CONCURRENT_SENDS`); a broadcast to a few hundred members is a few hundred small POSTs. The day that is not enough, the change is `deliver()` writing to a queue instead of to the push services — `notify()` does not know `app/push.py` exists, and `app/push.py` does not know what raised the row.
