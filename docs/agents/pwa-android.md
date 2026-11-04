<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### Installable — the PWA layer

`app/routers/pwa.py` (the manifest and the worker's address), `app/static/js/sw.js` (the worker), `app/static/offline.html`, `app/scripts/generate_app_icons.py` + the four PNGs in `app/static/img/`, the `<head>` block in all three shells, and `initServiceWorker()` / `paintInstall()` in `app.js`. No model, JSON router or visibility rule is touched by any of it.

**Two files cannot come off the `/static` mount, and that is why the router exists.** The manifest needs `application/manifest+json` — Python's `mimetypes` does not know `.webmanifest`, and a `text/plain` manifest is rejected with no symptom except that the install option never appears. The worker needs the origin's **root**: a worker fetched from `/static/js/sw.js` is scoped to `/static/` and can never see a page navigation, which is the only thing it is there for. The file still *lives* beside the rest of the front end; only its address is special.

**The head block is repeated in all three shells** (`layout.html`, `user/auth.html`, `common/error.html`) because this app has no base document — a shell that misses it is a page the app cannot be installed from, which fails silently. `tests/test_pwa.py` walks all three, the same call `test_explainers.py` makes about registrations. Safari reads none of the manifest, so the four `apple-*` tags are there for iOS and are what separate an installed app from a bookmark.

**`theme_color` is answered twice, because a manifest is one document and the theme has three states.** The manifest carries the light `--bg-0`, which is only what a launcher paints for the splash; the colour that actually follows the reader is the pair of media-keyed `<meta name="theme-color">` tags, and the pre-paint theme script **replaces both** when an explicit choice contradicts the device — a media query cannot express that.

**The worker's whole design is what it refuses to do.** No HTML is ever cached: every SSR page computes its ring, streaks and counters live off `CheckIns`, so a cached page is a page of confidently wrong numbers. Navigations are network-first and fall back to the offline page **only when `fetch` rejects**, never on a status code — the 303/401 split (a page redirects, a `/fragment` answers a real 401 `createInfiniteScroller()` reads) depends on those responses arriving exactly as written. The JSON API and every `/fragment` have **no handler at all** and fall straight through, which is also why the session cookie is untouched: the worker never constructs a request of its own for them. Non-GET is returned before anything else — a worker between a `POST /checkins` and its `(enrollment_id, occurrence_key)` idempotency is the one place this could do real damage.

`/static/` and `/media/` are cache-first with a background refresh. `CACHE_VERSION` retires old caches in `activate` (the `TOUR_VERSION` discipline), and the refresh is the safety net under it: a deploy that edits `styles.css` and forgets the bump costs one stale paint instead of pinning members to the previous release.

**The offline page is a plain static document**, not a template: a page whose entire job is to render when the server is unreachable has no business being rendered by the server. It is precached with `styles.css`, `app.js` and the two icons.

**The install row is the one thing on `/views/settings/` the server does not decide.** Whether a browser will offer an install is a fact only that browser holds, so the section and both rows ship `hidden` and `paintInstall()` un-hides what applies — the nav trail's trade, honouring the page's own rule that a row which only toasts is worse than no row. `beforeinstallprompt` is caught at *parse* time (it can fire before `DOMContentLoaded`) and the event is kept, since a browser hands it over once. iOS gets the other row: no prompt exists there, so it explains, and the steps live in the `install-ios` explainer rather than in the hint.

**Everything ships in the image.** The icons are generated once by `python -m app.scripts.generate_app_icons` and committed — the avatars' and emoji catalogue's rule, because the app runs with no outbound network — and the mark is the logo's own path at the same proportions (see «نشان» above). The maskable one is drawn smaller: Android crops to the launcher's shape and would take the corners off an "any"-sized mark.

**Push notifications are no longer «not here»** -- see «Push» below; the worker's `push`/`notificationclick` handlers are the one part of it that had to live in this file.

**Offline check-ins are deliberately not here.** The `(enrollment_id, occurrence_key)` idempotency and the `BACKFILL_DAYS` window would make Background Sync possible, but it is a feature with its own questions and its own plan.

### The Android shell — Capacitor over the deployed site

`mobile/` (its own runbook is `docs/ANDROID.md`). A Capacitor WebView pointed
at the deploy, packaged as an APK for Cafe Bazaar. It renders nothing: the web
app is loaded from `serverUrl`, so every page, cookie, service worker and
asset arrives exactly as it does in a browser tab. **No model, router,
template or visibility rule is touched by any of it**, and the only thing in
`app/` that knows the shell exists is `initNativeShell()` / `paintNativeChrome()`
in `app.js`, both of which return immediately when `window.Capacitor` is absent.

**One file is the source of truth for everything that separates the shell
under development from the shell that ships.** `mobile/app.config.json` holds
`serverUrl`, `appId`, `appName` and the version pair, and it is read by
`capacitor.config.js`, by `android/app/build.gradle` (which parses it with
`JsonSlurper` rather than restating the values) and by
`scripts/apply-config.mjs`, which writes the address into the one local page.
Nothing is typed twice, so the shell cannot point at one server while the
package is versioned for another.

**`MainActivity.java` is the whole of the native code, and it exists for one
correction.** `server.errorPath` puts the app's own «به سرور وصل نشدیم» page
in front of a member instead of the WebView's `net::ERR_*` screen -- a shell
has no address bar, so that screen is a dead end. But Capacitor loads that
page from *two* callbacks, and the second is `onReceivedHttpError`. A 404 here
is a designed answer with a page behind it (somebody else's profile, an admin
screen, a group you are not in), and swapping in the offline page would tell a
member their connection is down while they look at a healthy server -- and
hide the app's own error page with it. So the HTTP half is overridden to do
nothing, which is what `WebViewClient` itself does, and the transport half is
left alone. **Removing `errorPath` means removing that override too.**

**The native chrome answers a question CSS cannot.** Android resource
qualifiers (`values/` vs `values-night/`) can express the device preference
and nothing else; this app's theme has three states, and the third -- an
explicit «روشن»/«تاریک» on a phone set the other way -- is carried at runtime
by `paintNativeChrome()`, which `setTheme` calls so the bar moves with the
segmented control rather than on the next cold start. The two `--bg-0` values
are copied by value into `colors.xml` and into that function, for the reason
the icon generator copies them: neither a theme nor a native call can read a
CSS variable.

**The splash has a ceiling and a release, and both are needed.** The web app
calls `SplashScreen.hide()` once it has painted, which is what makes a warm
start feel immediate; `launchShowDuration` is the ceiling under it, so a page
whose script never ran cannot leave a member staring at a blank window with no
way out. **The splash it hides carries no mark** — see «پردهٔ آغاز» above.

**The artwork is the same drawing as everywhere else.**
`app.scripts.generate_android_icons` imports `render` from its PWA sibling
rather than copying it, and rasterises only what has to be a bitmap: the
legacy launcher icon on API 23-25. The adaptive icon, the splash and Android
12's splash icon are hand-written `<vector>`s, so Capacitor's eleven
`splash.png` files and five `ic_launcher_foreground.png` are deleted rather
than regenerated.

**`adjustMarginsForEdgeToEdge: "auto"`** is not cosmetic: Android 15 forces
edge-to-edge on anything targeting SDK 35, and the top bar reads
`env(safe-area-inset-top)` nowhere, so without it the app's own header paints
under the status bar's clock.

**Two things are deliberately absent.** There is no `google-services.json` and
the Gradle block looking for one is deleted -- FCM is not dependable from
Iran, which is why push goes to a native gateway, and a dead branch reading
for a file that is never coming is a question the next person has to answer
again. And the manifest carries exactly one permission, `INTERNET`: a store
reviewer reads that list, and the file picker the avatar and challenge
uploaders use needs no camera permission of its own because the system chooser
asks for its own.

**Publishing on Cafe Bazaar** is in `docs/ANDROID.md` («انتشار در کافه‌بازار»)
and the store listing texts in `docs/BAZAAR.md`. Release builds are signed by a
key kept **outside the repo** (`C:\Users\Mahdi\Keys\actpact\`, named by the
gitignored `mobile/android/keystore.properties`); losing it means the app can
never be updated. Fixed for good once published: `appId` `ir.actpact.app`,
`serverUrl` `https://actpact.ir`, and that key.

**The privacy policy is `/views/settings/privacy`** (`settings/privacy.html`),
readable signed out and linked from the sign-in page, because Bazaar requires
it inside the app at the first step of signing up; the listing links to it too.
It states what the code actually collects and shares, so a change that collects
something new (a new third party, a new personal field) updates it in the same
commit.
