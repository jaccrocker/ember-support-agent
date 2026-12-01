# Ember Support Agent v0.1.0

First release, built for the Muse Ember hackathon. A Muse Ember agent works a retailer's support chat for you, argues for a fair concession, asks before it accepts any offer, and hands you every verification check, limit or block.

## What is in this release

- **Muse Ember planner.** Every planning call runs on `muse-ember-1.0` through the Meta Model API with tool calling: `send_message`, `wait`, `ask_user`, `hand_to_user`, `finish`.
- **Guardrails in code.** A CAPTCHA, human check, merchant limit or block ends the run with a hand off. No offer is accepted without your approval. 12 step cap, per run spend cap and a $10 total budget ledger.
- **cua-driver channel.** `python3 -m ember_agent run --cua` reads and types in a Chrome chat window by accessibility, with no remote debugging. `--yes` is refused with `--cua`, and two matching windows are refused.
- **Cartly mock merchant.** A fictional retailer customer service page (`/shop`) and a scripted rep with three scenarios: late delivery, human check, merchant limit.
- **Web demo.** Landing page, demo page with Ember's steps and the approval prompt, per-visitor sessions, Docker image and CI.
- **Mock mode.** With no API key a scripted planner, labeled as mock everywhere, runs the same flow.

## Measured cost per case (Muse Ember, 11/28/26)

| Scenario | Ember calls | Cost |
|---|---|---|
| Late delivery, offer approved | 6 | about $0.0020 |
| Human check, handed to user | 2 | about $0.0007 |
| Merchant limit, handed back | 3 | about $0.0009 |

## Prerequisites

Python 3.10 or later, cua-driver (macOS, https://github.com/trycua/cua, tested with 0.62.1) for `--cua`, and a Meta Model API key for live mode. Assumption: Google Chrome is installed.

## Known limits

The cua-driver channel is tested against the Cartly page only, not any real retailer's chat. Phone calls, email disputes, chargebacks and signing in for the user are out of scope.

## Demo video

3 minutes, captions and music: `ember-support-agent-demo.mp4`, attached to this release.
