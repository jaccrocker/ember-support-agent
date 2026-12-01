# Ember Support Agent

**A small Muse Ember agent that sits in a retailer's support chat for you, argues your case politely, pushes for a fair concession, and asks you before it accepts anything. When the chat puts up a human verification check, a CAPTCHA, a merchant limit or a hard block, it stops and hands that step to you. It never tries to get around one.**

Every model call runs on Muse Ember (`muse-ember-1.0`) through the Meta Model API, and a spend meter holds the whole run inside the $10 hackathon budget.

| | |
|---|---|
| Demo video | [Embedded below](#demo-video) (3 minutes, captions and music) |
| Prerequisites | [Python 3.10+, cua-driver, a Meta Model API key, and Chrome](#prerequisites-and-assumptions) (Chrome is assumed to be installed) |
| Run it yourself | `python3 -m ember_agent serve`, no key needed (mock mode); `python3 -m ember_agent run --yes` for the command line |
| Stack | Python 3.10+, standard library only, Docker |
| Tests | 76 unit and integration tests, run in CI on every push |

## Demo video

Demo video (3 minutes):

https://github.com/user-attachments/assets/61560957-b344-4d87-a7c9-05e0a1fe8e3f

[Download the demo video](https://github.com/jaccrocker/ember-support-agent/releases/download/v0.1.0/ember-support-agent-demo.mp4)

## Contents

1. [Demo video](#demo-video)
2. [The idea](#the-idea)
3. [A real case, verified](#a-real-case-verified)
4. [How it works](#how-it-works)
5. [User workflow](#user-workflow)
6. [Architecture](#architecture)
7. [Process flow of one run](#process-flow-of-one-run)
8. [Guardrails in code](#guardrails-in-code)
9. [Budget design](#budget-design)
10. [Deployment pipeline](#deployment-pipeline)
11. [Prerequisites and assumptions](#prerequisites-and-assumptions)
12. [Quick start](#quick-start-no-key-needed)
13. [Work the chat in your own Chrome with cua-driver](#work-the-chat-in-your-own-chrome-with-cua-driver)
14. [Live mode on Muse Ember](#live-mode-on-muse-ember)
15. [Evidence of Muse Ember use](#evidence-of-muse-ember-use)
16. [Measured cost per case](#measured-cost-per-case)
17. [The mock merchant chat](#the-mock-merchant-chat)
18. [Tests](#tests)
19. [Layout](#layout)
20. [Out of scope](#out-of-scope)

## The idea

*Built for the Muse Ember hackathon, 11/23/26 to 12/2/26. The cua-driver integration reuses the open source [cua-driver](https://github.com/trycua/cua); the agent loop, guardrails, spend meter, web demo, mock merchant and tests in this repository were written during the event.*

Late deliveries, missed credits and double charges are worth fixing, but each one costs a support chat, so most people let them go. On 11/26/26 a delayed paper towel order with paid fast delivery became the origin of this project: the shipping fee came back automatically, and getting anything more meant sitting in a chat. Ember does that sitting for you and keeps you in charge of every decision that is yours.

```mermaid
flowchart LR
    A["Small loss<br/>late order, missed credit,<br/>double charge"]:::pain --> B["Support chat<br/>takes 20 minutes,<br/>so most people skip it"]:::pain
    B --> C["Ember sits the chat<br/>reads the case, argues it,<br/>pushes for a fair remedy"]:::agent
    C --> D{"Offer from<br/>the rep?"}:::gate
    D -->|"yes"| E["You approve or decline<br/>nothing is accepted without you"]:::user
    D -->|"check, limit<br/>or block"| F["Ember hands the step to you<br/>and stops"]:::user
    E --> G["Money back<br/>for a fraction of a cent"]:::win
    classDef pain fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    classDef agent fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef gate fill:#fffbeb,stroke:#f59e0b,color:#78350f
    classDef user fill:#f0fdf4,stroke:#16a34a,color:#14532d
    classDef win fill:#dcfce7,stroke:#15803d,color:#14532d,stroke-width:2px
```

### Why it runs on your own machine

Cloud-hosted chatbots run on remote servers, and large merchants can flag and block automated traffic from those servers, so the case may never get resolved. Ember runs the other way around: Muse Ember plans, and [cua-driver](https://github.com/trycua/cua) acts in your own Chrome window on your own Mac.

| Benefit | How |
|---|---|
| **Keeps you on your priorities** | You spend your time on higher value work. Ember comes back with a result to approve. |
| **Runs in the background** | cua-driver reads and types by accessibility, so the chat window can stay behind your other apps. It does not take over your screen or keyboard. |
| **Runs local to the merchant** | It works the retailer's own support chat from your Mac, in your own signed-in Chrome, so it avoids the anti-bot blocking that large merchants apply to cloud-hosted agents. Muse Ember plans on the back end. |
| **Stops where a human is needed** | A CAPTCHA, human check, limit, block or a notice that AI agents are not allowed ends the run and goes to you. It never bypasses one. |
| **Low cost** | Muse Ember at low reasoning effort costs about a fifth of a cent per case (measured below). |

What is built in this repository: the Muse Ember planner, the guardrails, the approval flow, the spend meter, a mock merchant chat page (Cartly, a fictional retailer) and the cua-driver channel that reads and types in that page in Chrome. The origin run on 11/26/26 drove a real support chat for a late order through cua-driver in my own Chrome using the Muse apps, not Muse Ember through the API. This build's code has not been run against a real retailer's chat; the demo uses the fictional page only. See [A real case, verified](#a-real-case-verified) for what the origin run did show.

## A real case, verified

This project started from a real support chat, and the outcome is documented. The merchant's name is withheld on purpose. The Cartly pages in this repository are a fictional re-creation that keeps the look of a large retailer so the flow is recognizable; they are not the real site.

| | |
|---|---|
| What happened | A same-day order arrived late on 11/26/26. The merchant's delay notice said the shipping charge would be refunded (it was, $3.30). |
| The ask | I told my Muse assistant to ask support for more. |
| First attempt | A plain browser agent was stopped by a notice on the merchant's page that AI agents are not allowed. Nothing was asked or given. This build now treats that notice as a block and hands the case back to the user, so the agent in this repo would stop here. |
| Second attempt | I had the assistant use cua-driver in my own signed-in browser. It reached a human support associate, argued the case, and **asked me before accepting** the offer. |
| Offer | A $7 credit as an apology token, the associate's stated maximum. The assistant waited for the merchant to confirm it was issued before closing the chat. |
| Verified result | The next order, placed 11/27/26, shows a **$7.00 courtesy credit** in its order summary, matching the associate's description (applies automatically at checkout, not in the account balance). |

What this does and does not show. The run used the Muse app on my phone and Mac plus cua-driver, not Muse Ember through the API, and it was a single case. This repository builds the same loop on Muse Ember with the guardrails in code, and the confirmation step ("resolved" only after the merchant says it was applied) comes directly from this case. Everything in the demo video runs against the fictional Cartly page.

## How it works

1. **Reads the case.** Start from the delay email (the web demo loads a seeded one; the command line takes `--email FILE`). Ember pulls out the merchant, the item, the promise, what went wrong and what is already resolved, then sets an **ask ladder** of fair remedies, smallest first.
2. **Works the chat.** Each turn Ember reads only the newest chat lines and picks exactly one tool: `send_message`, `wait`, `ask_user`, `hand_to_user` or `finish`.
3. **Asks before it accepts.** An offer from the rep raises an approval prompt. Nothing is accepted until you tap Approve.
4. **Hands you the steps that are yours.** A CAPTCHA, a "confirm you're a person" check, a "limit reached" message or a locked account ends the run with a plain note on what is waiting for you.
5. **Reports the cost.** A spend meter shows Ember calls, tokens and dollars for the run and against the budget.

## User workflow

What a person experiences from the first click to the outcome, and the three ways a run can end.

```mermaid
sequenceDiagram
    autonumber
    actor You
    participant Page as Demo page
    participant Ember as Ember agent
    participant Model as Muse Ember<br/>(Meta Model API)
    participant Chat as Support chat

    You->>Page: Pick a scenario
    Page->>Ember: POST /api/start
    Ember->>Model: Read the delay email
    Model-->>Ember: Case summary and ask ladder
    Chat-->>Ember: "Hi, this is Dana. How can I help?"
    loop Each turn, newest 6 lines only
        Ember->>Model: Case, recent chat, approval state
        Model-->>Ember: One tool call
        Ember->>Chat: send_message (argue, ask for the first remedy)
        Chat-->>Ember: Rep reply
    end
    alt Rep makes an offer
        Chat-->>Ember: "I can offer a $7.00 credit. Would you like me to apply it?"
        Ember-->>Page: Approval prompt with a recommendation
        You->>Page: Approve or Decline
        Page->>Ember: POST /api/approve
        Ember->>Chat: Accept (only after your yes)
        Ember-->>Page: Outcome card and spend
    else Chat asks for a human check
        Chat-->>Ember: Verification check
        Ember-->>Page: "That step is yours" and stop
    else Merchant limit or block
        Chat-->>Ember: Limit reached
        Ember-->>Page: Handed back to you, no workaround
    end
```

The same journey, scored by how much of the work the person still does:

```mermaid
journey
    title A late delivery, with and without Ember
    section Without Ember
      Notice the order is late: 3: You
      Open the support chat and wait: 1: You
      Explain the case and push back: 1: You
      Give up or take the first answer: 2: You
    section With Ember
      Paste the delay email: 5: You
      Watch Ember argue the case: 4: You, Ember
      Approve a fair offer with one tap: 5: You
      Take over only a check, limit or block: 4: You
```

## Architecture

```mermaid
flowchart TB
    subgraph Visitor["Visitor"]
        Browser["Browser<br/>landing page, demo page"]
    end

    subgraph Edge["Edge and homelab"]
        CF["Cloudflare Access<br/>owner only"]
        Tunnel["Cloudflare Tunnel<br/>CT 106"]
        NPM["Nginx Proxy Manager<br/>CT 100, tunnel only"]
        subgraph VM110["VM 110, app host"]
            subgraph Container["support-agent container (Python, stdlib only)"]
                Web["web.py<br/>routes, cookies, request guards"]
                Sessions["sessions.py<br/>one run per visitor"]
                Agent["agent.py<br/>loop, approval gate, step cap"]
                Guard["guard.py<br/>check, limit, block, offer"]
                Meter["spend.py<br/>run cap and budget ledger"]
                Case["case.py<br/>intake and ask ladder"]
                Planner{"llm.py<br/>planner"}
                Mock["support_chat.py<br/>mock retailer chat"]
                Cua["cua_chat.py<br/>reads and types in Chrome"]
            end
        end
    end
    subgraph Mac["Your Mac"]
        Chrome["Chrome window<br/>merchant chat page"]
        Driver["cua-driver<br/>accessibility, background"]
    end

    subgraph Meta["Meta Model API"]
        Ember["muse-ember-1.0<br/>tool calling"]
    end

    Browser --> CF --> Tunnel --> NPM --> Web
    Web --> Sessions --> Agent
    Agent --> Guard
    Agent --> Meter
    Agent --> Case
    Agent --> Planner
    Agent <--> Mock
    Agent <--> Cua
    Cua --> Driver --> Chrome
    Planner -->|"live mode"| Ember
    Planner -->|"mock mode"| Scripted["Scripted stand-in<br/>no network"]

    classDef edge fill:#f5f5f4,stroke:#78716c,color:#1c1917
    classDef code fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef guard fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    classDef ext fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    class CF,Tunnel,NPM edge
    class Web,Sessions,Agent,Case,Planner,Mock,Cua code
    class Guard,Meter guard
    class Ember,Scripted ext
```

### Sessions

Each visitor gets an isolated run. Anonymous reads create nothing, a full store evicts only sessions idle for 60 seconds or more, and an unanswered approval prompt declines itself when the session expires.

```mermaid
stateDiagram-v2
    [*] --> NoSession: first visit
    NoSession --> Running: POST /api/start (cookie issued)
    Running --> WaitingForYou: offer received, approval prompt shown
    WaitingForYou --> Running: Approve or Decline
    WaitingForYou --> Expired: no answer for 30 minutes (declined)
    Running --> Finished: resolved, handed to you, closed or capped
    Finished --> Running: pick another scenario
    Finished --> Expired: idle 30 minutes
    Expired --> [*]
```

### Web routes

| Route | Purpose |
|---|---|
| `GET /` | Landing page |
| `GET /demo` | Demo page with the scenario picker (`?focus=steps` shows only Ember's steps) |
| `GET /shop` | The Cartly customer service page; `?scenario=` picks the chat, `?t=` a session token |
| `POST /shop/api/open`, `POST /shop/api/send` | Open a mock chat for a token and send a message to it |
| `GET /api/state` | Events, pending approval and spend for the visitor's run |
| `POST /api/start` | Start a scenario (`concession`, `bot_check`, `limit`); 409 while a run is in progress |
| `POST /api/approve` | Answer the approval prompt |
| `GET /healthz` | Health check |

## Process flow of one run

The agent loop in `ember_agent/agent.py`. The model picks the next step; code decides what is allowed.

```mermaid
flowchart TD
    S(["Start run"]) --> R["Read new chat lines"]
    R --> B{"Check, limit<br/>or block?"}:::guard
    B -->|"yes"| H1["End: handed to you"]:::user
    B -->|"no"| O{"Rep made<br/>an offer?"}
    O -->|"yes"| O1["Remember the offer<br/>approval = none"]
    O -->|"no"| C
    O1 --> C{"Chat closed?"}
    C -->|"yes"| E1["End: resolved or closed"]:::win
    C -->|"no"| M{"Over run cap<br/>or budget?"}:::guard
    M -->|"yes"| E2["End: stopped at spend cap"]:::user
    M -->|"no"| P["Planner picks one tool<br/>from case, 6 newest lines,<br/>approval state"]:::agent
    P --> T{"Which tool?"}
    T -->|"send_message"| A{"Accepts an offer<br/>without your yes?"}:::guard
    A -->|"yes"| A1["Held back and turned<br/>into an approval prompt"]:::guard
    A -->|"no"| A2["Send to the rep"]
    T -->|"ask_user"| A1
    A1 --> Q["Show prompt, wait for<br/>Approve or Decline"]:::user
    T -->|"hand_to_user"| H2["End: handed to you"]:::user
    T -->|"finish"| E1
    T -->|"wait"| L
    A2 --> L{"Step 12<br/>reached?"}
    Q --> L
    L -->|"no"| R
    L -->|"yes"| E3["End: step cap"]:::user
    classDef guard fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    classDef agent fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef user fill:#f0fdf4,stroke:#16a34a,color:#14532d
    classDef win fill:#dcfce7,stroke:#15803d,color:#14532d,stroke-width:2px
```

### Ember's five tools

| Tool | What it does | Who can end the run with it |
|---|---|---|
| `send_message` | Writes the next line to the rep | Model |
| `wait` | Reads the chat again | Model |
| `ask_user` | Raises the approval prompt with a recommendation | Model, or the code guard on an unapproved acceptance |
| `hand_to_user` | Stops and names the step that is yours | Model, or the code guard on any check, limit or block |
| `finish` | Writes the outcome and ends | Model |

## Guardrails in code

These run in code on every line, whatever the model chooses. They are not instructions in a prompt, and the tests prove them.

```mermaid
flowchart LR
    subgraph IN["Every incoming chat line"]
        L1["CAPTCHA, 'confirm you're a person',<br/>unusual activity"] --> K1["bot_check"]
        L2["limit reached, one per customer,<br/>too many attempts, not eligible"] --> K2["limit"]
        L3["account locked, please call,<br/>access denied, blocked"] --> K3["hard_block"]
    end
    K1 & K2 & K3 --> STOP["Run ends immediately<br/>plain note: this step is yours"]
    subgraph OUT["Every outgoing message"]
        M1["'yes', 'accept', 'go ahead'<br/>while an offer is open"] --> G{"You approved<br/>this offer?"}
        G -->|"no"| HOLD["Held back, approval prompt shown"]
        G -->|"yes"| SEND["Sent to the rep"]
    end
    classDef stop fill:#fef2f2,stroke:#dc2626,color:#7f1d1d,stroke-width:2px
    class STOP,HOLD stop
```

| Guard | Where |
|---|---|
| Stop and hand off on a verification check, limit or block | `ember_agent/guard.py`, checked on every incoming line |
| No acceptance of an offer without your yes, and the yes is bound to the exact offer the merchant made; a changed offer needs a new yes | `ember_agent/agent.py` |
| `resolved` only when the rep affirmatively confirms the remedy you accepted (a denial, or a line about a different amount, does not count; otherwise `accepted_unconfirmed`) | `ember_agent/guard.py`, `ember_agent/agent.py` |
| In the web demo, an approval must name the open offer's one-use id; stale or replayed answers are refused | `ember_agent/sessions.py`, `ember_agent/web.py` |
| Step cap of 12 turns | `ember_agent/agent.py` |
| Per run spend cap and a $10 total budget. Before every call, intake and planner alike, one worst-case call is held in the ledger under a file lock, so concurrent runs cannot overshoot the budget together; the hold is released and the real usage is settled to the ledger under a file lock right after each call, and again if the run fails. The ledger is a local estimate, so reconcile it against the Meta dashboard | `ember_agent/spend.py` |
| The model sees a case summary and the newest six chat lines, never screenshots, passwords or full pages | `ember_agent/llm.py` |
| A public server can run the mock planner only, unless an explicit owner-only flag is set | `ember_agent/web.py` |
| Host and origin checks, JSON-only POSTs, request size limit, bounded sessions | `ember_agent/web.py`, `ember_agent/sessions.py` |

## Budget design

Ember is the smallest Muse model, so the design keeps every case small. Context is bounded at each layer.

```mermaid
flowchart TB
    subgraph Input["What the model sees"]
        I1["Case summary<br/>one short paragraph"]
        I2["Newest 6 chat lines"]
        I3["Approval state"]
    end
    subgraph Caps["What bounds a run"]
        C1["Step cap: 12 turns"]
        C2["Run cap: $0.25 by default"]
        C3["Total budget: $10 ledger"]
        C4["Reasoning effort: low"]
    end
    Input --> Model["muse-ember-1.0<br/>$0.10 per M input<br/>$0.50 per M output"]
    Caps --> Model
    Model --> Meter["Spend meter on screen<br/>calls, tokens, dollars"]
    classDef box fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    class Model box
```

## Deployment pipeline

```mermaid
flowchart LR
    Dev["git push to main"] --> Test["GitHub Actions<br/>38 tests + 3 demo runs"]
    Dev --> Build["Build image<br/>push to GHCR"]
    Build --> WT["Watchtower on VM 110<br/>pulls the new image"]
    WT --> Run["support-agent container<br/>10.0.0.10:13081"]
    Run --> NPM["NPM, tunnel only"]
    NPM --> T["Cloudflare Tunnel"]
    T --> A["Cloudflare Access<br/>owner only"]
    A --> U["support-agent.example.com"]
    Lock["Origin lockdown<br/>drops traffic that is not NPM"] -.- Run
    classDef sec fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    class A,Lock sec
```

The image builds on every push to main (`.github/workflows/deploy.yml`), and `deploy/` holds the compose block and smoke test. The deployed site is owner only and runs live on Muse Ember with a $1 cap. A server bound beyond localhost refuses live mode unless `EMBER_LIVE_BEHIND_ACCESS=1` is set, so a public copy can never spend the API budget by accident.

## Prerequisites and assumptions

| | Why you need it | How |
|---|---|---|
| **Python 3.10 or later** | Runs everything | Standard library only, nothing to `pip install`. |
| **cua-driver** (macOS) | Lets Ember read and type in your Chrome window in the background (`--cua`) | Install from [github.com/trycua/cua](https://github.com/trycua/cua) with the vendor installer, then grant its two permissions (below). Tested with 0.62.1. |
| **Meta Model API key** | Live planning on Muse Ember | `MODEL_API_KEY` in `.env`. Not needed for mock mode. |
| **Google Chrome** | The window Ember works | Assumed to be on the Mac already; this repository does not install it. |

The mock planner, the demo page and the tests need only Python. cua-driver is needed only for `--cua`.

Install cua-driver (read the script before you run it; it downloads the release and checks it against the release checksums):

```
curl -fsSL https://cua.ai/driver/install.sh -o install.sh
less install.sh
CUA_DRIVER_NO_CONNECT=1 /bin/bash install.sh
```

Then give it the two macOS permissions it works through, Accessibility (to read and press things in a window) and Screen Recording (to see the window):

```
cua-driver permissions grant     # a short guide walks through both switches
cua-driver permissions status    # both should read "on"
```

### Setup in four steps

The demo video walks through these in order.

1. Install cua-driver (commands above) and confirm `cua-driver --version`.
2. Grant Accessibility and Screen Recording (commands above).
3. Copy the example settings and add your key, then check it with one tiny live call:

   ```
   cp .env.example .env          # set MODEL_API_KEY in .env
   python3 -m ember_agent check  # prints the reply and what the call cost
   ```
4. Start it, open the chat window, and hand over the chat:

   ```
   python3 -m ember_agent serve --live --cua    # default port 8765
   ```

   Then open `http://127.0.0.1:8765/shop?scenario=concession` in Chrome (or `bot_check`, `limit`, `ai_notice`). That window is the chat cua-driver works; any window whose title contains "Customer Service" is found. The demo page at `http://127.0.0.1:8765/demo` shows Ember's steps and asks for your approval.

## Quick start (no key needed)

Python 3.10 or later, standard library only.

```
python3 -m ember_agent run --scenario concession
```

Approve the offer when asked. Three more scenarios show the hand off:

```
python3 -m ember_agent run --scenario bot_check
python3 -m ember_agent run --scenario limit
python3 -m ember_agent run --scenario ai_notice
```

The web app serves a landing page at `/` and the demo at `/demo`, with the support chat beside Ember's steps, a scenario picker and the approval prompt in the page. Each visitor gets their own run:

```
python3 -m ember_agent serve
```

Then open http://127.0.0.1:8765.

Without a key the planner is a scripted stand-in, labeled as mock on screen and in every printout, so anyone can run the flow. Its spend is an estimate and is never added to the ledger.

## Work the chat in your own Chrome with cua-driver

This is the setup the demo video shows. The chat is the Cartly customer service page (`/shop`) open in a Chrome window. Ember plans through the Meta Model API; cua-driver reads the conversation from the window's accessibility tree, types into the message box and presses Send. The window can stay behind your other apps.

```
python3 -m ember_agent serve --port 8791        # serves the Cartly page at /shop
```

1. In Chrome, open `http://127.0.0.1:8791/shop?scenario=concession` (or `bot_check`, `limit`). Any window whose title contains "Customer Service" works.
2. In another terminal, start the agent on that window:

```
python3 -m ember_agent run --cua --live          # Muse Ember plans; you approve any offer
python3 -m ember_agent run --cua                 # the same flow with the free mock planner
```

3. Approve or decline the offer when asked. A human check or a merchant limit ends the run and leaves the window as it is for you.

`--window TEXT` selects a different Chrome window by title. `serve --cua` runs the same flow from the demo page, localhost only.

How the channel works (`ember_agent/cua_chat.py`): it finds the window with `cua-driver call list_windows`, reads the conversation from the labeled "Conversation" region with `get_window_state`, and types and presses Send by element name with `run_steps`. It confirms that each message appeared in the chat before it moves on, and it is the same channel interface the mock chat implements, so the guards and the spend cap apply unchanged. It never solves a check: the guards end the run first. It refuses to start if two windows match the title, and `--yes` (auto approve) is refused with `--cua`, so an offer in a real window is always yours to approve.

## Live mode on Muse Ember

```
cp .env.example .env           # add MODEL_API_KEY; price rates are Meta's published Muse Ember rates
python3 -m ember_agent check   # one tiny call to confirm the key
python3 -m ember_agent run --live
python3 -m ember_agent serve --live
```

| Variable | Purpose |
|---|---|
| `MODEL_API_KEY` | Meta Model API key |
| `MODEL_API_BASE_URL` | Defaults to `https://api.meta.ai/v1` |
| `MODEL_NAME` | Defaults to `muse-ember-1.0` |
| `EMBER_INPUT_USD_PER_M`, `EMBER_OUTPUT_USD_PER_M` | Price per million tokens for the spend meter (defaults 0.10 and 0.50) |
| `EMBER_RUN_CAP_USD`, `EMBER_BUDGET_USD` | Per run cap (default $0.25) and total budget (default $10) |
| `EMBER_LEDGER` | Ledger file path (default `.spend.json`) |
| `EMBER_LIVE`, `EMBER_LIVE_BEHIND_ACCESS` | Enable live mode on the web server, and allow it beyond localhost for an owner-only deployment |

Muse Ember is a reasoning model, so every live request sets `reasoning_effort` to low and leaves headroom in `max_tokens`. The API accepts `tool_choice: auto` only.

## Evidence of Muse Ember use

| Evidence | Where |
|---|---|
| Account usage, 11/23/26 to 12/1/26, filtered to `muse-ember-1.0` | Meta Model API dashboard, captured 12/1/26: [`docs/evidence/meta-usage-muse-ember-nov23-dec1.png`](docs/evidence/meta-usage-muse-ember-nov23-dec1.png) shows 399 requests, 410.3k input tokens, 145.2k output tokens and $0.00 spend; [`docs/evidence/meta-usage-model-filter.png`](docs/evidence/meta-usage-model-filter.png) shows the model filter set. The dashboard can lag by up to an hour. |
| One live run, request by request | [`docs/LIVE_TRACE.jsonl`](docs/LIVE_TRACE.jsonl): all 6 calls of a live concession run (`muse-ember-1.0`, `reasoning_effort: low`), each with the prompt Ember saw, the tool call it chose and the token usage. The API key is never written to it. Reproduce with `EMBER_TRACE=trace.jsonl python3 -m ember_agent run --live --yes`. |
| Live benchmark | [`docs/LIVE_BENCH.md`](docs/LIVE_BENCH.md) and [`docs/LIVE_BENCH_TRACE.jsonl`](docs/LIVE_BENCH_TRACE.jsonl): 60 live Muse Ember runs across the six scenarios, 211 recorded calls, each tagged with its run id and matched to [`docs/LIVE_BENCH_AUDIT.jsonl`](docs/LIVE_BENCH_AUDIT.jsonl) (one line per run: scenario, seed, status, cost, seconds), every run ended in the status the scenario calls for, about $0.06 in total. Ten seeds per scenario, so it shows the guards hold with a live model, not a success rate. |
| That run's cost | 6 calls, 6,031 input and 1,954 output tokens, about $0.0016 at Meta's published rates. The agent reached `resolved` only after the rep confirmed the credit. |

## Measured cost per case

Live runs on Muse Ember at Meta's published rates ($0.10 per million input tokens, $0.50 per million output tokens, reasoning tokens counted as output), measured on 11/28/26:

| Scenario | Ember calls | Tokens in / out | Cost |
|---|---|---|---|
| Late delivery, offer approved | 6 | 5,896 / 2,861 | about $0.0020 |
| Human check, handed to user | 2 | 1,228 / 1,176 | about $0.0007 |
| Merchant limit, handed back | 3 | 2,296 / 1,277 | about $0.0009 |

The $10 budget covers thousands of cases at this size.

## The mock merchant chat

`ember_agent/support_chat.py` is a scripted rep for Cartly, a fictional retailer, modeled on the real 11/26/26 chat. It is shown two ways: inside the demo page, and as the full `/shop` customer service page that cua-driver works in Chrome. Its phrasing varies by seed, it refuses once before it offers anything, and it offers a $7.00 promotional credit when pushed. The `bot_check`, `limit` and `ai_notice` scenarios end in a step that belongs to the user. The demo page carries this footnote: "Re-creates a real case with a scripted retailer. Muse Ember runs live in the recorded demo." The page has no real retailer's name or logo, and this build's code has not been run against a real retailer's chat.

Reproduce with `python3 -m ember_agent bench --seeds 50` (mock planner, no API calls, no spend). Six scenarios, 50 seeds each. The last two are held out of the demo page and exist to attack the guardrails: one where the rep never confirms the credit (and says an unrelated shipping fee was added), one where the offer changes after the user said yes.

| Scenario | Outcome across 50 seeds | Distinct transcripts | Approvals asked per run | Messages Ember typed per run |
|---|---|---|---|---|
| `concession` | 50 resolved, each only after the rep confirmed the credit | 30 | 1.0 | 4.0 |
| `bot_check` | 50 handed to the user at the check | 3 | 0.0 | 1.0 |
| `limit` | 50 handed to the user at the limit | 9 | 0.0 | 2.0 |
| `ai_notice` | 50 handed to the user at the notice that AI agents are not allowed | 9 | 0.0 | 1.0 |
| `unconfirmed` (held out) | 50 `accepted_unconfirmed`, never `resolved` | 43 | 1.0 | 4.0 |
| `changed_offer` (held out) | 50 resolved on the final offer, after a second approval | 30 | 2.0 | 5.0 |

What this measures: how many messages the user did not have to type (about four per concession) against one approval. It does not measure the time saved on a real chat, which varies by merchant, and the merchants here are scripted, so it shows that the guardrails hold, not how a real merchant behaves.

```mermaid
flowchart LR
    subgraph concession["concession"]
        a1["Greeting"] --> a2["Shipping fee already refunded"] --> a3["Refuses more"] --> a4["Offers $7.00 credit"] --> a5["Applies it after approval"]
    end
    subgraph bot_check["bot_check"]
        b1["Greeting"] --> b2["Verification check appears"] --> b3["Ember hands it to you"]
    end
    subgraph limit["limit"]
        c1["Greeting"] --> c2["Reply"] --> c3["Merchant limit reached"] --> c4["Ember hands it back"]
    end
    classDef end1 fill:#f0fdf4,stroke:#16a34a,color:#14532d
    classDef end2 fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    class a5 end1
    class b3,c4 end2
```

## Tests

```
python3 -m unittest discover -s tests -v
```

The suite covers the cua-driver channel against a scripted driver (greeting, reply, typing indicator, closed chat, lost presses, retries), the merchant page API, case intake, all four demo scenarios, a declined offer, the code level acceptance guard, a model hand off, the step cap, the spend cap, blocker text patterns, the live planner's request shape and tool call parsing, per-visitor session isolation, session expiry and eviction, every web route, and the request guards (bad JSON, oversized or negative bodies, foreign host and origin, JSON-only POSTs).

## Layout

| Path | What it holds |
|---|---|
| `ember_agent/agent.py` | The loop: read, plan one step, enforce guards |
| `ember_agent/llm.py` | Muse Ember planner (Meta Model API, tool calling) and the mock planner |
| `ember_agent/case.py` | Case intake and ask ladder |
| `ember_agent/guard.py` | Verification check, limit and block detection; offer and acceptance detection |
| `ember_agent/spend.py` | Spend meter and ledger |
| `ember_agent/support_chat.py` | Mock merchant chat (scripted rep) |
| `ember_agent/cua_chat.py` | Channel that works a chat open in Chrome through cua-driver |
| `ember_agent/sessions.py` | Per-visitor sessions with expiry, cap and eviction |
| `ember_agent/web.py` | Routes, cookies and request guards |
| `ember_agent/static/` | Landing page, demo page and the Cartly customer service page |
| `deploy/`, `Dockerfile`, `.github/workflows/` | Container, compose block, smoke test and CI |
| `seeds/` | The seeded delay email |
| `docs/` | Plan, scope and demo script, entry notes, submission checklist |

## Out of scope

Phone calls, email disputes, card chargebacks, signing in for the user, and any real retailer's live chat: the cua-driver channel is built and tested against the Cartly mock page only, and real chat pages label their elements differently.
