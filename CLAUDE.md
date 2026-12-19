# credsim: notes for coding agents

Credit news agent: a simulated lender's book of real companies and countries, a news stream
(simulated or RSS), and a LangGraph analyst that says whether each item is positive, negative or
neutral for the lender, and why. Two specs:

- `docs/intent.md` is **v0**: the smallest end-to-end loop. Build only what it lists.
- `docs/future-work/intent.md` is the full design. Section numbers below (§5, §7...) point into it.

The architecture rules below hold from v0 on. Parts of this file describe things v0 defers (record and
replay, the demo recording, eval datasets, Logfire, the error taxonomy, rule cards);
those apply once that part is built. Where this file and `docs/intent.md` differ for v0, the v0 spec wins.
Read the relevant section before changing a component.

## Commands

```bash
uv sync                          # create .venv from uv.lock and install credsim itself, editable (Python 3.12+)
uv run ruff check . && uv run ruff format --check .   # first-party code under src/ only
uv run ty check                  # every rule an error; first-party code under src/ only
uv run pytest                    # discovers every <pkg>/tests under src/; no network, no API key
uv run pytest src/credsim/domain      # the tests of one package
uv run pytest -k <name> -x       # one test, stop at first failure
uv run pytest -m bdd             # pytest-bdd behaviour specs only
uv run credsim run --model-is-fake true --n 6 --seed 42   # LangGraph flow with the rule-based fake model: no key, no cost
uv run credsim ui                # the Streamlit dashboard at http://localhost:8501 (docs/running-locally.md)
uv build                         # sdist + wheel via hatchling
uvx hatch version minor          # bump the version (hatch does versions only; uv owns envs)
```

Before you say a change is done, run ruff, ty and pytest and the import checks below. All must pass.

### CI checks on every pull request and push to main

`.github/workflows/checks.yml` runs Ruff (`ruff check`, `ruff format --check`, Ruff 0.17.7, settings in
`pyproject.toml`), gitleaks 8.30.1 (its built-in rules plus the Mistral rules and the FAKEFAKEFAKE
test-key allowlist in `.gitleaks.toml`, over the files and the whole history) and zizmor 1.33.1 (audits `.github/workflows/`; any finding fails
the job). It also runs code-health (the `code-health` job, warn mode): it scores the Python files each
push or pull request changed and reports what got worse in the job summary and on the changed lines,
without failing the job. Read those findings for your own changes and fix what you made worse. Run the
same check locally with `uvx --from "git+https://github.com/seanreed1111/claude-plugins-for-python-devs#subdirectory=plugins/code-health/server" codehealth delta`.
Setting `CODEHEALTH_GATE_IS_FAIL: "true"` in that job's `env` makes a drop in a file's health fail it;
the action is pinned to one commit of the plugin repo, moved on purpose. Check a workflow change locally
with `uvx zizmor@1.33.1 .`. Keep every workflow on `pull_request`
(never `pull_request_target`), with `permissions: contents: read`, actions pinned to a commit SHA and
`persist-credentials: false` on checkout. To run the secrets scan locally, install
[gitleaks](https://github.com/gitleaks/gitleaks), then:

```bash
gitleaks dir . --config .gitleaks.toml --redact   # the files on disk
gitleaks git . --config .gitleaks.toml --redact   # every commit
```

To block a secret before it is committed, add a config-defined hook (git 2.54+). It runs before the beads
hook in `core.hooksPath`, so leave `core.hooksPath` and `.beads/hooks` alone:

```bash
git config set hook.gitleaks-staged.command 'gitleaks --config .gitleaks.toml --no-banner --redact --verbose git --pre-commit --staged'
git config set --append hook.gitleaks-staged.event pre-commit
git config set --append hook.gitleaks-staged.event pre-merge-commit
```

Never commit a key, even a revoked one: history is scanned too. Every fake key in a test, fixture or doc
must contain `FAKEFAKEFAKE` (keep the provider's prefix and length), so `.gitleaks.toml` lets it through.
For a true false positive, add a `gitleaks:allow` comment on the line, or its fingerprint to
`.gitleaksignore`; never loosen the rules or the hook.

## Configuration and tooling (§12)

- **pydantic-settings is the only source of config.** Every flag, env var and config value is a field on
  `Settings` in `src/credsim/settings.py` (nested models, `CREDSIM_` prefix, `__` nesting). Precedence:
  CLI > kwargs > env > `.env` > `credsim.toml` > field defaults. Never read `os.environ`/`os.getenv` or a
  config file anywhere else (ruff `TID251` fails CI); secrets are `SecretStr`, from env or `.env` only.
- **A setting with only two possible values is a `bool`** named for what `true` means, `<field>_is_<value>`
  (env `CREDSIM_<FIELD>_IS_<VALUE>`), so only `true`/`false` reaches the config and code never compares
  strings: `headless_is_on`, not `headless=yes|no`. Use whichever verb reads true: `is_`, `has_`, `uses_`,
  `allows_`, `requires_`, `skips_`, `sends_`/`logs_`, `causes_` (`cache_uses_redis`, `ci_skips_slow_tests`).
  Make `false` the safe default where you can; never a negative name (`disable_`, `no_`). Even the analyst choice is switches:
  `analyst_is_keyword` and `model_is_fake` (Sean's call, 2026-12-14); `Settings.analyst_kind` is only a label.
- **uv** owns Python, the env, `uv.lock`, dependency groups and running things. **hatchling** is the build
  backend. **hatch** only bumps the version in `src/credsim/__about__.py`; define no hatch environments.
- **Everything lives in `pyproject.toml`**: no `setup.py`, `setup.cfg`, `requirements.txt` or `pytest.ini`.
- **Src layout, one installed package.** All code is under `src/credsim/` and is installed editable into
  `.venv` by `uv sync`. Every import is absolute and names the installed package
  (`from credsim.domain.models import Facility`). No relative imports (ruff `TID252`), no `sys.path`
  edits, no running modules by file path. The architecture feature checks both.
- **Tests live next to the code they test.** For a package `src/credsim/<pkg>/` (nested ones count,
  such as `adapters/news/`):
  - plain pytest: `<pkg>/tests/test_*.py`
  - pytest-bdd: `<pkg>/tests/bdd/test_*.py`, with `<pkg>/tests/bdd/features/*.feature` and
    `<pkg>/tests/bdd/steps/*_steps.py` beside them (a test module binds its features with
    `scenarios("features/<name>.feature")`, relative to itself, and star-imports the step modules it uses)
  - every `tests/`, `bdd/` and `steps/` folder is a package (`__init__.py`), so test modules have full
    names such as `credsim.domain.tests.bdd.test_rules`
  - shared support that no one package owns (fakes, builders, `common_steps`, paths, and features that span
    packages: architecture, settings, run, cli) lives in `src/credsim/tests/`. A package's steps may be
    imported by tests of packages that depend on it (the analyst tests reuse the generator's steps).
  - pytest finds all of it from `testpaths = ["src"]`; add a test file and it runs, with no registration.
  - Tests are left out of the wheel and the sdist (hatch `exclude`), and the layering scans skip them.
  - Feature files never call a live model.
- **Ruff and ty check first-party code only** (`src/`). Third-party code is resolved from `.venv`, never
  checked.

## Architecture rules (these are the point of the project)

1. **Protocols live in `src/credsim/ports.py`. Nowhere else.** `src/credsim/domain/` holds the shared
   models (`models.py`), exposure math, the event taxonomy (`taxonomy.py`) and the rulebook (`rules/`, one
   module per family). It's pure Python with no I/O and imports nothing else from `credsim`. Adapters in
   `src/credsim/adapters/` implement the Protocols (§5).
2. **Only the composition root picks adapters.** `src/credsim/app.py`, driven by `Settings`, is the one
   place that imports from `src/credsim/adapters/`. Graph nodes, the CLI, the dashboard and the evals
   depend on `ports.py` and `domain/` only; the CLI and the dashboard (`src/credsim/ui/`) get their
   results by calling `app.py` (`run`, `simulate`, `assess_story`, `book_view`). Only `ui/` imports
   Streamlit, and `ui/dashboard.py` only draws: shape its tables in `ui/tables.py` and test them there. No DI framework: constructor injection and plain functions.
3. **Every Protocol has an in-memory fake in `src/credsim/tests/fakes.py`, and every adapter ships with a
   test** in its own `tests/` folder. The whole pipeline must run in unit tests with no network and no API
   key. For the LLM use `FakeLlmClient` (scripted with real `LlmResponse` objects); only the LangChain
   adapter's own test needs a fake chat model. For logs use `structlog.testing.capture_logs`.
4. **Nothing outside `src/credsim/agents/` imports LangGraph.** `LangGraphAnalyst`
   (`adapters/analysts/langgraph_analyst.py`) calls `agents.analyst_graph.build_analyst_graph(deps)` and
   keeps the result behind `CreditAnalyst`; it does not import `langgraph` itself. Graph nodes live in
   `agents/nodes/`, one module each; the LLM extractor (`LlmEventExtractor`) is in `agents/nodes/extract.py`. The CLI, dashboard and evals only see
   `CreditAnalyst`. (LangChain and the Anthropic SDK are imported only in `adapters/llm/` and `app.py`.)
5. **Deterministic parts stay plain Python:** portfolio and exposure math, the news generator, the rules
   engine (`RuleBook`), entity graph expansion, aggregation arithmetic, validation, the eval harness. No
   LLM calls and no LangGraph in them.
6. **Ground truth stays independent of the thing being graded** (§4.5, §9.3a).
   - Analyst code (`agents/`, `adapters/analysts/`, and the fake model in `adapters/llm/fake_model.py`) never reads `GroundTruth`, `LabeledNewsSource` or the
     generator's `CreditEvent`s. It sees `NewsItem` text plus book data from tools, nothing else.
   - The generator and ground-truth code never import `agents/`, an analyst, or a chat model.
   - Never change a rule, a status weight or a seed attribute to make an end-to-end eval pass. Rules are
     judged by their table-driven tests, their `domain/tests/bdd/features/rules/` scenarios and the hand-labelled rules set
     (`evals/datasets/rules_handlabelled_v1.yaml`). If the analyst and ground truth
     disagree, report it; don't "fix" whichever side is easier.
   - Never write or edit the expected answers in the hand-labelled rules set. Draft a scenario if asked,
     mark it unreviewed, and leave the label to a person.
7. **The LLM sits behind the `LlmClient` Protocol** (`ports.py`: `complete(LlmRequest) -> LlmResponse`).
   Analysts take an `LlmClient` in their constructor and never build one. The request and response types
   are the frozen dataclasses in `src/credsim/contracts/` (the Anthropic Messages shape, with fixtures), so
   tests and replay hand over real-looking objects with no connection. One adapter,
   `adapters/llm/langchain_client.py`, wraps a LangChain `BaseChatModel`; `app.py` builds it. The same goes
   for anything else that does I/O: inject it, so replay and tests can replace it. All live request and
   response contracts live in `src/credsim/contracts/` (read its README first).
8. **Simulated news stays labelled** (§4.6): `is_simulated=True`, `source="SimWire"`, `[SIMULATED]` on
   every displayed or exported headline, and no real individuals named in generated text.

Import checks (each must print nothing):

These skip every `tests/` folder (`-g '!**/tests/**'`): test code may import across layers. The
architecture feature (`src/credsim/tests/bdd/features/architecture.feature`) is the full, enforced version.

```bash
rg -l -g '!**/tests/**' '^\s*(from|import)\s+langgraph' src/credsim | rg -v '^src/credsim/agents/'
rg -l -g '!**/tests/**' 'credsim\.adapters' src/credsim | rg -v '^src/credsim/(app\.py|adapters/)'
rg -l -g '!**/tests/**' '^\s*(from|import)\s+streamlit' src/credsim | rg -v '^src/credsim/ui/'
rg -l -g '!**/tests/**' 'GroundTruth|LabeledNewsSource|ground_truth' src/credsim/agents src/credsim/adapters/analysts src/credsim/adapters/llm
rg -lP -g '!**/tests/**' '^\s*(from|import)\s+credsim\.(?!domain\b)' src/credsim/domain   # domain imports only domain
```

## Errors and logging (§10)

- Raise a `CredsimError` subclass from `src/credsim/observability/errors.py` with a stable `code`, `category`,
  `retryable`, `remediation` and `context`. Add a new code to the taxonomy rather than raising a bare
  exception.
- Log once, where the error is handled. Lower layers raise with context attached; they don't log and re-raise.
- Bind context with `structlog.contextvars` at the boundary where it becomes known (§10.2); don't pass
  `run_id` or `item_id` around by hand.
- Never log secrets or raw prompt bodies above DEBUG.
- Every ERROR line must carry `error.code`, `trace_id` and a working `replay_cmd`. If you add a failure
  path, add a test with `capture_logs` that checks those keys.

## Record, replay and evals without an API key (§9.5, §11.3)

The demo recording `runs/demo/demo-seed42/` ships in the repo (`JsonlRunArchive` format; every
other run under `runs/` is git-ignored). Strict replay serves every LLM and tool call from the recording,
so it needs no `ANTHROPIC_API_KEY` and makes zero model calls:

```bash
env -u ANTHROPIC_API_KEY uv run credsim eval --dataset analyst_golden_v1 --from-run demo-seed42
env -u ANTHROPIC_API_KEY uv run credsim replay <run_id> --strict
uv run credsim replay <run_id> --item <item_id> --show-diff   # text diff of a changed call input
uv run credsim diff <run_id> <replay_run_id>          # what changed, case by case
uv run credsim runs list                              # other run ids
```

Eval datasets are versioned files in `evals/datasets/` (`analyst_golden_v1.jsonl`,
`extraction_tricky_v1.yaml`, `rules_handlabelled_v1.yaml`, `chat_golden_v1.yaml`), named by file stem.
A new version is a new file, never an edit.

Unsetting the key proves the point: a strict replay that tries a live call fails instead of spending money.

- Recordings are looked up by position (`run_id`, `item_id`, node, obligor, call index), and the input
  fingerprints are compared after that.
  - `REPLAY_MISS`: no recording at that position. The graph took a different path (new or dropped call,
    different candidates).
  - `REPLAY_INPUT_CHANGED`: a recording exists but its input differs. The error names the parts that
    changed (prompt version, system prompt, messages, tool schemas, model and params); `--show-diff`
    prints the text. You changed a prompt, a schema, tool output or code upstream of an LLM call.
  - If the change is intended, bump `prompt_version` and re-record with
    `credsim eval --dataset analyst_golden_v1 --record --run-id demo-seed42` (that needs a live key and
    costs money, so ask the developer first). If not, you found the regression.
- Never run `--live`, `--record`, `credsim eval` without `--from-run`, or `--paraphrase` without being
  asked: they call the paid API.
- Rule cards: `uv run credsim rules cards` regenerates `docs/rule_cards.md` from the rule registry and
  `src/credsim/domain/tests/bdd/features/rules/*.feature`. Run it after changing a rule or its scenarios; CI will fail on a stale file.
- Span-based eval checks (`HasMatchingSpan`) need the Logfire SDK configured, but not a Logfire account.
  Locally, configure it so nothing is sent (`send_to_logfire=False`); `NoopTelemetry` skips those checks.

## Traces: the Logfire MCP server

`.mcp.json` registers Logfire's remote MCP server as `logfire`. Use it when a question is about what a
run actually did: the span tree for a `trace_id` from an error line, slow nodes, token cost, how often a
node retried, or whether LangGraph spans show up at all. Typical calls:

- `query_schema_reference` first, to see the table and column names, then `query_run` with SQL, for example
  all spans of one trace ordered by start time, filtered on `trace_id = '<id>'`.
- `query_find_exceptions_in_file` to find exceptions raised from one source file.
- `project_logfire_ui_link` to hand the developer a link to the trace.

Use only the query and project tools. Don't create or change dashboards, alerts, channels or managed
variables unless the developer asks. Logfire only has data for runs that were sent to it; for replays,
tests and local runs with `send_to_logfire=False`, read `logs/credsim.jsonl` and the run archive instead.
If the server isn't connected, carry on without it.

## Skills in `.claude/skills/`

- `add-adapter`: a new implementation of a Protocol, or a new Protocol, end to end.
- `add-event-type`: a news event type in every place it must appear, plus the completeness checks.
- `debug-from-log`: from a structlog error line to the failing node, via strict replay and diff.

## Style

Python 3.12, Pydantic v2 models, `typing.Protocol` (add `@runtime_checkable` only where code uses
`isinstance`), full type hints (ty, every rule an error; annotate public functions and tests yourself, ty does not require it), ruff for lint and format. Keep functions small and pure
where the domain allows. Config values such as status weights and thresholds live in `credsim.toml`, read through `Settings`, not code.
