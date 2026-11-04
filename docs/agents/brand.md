<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### «نشان» — the logo, the wordmark, and the launch screen

The mark is «actpact»'s own drawing: an A whose crossbar and stem make the t,
with a play triangle in its lower quadrant. **The form is fixed artwork.**
What belongs to this app is the colour, the ground and the light — the four
stroke paths and the polygon are copied verbatim into every surface that draws
it and are not ours to move.

**It is one picture, in one pair of hues, everywhere.** The mark always sits
inside the same deep-sage roundel, in the same pastel sage/apricot pair, in
both themes — so the glyph on the sign-in card, the one on the launch screen
and the one on a home screen are the same drawing rather than three cousins.
The tokens are `--brand-tile-1..2` / `--brand-cool` / `--brand-warm` in all
three theme blocks of `styles.css`, and the values are *copied* (never
imported) into three other places that cannot read a CSS variable:
`generate_app_icons.py`, `mobile/.../res/values/colors.xml`, and
`mobile/www/index.html`. Only the **wordmark** is theme-aware
(`--brand-word-1/2`), because that one is ink on the page's own ground.

The roundel is deep rather than cream on purpose: a launcher icon sits on
somebody else's wallpaper, and the pastel pair is what the logo is actually
made of. It also means `values-night/colors.xml` carries no `brand_*` twin —
the roundel travels with the mark, so one vector serves the splash in both
themes.

**The two halves are classed, not painted with presentation attributes**
(`.bm-cool` / `.bm-warm` / `.bm-play`): `stroke="var(--x)"` is not something an
attribute can say, only a rule.

**`.brand-word` is where the app says its name in Latin letters** — `act` in
the cool half, `pact` in the warm one, split exactly where the logo splits.
`direction:ltr; unicode-bidi:isolate`, or an RTL page drags its letters about.

**«پردهٔ آغاز» is one launch screen for both shells.** The Capacitor WebView
and an installed PWA both open an ordinary page of this app, so a splash the
app renders itself is the same screen on both — and it is the only splash a
PWA can have that is more than a colour and an icon. It ships in
`layout.html`, is gated **in CSS** (`:root[data-launching] .app-splash`) off a
mark a pre-paint `<head>` script sets, and `initAppSplash()` in `app.js` takes
it down. **The timeline lives in CSS and nowhere else**: `--sp-lead` (a beat of
nothing before the first stroke — **0 today**, because the curtain is the first
thing on screen, kept as a token only because every delay beside it is
expressed against it), `--sp-linger` (the beat *after* the last stroke lands,
so the finished mark is readable rather than snatched away on the frame it
completed) and `--sp-total` (when the last animation lands), all on
`.app-splash` beside the keyframes they have to agree with. `splashMs()`
*reads* them rather than restating them — a JS copy that drifted low would take
the curtain away in the middle of the drawing, which is the one way this
feature fails without looking broken. Four more things are load-bearing:

- **The exit is the animations' own, not a clock's.** `initAppSplash()` awaits
  `el.getAnimations({subtree: true})` and only then waits `--sp-linger`;
  `--sp-total` is nothing but the **ceiling** under that, for the two cases
  where no animation will ever finish (reduced motion, where the media block
  shortens it for exactly this reason, and a tab backgrounded before it
  painted). A schedule cannot do this job: the drawing starts at the first
  *paint*, which is after the stylesheet has arrived, so anything counted from
  the start of the navigation is short by however long the page took to load —
  and the part it cuts is the end of the drawing. That was a real bug, and its
  signature is the one to recognise: **a cold launch cut off mid-stroke while a
  warm one looked perfect**. An already-finished animation hands back a
  resolved promise, so a slow `app.js` on a fast paint is not a way to miss the
  exit either.

- **The decision is pre-paint**, for the theme script's reason: un-hiding a
  curtain a frame later is a curtain dropping over a page that had drawn.
- **It shows only on a launch** — standalone *and* once per session, keyed on
  `sessionStorage["chalesh-launched"]`. A browser tab never sees it: somebody
  reading the site did not launch anything, and a curtain over a page they
  navigated to is a page that feels slow.
- **The Android shell is recognised by its user agent, not by
  `window.Capacitor`.** A WebView reports `display-mode: browser`, so the test
  every installed PWA passes fails there; and with a remote `server.url` the
  native bridge is injected from `onPageStarted`, which is not guaranteed to
  have run by the time a `<head>` script does. `appendUserAgent:
  "ActpactShell"` in `mobile/capacitor.config.js` is on the first byte of
  every request and survives every navigation, so it is the only answer
  available early enough. Without it the curtain simply never appeared in the
  APK — the symptom being a static native splash and nothing after it.
- **The shell runs it too, and the native splash was emptied to let it.** The
  mark carries one value, `run`, in both shells. Android cannot be talked out
  of showing a window at a cold start, but it can be given nothing to show:
  the launch theme in `values/styles.xml` names **no** icon — no
  `windowSplashScreenAnimatedIcon`, and `android:background` is the flat
  `splash_background` colour rather than `@drawable/splash` — so the
  platform's window reads as the app opening rather than as a splash of its
  own, and the first *drawing* a launch shows is this one, from its first
  stroke. **Naming the icon empty is the whole trick and it cannot be
  skipped**: Android 12's splash always draws one, and leaving
  `windowSplashScreenAnimatedIcon` unset does not mean «no icon» — it falls
  back to the launcher icon from the manifest. So the theme points at
  `@drawable/ic_splash_blank`, a `<vector>` with nothing in it, with
  `windowSplashScreenAnimationDuration` at 0. The symptom of getting this
  wrong is specific and easy to misread as something else: the mark is absent
  on the first launch after an install and back on every relaunch from
  recents. `launchFadeOutDuration` is therefore 0: both sides of that fade are
  the same flat colour, and a cross-fade only delays the thing the member is
  waiting on. `initNativeShell()` calls `SplashScreen.hide()` as early as it
  can and there is nothing to release or hold. **The earlier design was the
  opposite** — a `hold` value, `animation-play-state: paused`, and a
  `releaseAppSplash()` cross-fading two copies of the same mark — and it cost
  a native logo *plus* a `--sp-lead` beat before the web one moved.
  `@drawable/splash` and `@drawable/ic_splash_icon` are kept for the day the
  mark comes back there; nothing references them today.

The strokes draw themselves in with `stroke-dasharray` over `pathLength="100"`
— one dash length correct for all four paths, so the stagger cannot drift the
first time the artwork is nudged — and the play mark arrives last, because it
is the half of the logo that means «برو». `prefers-reduced-motion` still gets
the screen (a blank frame is worse than a still one) with nothing animating.
