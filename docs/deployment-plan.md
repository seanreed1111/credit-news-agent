# Deployment plan: a free public demo of the dashboard

How to package credsim and put the Streamlit dashboard on a free host, so anyone with the link can try
it without installing anything and without spending money on Sean's Anthropic account. This is a plan:
nothing here has been deployed yet. [Section 6](#6-execution-steps) is written so the next session can
carry it out step by step.

Host facts were checked on each host's own pages on **2026-12-13**. Free tiers change often, so check the
links in [section 9](#9-sources) again before you deploy.

## Contents

1. [Recommendation in one paragraph](#1-recommendation-in-one-paragraph)
2. [What gets deployed](#2-what-gets-deployed)
3. [Choosing the host](#3-choosing-the-host)
4. [Packaging](#4-packaging)
5. [The API key on a public page](#5-the-api-key-on-a-public-page)
6. [Execution steps](#6-execution-steps)
7. [Storage, logs and CI](#7-storage-logs-and-ci)
8. [Fallback: Docker on Render](#8-fallback-docker-on-render)
9. [Sources](#9-sources)
10. [Dos and don'ts](#10-dos-and-donts)

## 1. Recommendation in one paragraph

**Deploy the dashboard to Streamlit Community Cloud from `main`, with no Anthropic key on the server.**
It is the only host in the comparison that is free with no card, builds straight from `uv.lock`, sleeps
only after 12 hours without visitors (not 15 minutes), and has more memory than this app needs. The
public page offers the fake LLM analyst (the real LangGraph flow with a rule-based model, no key) and the
keyword baseline, so
a visitor can see the whole loop and nobody can spend money. Packaging needs no Dockerfile: Community
Cloud runs `uv sync` against the lock file and starts `src/credsim/ui/dashboard.py`, the same script
`credsim ui` starts locally. Cost is **$0**. The catches: the app sleeps after 12 idle hours (a visitor
clicks once to wake it), it is hosted in the US only, disk is not persistent, and the URL is a
`*.streamlit.app` subdomain.

## 2. What gets deployed

```mermaid
flowchart LR
    accTitle: The deployed demo
    accDescr: Visitors open a streamlit.app URL. Streamlit Community Cloud runs one container built from the GitHub repository's main branch with uv sync. The container runs the Streamlit server and the credsim package in one process, reads the seed book from the checkout, and writes runs and logs to temporary disk. No Anthropic key is configured, so nothing calls the paid API.

    visitor(["Visitor's browser<br/>https://credsim-demo.streamlit.app"])
    gh[("GitHub<br/>seanreed1111/credit-risk-simulator<br/>branch main")]
    subgraph scc["Streamlit Community Cloud (free)"]
        build["Build: uv sync from uv.lock<br/>Python 3.12"]
        subgraph proc["One process: streamlit run src/credsim/ui/dashboard.py"]
            st["Streamlit 1.68.0 server"]
            core["credsim<br/>keyword baseline, fake LLM analyst"]
        end
        seed[("seed/*.yaml<br/>from the checkout")]
        tmp[("/tmp/credsim<br/>runs and logs, wiped on restart")]
        secrets["Secrets (TOML)<br/>CREDSIM_* settings only<br/>no ANTHROPIC_API_KEY"]
    end
    api(["Anthropic API"])

    visitor -- "HTTPS + websocket" --> st
    gh -- "push to main redeploys" --> build
    build --> proc
    st --> core
    core --> seed
    core --> tmp
    secrets -. "root keys become env vars" .-> core
    core -. "never called: no key on the server" .-x api
```

Nothing new runs in the cloud: it is the same one-process design as the local demo
([`docs/running-locally.md`](running-locally.md), section 1). The dashboard reads its settings through
`Settings()` ([`src/credsim/ui/dashboard.py::55`](../src/credsim/ui/dashboard.py#L55)), which reads the
environment ([`src/credsim/settings.py::32`](../src/credsim/settings.py#L32)). Community Cloud turns
each root-level string key in the app's Secrets box into an environment variable when the server starts
(Streamlit 1.68.0 parses secrets in `web/bootstrap.py` before any script runs), so every `CREDSIM_*`
setting can be set there with no code change.

## 3. Choosing the host

What this app needs, measured on 2026-12-13 with Streamlit 1.68.0, LangGraph 1.3.3 and
langchain-anthropic 1.9.1: the Streamlit server idles at about **115 MB** resident memory, and a
process with credsim, Streamlit, LangGraph and langchain-anthropic imported peaked at about **142 MB**
after a 50-item keyword run. Plan on 250 to 350 MB with a few visitors. The installed environment is
about 470 MB on disk. It needs a websocket (Streamlit), a writable temporary folder, and Python 3.12 or
newer.

| Host | Free with no card? | Sleep and wake | Memory | Builds from `uv.lock`? | Secrets | Fit |
|---|---|---|---|---|---|---|
| **Streamlit Community Cloud** | Yes | Sleeps after 12 h with no traffic; any visitor can wake it with one click | 690 MB to 2.7 GB, 0.078 to 2 cores (Streamlit's figures from Feb 2024) | Yes, native (`uv.lock` has top precedence) | TOML box, root keys become env vars | **Recommended** |
| Render (free web service) | Yes | Spins down after 15 min idle, about 1 min to wake | 512 MB, CPU not published | Through a Dockerfile | Env vars in the dashboard | Good fallback ([section 8](#8-fallback-docker-on-render)) |
| Hugging Face Spaces | Unclear | Not checked | 2 vCPU, 16 GB on CPU Basic | Through a Dockerfile | Space secrets | Not a safe $0 pick: since July 2026 users report Docker Spaces on free CPU Basic need PRO ($9/month), with no official notice |
| Koyeb (free instance) | No, card plus a $29 hold | Not stated | 512 MB, 0.1 vCPU | Through a Dockerfile | Env vars | Card needed, small CPU |
| Fly.io | No, card for the $5/month allowance | Not checked | A 256 MB Machine is $2.19/month | Through a Dockerfile | `fly secrets` | Card needed; crossing $5 bills the month |
| Google Cloud Run | No, billing account | Scales to zero, cold start | Configurable | Through a Dockerfile | Secret Manager | Card needed; free tier is a monthly allowance |
| Railway | No ongoing free tier | n/a | 0.5 GB | Native or Docker | Env vars | $5 one-time trial, then $1/month credit |

**Why Community Cloud wins here.** It is built for exactly this kind of app, it reads the lock file this
repo already keeps, it needs no new file to build, and of the no-card hosts it is the one where a
portfolio visitor is least likely to meet a cold start. Render is the only other host that is free with
no card, and it is the fallback if Community Cloud ever refuses the build.

## 4. Packaging

**Recommendation: no Dockerfile and no `requirements.txt` for the recommended path.** Community Cloud
looks for dependency files in the entrypoint's folder first, then the repository root, and uses the first
one it finds in this order: `uv.lock`, `Pipfile`, `environment.yml`, `requirements.txt`,
`pyproject.toml`. This repo has `uv.lock` at the root and nothing in `src/credsim/ui/`, so it runs
`uv sync` on the lock. Because `[tool.uv] package = true`, that installs credsim itself (editable) and
the default `dev` group, which pulls in `credsim[ui]` and so Streamlit 1.68.0. The dev tools (pytest,
ruff, ty) come along; they cost install time, not memory, so it is not worth a second lock or a
`requirements.txt` that would take precedence and drift from the lock.

What the build uses, and what to keep true:

| Item | Where | Note |
|---|---|---|
| Entrypoint | `src/credsim/ui/dashboard.py` | The same file `credsim ui` runs ([`src/credsim/ui/launch.py::16`](../src/credsim/ui/launch.py#L16)), so local and hosted behave the same |
| Lock file | `uv.lock` (root) | CI already runs `uv sync --locked`, so a stale lock fails CI before it reaches the host |
| Python | 3.12, chosen in the deploy dialog | `requires-python = ">=3.12"`; 3.12 is also Community Cloud's default |
| Seed book | `seed/*.yaml`, read relative to the working folder | Community Cloud runs apps from the repository root (step 6 checks it), so the default `book_dir = "seed"` ([`src/credsim/settings.py::50`](../src/credsim/settings.py#L50)) works. The wheel leaves `seed/` out on purpose ([`pyproject.toml`](../pyproject.toml), `[tool.hatch.build.targets.sdist]`), which is fine because every host here deploys a checkout, not a wheel |
| Streamlit config | new `.streamlit/config.toml` (step 3 in section 6) | `credsim ui` passes its options as flags ([`src/credsim/ui/launch.py::16`](../src/credsim/ui/launch.py#L16)); on Community Cloud nobody passes flags, so the same options go in the config file |

Making the wheel self-contained (seed data as package data read with `importlib.resources`) would only
matter for a `pip install credsim` user, and no host here needs it. Leave it for later.

## 5. The API key on a public page

A public URL plus a server-side key means anyone can spend Sean's Anthropic credit, one paid call per
news item, as many times as they like. Today the dashboard picks the LLM analyst by default whenever a
key is present ([`src/credsim/ui/dashboard.py::70`](../src/credsim/ui/dashboard.py#L70)).

| Option | How | Verdict |
|---|---|---|
| **A. No key on the server, public demo mode** | Never put `ANTHROPIC_API_KEY` in the host's secrets. A new `public_demo` setting hides the live LLM choice and offers the keyword baseline and the fake LLM analyst; if a key turns up anyway, the page refuses to start | **Recommended.** Nothing on the server can spend money, by construction |
| B. Visitor brings their own key | A password field in the sidebar; the key lives only in that visitor's session state and goes into `Settings` as a `SecretStr` | Sound, and a later add-on to A. It asks visitors to paste a secret into someone else's app, which few will do for a portfolio demo |
| C. Server key with a spend cap | Put a key from a dedicated Anthropic Console workspace with a monthly spend limit and rate limits | Caps the damage but still lets strangers burn the whole cap. Use only for a private, password-gated demo |

**Recommendation: A now.** If Sean later wants visitors to see the live model, add B on top of A. If he
wants to show the live model himself in an interview, run it locally with his key
([`docs/running-locally.md`](running-locally.md)). If a server key is ever used (C), make it a key in its
own Console workspace with a monthly spend limit and per-minute rate limits, set at
`platform.claude.com/spending/spend-limits` and `.../rate-limits`, so a leak is capped and can be
revoked without touching other keys.

The fake LLM analyst landed on `main` in commit 67ba9e0 (`--analyst fake`, `CREDSIM_ANALYST=fake`): the
real LangGraph flow with a rule-based model in place of Claude, free and deterministic, with every reason
labelled "[fake model]". It is the best thing to show a visitor, so the public page defaults to it.

## 6. Execution steps

Each step says who does it. Sean does everything that needs his accounts.

### Step 1: check the starting point (Claude)

- `git pull` on `main` and confirm CI is green.
- The dashboard offers `keyword`, `fake` and `langgraph` (the `AnalystKind` literal in
  [`src/credsim/settings.py`](../src/credsim/settings.py)); step 2 drops `langgraph` in public mode. If
  that list has changed, filter on "needs a key" rather than on names.

### Step 2: public demo mode (Claude, one commit, test first)

- Add `public_demo: bool = False` to `UiCommand` ([`src/credsim/settings.py::104`](../src/credsim/settings.py#L104)),
  so it reads `CREDSIM_UI_PUBLIC_DEMO`. It belongs with the dashboard's other settings, and
  pydantic-settings stays the only source of config.
- In the dashboard, read `UiCommand().public_demo`. When it is true:
  - offer only the analysts that need no key (keyword and fake), and hide the model box;
  - if `Settings().anthropic_api_key` is set, show an error and `st.stop()`: a public page with a key
    is a misconfiguration, not something to work around;
  - leave out the "saved to <path>" caption, which shows server paths.
- Serialize runs in the dashboard with one process-wide `threading.Lock` around `app.simulate` and
  `app.assess_story`. `logging_to` calls `structlog.configure` and `structlog.reset_defaults` globally
  ([`src/credsim/observability/logging.py::26`](../src/credsim/observability/logging.py#L26)), so two
  visitors running at once would swap each other's log setup. Keyword and fake runs take well under a
  second, so the lock costs nothing visible. Configuring structlog once per process is the cleaner fix
  and can come later.
- Tests (Streamlit `AppTest`, marker `ui`): with `CREDSIM_UI_PUBLIC_DEMO=true` the LLM choice is absent;
  with that and a key set, the page shows the error and runs nothing; a keyword run still scores.

### Step 3: Streamlit config for the hosted server (Claude)

Add `.streamlit/config.toml` at the repository root (Community Cloud reads it from there):

```toml
[browser]
gatherUsageStats = false

[client]
# Visitors see the error type, not a traceback. The terminal and the host's log still have it all.
showErrorDetails = "type"
```

`.streamlit/secrets.toml` is already in `.gitignore`; keep it that way.

### Step 4: a CI smoke job (Claude)

Add a `ui-smoke` job to [`.github/workflows/checks.yml`](../.github/workflows/checks.yml) that proves the
server boots from a clean `uv sync --locked`, the way the host will build it:

```yaml
  ui-smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Install uv
        uses: astral-sh/setup-uv@36300bab3f61b84e19f32b6bd26b7897f3c7e951 # v10.4.2
        with:
          version: "0.13.15"
          enable-cache: false
      - name: uv sync
        run: uv sync --locked
      - name: Start the dashboard in public demo mode and check its health endpoint
        env:
          CREDSIM_UI_PUBLIC_DEMO: "true"
        run: |
          uv run credsim ui --headless true --port 8501 &
          for _ in $(seq 1 30); do
            if curl -fsS http://localhost:8501/_stcore/health; then exit 0; fi
            sleep 2
          done
          exit 1
```

It inherits the workflow's `permissions: contents: read`, has no secrets, uses the same pinned actions
as the other jobs, and stays zizmor-clean. Run `zizmor` locally (1.33.1) before pushing.

Then commit steps 2 to 4 together, push to `main`, and wait for CI to pass.

### Step 5: Sean creates the app (Sean, about five minutes)

1. Go to `share.streamlit.io`, sign in with GitHub and allow Streamlit's GitHub app. A public repo needs
   only the default scopes.
2. **Create app**, then deploy from GitHub: repository `seanreed1111/credit-risk-simulator`, branch
   `main`, file path `src/credsim/ui/dashboard.py`, App URL for example `credsim-demo`.
3. **Advanced settings**: Python **3.12**. In **Secrets**, paste exactly this, as strings (Streamlit
   promotes only strings and numbers to environment variables, not TOML booleans):

   ```toml
   CREDSIM_UI_PUBLIC_DEMO = "true"
   CREDSIM_ANALYST = "fake"
   CREDSIM_RUNS_DIR = "/tmp/credsim/runs"
   CREDSIM_LOG_FILE = "/tmp/credsim/logs/credsim.jsonl"
   ```

   Do not add `ANTHROPIC_API_KEY`.
4. **Deploy**, then send Claude the URL.

### Step 6: verify the live page (Claude)

- `GET https://<name>.streamlit.app/` loads, and the build log shows `uv-sync` with `uv.lock`.
- Portfolio tab lists the six borrowers. If it says the book is missing, the working folder is not the
  repository root: add `CREDSIM_BOOK_DIR` with the absolute path the build log shows, plus `/seed`.
- Simulated run with seed 42 matches `uv run credsim run --analyst keyword --n 6 --seed 42` locally.
- Assess a story works with the keyword and fake analysts; the sidebar has no live LLM choice.
- Add a "Live demo" link to the README's Dashboard section and push.

### Step 7: later, only if wanted

- Bring-your-own-key (option B in section 5), on top of public demo mode.
- Configure structlog once per process and drop the lock from step 2.

## 7. Storage, logs and CI

**Storage.** Community Cloud's disk is not persistent: a reboot, redeploy or sleep wipes it. That
suits this app: `runs/` and `logs/` are per-run outputs, not state the dashboard reads back. Pointing
them at `/tmp/credsim` (step 5) makes that explicit and avoids writing into the checkout. Nothing to
back up.

**Logs.** credsim's JSON log goes to `/tmp/credsim/logs/credsim.jsonl`, which is wiped with the disk.
Streamlit's own output and any traceback show in the app's log panel (**Manage app**), which is what you
need to debug a failed deploy. Shipping credsim's logs somewhere lasting (Logfire) belongs to the later
versions of the spec, not to this demo.

**Deploys.** Community Cloud redeploys on every push to `main`, so there is no deploy workflow to write.
CI guards what reaches it: the existing `ruff`, `tests`, `architecture`, `git-secrets` and `zizmor` jobs
plus the new `ui-smoke`. Branch protection on `main` (an open item already) would make "CI green before
it goes live" a rule rather than a habit; recommended, not required.

**Why no GitHub Action deploys.** A deploy action would need a host token stored as a repository secret,
which is one more credential to guard and to keep zizmor-clean, for no gain over the host's own
auto-deploy. If the Render fallback is ever used, its auto-deploy from `main` works the same way.

## 8. Fallback: Docker on Render

Use this only if Community Cloud cannot build or run the app. Render's free web service is free with no
card, takes a Dockerfile, gives 512 MB (enough for the measured 250 to 350 MB), and spins down after 15
idle minutes with about a minute to wake. The Dockerfile below follows uv's Docker guidance: two stages,
dependencies cached in their own layer, bytecode compiled, a non-root user, and a health check.

```dockerfile
# syntax=docker/dockerfile:1
# Pin both images by digest before use: docker buildx imagetools inspect <image:tag>
FROM ghcr.io/astral-sh/uv:0.13.15 AS uv

FROM python:3.12-slim-trixie AS build
COPY --from=uv /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
# Dependencies first, so code changes don't reinstall them.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --extra ui --no-install-project
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra ui --no-editable

FROM python:3.12-slim-trixie
RUN useradd --create-home --uid 10001 credsim
WORKDIR /app
COPY --from=build /app/.venv /app/.venv
COPY seed ./seed
ENV PATH="/app/.venv/bin:$PATH" \
    CREDSIM_UI_ADDRESS=0.0.0.0 \
    CREDSIM_UI_PORT=8501 \
    CREDSIM_UI_HEADLESS=true \
    CREDSIM_UI_PUBLIC_DEMO=true \
    CREDSIM_RUNS_DIR=/tmp/credsim/runs \
    CREDSIM_LOG_FILE=/tmp/credsim/logs/credsim.jsonl
USER credsim
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"
CMD ["credsim", "ui"]
```

On Render: new Web Service from the repo, runtime Docker, instance type Free, health check path
`/_stcore/health`, and set `CREDSIM_UI_PORT` to the port Render assigns (its `PORT`, 10000 by default).
Add a `.dockerignore` (`.venv`, `.git`, `runs`, `logs`, `.env`) so local files never reach the image.
The same image runs on any other host in section 3 if a card is ever fine.

This Dockerfile has not been built yet (the image registry was out of reach when this plan was written).
Build it and run `docker run -p 8501:8501 credsim-demo` before relying on it.

## 9. Sources

Checked 2026-12-13 unless noted.

- Streamlit Community Cloud, app resources, limits and sleep after 12 hours:
  https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app
- Community Cloud dependency files and their order:
  https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies
- Community Cloud deploy dialog (Python version, default 3.12, App URL):
  https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- Community Cloud status and limitations (Debian 11, US hosting, GitHub scopes):
  https://docs.streamlit.io/deploy/streamlit-community-cloud/status
- Root-level secrets as environment variables:
  https://docs.streamlit.io/develop/concepts/connections/secrets-management
- Render free instances (spin-down, hours, ephemeral disk) and pricing (512 MB):
  https://render.com/docs/free and https://render.com/pricing
- Hugging Face pricing (CPU Basic, PRO $9/month): https://huggingface.co/pricing; user reports of the
  July 2026 change:
  https://discuss.huggingface.co/t/official-community-complaint-revert-free-cpu-basic-spaces-and-remove-anti-developer-sdk-restrictions/177703
- Koyeb free instance and card hold: https://www.koyeb.com/docs/faqs/pricing
- Cloud Run free allowance: https://cloud.google.com/run/pricing
- Fly.io and Railway free terms (side-by-side, checked 2026-12-02): https://flaviocopes.com/hosting-free-tiers/
- Anthropic workspace spend and rate limits:
  https://platform.claude.com/docs/en/manage-claude/workspaces

Versions referenced: Python 3.12, uv 0.13.15 (CI), Streamlit 1.68.0, LangGraph 1.3.3,
langchain-anthropic 1.9.1, langchain-core 1.9.4, pydantic 2.14.4, pydantic-settings 2.16.4, structlog
26.1.0, zizmor 1.33.1, actions/checkout v7.0.1, astral-sh/setup-uv v10.4.2.

## 10. Dos and don'ts

✅ Keep `ANTHROPIC_API_KEY` out of every public host's secrets; public demo mode refuses to start if one
is there.

✅ Deploy from `main` with the host's own auto-deploy, and let CI (including `ui-smoke`) gate `main`.

✅ Keep `uv.lock` the single source of dependencies; CI's `uv sync --locked` catches a stale lock.

✅ Write secret values as TOML strings (`"true"`, not `true`), so Streamlit turns them into environment
variables.

✅ Point `runs/` and `logs/` at `/tmp` on a host, and treat them as throwaway.

✅ Pin images and actions by digest or SHA, with the version in a comment, as the existing workflow does.

✅ Re-check each host's free terms on its own page before deploying; they move.

❌ Don't add a `requirements.txt` next to `uv.lock`: two dependency lists drift, and the host may pick the
wrong one.

❌ Don't put a server-side key behind a public URL, even with a spend cap; strangers can use up the cap.

❌ Don't add a deploy workflow with a host token when the host deploys from `main` on its own.

❌ Don't use `pull_request_target` or give a workflow more than `contents: read`.

❌ Don't rely on anything written to the host's disk surviving a restart.

❌ Don't run the container as root, or copy `.env`, `.git` or `.venv` into an image.
