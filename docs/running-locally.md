# Running the demo locally

How to start credsim on your own computer: the Streamlit dashboard in a browser, and the `credsim run`
command in a terminal. Commands are given for bash (macOS, Linux, Git Bash, WSL) and PowerShell (Windows)
where they differ.

## Contents

1. [What runs where](#1-what-runs-where)
2. [Prerequisites](#2-prerequisites)
3. [One-time setup](#3-one-time-setup)
4. [The API key (only for the LLM analyst)](#4-the-api-key-only-for-the-llm-analyst)
5. [Start the dashboard](#5-start-the-dashboard)
6. [Using the four tabs](#6-using-the-four-tabs)
7. [The command line instead](#7-the-command-line-instead)
8. [A five-minute demo script](#8-a-five-minute-demo-script)
9. [Troubleshooting](#9-troubleshooting)
10. [Dos and don'ts](#10-dos-and-donts)

## 1. What runs where

**There is one process to start.** The dashboard has no separate backend server: `uv run credsim ui`
starts Streamlit's web server, and that same Python process imports `credsim` and runs the analysts,
the news generator and the scoring through `credsim.app`, exactly as the CLI does.

```mermaid
flowchart LR
    accTitle: The local demo
    accDescr: The browser talks to one local Python process started by uv run credsim ui. That process serves the Streamlit page and runs credsim itself, reading the seed book and, for the LLM analyst only, calling the Anthropic API.

    browser(["Your browser<br/>http://localhost:8501"])
    subgraph proc["One process: uv run credsim ui"]
        st["Streamlit server<br/>src/credsim/ui/dashboard.py"]
        core["credsim package<br/>app.py, analysts, generator, rules"]
    end
    seed[("seed/*.yaml")]
    api(["Anthropic API<br/>LLM analyst only"])
    files[("runs/ and logs/")]

    browser -- "page and clicks" --> st
    st -- "Python calls" --> core
    core --> seed
    core -- "HTTPS, needs a key" --> api
    core --> files
```

So "start the frontend and the backend" is one command. Two designs were possible:

| Option | How | Fit for v0 |
|---|---|---|
| **A. In process** (built) | Streamlit imports `credsim` and calls `app.simulate`, `app.assess_story` and `app.book_view` | One command, no extra port, no wire format; the dashboard still sees only the `CreditAnalyst` seam |
| B. Separate API | A FastAPI service wraps `app.py`; Streamlit calls it over HTTP | Two processes and an API contract to keep in step; worth it only with several clients or long background jobs |

**Recommendation: A**, which is what is built. It is a single-user local demo, and the layering rules
already keep the dashboard off the adapters. Revisit B if the dashboard ever needs to serve several
people or run long jobs in the background.

## 2. Prerequisites

| Need | Version | Notes |
|---|---|---|
| Git | any recent | to clone the repository |
| [uv](https://docs.astral.sh/uv/) | 0.11 or newer (CI pins 0.13.15) | installs Python, the virtual environment and every package from `uv.lock` |
| Python | 3.12 or newer | uv downloads it if you don't have it |
| A browser | any current one | the dashboard opens at `http://localhost:8501` |
| Anthropic API key | | only for the real LLM analyst; the keyword baseline and the fake model need nothing |

Package versions come from `uv.lock`. At the time of writing: Streamlit 1.68.0, LangGraph 1.3.3,
langchain-anthropic 1.9.1, pydantic 2.14 and pydantic-settings 2.16.

Install uv if you don't have it (the official installers):

```bash
# bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

```powershell
# PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Open a new terminal afterwards so `uv` is on your `PATH`, then check with `uv --version`.

## 3. One-time setup

```bash
git clone https://github.com/seanreed1111/credit-risk-simulator.git
cd credit-risk-simulator
uv sync
```

The commands are the same in PowerShell. `uv sync` creates `.venv/` and installs credsim itself
(editable), its runtime dependencies, Streamlit and the dev tools. Streamlit is the package's optional
`ui` extra, and the `dev` dependency group includes it, so a plain `uv sync` is all you need.

To check the install without a key or a network:

```bash
uv run pytest -q
```

**Run every command from the repository root.** credsim finds the book at `seed/` and reads `.env`
relative to the folder you are in.

## 4. The API key (only for the LLM analyst)

The keyword baseline and the fake model need no key (see [Which analyst to demo](#which-analyst-to-demo)).
The real LLM analyst (a three-node LangGraph calling the Anthropic API)
reads `ANTHROPIC_API_KEY`, and **each assessed item is a paid model call**.

The easiest way is a `.env` file at the repository root (it is git-ignored). Copy the template and fill
in the key:

```bash
# bash
cp .env.example .env
```

```powershell
# PowerShell
Copy-Item .env.example .env
```

Then edit `.env` and set `ANTHROPIC_API_KEY=` to your key. Or set it for one terminal session only:

```bash
# bash
export ANTHROPIC_API_KEY='<your key>'
```

```powershell
# PowerShell
$env:ANTHROPIC_API_KEY = '<your key>'
```

Other settings use the `CREDSIM_` prefix (`CREDSIM_MODEL`, `CREDSIM_SEED`, `CREDSIM_UI_PORT` and more;
see `.env.example` and `uv run credsim run --help`). The key is never a command-line flag: credsim
refuses one, because flags end up in shell history.

The dashboard rebuilds its settings on every click, so after you edit `.env` just refresh the page.

### Which analyst to demo

There are three choices, in the sidebar (under **Who judges each news item?**). On the command line two
true/false switches pick them: `--analyst-is-keyword` (`CREDSIM_ANALYST_IS_KEYWORD`) and `--model-is-fake`
(`CREDSIM_MODEL_IS_FAKE`), both `false` by default. `--model-is-fake` is ignored when
`--analyst-is-keyword` is `true`.

| Choice | Flags | Key | Cost | What answers |
|---|---|---|---|---|
| **Keyword baseline** | `--analyst-is-keyword true` | no | free | mood words in the headline |
| **LLM analyst with a fake model** | `--model-is-fake true` | no | free | the full three-node LangGraph, with fixed rules of thumb in `adapters/llm/fake_model.py` answering in place of a model |
| **LLM analyst with Claude** | neither (command-line default) | yes | paid, one call per item | the full three-node LangGraph and Claude |

The fake model sits behind the same `LlmClient` seam as the real one, so everything else (prompt,
forced `record_assessment` call, per-borrower reasons, aggregation by exposure) runs exactly as it does
live. It reads only the prompt text, never the answer key, and every reason starts with `[fake model]`.
The dashboard shows a "Fake model" notice in the sidebar and above every fake result.

Its score on simulated news is near perfect (20/20 on several seeds), because SimWire stories state the
facts plainly ("with borrowed money", "fell 20%"). That says nothing about how an LLM would do, so
don't present it as one.

**Recommendation:** use the real LLM analyst when you have a key, because that is the thing the demo
is about. Use the fake model to rehearse, to demo on a machine without a key, or to show the flow when
the network is unreliable, and say out loud that it is fake. Keep the keyword baseline as the point of
comparison.

## 5. Start the dashboard

```bash
uv run credsim ui
```

Same in PowerShell. Streamlit prints `URL: http://localhost:8501` and opens your browser. If it doesn't,
open that address yourself. Stop it with **Ctrl+C** in the terminal.

| Flag | Default | What it does |
|---|---|---|
| `--port 8502` | `8501` | serve on another port (or set `CREDSIM_UI_PORT`) |
| `--headless-is-on true` | `false` | don't open a browser tab |
| `--address 0.0.0.0` | `localhost` | listen beyond this computer; leave the default for a demo |

credsim passes Streamlit its own settings: usage statistics off and no first-run email prompt.

If you'd rather call Streamlit directly, this serves the same page:

```bash
uv run streamlit run src/credsim/ui/dashboard.py
```

Started this way the dashboard is locked like a hosted one (see section 6), so use `credsim ui` for a
demo with your own key.

## 6. Using the four tabs

The sidebar picks the analyst; each choice has a line under it saying what answers and what it costs.
With no key it starts on **LLM analyst with a fake model**, which runs the LangGraph analyst with the
fake model and labels every result as fake. With a key, and started with `uv run credsim ui` on
`localhost`, it starts on **LLM analyst with Claude**.

Started any other way (`streamlit run` directly, `--address 0.0.0.0`, or hosted as in
`docs/deployment-plan.md`), the dashboard treats the visitor as a stranger: it offers only the keyword
baseline and the fake model, and the paid analyst appears only after someone types the access code set
in `CREDSIM_DEMO_ACCESS_CODE` (12 characters or more), and then for at most `CREDSIM_DEMO_REAL_ITEM_LIMIT`
news items (10 by default) in that browser session. With no code set, it never appears.

- **Assess a story** (the first tab). Type or paste any story, or click one of the six made-up
  examples (a falling real, a debt-funded buyback, a takeover paid with new debt, a refinery sale, a
  weaker yen, a recall) to fill the box, then press **Assess**. Each example names a borrower in the
  book. The first line is treated as the
  headline and the rest as the body. You get the predicted impact for the lender and a row per borrower
  the story touches, with the reason. A pasted story has no answer key, so nothing is scored, and it is
  not saved to `runs/` (only a `story_assessed` log line). The keyword baseline reads only the
  headline's mood words; every analyst links borrowers from company and country names anywhere in the
  text. A story naming nothing in the book comes back neutral with no borrowers.
- **Simulated run.** Press **Run**. A line above the button says how many items, which seed and which
  analyst the run will use; change the first two in **Settings**. Each SimWire story (headlines start
  with `[SIMULATED]`) shows the analyst's call on every linked borrower next to the hidden answer, with
  ✓ or ✗, then the overall call for the lender. The totals sit on top. The same seed gives the same news.
  Each run is also saved to `runs/<run_id>/assessments.jsonl`.
- **Portfolio.** The book: each company with its domicile, internal rating, facilities, committed,
  drawn and EAD (USD millions), where it operates and its currency mixes, with a per-company list of
  facilities; and each country with the companies domiciled or operating there and their combined EAD,
  which is what a story naming that country would put in play.
- **Settings.** News items per run (default 6) and the seed (default `CREDSIM_SEED`, 42). On
  `localhost` it also holds the model name for the LLM analyst with Claude (default `CREDSIM_MODEL`);
  anywhere else the model is shown but fixed. The values carry over to the other tabs as you switch.

Everything is simulated: the companies and countries are real names, but the loans, amounts and
ratings are invented, and SimWire news is generated.

## 7. The command line instead

The same loop prints to the terminal:

```bash
uv run credsim run --analyst-is-keyword true --n 6 --seed 42   # free, no key
uv run credsim run --model-is-fake true --n 6 --seed 42      # LangGraph flow, fake model: free, no key
uv run credsim run --n 10 --seed 42                    # LLM analyst, needs the key, paid
```

To make the fake model the default for a session, set `CREDSIM_MODEL_IS_FAKE=true` (bash: `export
CREDSIM_MODEL_IS_FAKE=true`; PowerShell: `$env:CREDSIM_MODEL_IS_FAKE = 'true'`) or put it in `.env`. A fake run's
last line ends `analyst=langgraph model=fake-model`, and its saved run id contains `fake`.

Exit codes: 0 ok, 1 some items failed, 2 a usage or configuration error.

## 8. A five-minute demo script

1. **Portfolio tab.** Show the six borrowers and their exposure. Point out that Vale (an exporter with
   dollar revenue) and AB InBev (reais revenue, hard-currency debt) both link to Brazil.
2. **Simulated run, keyword baseline, seed 42, 6 items.** It scores 2/6 overall: it reads "buy back"
   as good and "fell" as bad, which is the equity view, not the lender's.
3. **Same run with the LLM analyst** (key needed). Same news, different calls, each with a reason.
   No key? Pick **LLM analyst, FAKE model** instead, and say it is fake: it shows the same flow and
   the per-borrower reasons, but the calls come from fixed rules, not a model.
4. **Assess a story.** Click **Brazil's real slides** (one story, two borrowers pulled opposite
   ways) or **Apple borrows for a buyback**, press **Assess**, and show the call and reasons, with no
   answer to compare against. Then paste a story of your own.

## 9. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `credsim: error: the dashboard needs Streamlit` | Streamlit isn't installed in `.venv`. Run `uv sync`. If you used `uv sync --no-dev`, use `uv sync --extra ui` instead. |
| The page shows "could not find the seed book" or names `seed` | You started it outside the repository root. `cd` to the root and start again, or set `CREDSIM_BOOK_DIR` to the `seed` folder. |
| Sidebar says `ANTHROPIC_API_KEY is not set` | Add it to `.env` at the root (or the environment) and refresh the page; if you set it in the environment, restart `credsim ui` from that terminal. Or use the keyword baseline or the fake model. |
| An item shows "Assessment failed" | The model call failed (network, quota, model name). The traceback is in `logs/credsim.jsonl` on an `item_failed` line; the run carries on. Check the model name in the Settings tab. |
| `Port 8501 is already in use` | Another Streamlit app is running. Stop it, or start with `--port 8502`. To find it: `lsof -i :8501` (bash) or `Get-NetTCPConnection -LocalPort 8501` (PowerShell). |
| No browser opens | Open `http://localhost:8501` yourself; on a remote or WSL setup, start with `--headless-is-on true`. |
| `uv` is not recognised (PowerShell) | Open a new terminal after installing uv, or add `%USERPROFILE%\.local\bin` to `PATH`. |
| Ctrl+C doesn't stop it on Windows | Press it again, or close the terminal window. |
| Check marks look garbled in the CLI on Windows | Use Windows Terminal; credsim already forces UTF-8 output. The dashboard is unaffected. |

## 10. Dos and don'ts

- ✅ Run every command from the repository root.
- ✅ Keep the key in `.env` (git-ignored) or the environment.
- ✅ Start with the keyword baseline or the fake model to check everything works before spending on the
  LLM analyst.
- ✅ Say "fake model" out loud whenever you demo it; the dashboard labels it, but a screenshot can lose
  the sidebar.
- ❌ Don't quote the fake model's score as an LLM result: it is rules of thumb on stories that state their
  facts plainly.
- ✅ Use a small item count (6 to 10) for live LLM runs: each item is one paid call.
- ❌ Don't put the key on the command line or in a committed file; CI scans the whole history for keys.
- ❌ Don't serve the dashboard on `0.0.0.0` outside a trusted network. It locks the paid analyst behind
  the access code there, but it has no login, and anyone who learns the code can spend your key up to
  the per-session cap, session after session.
- ✅ If you set an access code, make it long and random, keep it in `.env` or the environment, and use a
  separate demo key with a low spend limit (see `docs/deployment-plan.md`).
- ❌ Don't present SimWire stories or the book's numbers as real; keep the `[SIMULATED]` label in
  screenshots.
