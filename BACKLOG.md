# Backlog

Requested work not done yet: bugs, changes, features. Rules: `G:\Repos\CLAUDE.md` → "Backlog".
One line per item: `- [ ] YYYY-MM-DD · bug|change|feature · short description`

## Open

- [ ] 2026-12-26 · feature · **SMS OTP (owner: remind me at every session start until done): turn on sign-in codes by SMS.** Code and API key are ready; only `KAVENEGAR_OTP_TEMPLATE` is missing on the server.**** The Kavenegar panel and our own service line are ready. Order stays Bale → SMS (`G:\Repos\_rules\bale-gateway.md`).
- [ ] 2026-12-06 · change · Self-audit agent docs + global rules: follow `G:\Repos\_rules\project-docs-audit.md` (check first; change only what is wrong; bot-button check if this project has bot buttons).
  - Findings 2026-12-13 (G:\Repos agent): the Architecture section moved to `docs/agents/architecture.md` (CLAUDE.md 282 → ~160 lines) and the off status + safe-deploy are now in Production. Left:
  - `CLAUDE.md` still has 12 lines over 300 chars and long Commands/Versioning parts: one fact per line, move detail into `docs/agents/` (target ≤ 120 lines, ≤ 12 KB).
  - Root files `FEATURE_INVENTORY.md` (22 KB) and `UI_IA_REVIEW.md` are not reached from `CLAUDE.md`: link with a trigger, fold into `docs/agents/`, or delete.
  - `docs/agents/act.md` and others have very long lines (essay style): rewrite as short one-fact lines when next touched.
