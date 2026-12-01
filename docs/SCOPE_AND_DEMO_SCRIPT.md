# Scope and demo script

Ember works the support chat through the normal channel and hands the user any verification check, CAPTCHA, merchant limit or hard block.

## Scope

The entry turns the 11/26/26 delayed delivery into a repeatable agent that recovers small consumer losses within the $10 budget.

**Problem.** Late deliveries, missed credits and double charges are worth fixing, but each costs a support chat, so most people let them go.

**What the demo shows.** One case end to end, seeded from the real 11/26/26 delay: the delay email is pasted in, Ember sets an ask ladder, works the Cartly chat (a fictional name for the merchant in the real 11/26/26 case), asks for a fair remedy, pauses for the user's approval on the offer, and reports what was won and what it cost in API spend. Two short extra scenarios show the hand off: a verification check and a merchant limit, each ending with a plain note on what is waiting for the user.

**What Muse Ember does (Meta Model API, tool calling).**

1. Reads the case (order, promise, what went wrong, what is already resolved) and sets an ask ladder, smallest remedy first.
2. On each turn reads the newest chat lines and picks one tool: send message, wait, ask the user, hand to the user, or finish.
3. Drafts every message to the rep, short and polite.
4. Stops for the user's yes before accepting any offer, then writes a short outcome.

**What cua-driver does.** The chat is a page open in a Chrome window on the user's Mac. `ember_agent/cua_chat.py` finds the window, reads the conversation from its accessibility tree, types each message and presses Send, and confirms the message appeared. It needs no remote debugging and no screenshots, and the same guards apply as with the mock chat.

**Prerequisites and assumption.** Python 3.10 or later, cua-driver (github.com/trycua/cua, with Accessibility and Screen Recording granted) and a Meta Model API key for live mode. Assumption: Google Chrome is already installed.

**What code does regardless of the model.** Detects verification checks, limits and blocks on every incoming line and ends the run with a hand off; holds back any acceptance the user has not approved; caps steps; caps spend per run and against the $10 total.

**Budget design.** Ember sees only the case summary and the newest six chat lines, never screenshots or full pages; a step cap ends any run that loops. The spend meter shows cost per case against the $10 total.

**Out of scope.** Phone calls, email disputes, card chargebacks, signing in for the user, more than one retailer, and any real retailer's live chat. The cua-driver channel is built and tested against the Cartly page only; real chat pages label their elements differently.

## Risks

| Risk | Why it matters | Fallback |
|---|---|---|
| API credits not claimed | The claim closed 11/25/26 at 12 PM ET; no confirmation shows in mail | Check the Billing page; if empty, ask organizers on Discord, or fund the account (Jac's call) |
| Rule fit | Every call must run on Muse Ember through the API | All planning runs through `EmberPlanner`; the 11/26 run is told only as the origin |
| Framing and optics | An entry about getting past bot blocking would read badly and was declined | The entry is about working the normal channel and handing the user every check, limit or block |
| Smallest model | Ember may lose the thread in a long chat or repeat itself | Tight tool schema, newest lines only, 12 step cap, hand off on doubt |
| Mock reads as a toy | Judges may discount a scripted counterpart | A realistic customer service page worked through a real Chrome window by cua-driver, varied rep replies, one refusal before an offer, and an on screen note that it mirrors the real 11/26/26 chat |
| cua-driver permissions | The channel fails without Accessibility and Screen Recording | `cua-driver permissions status` is in the README prerequisites; the channel prints the fix when a window is missing |
| Public site burns credits | Strangers could run live cases | Mock by default on the public site; live behind a passcode and a daily cap |
| Privacy on video | Order numbers, address and name could appear | None appear in the mock; blur anything else in the edit |

## Demo script

The video runs exactly 3:00 with captions and original music, no voiceover. It earns its time on two moments: the approval tap that wins money back, and the same flow running in a real Chrome window through cua-driver.

| Time | On screen | Caption |
|---|---|---|
| 0:00 to 0:06 | Title card | Your own assistant works the support chat in your own Chrome |
| 0:06 to 0:16 | The problem: merchants can block the agents they spot | |
| 0:16 to 0:24 | The approach: Muse Ember plans, cua-driver acts, your Chrome | |
| 0:24 to 0:34 | Prerequisites: Python, cua-driver, Meta Model API key, Chrome assumed | |
| 0:34 to 0:46 | Setup 1: install cua-driver (read the script first, then run it) | |
| 0:46 to 0:56 | Setup 2: grant Accessibility and Screen Recording, check status | |
| 0:56 to 1:08 | Setup 3: add the key to .env, run `check` | |
| 1:08 to 1:16 | Setup 4: start `serve --live --cua` | |
| 1:16 to 1:36 | Demo page, live Muse Ember on the Cartly chat: the offer; Approve; the rep confirms | Live Muse Ember, fictional merchant; nothing accepted without you |
| 1:36 to 2:00 | A Chrome window on the Cartly page, driven by cua-driver, beside Ember's steps; the offer; Approve; the rep confirms | In a real Chrome window; by accessibility |
| 2:00 to 2:07 | Human check: Ember hands it over | Never bypassed |
| 2:07 to 2:14 | Merchant limit: handed back | Handed back |
| 2:14 to 2:21 | No-AI notice: the chat says AI agents are not allowed; Ember stops and hands it over | Ended, handed to me |
| 2:21 to 2:31 | The real case: a plain agent was stopped by a no-AI notice, a supervised session won a $7 credit, confirmed on the next order | |
| 2:31 to 2:41 | Guardrails, including merchant confirmation before resolved | |
| 2:41 to 2:53 | Why it matters: priorities, background, local to the merchant, stops where a human is needed; low cost last | |
| 2:53 to 3:00 | End card | | |
