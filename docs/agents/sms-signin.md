<!-- Moved out of CLAUDE.md so it loads only when needed. Keep it current. -->

### Signing in by SMS

`app/phone.py` (a typed string becomes an identity), `app/sms.py` (the Kavenegar gateway, the only place the provider exists), `app/otp.py` (all policy), `app/models/otp.py`, `app/schemas/otp.py`, `app/routers/otp.py` (`POST /auth/otp/request`, `POST /auth/otp/verify`). The page is `/views/auth/`.

**Sign-up and sign-in are one flow.** There is no "do you have an account" branch: `/request` texts a code to whatever number it is given, and `/verify` creates the account if the proved number is new. So enumeration learns nothing, and **an account needs no personal information at all** — a new one gets a placeholder «کاربر ۴۵۶۷» from the last four digits of its own number.

**The credential is `Users.mobile`, deliberately not `Users.phone`.** `phone` stays an optional free-text contact detail writable through `PATCH /users/{id}` — which is exactly why it cannot be the credential. `mobile` is UNIQUE, canonical `+989…`, absent from every `User*` write schema, and has **one door**: `POST /auth/otp/verify`, after a code was proved. `mobile_verified_at` sits beside it, re-stamped on every sign-in. Both are nullable permanently (a password account has neither), which is also what lets a migration add them to a populated table. The profile renders the verified number as a read-only «شماره ورود» row and only when there is one; the editable field is «شماره تماس».

**`app/phone.py` is the one place a typed string becomes an identity.** `09121234567`, `+98 912 123 4567`, `۰۹۱۲۱۲۳۴۵۶۷` and `00989121234567` are one account. It is Iran-only on purpose: this gates a login and the gateway delivers to Iranian carriers. That is a different question from `schemas/user.py`'s `_plausible_phone`, which stays permissive because it guards a contact detail. The invisible bidi marks an RTL paste carries are stripped, named by code point rather than written into the pattern.

**`app/otp.py` is the only door in**, holding six invariants:

1. **The code is never stored.** `hash_code` is an HMAC keyed on `secret_key` and **bound to the mobile**, so a leaked table is not a set of logins and a code cannot be replayed against another number. Rotating `secret_key` invalidates every outstanding code.
2. **A code dies on the first success and on the last wrong guess.** `attempts` is counted on the row and the row is *burned* at `MAX_ATTEMPTS` — the next guess must find no live row.
3. **Requesting a new code kills the old ones**, or every resend widens the set of valid codes.
4. **Sending is bounded per number *and* per source.** `X-Forwarded-For` is honoured and known to be spoofable: the header only ever *widens* how many buckets exist, so forging it escapes your own limit but never consumes somebody else's; the per-mobile limit no header can move is the one that protects a member and the SMS bill.
5. **Nothing says whether an account exists.** One refusal message covers "never asked", "expired", "already used" and "wrong".
6. **The code goes out before the row is committed.** `request_code` flushes and sends but never commits; a gateway failure rolls the row back with the request. `verify_code` is the opposite on refusal — the router **commits** the attempt counter, since discarding it would make `MAX_ATTEMPTS` unenforceable.

**Password accounts still work, and an OTP account has no password.** `Users.password_hash` is NOT NULL and SQLite cannot relax a column, so an OTP account gets `unusable_password_hash()` — a random `!`-prefixed marker. `verify_password` refuses it on the *meaning* rather than the parse, and the marker is random so two such accounts are not equal either.

**Bale first** (rule for every app: `G:/Repos/_rules/bale-gateway.md`): with `BALE_SAFIR_API_KEY` + `BALE_SAFIR_BOT_ID` set, `send_otp` sends the code through geekware's Safir bot (the shared gateway). actpact has no bot, so that message carries the code itself + «کپی کد» (`copy_text`), no link. Any Safir failure (17 no Bale account, 20 no credit) falls back to Kavenegar. Test: `tests/test_sms_gateway.py`.

**The provider is Kavenegar's `verify/lookup`, not `sms/send`**: no sender line to approve, it reaches numbers opted out of bulk messaging, and it escapes the night-time delivery window. The cost is that the *wording* lives in an approved template on the Kavenegar panel. `sms/send` remains the fallback for a deploy with a sender line and no template (`KAVENEGAR_SENDER` + `OTP_SMS_TEXT`). Kavenegar answers `200 OK` for most failures and carries the real outcome in `return.status`, so both layers are checked and the provider's own wins. **Development without a working gateway does not fail**: the code is printed to the server log and the send counts as successful. "Working" is the *pair* — a key plus one of template/sender. Outside development that same state is a hard failure.

**The page is two steps on one card.** Step two keeps naming the number the code went to (`.otp-target`, masked, with «تغییر شماره») — the commonest failure here is a typo in that number. Six `maxlength="1"` boxes running `dir="ltr"` inside the RTL page. **One `input` handler covers typing, pasting and platform autofill**: all three arrive as an `input` event, and autofill drops the whole code into whichever box is focused, so spreading from there means no second code path can get the order wrong. It folds Farsi digits, auto-submits on the sixth, and steps back on Backspace from an empty box. The resend control **is** the countdown until it reaches zero. Errors are an inline `.auth-error`, not a toast.

Email + password is kept for accounts that have one, behind a `.auth-alt` link under the card rather than a third tab.

**Where it grows.** Binding a mobile to an *existing* password account is a second `OtpCodes.purpose` value plus a session-gated route, deliberately not built (it carries a merge question). `purge_expired_codes` exists and nothing schedules it — there is no job runner — and its window is days rather than minutes because a burned row is the only record of a number being hammered.
