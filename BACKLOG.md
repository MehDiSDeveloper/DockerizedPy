# Backlog

Requested work not done yet: bugs, changes, features. Rules: `CLAUDE.md` → "Backlog".
One line per item: `- [ ] YYYY-MM-DD · bug|change|feature · short description`

## Open

- [ ] 2026-12-06 · change · Self-audit agent docs + global rules: follow `G:\Repos\_rules\project-docs-audit.md` (check first; change only what is wrong; bot-button check if this project has bot buttons).
- [ ] 2026-10-25 · feature · Sign-in codes through Bale Safir: SMS sign-in still doesn't work (no Kavenegar template); add Safir as a second gateway beside `app/sms.py`: Safir first, Kavenegar fallback (Safir error 17 = no Bale account → SMS). Policy: `devops/RUNBOOK.md` → "Bale Safir".
  - Ask the owner first: actpact has no Bale bot yet; make one in @BotFather (username?), add it to the business panel, then set `BALE_SAFIR_API_KEY` + `BALE_SAFIR_BOT_ID` with env-set.sh, never in chat.
