# KMSPico EPG public agent instructions

Read [README.md](README.md) and [stations/README.md](stations/README.md) first. Everything in this repository is public.

## Short messages from the maintainer

Before acting on any message, fetch `main`. If it moved since you last read it, reread this file and README.md. An open chat does not see new work by itself.

| The maintainer says | Do this |
|---|---|
| **Continue** | Check the latest scheduled runs, then fix the first real problem. Merge when its checks pass. |
| **Status** | Five plain lines or fewer: what works now, what is broken, what is next, what you need from the maintainer. Change nothing. |
| **Audit** | Fix overlooked faults and future risks. Add nothing new. |
| **Stop** | Reach a safe point, push your branch and say where it stands. |

## Cloud compute

Use the maintainer's cloud services when a job is too heavy for GitHub Actions. The guide builds in under a minute, so most work here needs none.

- **Kaggle, Google Colab, Modal or Hugging Face:** large one-time analysis, such as comparing guide sources across many days.
- **Cloudflare Workers:** small scheduled jobs or serving finished files. Do not parse the full guide in a Worker on the free plan.
- **Codex or Google Antigravity:** separate coding tasks that arrive as reviewable pull requests.
- **Codex or Google Flow:** original images for the project page. Do not generate network or team logos.

**Rules**
- Stay inside included allowances. Never buy credits, upgrade a plan or open extra accounts for more quota. Check the account's current limits before a large job.
- Never upload or commit playlists, provider exports, stream addresses, logins, tokens or keys.
- Do not publish the guide or its listings anywhere new without the maintainer's approval.
- Record the service, commit, command and settings for any result added here.
- If you cannot reach a service, say so. Never report a run that did not happen.
