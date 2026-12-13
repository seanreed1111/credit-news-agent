# Deployment plan: a free public demo of the dashboard

How to package credsim and put the Streamlit dashboard on a free host, so anyone with the link can try
it without installing anything, and people Sean gives an access code to can see the real LLM analyst
without being able to run up his Anthropic bill. This is a plan: nothing here has been deployed yet. The
access-code gate it relies on is already on `main`. [Section 6](#6-execution-steps) is written so the next session can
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

**Deploy the dashboard to Streamlit Community Cloud from `main`. Everyone gets the fake LLM analyst by
default; the real one is offered only to a browser session that types the access code, and only for a
few news items per session, paid for by a separate demo key with a low monthly spend limit.**
Community Cloud is the only host in the comparison that is free with no card, builds straight from
`uv.lock`, sleeps only after 12 hours without visitors (not 15 minutes), and has more memory than this
app needs. A visitor without the code sees the whole loop on the fake model (the real LangGraph flow
with a rule-based model) and the keyword baseline, and nothing they do costs money. An employer Sean
gives the code to can switch to Claude and see real calls, up to the per-session cap. Packaging needs no
Dockerfile: Community Cloud runs `uv sync` against the lock file and starts
`src/credsim/ui/dashboard.py`, the same script `credsim ui` starts locally. Hosting costs **$0**; the
demo key costs at most its monthly limit (for example $10). The key is optional: leave it out and the
page is fake-only. The catches: the app sleeps after 12 idle hours (a visitor clicks once to wake it),
it is hosted in the US only, disk is not persistent, and the URL is a `*.streamlit.app` subdomain.

## 2. What gets deployed

```mermaid
flowchart LR
    accTitle: The deployed demo
    accDescr: Visitors open a streamlit.app URL. Streamlit Community Cloud runs one container built from the GitHub repository's main branch with uv sync. The container runs the Streamlit server and the credsim package in one process, reads the seed book from the checkout, and writes runs and logs to temporary disk. The Secrets box holds the access code and, optionally, a demo-only Anthropic key; they reach credsim as environment variables. Only a browser session that entered the access code can call the Anthropic API, and only up to its per-session cap.

    visitor(["Visitor's browser<br/>https://credsim-demo.streamlit.app"])
    gh[("GitHub<br/>seanreed1111/credit-risk-simulator<br/>branch main")]
    subgraph scc["Streamlit Community Cloud (free)"]
        build["Build: uv sync from uv.lock<br/>Python 3.12"]
        subgraph proc["One process: streamlit run src/credsim/ui/dashboard.py"]
            st["Streamlit 1.68.0 server"]
            gate{"Access code entered<br/>in this session?"}
            free["keyword baseline<br/>fake LLM analyst"]
            real["LLM analyst (Claude)<br/>at most N items per session"]
        end
        seed[("seed/*.yaml<br/>from the checkout")]
        tmp[("/tmp/credsim<br/>runs and logs, wiped on restart")]
        secrets["Secrets (TOML)<br/>CREDSIM_DEMO_ACCESS_CODE<br/>ANTHROPIC_API_KEY (demo key, optional)"]
    end
    api(["Anthropic API<br/>demo workspace, monthly spend limit"])

    visitor -- "HTTPS + websocket" --> st
    gh -- "push to main redeploys" --> build
    build --> proc
    st --> gate
    gate -- "no (default)" --> free
    gate -- "yes" --> real
    free --> seed
    real --> seed
    free --> tmp
    real --> api
    secrets -. "root keys become env vars,<br/>read by Settings()" .-> proc
```

Nothing new runs in the cloud: it is the same one-process design as the local demo
([`docs/running-locally.md`](running-locally.md), section 1). The dashboard reads every setting through
`Settings()` ([`src/credsim/ui/dashboard.py::95`](../src/credsim/ui/dashboard.py#L95)), the
pydantic-settings class in [`src/credsim/settings.py::27`](../src/credsim/settings.py#L27) that reads
the environment with the `CREDSIM_` prefix; it never reads `st.secrets` itself. Community Cloud gets the
values into the environment: in Streamlit 1.68.0, `web/bootstrap.py` parses the Secrets box when the
server starts, before any script runs, and `runtime/secrets.py` (`_maybe_set_environment_variable`)
copies every root-level key whose value is a TOML string, integer or float into `os.environ`. TOML
booleans, and keys inside a `[section]`, are not copied. The Streamlit docs say the same: "the
root-level secrets are also accessible as environment variables" ([section 9](#9-sources)).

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
| Entrypoint | `src/credsim/ui/dashboard.py` | The same file `credsim ui` runs ([`src/credsim/ui/launch.py::14`](../src/credsim/ui/launch.py#L14)), so local and hosted behave the same |
| Lock file | `uv.lock` (root) | CI already runs `uv sync --locked`, so a stale lock fails CI before it reaches the host |
| Python | 3.12, chosen in the deploy dialog | `requires-python = ">=3.12"`; 3.12 is also Community Cloud's default |
| Seed book | `seed/*.yaml`, read relative to the working folder | Community Cloud runs apps from the repository root (step 6 checks it), so the default `book_dir = "seed"` ([`src/credsim/settings.py::50`](../src/credsim/settings.py#L50)) works. The wheel leaves `seed/` out on purpose ([`pyproject.toml`](../pyproject.toml), `[tool.hatch.build.targets.sdist]`), which is fine because every host here deploys a checkout, not a wheel |
| Streamlit config | new `.streamlit/config.toml` (step 3 in section 6) | `credsim ui` passes its options as flags ([`src/credsim/ui/launch.py::17`](../src/credsim/ui/launch.py#L17)); on Community Cloud nobody passes flags, so the same options go in the config file |

Making the wheel self-contained (seed data as package data read with `importlib.resources`) would only
matter for a `pip install credsim` user, and no host here needs it. Leave it for later.

## 5. The API key on a public page

A public URL plus a server-side key means anyone can spend Anthropic credit, one paid call per news
item, as often as they like. Sean wants employers to see the real analyst, so "no key on the server" is
too little. The question is how to let the right people use the key and cap the damage if the wrong
people do.

| Option | How | Verdict |
|---|---|---|
| **A. Access code, per-session cap, separate demo key** | The fake analyst is the default. The real one is offered only after a visitor types the access code; that session may then send at most `demo_real_item_limit` items. The key comes from its own Console workspace with a low monthly spend limit | **Recommended, and built.** Strangers can't spend anything; a leaked code can spend only up to the workspace limit, and changing the code or revoking the key ends it |
| B. No key on the server | Leave `ANTHROPIC_API_KEY` out of the Secrets | Safe, and the gate already behaves this way with no key: fake and keyword only. Use it until the demo key exists, or whenever the code may have leaked |
| C. Visitor brings their own key | A password field where visitors paste their own key, kept only in their session | Sound, but few employers will paste a secret into someone else's app. Not built |
| D. Server key, no gate | A capped key behind a public URL | Not sound: strangers use up the cap, and real users then get errors |

**How the gate works** ([`src/credsim/ui/access.py`](../src/credsim/ui/access.py)):

- **Who is gated.** Everyone except the owner's own `credsim ui` on a loopback address.
  [`src/credsim/ui/launch.py::17`](../src/credsim/ui/launch.py#L17) adds `-- --trusted-local` to the
  Streamlit command only for `localhost`, `127.0.0.1` or `::1`
  ([`src/credsim/ui/access.py::27`](../src/credsim/ui/access.py#L27)). Community Cloud runs the script
  itself and a container listens on `0.0.0.0`, so both are gated. It fails closed: anything unexpected
  counts as a stranger.
- **The code.** `demo_access_code` is a `SecretStr`
  ([`src/credsim/settings.py::86`](../src/credsim/settings.py#L86)), set only in the environment, `.env`
  or the host's Secrets. `credsim` refuses it as a command-line flag. Under 12 characters, or not set,
  and the gate stays shut even with a key
  ([`src/credsim/ui/access.py::37`](../src/credsim/ui/access.py#L37)).
- **The check.** Both values are hashed with SHA-256 and compared with `hmac.compare_digest`, so the
  time taken doesn't depend on how much of the code was right
  ([`src/credsim/ui/access.py::44`](../src/credsim/ui/access.py#L44)). The box is emptied on every try,
  the code is never shown, logged or kept in session state, and five wrong tries lock that session.
- **The cap.** An unlocked session may send at most `demo_real_item_limit` news items (default 10,
  0 to 200) to the model ([`src/credsim/settings.py::90`](../src/credsim/settings.py#L90),
  [`src/credsim/ui/access.py::56`](../src/credsim/ui/access.py#L56)). A run that would go over is
  refused before anything is called, with a message saying how many are left and that the fake model is
  free ([`src/credsim/ui/dashboard.py::195`](../src/credsim/ui/dashboard.py#L195)). The sidebar shows
  what is left. A gated session cannot change the model name either.
- **The default.** `demo_default_analyst` (default `fake`) is what a gated visitor starts on
  ([`src/credsim/settings.py::96`](../src/credsim/settings.py#L96)).

**What the cap does not stop.** It is per browser session, so someone with the code can open a new tab
and get another ten items. That is why the key's own monthly spend limit is the real ceiling, and why
the code should go only to people Sean sends it to. Change the code in the Secrets box to cut everyone
off; revoke the key in the Console to stop all spending at once.

**The demo key (Sean's steps, in the Anthropic Console).** Create a workspace just for this demo (for
example `credsim-demo`), set its monthly spend limit low (for example $10) and its rate limits low, and
create one API key in that workspace. Put it only in the app's Secrets box, never in the repo, `.env`
in a shared folder, a chat or a screenshot. A leak then costs at most the limit and can be revoked
without touching any other key. Spend and rate limits are under the workspace's settings in the
Console ([section 9](#9-sources)).

## 6. Execution steps

Each step says who does it. Sean does everything that needs his accounts.

### Step 1: check the starting point (Claude)

- `git pull` on `main` and confirm CI is green.
- The dashboard offers `keyword`, `fake` and `langgraph` (the `AnalystKind` literal at
  [`src/credsim/settings.py::20`](../src/credsim/settings.py#L20)); the gate treats `langgraph` as the
  paid one. If that list changes, update `REAL` in `src/credsim/ui/dashboard.py`.

### Step 2: the access-code gate (done)

Built and on `main`: the fake default, the access code, the per-session cap, the three settings in
`Settings`, and tests for each (`src/credsim/ui/tests/test_access.py`, the gate tests in
`src/credsim/ui/tests/test_dashboard.py`). See [section 5](#5-the-api-key-on-a-public-page).

### Step 3: hosting hardening (Claude, one commit, test first)

- Serialize runs in the dashboard with one process-wide `threading.Lock` around `app.simulate` and
  `app.assess_story`. `logging_to` calls `structlog.configure` globally
  ([`src/credsim/observability/logging.py::26`](../src/credsim/observability/logging.py#L26)), so two
  visitors running at once would swap each other's log setup. Keyword and fake runs take well under a
  second, so the lock costs nothing visible. Configuring structlog once per process is the cleaner fix
  and can come later.
- In a gated session, leave out the "saved to <path>" caption
  ([`src/credsim/ui/dashboard.py::300`](../src/credsim/ui/dashboard.py#L300)), which shows server paths.
- Add `.streamlit/config.toml` at the repository root (Community Cloud reads it from there):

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
      - name: Start the dashboard the way a host does and check its health endpoint
        run: |
          uv run streamlit run src/credsim/ui/dashboard.py --server.headless true --server.port 8501 &
          for _ in $(seq 1 30); do
            if curl -fsS http://localhost:8501/_stcore/health; then exit 0; fi
            sleep 2
          done
          exit 1
```

It inherits the workflow's `permissions: contents: read`, has no secrets, uses the same pinned actions
as the other jobs, and stays zizmor-clean. Run `zizmor` locally (1.33.1) before pushing.

Then commit steps 3 and 4 together, push to `main`, and wait for CI to pass.

### Step 5: Sean creates the demo key and the app (Sean, about ten minutes)

1. **Anthropic Console** (skip for a fake-only page): create a workspace for the demo, set a low monthly
   spend limit (for example $10) and low rate limits, and create one API key in it. Copy it straight
   into step 4 below; don't save it anywhere else.
2. Pick an access code: 12 characters or more, random, used nowhere else (a password manager's
   generator is fine). This is what you send to an employer.
3. Go to `share.streamlit.io`, sign in with GitHub and allow Streamlit's GitHub app. A public repo needs
   only the default scopes. **Create app**, then deploy from GitHub: repository
   `seanreed1111/credit-risk-simulator`, branch `main`, file path `src/credsim/ui/dashboard.py`, App URL
   for example `credsim-demo`.
4. **Advanced settings**: Python **3.12**. In **Secrets**, paste this at the top level (no `[section]`
   header), with every value in quotes:

   ```toml
   # The demo key from step 1. Leave this line out for a fake-only page.
   ANTHROPIC_API_KEY = "sk-ant-..."
   # The code from step 2. Without it, nobody can reach the real analyst.
   CREDSIM_DEMO_ACCESS_CODE = "<12 or more random characters>"
   # Most news items one unlocked browser session may send to Claude.
   CREDSIM_DEMO_REAL_ITEM_LIMIT = "10"
   # What a visitor starts on: "fake" or "keyword".
   CREDSIM_DEMO_DEFAULT_ANALYST = "fake"
   # Throwaway disk.
   CREDSIM_RUNS_DIR = "/tmp/credsim/runs"
   CREDSIM_LOG_FILE = "/tmp/credsim/logs/credsim.jsonl"
   ```

   Strings, integers and floats all become environment variables; booleans do not. Quoting everything
   keeps it simple.
5. **Deploy**, then send Claude the URL (not the code or the key).

To change the code or the cap later, edit the Secrets box under **Manage app → Settings → Secrets**,
save, and reboot the app so every setting is read fresh.

### Step 6: verify the live page (Claude, then Sean)

- `GET https://<name>.streamlit.app/` loads, and the build log shows `uv-sync` with `uv.lock`.
- Portfolio tab lists the six borrowers. If it says the book is missing, the working folder is not the
  repository root: add `CREDSIM_BOOK_DIR` with the absolute path the build log shows, plus `/seed`.
- Simulated run with seed 42 on the keyword baseline matches
  `uv run credsim run --analyst keyword --n 6 --seed 42` locally.
- The sidebar starts on the fake model and offers no real LLM until the code is entered; a wrong code is
  refused. (Claude checks this without the code.)
- Sean enters the code, runs a few items with Claude, and sees the remaining count drop and the run
  refused past the cap.
- Add a "Live demo" link to the README's Dashboard section and push.

### Step 7: later, only if wanted

- Configure structlog once per process and drop the lock from step 3.
- A cap across all sessions (for example per day), kept somewhere that survives a restart. Today the
  Console's monthly limit plays that part.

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
plus the new `ui-smoke`. The gate itself is covered by the `tests` job. Branch protection on `main` (an open item already) would make "CI green before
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
Set `CREDSIM_DEMO_ACCESS_CODE` and, if wanted, `ANTHROPIC_API_KEY` as Render environment variables
(marked secret), never in the Dockerfile. The container listens on `0.0.0.0`, so the dashboard is gated
exactly as on Community Cloud.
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
- Streamlit 1.68.0 source, read from the installed package: `streamlit/web/bootstrap.py` (secrets parsed
  at server start) and `streamlit/runtime/secrets.py` (`_maybe_set_environment_variable`: str, int and
  float only)

Versions referenced: Python 3.12, uv 0.13.15 (CI), Streamlit 1.68.0, LangGraph 1.3.3,
langchain-anthropic 1.9.1, langchain-core 1.9.4, pydantic 2.14.4, pydantic-settings 2.16.4, structlog
26.1.0, zizmor 1.33.1, actions/checkout v7.0.1, astral-sh/setup-uv v10.4.2.

## 10. Dos and don'ts

✅ Keep the fake LLM analyst as the public default, and the real one behind the access code.

✅ Use a demo-only key from its own Console workspace, with a low monthly spend limit and low rate
limits; that limit is the real ceiling on cost.

✅ Keep the key and the access code only in the host's Secrets box (and `.env` locally); send the code
only to people you choose.

✅ Make the code 12 characters or more and random; change it in Secrets when you want everyone cut off,
and revoke the key in the Console to stop spending at once.

✅ Put secrets at the top level of the Secrets box and quote every value, so Streamlit turns them into
environment variables for `Settings()`.

✅ Deploy from `main` with the host's own auto-deploy, and let CI (including `ui-smoke`) gate `main`.

✅ Keep `uv.lock` the single source of dependencies; CI's `uv sync --locked` catches a stale lock.

✅ Point `runs/` and `logs/` at `/tmp` on a host, and treat them as throwaway.

✅ Pin images and actions by digest or SHA, with the version in a comment, as the existing workflow does.

✅ Re-check each host's free terms on its own page before deploying; they move.

❌ Don't put a key behind a public URL without the access code: strangers would use up the cap.

❌ Don't reuse a personal or work key for the demo, or a code you use anywhere else.

❌ Don't commit the key or the code, pass them as flags, or put them in a screenshot or a chat.

❌ Don't read secrets with `st.secrets` in the dashboard; `Settings()` is the one source of config.

❌ Don't treat the per-session cap as a budget: a new tab is a new session.

❌ Don't add a `requirements.txt` next to `uv.lock`: two dependency lists drift, and the host may pick the
wrong one.

❌ Don't add a deploy workflow with a host token when the host deploys from `main` on its own.

❌ Don't use `pull_request_target` or give a workflow more than `contents: read`.

❌ Don't rely on anything written to the host's disk surviving a restart.

❌ Don't run the container as root, or copy `.env`, `.git` or `.venv` into an image.
