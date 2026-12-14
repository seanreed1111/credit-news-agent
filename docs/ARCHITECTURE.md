<!-- Generated from ARCHITECTURE.src.md by build_architecture.py. Edit the source, then run
     python3 docs/build_architecture.py -->

# credsim architecture reference

credsim is a simulated corporate credit desk. A made-up lender holds a book of loans to six real companies in six real countries. A seeded generator invents news about those companies, and an analyst says whether each item is positive, negative or neutral **for the lender** and why. Every item also carries a hidden correct answer, so the analyst is scored against it and against a keyword baseline. This document lets a person or an agent find their way around, understand why the code is split the way it is, and change a part without breaking the rules that make the project useful.

**Covers:** everything under `src/credsim/` as of 2026-12-13: the v0 loop, which runs `credsim run`, and the Streamlit dashboard, which runs `credsim ui`. It does not cover the rest of the full design in `docs/future-work/intent.md` (record and replay, evals, Logfire, the dashboard's chat panel), which is not built. The v0 spec is `docs/intent.md`; where this file and a spec differ, the code is what is described here.

**How to read the code references.** A reference looks like `path::line`, for example [`src/credsim/ports.py::45`](../src/credsim/ports.py#L45). The path is relative to the repository root. Each one is a relative link, so it opens that line on GitHub on the branch you are viewing and resolves in a local checkout. Agents can turn `path::line` into a read of `<path>` starting at `line`.

**Why the line numbers are right.** This file is generated. Its source, `ARCHITECTURE.src.md`, names each reference by a piece of text on the line rather than by a number, and `build_architecture.py` finds the current line for each one; CI fails when this file is out of date. [The last section](#13-keeping-this-document-accurate) explains how to edit it.

## Technologies used

Runtime dependencies are declared in [`pyproject.toml::13`](../pyproject.toml#L13); Streamlit is the optional `ui` extra ([`pyproject.toml::27`](../pyproject.toml#L27)), and the `dev` group pulls it in together with the toolchain, so a plain `uv sync` installs it. Python 3.12 or newer.

**LLM stack**

| Package | What credsim uses it for | Where |
|---|---|---|
| `langgraph` | Builds the analyst as a small state graph: three nodes and one conditional edge | Only `agents/` ([`src/credsim/agents/analyst_graph.py::24`](../src/credsim/agents/analyst_graph.py#L24)) |
| `langchain-anthropic` | `ChatAnthropic`, the live chat model, imported lazily so a keyword run never loads it | Only `app.py` ([`src/credsim/app.py::391`](../src/credsim/app.py#L391)) |
| `langchain-core` | The `BaseChatModel` interface, `bind_tools` with a forced tool choice, and message types | Only `adapters/llm/` |
| Anthropic Messages API | The wire shape that `contracts/llm.py` copies as frozen dataclasses; reached through LangChain, not called directly | `contracts/` |

**Application components**

| Package | What credsim uses it for |
|---|---|
| `pydantic` v2 | Frozen, validated models for the book, events, answers and assessments, and the event taxonomy |
| `pydantic-settings` | The only source of config, and the `credsim` CLI itself through `CliApp` |
| `pyyaml` | Loads the seed book from `seed/*.yaml` |
| `structlog` | JSON-lines logging with `run_id` and `item_id` bound through `contextvars` |
| `typing.Protocol` (stdlib) | Every seam in `ports.py` |
| `streamlit` (the `ui` extra, 1.68) | The dashboard in `ui/`: a scored simulated run, a box to assess a pasted story, and the book. Only `ui/` imports it |

**Build and quality tools (dev only)**

| Tool | Role |
|---|---|
| `uv` and `hatchling` | Environment, lock file and build backend |
| `pytest` and `pytest-bdd` | Unit tests and Gherkin behaviour specs, including the layering scans |
| `ruff` and `ty` | Lint and format; type checking with every rule an error |

The LLM packages are deliberately confined to a few modules, and the architecture feature enforces it ([section 11](#11-invariants-and-rules-the-code-doesnt-show), rules 3 and 4). Everything else, including all of `domain/`, is plain Python.

## Contents

- [Technologies used](#technologies-used)
1. [The big picture](#1-the-big-picture)
2. [Where things live](#2-where-things-live)
3. [Building blocks and their boundaries](#3-building-blocks-and-their-boundaries)
4. [Key flows](#4-key-flows)
5. [The domain: book, events, rules and arithmetic](#5-the-domain-book-events-rules-and-arithmetic)
6. [The news generator and its hidden answer](#6-the-news-generator-and-its-hidden-answer)
7. [The analysts](#7-the-analysts)
8. [The composition root, run loop and CLI](#8-the-composition-root-run-loop-and-cli)
9. [Data and state](#9-data-and-state)
10. [Cross-cutting concerns](#10-cross-cutting-concerns)
11. [Invariants and rules the code doesn't show](#11-invariants-and-rules-the-code-doesnt-show)
12. [Decisions, extending and sharp edges](#12-decisions-extending-and-sharp-edges)
13. [Keeping this document accurate](#13-keeping-this-document-accurate)

The quick index for agents is the table at the end of section 12.

---

## 1. The big picture

The point of credsim is a gap: news that cheers shareholders can hurt lenders. A debt-funded buyback raises a company's leverage, which is good for equity holders and bad for the people who lent it money. The project builds a loop that makes this gap measurable. A generator writes news from a structured event and computes the right answer from rules **before** it renders any text. An analyst sees only the text plus book data, and is scored against the answer it never saw.

Two ideas explain most of the design:

1. **Ground truth and the thing being graded stay independent.** The answer key comes from deterministic rules in `domain/`. The analyst (an LLM in a LangGraph graph, or a keyword baseline) never reads the answer key or the generator's events. Nothing is tuned so a score looks better.
2. **Ports and adapters, with one place that chooses.** Every seam is a `typing.Protocol` in one file, every implementation lives in `adapters/`, and one module (`app.py`) picks them from `Settings`. So the whole pipeline runs in tests with no network and no API key.

```mermaid
flowchart LR
    accTitle: credsim in context
    accDescr: A developer runs credsim run in a terminal or opens the dashboard that credsim ui serves. credsim reads the seed book from YAML files, optionally calls the Anthropic model, and writes a printout or a web page, a JSONL results file and a JSON log.

    dev(["Person: developer<br/>runs credsim run or credsim ui"])
    subgraph sys["credsim (Python 3.12, one installed package, one process)"]
        cli["CLI and run loop<br/>cli.py, app.py"]
        ui["Streamlit dashboard<br/>ui/dashboard.py"]
    end
    seed[("seed/*.yaml<br/>the simulated loan book")]
    model(["Anthropic model<br/>via LangChain, langgraph analyst only"])
    out[("runs/RUN_ID/assessments.jsonl<br/>logs/credsim.jsonl")]

    dev -- "runs a command, shell" --> cli
    cli -- "reads the book at startup, YAML" --> seed
    cli -- "one forced tool call per item, HTTPS" --> model
    cli -- "appends one line per item, JSONL" --> out
    cli -- "prints analyst call next to answer, stdout" --> dev
    dev -- "uses four tabs, browser on localhost:8501" --> ui
    ui -- "calls simulate, assess_story, book_view" --> cli
```

The diagram shows the system as one box. The dashboard is not a separate backend: the Streamlit server is a Python process that imports `credsim` and calls the same functions in `app.py` as the CLI. Notice that the model is optional: `--analyst-is-keyword true` and `--model-is-fake true` make no outside call at all, which is also how the offline quick start in the README works.

## 2. Where things live

All code is under `src/credsim/`, one installed package, imported absolutely (`from credsim.domain.models import Facility`). Tests sit in a `tests/` folder next to the code they test, are excluded from the wheel, and are skipped by the layering scans.

| Path | What it is | Layer |
|---|---|---|
| [`src/credsim/ports.py::24`](../src/credsim/ports.py#L24) | Every Protocol: `NewsSource`, `LabeledNewsSource`, `PortfolioRepository`, `CreditAnalyst`, `AssessmentStore`, `LlmClient` | Seams |
| [`src/credsim/domain/models.py::51`](../src/credsim/domain/models.py#L51) | Pydantic models for the book, news, answers and assessments | Domain |
| [`src/credsim/domain/exposure.py::30`](../src/credsim/domain/exposure.py#L30) | Exposure at default arithmetic | Domain |
| [`src/credsim/domain/aggregate.py::19`](../src/credsim/domain/aggregate.py#L19) | The overall label from per-borrower calls | Domain |
| [`src/credsim/domain/taxonomy.py::69`](../src/credsim/domain/taxonomy.py#L69) | The structured event and its five attribute schemas | Domain |
| [`src/credsim/domain/rules.py::39`](../src/credsim/domain/rules.py#L39) | Ground-truth rules, one function per event type | Domain |
| [`src/credsim/domain/linking.py::37`](../src/credsim/domain/linking.py#L37) | Which borrowers a text touches | Domain (shared by analysts) |
| [`src/credsim/contracts/llm.py::98`](../src/credsim/contracts/llm.py#L98) | Frozen request and response dataclasses in the Anthropic Messages shape, plus the forced tool spec | Contracts |
| [`src/credsim/adapters/news/simulated.py::249`](../src/credsim/adapters/news/simulated.py#L249) | Seeded news generator with hidden ground truth | Adapter |
| [`src/credsim/adapters/portfolio/yaml_repo.py::28`](../src/credsim/adapters/portfolio/yaml_repo.py#L28) | Loads and validates the seed book | Adapter |
| [`src/credsim/adapters/analysts/langgraph_analyst.py::17`](../src/credsim/adapters/analysts/langgraph_analyst.py#L17) | `CreditAnalyst` that runs the graph | Adapter |
| [`src/credsim/adapters/analysts/keyword_baseline.py::35`](../src/credsim/adapters/analysts/keyword_baseline.py#L35) | `CreditAnalyst` that reads sentiment off the headline | Adapter |
| [`src/credsim/adapters/llm/langchain_client.py::42`](../src/credsim/adapters/llm/langchain_client.py#L42) | `LlmClient` over a LangChain chat model | Adapter |
| [`src/credsim/adapters/llm/fake_model.py::63`](../src/credsim/adapters/llm/fake_model.py#L63) | `LlmClient` that answers with lender-side rules of thumb, for demos with no key (`--model-is-fake true`) | Adapter |
| [`src/credsim/adapters/storage/jsonl_store.py::17`](../src/credsim/adapters/storage/jsonl_store.py#L17) | `AssessmentStore` writing one JSON line per item | Adapter |
| [`src/credsim/agents/analyst_graph.py::24`](../src/credsim/agents/analyst_graph.py#L24) | The only place that builds a LangGraph graph | Agents |
| [`src/credsim/agents/nodes/assess.py::28`](../src/credsim/agents/nodes/assess.py#L28) | The one node that calls the model | Agents |
| [`src/credsim/agents/prompts.py::39`](../src/credsim/agents/prompts.py#L39) | System prompt and per-item request | Agents |
| [`src/credsim/app.py::136`](../src/credsim/app.py#L136) | Composition root, run loop, pasted-story assessment and the book view | Root |
| [`src/credsim/cli.py::69`](../src/credsim/cli.py#L69) | The `credsim` command: `run` and `ui` | Edge |
| [`src/credsim/ui/dashboard.py::485`](../src/credsim/ui/dashboard.py#L485) | The Streamlit dashboard: four tabs over `app.py` | Edge |
| [`src/credsim/ui/examples.py::15`](../src/credsim/ui/examples.py#L15) | The made-up example stories on the first tab | Edge |
| [`src/credsim/ui/tables.py::30`](../src/credsim/ui/tables.py#L30) | Plain functions that shape the dashboard's tables | Edge |
| [`src/credsim/ui/access.py::44`](../src/credsim/ui/access.py#L44) | The gate on the paid analyst: access code check, per-session budget, who counts as the local owner | Edge |
| [`src/credsim/ui/launch.py::46`](../src/credsim/ui/launch.py#L46) | `credsim ui`: starts the Streamlit server on the dashboard | Edge |
| [`src/credsim/settings.py::38`](../src/credsim/settings.py#L38) | Every flag, env var and config value | Config |
| [`src/credsim/observability/logging.py::22`](../src/credsim/observability/logging.py#L22) | JSON-lines structlog setup | Observability |
| [`src/credsim/tests/fakes.py::77`](../src/credsim/tests/fakes.py#L77) | In-memory fakes for every Protocol | Test support |
| [`src/credsim/tests/bdd/features/architecture.feature::2`](../src/credsim/tests/bdd/features/architecture.feature#L2) | The layering rules as executable scans | Test support |
| [`seed/counterparties.yaml::10`](../seed/counterparties.yaml#L10) | The six simulated borrowers (`countries.yaml` and `facilities.yaml` sit beside it) | Data |

## 3. Building blocks and their boundaries

Dependencies point inward and downward: edges depend on the root, the root depends on adapters, adapters depend on `ports.py` and `domain/`, and `domain/` depends on nothing in credsim. `contracts/` depends on nothing at all.

```mermaid
flowchart TB
    accTitle: credsim layers and allowed dependencies
    accDescr: The CLI and the Streamlit dashboard call the composition root app.py. Only app.py and the adapters import adapters. Adapters and the agents package depend on ports and domain. Domain and contracts import nothing else from credsim. LangGraph is imported only in agents.

    cli["cli.py<br/>pydantic-settings CliApp"]
    ui["ui/<br/>Streamlit dashboard"]
    subgraph root["Composition root"]
        app["app.py<br/>picks adapters, runs the loop"]
        settings["settings.py<br/>Settings"]
    end
    subgraph adapters["adapters/ (implement the Protocols)"]
        news["news/simulated.py"]
        portfolio["portfolio/yaml_repo.py"]
        analysts["analysts/<br/>langgraph, keyword"]
        llm["llm/langchain_client.py,<br/>fake_model.py"]
        store["storage/jsonl_store.py"]
    end
    agents["agents/<br/>LangGraph graph, nodes, prompts"]
    ports["ports.py<br/>all Protocols"]
    domain["domain/<br/>models, rules, exposure, linking<br/>pure Python"]
    contracts["contracts/<br/>LlmRequest, LlmResponse<br/>stdlib only"]

    cli -- "calls app.run" --> app
    cli -- "credsim ui starts" --> ui
    ui -- "calls simulate, assess_story, book_view" --> app
    app -- "reads config" --> settings
    app -- "constructs and injects" --> adapters
    analysts -- "builds the graph through" --> agents
    adapters -- "implement" --> ports
    agents -- "uses LlmClient and PortfolioRepository from" --> ports
    ports -- "types its signatures with" --> domain
    ports -- "types LlmClient with" --> contracts
    agents -- "calls the pure functions in" --> domain
```

What to notice: `app.py` is the only arrow into `adapters/` from outside. `analysts/` reaches LangGraph only through `agents/`, so the CLI, the dashboard and the future evals can only ever see `CreditAnalyst`. Every rule on this picture is enforced by a scan in [`src/credsim/tests/bdd/features/architecture.feature::2`](../src/credsim/tests/bdd/features/architecture.feature#L2); [section 11](#11-invariants-and-rules-the-code-doesnt-show) lists them.

## 4. Key flows

### 4.1 One `credsim run`

`credsim run --analyst-is-keyword true --n 6 --seed 42` is the offline path. [`src/credsim/app.py::120`](../src/credsim/app.py#L120) calls [`src/credsim/app.py::136`](../src/credsim/app.py#L136), which builds the book, the analyst and the generator, then handles items one at a time and hands each `ItemResult` to a callback. `run` passes a callback that prints; the dashboard passes one that draws.

```mermaid
sequenceDiagram
    accTitle: One credsim run
    accDescr: The CLI parses settings and calls app.run. app.run builds the portfolio, analyst and news source, then for each item asks the analyst to assess it, reads the ground truth, stores both, and prints the analyst call next to the answer.

    participant U as Developer
    participant C as cli.main
    participant A as app.run
    participant P as YamlPortfolio
    participant N as SimulatedNewsSource
    participant S as CreditAnalyst
    participant D as JsonlAssessmentStore

    U->>C: credsim run --n 6
    C->>A: RunCommand settings
    A->>P: load and validate seed/*.yaml
    A->>S: build keyword or langgraph analyst
    A->>N: SimulatedNewsSource(portfolio, seed)
    loop each of n items
        A->>N: fetch(n) items, with hidden answers kept inside
        A->>S: assess(item)
        S-->>A: Assessment
        A->>N: ground_truth(item_id)
        N-->>A: GroundTruth
        A->>D: save(assessment, truth)
        A-->>U: headline, one row per borrower, overall row
    end
    A-->>U: accuracy line
    Note over A,U: an item that raises is logged and printed as failed; the loop carries on
```

Walking the code:

1. [`src/credsim/cli.py::69`](../src/credsim/cli.py#L69) forces UTF-8 output (the printout has check marks and a Windows pipe defaults to ANSI), refuses an API key given as a flag, and parses with `CliApp.run`. It returns exit code 0 ok, 1 when some items failed, 2 for bad usage or configuration.
2. [`src/credsim/app.py::136`](../src/credsim/app.py#L136) builds everything **before** it writes anything, so a missing key or a typo in the seed fails fast ([`src/credsim/app.py::152`](../src/credsim/app.py#L152)).
3. The loop wraps each item in `bound_contextvars(item_id=...)` and a broad `except Exception` ([`src/credsim/app.py::176`](../src/credsim/app.py#L176)). One bad item becomes an `item_failed` log line with a traceback and a "failed" row, and counts as wrong in the accuracy line.
4. [`src/credsim/app.py::404`](../src/credsim/app.py#L404) asks the analyst, then asks the source for the truth. A missing truth raises `LookupError` rather than scoring against nothing.

### 4.2 One item through the langgraph analyst

```mermaid
flowchart LR
    accTitle: The analyst graph for one news item
    accDescr: find_exposed finds candidate borrowers from the text. If there are none the graph skips the model and goes to aggregate. Otherwise assess makes one forced tool call and reconciles the answer with the candidates, then aggregate computes the overall label.

    start(["NewsItem"]) --> find["find_exposed<br/>deterministic text linking"]
    find -- "candidates found" --> assess["assess<br/>one forced record_assessment call"]
    find -- "no candidates" --> agg["aggregate<br/>exposure-weighted overall label"]
    assess -- "one impact per candidate" --> agg
    agg --> done(["Assessment"])
```

The shape lives in [`src/credsim/agents/analyst_graph.py::24`](../src/credsim/agents/analyst_graph.py#L24): three nodes, one conditional edge, no checkpointer. The routing rule is [`src/credsim/agents/nodes/find_exposed.py::23`](../src/credsim/agents/nodes/find_exposed.py#L23): no candidates means no model call, which is why a noise item costs nothing. Detail is in [section 7](#7-the-analysts).

### 4.3 The dashboard

`uv run credsim ui` runs [`src/credsim/ui/launch.py::46`](../src/credsim/ui/launch.py#L46), which hands `streamlit run ui/dashboard.py` to Streamlit's own CLI in the same process (usage statistics and the first-run email prompt off). Streamlit reruns [`src/credsim/ui/dashboard.py::485`](../src/credsim/ui/dashboard.py#L485) top to bottom on every interaction, building `Settings()` afresh each time, so an edit to `.env` takes effect on the next click. The sidebar picks the analyst (labels and one-line captions in [`src/credsim/ui/dashboard.py::95`](../src/credsim/ui/dashboard.py#L95)): keyword, the LangGraph analyst with the fake model, or the LangGraph analyst with Claude. The first tab is "Assess a story", with one-click made-up stories from [`src/credsim/ui/examples.py::20`](../src/credsim/ui/examples.py#L20) that fill the box (a test checks each one links a borrower). Items, seed and the model live in the Settings tab ([`src/credsim/ui/dashboard.py::280`](../src/credsim/ui/dashboard.py#L280)). It is the last tab on screen but is drawn first in the script, because Streamlit runs top to bottom and the run tab needs its values. A result whose `RunSummary.model` (or stored story model) is the fake model gets a "Fake model" notice above it, so a fake call is never mistaken for an LLM's.

**The gate on the paid analyst.** The dashboard can be hosted for strangers (`docs/deployment-plan.md`), so [`src/credsim/ui/access.py::44`](../src/credsim/ui/access.py#L44) and its module decide who may use Claude. `launch.py` passes [`src/credsim/ui/access.py::21`](../src/credsim/ui/access.py#L21) after Streamlit's `--` only when it serves on a loopback address; that session is the owner's machine and is not gated. Anything else (Streamlit Community Cloud runs the script itself, a container listens on `0.0.0.0`) is gated: the sidebar offers keyword and fake (starting on fake, or keyword when `demo_default_analyst_is_keyword` is true), and offers the paid analyst only after the visitor types `demo_access_code` into a password box. The check hashes both sides and compares with `hmac.compare_digest`; the box is emptied on every try, the code is never shown or logged, five wrong tries lock the session, and no configured code (or one under 12 characters) keeps the gate shut even with `ANTHROPIC_API_KEY` set. An unlocked session cannot change the model and may send at most `demo_real_item_limit` news items to it ([`src/credsim/ui/access.py::56`](../src/credsim/ui/access.py#L56)); a run that would go over is refused before anything is called. Because `logging_to` configures structlog for the whole process, the dashboard makes runs take turns with one lock shared by every session ([`src/credsim/ui/dashboard.py::135`](../src/credsim/ui/dashboard.py#L135)). A gated session never sees server paths, and `.streamlit/config.toml` shows visitors only an error's type; `credsim ui` on localhost overrides that to show full tracebacks.

```mermaid
sequenceDiagram
    accTitle: The dashboard tabs
    accDescr: The browser talks to the Streamlit server. The simulated run tab calls app.simulate with a callback that draws each item. The story tab calls app.assess_story, which links and assesses the pasted text with no answer key. The portfolio tab calls app.book_view.

    participant B as Browser
    participant D as ui/dashboard.py
    participant A as app.py
    participant S as CreditAnalyst

    B->>D: Run (items and seed from Settings, analyst from the sidebar)
    D->>A: simulate(settings, on_item=collect)
    loop each item
        A->>S: assess(item)
        A-->>D: ItemResult with answer and marks
        D-->>B: progress bar, then one card per item
    end
    B->>D: Assess (pasted text)
    D->>A: assess_story(settings, text)
    A->>S: assess(NewsItem from the text)
    A-->>D: ItemResult with no answer
    B->>D: Portfolio tab
    D->>A: book_view(settings)
    A-->>D: companies with facilities and EAD, countries with linked borrowers
```

- **Simulated run.** The same loop as `credsim run`, so the same seed gives the same items and score (`2/6` overall for the keyword baseline on seed 42). Results are written to `runs/<run_id>/` as usual; the last run is kept in session state so later clicks do not clear it.
- **Assess a story.** [`src/credsim/app.py::234`](../src/credsim/app.py#L234) makes a `NewsItem` from the text: first non-empty line as headline, the rest as body, `source="Pasted"`, `is_simulated=False`. [`src/credsim/app.py::204`](../src/credsim/app.py#L204) assesses it with the chosen analyst and logs a `story_assessed` line. There is no answer key, so `BorrowerCall.answer` is `None` and nothing is scored or stored.
- **Portfolio.** [`src/credsim/app.py::302`](../src/credsim/app.py#L302) reads the book through `PortfolioRepository` and computes EAD with `domain.exposure`. For each country it lists the borrowers domiciled or operating there, the ones a story naming that country would link.

## 5. The domain: book, events, rules and arithmetic

`src/credsim/domain/` is plain Python with no I/O. It holds the shared models, the exposure and aggregation arithmetic, the event taxonomy, the rules that produce the answer key, and the text linker both analysts share. It imports nothing else from credsim.

**The book.** [`src/credsim/domain/models.py::51`](../src/credsim/domain/models.py#L51) carries aliases, a domicile, operations by country with revenue shares, and three currency mixes (revenue, cost, debt). [`src/credsim/domain/models.py::69`](../src/credsim/domain/models.py#L69) is one credit line, and its validator rejects `drawn > committed`. All models inherit [`src/credsim/domain/models.py::22`](../src/credsim/domain/models.py#L22) which is frozen and forbids extra fields, so a typo in a seed file is an error and no model changes after it is built.

**Exposure.** The formula is `EAD = drawn + CCF x (committed - drawn)` in [`src/credsim/domain/exposure.py::30`](../src/credsim/domain/exposure.py#L30). Only overdrafts use the smaller cancellable CCF ([`src/credsim/domain/exposure.py::17`](../src/credsim/domain/exposure.py#L17)). The CCFs and neutral band travel in [`src/credsim/domain/exposure.py::20`](../src/credsim/domain/exposure.py#L20), which deliberately has no defaults: `Settings` owns them, so the domain cannot drift from config.

**The overall label.** [`src/credsim/domain/aggregate.py::19`](../src/credsim/domain/aggregate.py#L19) is arithmetic, not judgement, so the answer key and both analysts share it. `net = sum(sign(direction) x EAD)`; the label is neutral when `|net|` is under `neutral_band x total`, with neutral borrowers still counting toward the total. The comparison is strict ([`src/credsim/domain/aggregate.py::42`](../src/credsim/domain/aggregate.py#L42)), and a borrower with no exposure entry raises `KeyError` instead of silently counting as zero. [`src/credsim/domain/aggregate.py::47`](../src/credsim/domain/aggregate.py#L47) is what both analysts call, and [`src/credsim/domain/exposure.py::51`](../src/credsim/domain/exposure.py#L51) is the one place that says "a company in the book with no loan has zero exposure".

**Events and rules.** [`src/credsim/domain/taxonomy.py::69`](../src/credsim/domain/taxonomy.py#L69) pairs a type, a family and a discriminated attribute model. Its validator rejects an attribute set that disagrees with the type or a type in the wrong family. [`src/credsim/domain/rules.py::39`](../src/credsim/domain/rules.py#L39) maps an event to `TruthImpact`s, each with a rule code:

| Event | Condition | Direction | Rule code |
|---|---|---|---|
| `share_buyback` | funded by debt | negative | `BUYBACK_DEBT_FUNDED` |
| `share_buyback` | funded by cash | neutral | `BUYBACK_CASH_FUNDED` |
| `acquisition` | debt-funded, deal at least 1x EBITDA | negative | `ACQ_DEBT_FUNDED_LEVERAGE_UP` |
| `acquisition` | stock or cash funded, under 1x | neutral | `ACQ_NO_NEW_DEBT` |
| `divestiture` | proceeds repay debt | positive | `DIVEST_DEBT_PAYDOWN` |
| `fx_move` | company revenue in the currency at least 20% and debt share below revenue share | negative | `FX_DEVAL_HARD_CCY_DEBT` |
| `fx_move` | cost share at least 30% and revenue share under 20% | positive | `FX_DEVAL_EXPORTER_MARGIN_UP` |
| `fx_move` | any other company with ties to the currency | neutral | `FX_NO_MISMATCH` |

The thresholds are module constants ([`src/credsim/domain/rules.py::32`](../src/credsim/domain/rules.py#L32)), not settings, because they define the answer and must not move with config. A combination no rule covers (a debt-funded acquisition under 1x, a cash-funded one at or over 1x) raises `ValueError` ([`src/credsim/domain/rules.py::82`](../src/credsim/domain/rules.py#L82)) and the generator never emits it. News about a company not in the book impacts nobody.

**Linking.** [`src/credsim/domain/linking.py::37`](../src/credsim/domain/linking.py#L37) matches whole words only. A company named in the text is a `direct` candidate. A named country adds every company domiciled or operating there as a `country` candidate unless it is already direct. Tickers (short all-capitals aliases such as `BUD`) match only in capitals ([`src/credsim/domain/linking.py::99`](../src/credsim/domain/linking.py#L99)), so "a flower bud" does not link AB InBev. It lives in `domain/` rather than `agents/` so the keyword baseline links borrowers exactly the same way and the two analysts differ only in judgement.

## 6. The news generator and its hidden answer

[`src/credsim/adapters/news/simulated.py::249`](../src/credsim/adapters/news/simulated.py#L249) implements `LabeledNewsSource`: a `NewsSource` that also knows the answer. It works structure first, text second.

```mermaid
flowchart LR
    accTitle: How a simulated item and its answer are made
    accDescr: For each index a seeded random generator picks a scenario, builds a structured CreditEvent, evaluates the rules and aggregation arithmetic to get the ground truth, and separately renders headline and body text from a template. The analyst receives only the text.

    rng["random.Random(seed, index)"] --> kind["pick scenario"]
    kind --> event["CreditEvent<br/>structured, validated"]
    event --> truth["domain.rules.evaluate<br/>then domain.aggregate.overall_label"]
    event --> text["template render<br/>headline and body"]
    truth --> keep[("kept inside the source<br/>ground_truth(item_id)")]
    text --> item["NewsItem<br/>[SIMULATED], SimWire"]
```

What to notice:

- **Reproducible and prefix-stable.** Item `i` uses its own generator seeded with the string `credsim:SEED:i` ({{src/credsim/adapters/news/simulated.py|rng = random.Random(f"credsim:{self._seed}:{index}")}}), so `fetch(10)` is always the first ten items of `fetch(40)`. Times derive from the seed, never the clock.
- **The first six items are one of each scenario** in a seeded order (cash buyback, debt buyback, debt-funded acquisition, asset sale, the real falling, noise), so the sentiment-versus-lender gap shows up in every run ([`src/credsim/adapters/news/simulated.py::44`](../src/credsim/adapters/news/simulated.py#L44)).
- **Truth is computed from the event, not from the text.** [`src/credsim/adapters/news/simulated.py::303`](../src/credsim/adapters/news/simulated.py#L303) calls `evaluate` and `overall_label` with the book's exposure totals. Templates state every fact a rule reads and never say who is helped or hurt.
- **Labelling is part of the item.** {{src/credsim/adapters/news/simulated.py|headline=f"{SIMULATED_TAG} {drawn.headline}"}} puts `[SIMULATED]` on every headline, with source `SimWire`, and no real person is named.
- **Truth appears only after fetch.** `ground_truth` returns `None` for an item that has not been generated yet, which `app.py` treats as an error.

## 7. The analysts

Both implement [`src/credsim/ports.py::45`](../src/credsim/ports.py#L45) (`name` and `assess(item) -> Assessment`) and share the linker and the aggregation arithmetic.

### 7.1 The langgraph analyst

[`src/credsim/adapters/analysts/langgraph_analyst.py::17`](../src/credsim/adapters/analysts/langgraph_analyst.py#L17) takes a portfolio, an `LlmClient` and `RiskParams`, builds the compiled graph once, and per item invokes it with a fresh [`src/credsim/agents/state.py::31`](../src/credsim/agents/state.py#L31). It never builds an LLM client and never imports LangGraph itself (that is `agents/`'s job, [rule 4 in section 11](#11-invariants-and-rules-the-code-doesnt-show)). The dependencies reach the nodes through the frozen [`src/credsim/agents/state.py::22`](../src/credsim/agents/state.py#L22), and each node is a closure made by a `make_*` factory, which is the whole of the injection mechanism.

| Node | File | Calls a model? | What it does |
|---|---|---|---|
| `find_exposed` | [`src/credsim/agents/nodes/find_exposed.py::11`](../src/credsim/agents/nodes/find_exposed.py#L11) | No | Runs `find_candidates` on `headline + newline + body` |
| `assess` | [`src/credsim/agents/nodes/assess.py::28`](../src/credsim/agents/nodes/assess.py#L28) | Yes, once | Builds the request, calls `llm.complete`, parses the forced tool call, reconciles with candidates |
| `aggregate` | [`src/credsim/agents/nodes/aggregate.py::12`](../src/credsim/agents/nodes/aggregate.py#L12) | No | Computes the overall label from the impacts and the borrowers' facilities |

**The model call.** [`src/credsim/agents/prompts.py::39`](../src/credsim/agents/prompts.py#L39) puts the lender's point of view in [`src/credsim/agents/prompts.py::17`](../src/credsim/agents/prompts.py#L17) and the news text plus each candidate's book data (domicile, rating, currency mixes, facilities, EAD) in the user message. It forces the single tool [`src/credsim/contracts/llm.py::70`](../src/credsim/contracts/llm.py#L70), so the answer arrives as structured arguments. Nothing in the prompt says how the answer is scored.

**Strict parsing, forgiving reconciliation.** [`src/credsim/agents/nodes/assess.py::47`](../src/credsim/agents/nodes/assess.py#L47) raises `AssessmentError` when the model did not call the tool; a bad `direction` fails validation. Both fail the item. [`src/credsim/agents/nodes/assess.py::57`](../src/credsim/agents/nodes/assess.py#L57) is more forgiving about shape: ids the model invented or answered twice are dropped with an `assessment_id_dropped` warning, and a candidate it skipped becomes neutral with the reason `not assessed` and a `candidate_not_assessed` warning. The result always has exactly one impact per candidate in candidate order.

`AssessmentDraft` in `agents/state.py` must produce a schema compatible with `RECORD_ASSESSMENT_TOOL`; a test and a contract feature check this, since the two are written separately.

### 7.2 The keyword baseline

[`src/credsim/adapters/analysts/keyword_baseline.py::35`](../src/credsim/adapters/analysts/keyword_baseline.py#L35) reads the headline with a small word list ({{src/credsim/adapters/analysts/keyword_baseline.py|POSITIVE_WORDS = {}}: "buy back", "acquire", "record"; "fell", "cut", "loss" are negative) and gives every linked borrower the same label. It exists to show where sentiment goes wrong: a debt-funded buyback reads positive and is negative for lenders. It needs no key or network.

### 7.3 The LLM seam

`LlmClient.complete(LlmRequest) -> LlmResponse` is the only way analysts reach a model. The request and response types in `contracts/llm.py` follow the Anthropic Messages shape and are frozen dataclasses with validation in `__post_init__`. [`src/credsim/adapters/llm/langchain_client.py::42`](../src/credsim/adapters/llm/langchain_client.py#L42) is the live adapter: it binds the forced tool with `bind_tools(..., tool_choice=...)`, invokes the chat model, and maps the reply to `TextBlock`s, `ToolUseBlock`s, a stop reason and usage. A chat-model error propagates unchanged; the run loop logs it.

[`src/credsim/adapters/llm/fake_model.py::63`](../src/credsim/adapters/llm/fake_model.py#L63) is the second adapter, chosen by `--model-is-fake true`. It lets a demo run the real LangGraph analyst (same prompt, same forced tool call, same parsing and aggregation) with no key and no cost. It reads only the user message that `build_request` wrote, so it sees what a model would see and nothing of the generator or the answer key; the architecture feature scans `adapters/llm/` for ground-truth names and for imports of the generator, the rules or the taxonomy. From that text it applies fixed rules of thumb: a currency fall hurts a borrower earning in that currency with debt elsewhere and helps one paying costs in it, a debt-funded buyback or deal is negative, a sale of assets is positive, and mood words decide the rest. Every reason starts with [`src/credsim/adapters/llm/fake_model.py::25`](../src/credsim/adapters/llm/fake_model.py#L25), and results carry the model name [`src/credsim/adapters/llm/fake_model.py::24`](../src/credsim/adapters/llm/fake_model.py#L24), which the dashboard uses to show a "Fake model" notice. It scores near perfectly on simulated news because SimWire stories state their facts plainly; that measures the stories, not an LLM, and it is never tuned against the answer key.

It is not the test fake. [`src/credsim/tests/fakes.py::77`](../src/credsim/tests/fakes.py#L77) is scripted per test and fails when called more often than scripted; `FakeModelClient` is runtime code that answers any request.

## 8. The composition root, run loop and CLI

[`src/credsim/app.py::359`](../src/credsim/app.py#L359) is the only place that chooses an analyst and [`src/credsim/app.py::383`](../src/credsim/app.py#L383) the only place that builds a live model. Three details are worth knowing:

- `_live_llm` imports `ChatAnthropic` inside the function ([`src/credsim/app.py::391`](../src/credsim/app.py#L391)), so a keyword or fake run never loads the vendor SDK. For `fake`, `_analyst` builds the same `LangGraphAnalyst` with `FakeModelClient` ([`src/credsim/app.py::370`](../src/credsim/app.py#L370)), and [`src/credsim/app.py::376`](../src/credsim/app.py#L376) names the model for logs, the accuracy line and `RunSummary.model`.
- `run` and `simulate` accept `llm` and `store` overrides ({{src/credsim/app.py|llm: LlmClient | None = None,}}), which is how tests and a future replay hand in fakes; `run` also takes `out` to capture the printout, and `simulate` takes `on_item` instead.
- Scoring happens here. [`src/credsim/app.py::434`](../src/credsim/app.py#L434) scores a candidate the answer key does not list against `neutral`, and shows a borrower the key lists but the analyst never linked as `missing`, which is wrong. With no answer key (a pasted story) it scores nothing.
- The public result types, [`src/credsim/app.py::95`](../src/credsim/app.py#L95) and [`src/credsim/app.py::76`](../src/credsim/app.py#L76), are what both edges consume; the CLI turns them into lines in [`src/credsim/app.py::472`](../src/credsim/app.py#L472).

[`src/credsim/cli.py::37`](../src/credsim/cli.py#L37) is a pydantic-settings `BaseSettings` with `run` and `ui` subcommands ([`src/credsim/settings.py::146`](../src/credsim/settings.py#L146) holds the port, address and `headless_is_on` switch, with a `CREDSIM_UI_` prefix), so flags, environment and `.env` are parsed by one mechanism. Two workarounds are visible: [`src/credsim/cli.py::103`](../src/credsim/cli.py#L103) turns `--n` into pydantic-settings' short `-n` (the field must stay `n` for `Settings(n=3)` and `CREDSIM_N`), and [`src/credsim/cli.py::94`](../src/credsim/cli.py#L94) rejects `--anthropic-api-key` because a key on the command line lands in shell history.

## 9. Data and state

There is almost no mutable state. Everything in `domain/` is frozen; the only things that change during a run are the generator's item cache, the append-only results file and the log file.

```mermaid
erDiagram
    accTitle: Main data types
    accDescr: A Counterparty has Operations and owns Facilities. A NewsItem yields an Assessment from the analyst and a GroundTruth from the generator. Both contain per-borrower impacts that refer to a Counterparty by id.

    Country ||--o{ Operation : "is the country of"
    Counterparty ||--o{ Operation : "operates through"
    Counterparty ||--o{ Facility : "owes under obligor_id"
    NewsItem ||--|| Assessment : "analyst produces, by item_id"
    NewsItem ||--o| GroundTruth : "generator keeps, by item_id"
    Assessment ||--o{ ObligorImpact : "contains"
    GroundTruth ||--o{ TruthImpact : "contains"
    ObligorImpact }o--|| Counterparty : "obligor_id"
    TruthImpact }o--|| Counterparty : "obligor_id"
```

| State | Owner | Lifetime |
|---|---|---|
| The book | [`src/credsim/adapters/portfolio/yaml_repo.py::28`](../src/credsim/adapters/portfolio/yaml_repo.py#L28) | Loaded and cross-checked once at startup (unique ids, known countries, facilities pointing at real companies); read-only after |
| Items and answers | {{src/credsim/adapters/news/simulated.py|self._truths: dict[str, GroundTruth] = {}}} | In memory for one run |
| Results | [`src/credsim/adapters/storage/jsonl_store.py::17`](../src/credsim/adapters/storage/jsonl_store.py#L17) | `runs/<run_id>/assessments.jsonl`, appended per item, one `{"assessment": ..., "truth": ...}` line |
| Logs | [`src/credsim/observability/logging.py::22`](../src/credsim/observability/logging.py#L22) | `logs/credsim.jsonl`, appended |
| Dashboard results | Streamlit session state | The last run and the last pasted story, for one browser tab; a pasted story is never written to `runs/` |
| Gate state | Streamlit session state | Whether this browser session is unlocked, its wrong-code count and the paid items it has used; never the code itself |

The run id is `UTC-timestamp-analyst-sSEED-6hex` ([`src/credsim/app.py::396`](../src/credsim/app.py#L396)). Both `runs/` and `logs/` are git-ignored. Money is `Decimal` throughout the exposure code; mix shares are `float`.

## 10. Cross-cutting concerns

**Configuration.** [`src/credsim/settings.py::38`](../src/credsim/settings.py#L38) is the only source of config, with env prefix `CREDSIM_` and precedence CLI, then kwargs, then environment, then `.env`, then defaults. There is no config file in v0.

| Setting | Default | Meaning |
|---|---|---|
| `n` | 10 | News items to generate |
| `seed` | 42 | Same seed, same items |
| `analyst_is_keyword` | `false` | `true`: the keyword baseline. `false`: the LangGraph analyst |
| `model_is_fake` | `false` | `true`: the LangGraph analyst on the rule-based fake model (no key). `false`: on the real model (paid). Ignored when `analyst_is_keyword` is true |
| `model` | [`src/credsim/contracts/llm.py::30`](../src/credsim/contracts/llm.py#L30) | Model for the langgraph analyst |
| `book_dir`, `runs_dir`, `log_file` | `seed`, `runs`, `logs/credsim.jsonl` | Where data goes |
| `ccf_committed`, `ccf_cancellable` | 0.40, 0.10 | Basel III conversion factors on undrawn amounts |
| `neutral_band` | 0.10 | Net exposure under this share of the total is neutral |
| `anthropic_api_key` | none | Environment or `.env` only; a `SecretStr`, hidden from `--help` |
| `demo_access_code` | none | Dashboard only: unlocks the paid analyst for one gated session. Environment or `.env` only; a `SecretStr`, refused as a flag |
| `demo_real_item_limit` | 10 | Dashboard only: most news items one unlocked session may send to the paid model |
| `demo_default_analyst_is_keyword` | `false` | Dashboard only: a gated session starts on keyword (`true`) or the fake model (`false`) |

A setting that can only ever have two values is a `bool` named for what `true` means, `<field>_is_<value>`, so only `true` or `false` reaches the config: `headless_is_on` (`CREDSIM_UI_HEADLESS_IS_ON`, `--headless-is-on`). The three analysts are picked by two switches, `analyst_is_keyword` and `model_is_fake` (the fake analyst is the LangGraph analyst with a fake model plugged in); [`src/credsim/settings.py::127`](../src/credsim/settings.py#L127) turns them into the label (`keyword`, `fake`, `langgraph`) used in run ids and the dashboard, and the dashboard turns its choice back into switches with [`src/credsim/settings.py::29`](../src/credsim/settings.py#L29). Sean chose this on 2026-12-14 over keeping a list of names, saying he doesn't need room for more analysts; a new analyst means rethinking the switches.

Only `settings.py` and `app.py` may read the environment (ruff `TID251` bans `os.environ` and `os.getenv` elsewhere, with per-file ignores in `pyproject.toml`).

**Errors.** v0 has two error kinds a person can fix: [`src/credsim/settings.py::34`](../src/credsim/settings.py#L34) (missing key, broken seed; exit code 2) and per-item failures (exit code 1). `BookFileError` from the YAML repository is translated into `ConfigurationError` by `_portfolio`, adding the hint to run from the repository root. The richer error taxonomy in the full design is not built.

**Logging.** [`src/credsim/observability/logging.py::22`](../src/credsim/observability/logging.py#L22) configures structlog for the length of a run: JSON lines to a file, with `run_id`, `analyst` and `item_id` bound through `contextvars` where each becomes known, so no function passes them around. Events: `run_started`, `item_assessed`, `run_finished`, and on trouble `item_failed` (level error, with exception), `assessment_id_dropped`, `candidate_not_assessed`. Loggers are fetched inside functions, never cached, so `structlog.testing.capture_logs` sees every event. Nothing logs a prompt body or a secret.

**Testing.** `uv run pytest` needs no network and no key. Each Protocol has an in-memory fake in [`src/credsim/tests/fakes.py::77`](../src/credsim/tests/fakes.py#L77) and its siblings; `FakeLlmClient` is scripted with real `LlmResponse` objects and fails loudly when called more often than scripted. Behaviour is specified in Gherkin features under each package's `tests/bdd/features/` and bound with pytest-bdd; plain pytest covers the rest. Feature files never call a live model.

## 11. Invariants and rules the code doesn't show

These are absences and boundaries a reader cannot see in one file. Each is checked by a scan in [`src/credsim/tests/bdd/features/architecture.feature::2`](../src/credsim/tests/bdd/features/architecture.feature#L2), which also contains scenarios proving each scan catches a planted violation, and a rule that a scan matching no modules is refused so a typo cannot make it pass vacuously.

| # | Rule | How it is enforced |
|---|---|---|
| 1 | Protocols are defined in `ports.py` and nowhere else | Architecture feature scans for `Protocol` classes |
| 2 | Only `app.py` and `adapters/` import `credsim.adapters` | Architecture feature; CLAUDE.md import check |
| 3 | Only `agents/` imports LangGraph | Architecture feature |
| 4 | Only `adapters/llm/` and `app.py` import LangChain or the Anthropic SDK | Architecture feature |
| 5 | Analyst code (`agents/`, `adapters/analysts/`) never mentions `GroundTruth`, `LabeledNewsSource` or `ground_truth` | Architecture feature scans for the words |
| 6 | The answer-key side (`domain/rules.py`, `adapters/news/`) never imports an analyst or an LLM | Architecture feature |
| 7 | `domain/` imports nothing from credsim except `domain/`, and does no I/O | Architecture feature |
| 8 | `contracts/` imports only the standard library and itself | Architecture feature |
| 9 | Only `settings.py` and `app.py` read the environment | ruff `TID251` and the architecture feature |
| 10 | No relative imports and no `sys.path` edits, tests included | ruff `TID252` and the architecture feature |
| 11 | Every Protocol has an in-memory fake | Architecture feature table |
| 12 | Only `ui/` imports Streamlit, and the dashboard reaches adapters only through `app.py` | Architecture feature (rules 2 and this one) |
| 13 | Never change a rule, weight or seed attribute to make an end-to-end result look better | Not enforced by code; convention in `CLAUDE.md` |

Rule 13 is the one that matters most and the only one a tool cannot check. If the analyst and the answer key disagree, report it. Do not "fix" whichever side is easier.

Simulated news is always labelled: `is_simulated=True`, source `SimWire` and `[SIMULATED]` on every headline.

## 12. Decisions, extending and sharp edges

### 12.1 Decisions and trade-offs

| Decision | Why | Rejected |
|---|---|---|
| Rules are plain functions in `domain/`, not an LLM or a graph | The answer key must be deterministic and independent of the thing graded | Letting a model label its own test set |
| The linker is in `domain/linking.py`, shared by both analysts | Isolates the comparison to judgement alone | Each analyst linking its own way |
| One forced tool call per item, not a tool loop | Structured output with a single predictable request, easy to fake and replay | A `ToolNode` agent loop (listed as out of scope for v0 in `agents/analyst_graph.py`) |
| Constructor injection and plain functions, no DI framework | Few seams, readable wiring in one file | A container |
| `contracts/` holds the wire types, separate from `domain/` | The model request and response shapes have no business dependencies, so tests and replay can build real-looking objects | Using LangChain message types across the code |
| Thresholds of the rules are constants, CCFs and the band are settings | Constants define the answer; settings are tunable parameters of exposure | Everything configurable |

### 12.2 Extending the system

- **A new analyst or adapter.** Use the `add-adapter` skill. In short: add the Protocol to `ports.py` if it is a new seam, write the adapter under `adapters/<area>/`, add an in-memory fake to [`src/credsim/tests/fakes.py::77`](../src/credsim/tests/fakes.py#L77)'s file, add a test in the adapter's own `tests/` folder, and choose it in `app.py` driven by a new `Settings` field. Add the fake to the architecture feature's table.
- **A new event type.** Use the `add-event-type` skill. It touches the attribute schema in `taxonomy.py`, the generator's scenarios and templates, a rule in `rules.py` with its feature scenarios, and the eval cases, then runs the completeness checks.
- **A new setting.** Add a field on `Settings` only. Never read the environment elsewhere.
- **A new graph node.** Add a module under `agents/nodes/` with a `make_*` factory taking `AnalystDeps`, then wire it in `build_analyst_graph`. Keep it free of ground-truth words.

### 12.3 Known limits and sharp edges

**Amounts are assumed to be USD millions whatever `Facility.currency` says.** A EUR revolver in `seed/facilities.yaml` is summed with USD loans. Options: (a) leave it and keep the note in the seed file; (b) add an FX table and convert to USD in `domain/exposure.py`; (c) make the `Facility` validator reject a non-USD currency in v0. **Recommendation:** (a) for now. Conversion needs a rates source that v0 deliberately lacks and would put a second moving part into the answer key; revisit when an `fx_move` rule needs exposure in the moved currency.

**Scoring and the dashboard's view models live in `app.py`.** [`src/credsim/app.py::434`](../src/credsim/app.py#L434), the printout and `book_view` sit beside the composition code, so `app.py` is the largest module after the generator. The dashboard is a second consumer, but it reuses the same results rather than scoring again, so the scoring rule is still in one place. Options: (a) leave it; (b) move scoring and the result types into a new `scoring` module and keep `app.py` to wiring. **Recommendation:** (a) until the planned evals need scoring without running the loop, then do (b) as part of that change.

**The dashboard runs the analyst in the Streamlit process.** A langgraph run blocks that browser session until every item is assessed (the progress bar moves per item). Options: (a) keep it in process; (b) put a FastAPI service in front of `app.py` and make the dashboard an HTTP client. **Recommendation:** (a). It is a local, single-user demo, one process is one command to start, and (b) would add a second process, a wire format and a port for no gain until several clients or long background runs are needed.

**One bad item is swallowed by a broad `except Exception`.** The run carries on and the exit code becomes 1, which is the intended behaviour, but a programming error looks the same as a model failure in the printout. Options: (a) keep it; (b) catch only a defined set (`AssessmentError`, validation errors, client errors). **Recommendation:** (a). The traceback is logged on the `item_failed` line, and a narrower set would need the error taxonomy that v0 defers.

**Truth only exists after `fetch`.** `SimulatedNewsSource.ground_truth` returns `None` for an item not yet generated. Options: (a) keep, since `app.py` always fetches first; (b) generate lazily by parsing the item id. **Recommendation:** (a): lazy generation would let a caller ask for answers to items it never saw.

### 12.4 Quick index for agents

| If you need to... | Start at |
|---|---|
| Add or change a Protocol | [`src/credsim/ports.py::24`](../src/credsim/ports.py#L24) |
| Change what counts as positive, negative or neutral for the lender | [`src/credsim/domain/rules.py::39`](../src/credsim/domain/rules.py#L39) (and read rule 12 first) |
| Change how exposure or the overall label is computed | [`src/credsim/domain/exposure.py::30`](../src/credsim/domain/exposure.py#L30), [`src/credsim/domain/aggregate.py::19`](../src/credsim/domain/aggregate.py#L19) |
| Change how news text links to borrowers | [`src/credsim/domain/linking.py::37`](../src/credsim/domain/linking.py#L37) |
| Change the news scenarios or templates | [`src/credsim/adapters/news/simulated.py::249`](../src/credsim/adapters/news/simulated.py#L249) |
| Change what the model is told | [`src/credsim/agents/prompts.py::17`](../src/credsim/agents/prompts.py#L17) |
| Change the graph shape | [`src/credsim/agents/analyst_graph.py::24`](../src/credsim/agents/analyst_graph.py#L24) |
| Change how a model reply is parsed | [`src/credsim/agents/nodes/assess.py::47`](../src/credsim/agents/nodes/assess.py#L47) |
| Change the request or response contract | [`src/credsim/contracts/llm.py::98`](../src/credsim/contracts/llm.py#L98) |
| Add a flag or setting | [`src/credsim/settings.py::38`](../src/credsim/settings.py#L38) |
| Pick which adapter a setting selects | [`src/credsim/app.py::359`](../src/credsim/app.py#L359) |
| Change the fake model's rules of thumb | [`src/credsim/adapters/llm/fake_model.py::148`](../src/credsim/adapters/llm/fake_model.py#L148) |
| Change the printout or scoring | [`src/credsim/app.py::404`](../src/credsim/app.py#L404) |
| Change the dashboard | [`src/credsim/ui/dashboard.py::485`](../src/credsim/ui/dashboard.py#L485), tables in [`src/credsim/ui/tables.py::30`](../src/credsim/ui/tables.py#L30) |
| Change how a pasted story becomes a news item | [`src/credsim/app.py::234`](../src/credsim/app.py#L234) |
| Change the seed book | [`seed/counterparties.yaml::10`](../seed/counterparties.yaml#L10) |
| Find a fake for a Protocol | [`src/credsim/tests/fakes.py::77`](../src/credsim/tests/fakes.py#L77) |
| See which layering rules are enforced | [`src/credsim/tests/bdd/features/architecture.feature::2`](../src/credsim/tests/bdd/features/architecture.feature#L2) |

## 13. Keeping this document accurate

This file is generated; edit `ARCHITECTURE.src.md` next to it and rebuild:

```bash
python3 docs/build_architecture.py          # rebuild every docs/*.src.md
python3 docs/build_architecture.py --check  # what CI runs
```

A code reference is written in the source as `{{path|text on the line}}`, or `{{path|text|n}}` for the n-th line that contains the text, or `{{path}}` for the whole file. The build stops, listing every problem, when a file is gone, a piece of text is no longer found or matches more than one line, a link in the contents points to no heading, or a section is missing from the contents.

When you change a rule, a Protocol, a setting or a layer boundary, keep these in step: the README's quick start and output sample, `docs/intent.md`, the tables in sections 5, 10 and 11 of this document, and the architecture feature. Change the **Covers** line's commit and date on a substantive update.
