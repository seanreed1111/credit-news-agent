"""Steps for ../features/run.feature and cli.feature."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any, cast

import pytest
from pytest_bdd import given, parsers, then, when

from credsim import app, cli
from credsim.adapters.news.simulated import SimulatedNewsSource
from credsim.adapters.news.tests.bdd.steps.generator_steps import truth_of
from credsim.domain.exposure import RiskParams
from credsim.domain.linking import find_candidates
from credsim.domain.models import NewsItem
from credsim.ports import PortfolioRepository
from credsim.settings import AnalystKind, Settings, analyst_switches
from credsim.tests.bdd.steps.settings_steps import SENTINEL_KEY, clean_environment
from credsim.tests.builders import item_text
from credsim.tests.fakes import FakeLlmClient, InMemoryAssessmentStore
from credsim.tests.paths import SEED_DIR

MARKS = "✓✗"
BORROWER_LINE = re.compile(
    rf"^\s+(?P<name>\S.*?)\s+analyst: (?P<analyst>\w+)\s+answer: (?P<answer>\w+)\s+(?P<mark>[{MARKS}])"
)
ACCURACY_LINE = re.compile(
    r"^Overall direction: (?P<od>\d+)/(?P<ot>\d+) correct · per borrower: (?P<bd>\d+)/(?P<bt>\d+) correct · (?P<tail>.*)$"
)


@dataclass
class Dirs:
    runs_dir: Path
    log_file: Path


@dataclass
class ModelSpec:
    n: int
    seed: int
    mode: str  # "right" or "neutral"
    failing_call: int | None = None


# --- locations and models ------------------------------------------------------------------------


@given("working directories for runs and logs", target_fixture="dirs")
def working_directories(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Dirs:
    clean_environment(monkeypatch, tmp_path)
    return Dirs(tmp_path / "runs", tmp_path / "logs" / "credsim.jsonl")


@given(
    "the book, runs and log locations point at temporary folders", target_fixture="dirs"
)
def locations_from_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Dirs:
    dirs = Dirs(tmp_path / "runs", tmp_path / "logs" / "credsim.jsonl")
    monkeypatch.setenv("CREDSIM_BOOK_DIR", str(SEED_DIR))
    monkeypatch.setenv("CREDSIM_RUNS_DIR", str(dirs.runs_dir))
    monkeypatch.setenv("CREDSIM_LOG_FILE", str(dirs.log_file))
    return dirs


@given(parsers.parse('the API key "{key}" is configured'), target_fixture="api_key")
def api_key_configured(key: str) -> str:
    assert key == SENTINEL_KEY
    return key


@pytest.fixture
def api_key() -> str | None:
    return None


def _script_for(
    spec: ModelSpec, portfolio: PortfolioRepository, params: RiskParams
) -> FakeLlmClient:
    """One scripted answer per item that has candidates, built from the answer key.

    The fake model is scripted from the key here, in the test. The analyst under test never sees it.
    """
    source = SimulatedNewsSource(portfolio, seed=spec.seed, params=params)
    script: list[Any] = []
    for item in source.fetch(spec.n):
        candidates = find_candidates(
            item_text(item), portfolio.counterparties(), portfolio.countries()
        )
        if not candidates:
            continue
        answers = {i.obligor_id: i.direction for i in truth_of(source, item).impacts}
        script.append(
            [
                {
                    "obligor_id": c.obligor_id,
                    "direction": (
                        answers.get(c.obligor_id, "neutral")
                        if spec.mode == "right"
                        else "neutral"
                    ),
                    "reason": "scripted",
                }
                for c in candidates
            ]
        )
    if spec.failing_call is not None:
        script[spec.failing_call - 1] = RuntimeError("boom")
    return FakeLlmClient(script)


@given(
    parsers.parse(
        "a model scripted with the right answers for the first {n:d} items of seed {seed:d}"
    ),
    target_fixture="model_spec",
)
def spec_right(n: int, seed: int) -> ModelSpec:
    return ModelSpec(n, seed, "right")


@given(
    parsers.parse(
        'a model that calls every borrower "neutral" for the first {n:d} items of seed {seed:d}'
    ),
    target_fixture="model_spec",
)
def spec_neutral(n: int, seed: int) -> ModelSpec:
    return ModelSpec(n, seed, "neutral")


@given(
    parsers.parse(
        "a model scripted with the right answers for the first {n:d} items of seed {seed:d}, except that call {k:d} raises an error"
    ),
    target_fixture="model_spec",
)
def spec_failing(n: int, seed: int, k: int) -> ModelSpec:
    return ModelSpec(n, seed, "right", failing_call=k)


# --- running -------------------------------------------------------------------------------------


@dataclass
class RunResult:
    summary: app.RunSummary
    output: str
    dirs: Dirs
    store: InMemoryAssessmentStore | None = None


def _settings(
    dirs: Dirs, analyst: AnalystKind, n: int, seed: int, key: str | None
) -> Settings:
    return Settings(
        n=n,
        seed=seed,
        **analyst_switches(analyst),
        book_dir=SEED_DIR,
        runs_dir=dirs.runs_dir,
        log_file=dirs.log_file,
        anthropic_api_key=key,
    )


def _run(
    dirs: Dirs,
    analyst: AnalystKind,
    n: int,
    seed: int,
    key: str | None,
    llm: FakeLlmClient | None,
    store: InMemoryAssessmentStore | None = None,
) -> RunResult:
    out = StringIO()
    summary = app.run(
        _settings(dirs, analyst, n, seed, key), llm=llm, store=store, out=out
    )
    return RunResult(summary, out.getvalue(), dirs, store)


@when(
    parsers.parse("I run the langgraph analyst with seed {seed:d} for {n:d} items"),
    target_fixture="result",
)
def run_langgraph(
    dirs: Dirs,
    model_spec: ModelSpec,
    portfolio: PortfolioRepository,
    params: RiskParams,
    api_key: str | None,
    seed: int,
    n: int,
) -> RunResult:
    llm = _script_for(model_spec, portfolio, params)
    return _run(dirs, "langgraph", n, seed, api_key or "sk-ant-unused", llm)


@when(
    parsers.parse("I run the keyword analyst with seed {seed:d} for {n:d} items"),
    target_fixture="result",
)
def run_keyword(dirs: Dirs, seed: int, n: int) -> RunResult:
    return _run(dirs, "keyword", n, seed, None, None)


@when(
    parsers.parse(
        "I run the keyword analyst with seed {seed:d} for {n:d} items into an in-memory store"
    ),
    target_fixture="result",
)
def run_keyword_in_memory(dirs: Dirs, seed: int, n: int) -> RunResult:
    return _run(dirs, "keyword", n, seed, None, None, store=InMemoryAssessmentStore())


@when("I run it again with a freshly scripted model", target_fixture="second_result")
def run_again(
    dirs: Dirs,
    result: RunResult,
    model_spec: ModelSpec,
    portfolio: PortfolioRepository,
    params: RiskParams,
) -> RunResult:
    again = Dirs(dirs.runs_dir.parent / "runs2", dirs.log_file.parent / "second.jsonl")
    llm = _script_for(model_spec, portfolio, params)
    return _run(again, "langgraph", model_spec.n, model_spec.seed, "sk-ant-unused", llm)


@then("the run finished")
def run_finished(result: RunResult) -> None:
    assert result.summary is not None


# --- printout (shared by run.feature and cli.feature) --------------------------------------------


@pytest.fixture
def printout(request: pytest.FixtureRequest) -> str:
    """What the run printed: from the in-process run loop, or from the command, whichever ran."""
    try:
        return cast(CliResult, request.getfixturevalue("cli_result")).out
    except pytest.FixtureLookupError:
        return cast(RunResult, request.getfixturevalue("result")).output


def _lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.strip()]


def _headline_lines(text: str) -> list[str]:
    return [
        line
        for line in _lines(text)
        if not line[0].isspace() and not line.startswith("Overall direction:")
    ]


def _borrower_lines(text: str) -> list[re.Match[str]]:
    found = [BORROWER_LINE.match(line) for line in _lines(text) if line[0].isspace()]
    return [m for m in found if m is not None and m["name"] != "overall"]


def _overall_lines(text: str) -> list[re.Match[str]]:
    found = [BORROWER_LINE.match(line) for line in _lines(text) if line[0].isspace()]
    return [m for m in found if m is not None and m["name"] == "overall"]


def _accuracy(text: str) -> re.Match[str]:
    matches = [ACCURACY_LINE.match(line) for line in _lines(text)]
    found = [m for m in matches if m is not None]
    assert len(found) == 1, f"expected one accuracy line in:\n{text}"
    return found[0]


@then(parsers.parse('{n:d} headlines are printed, each starting with "{prefix}"'))
def headlines_printed(printout: str, n: int, prefix: str) -> None:
    headlines = _headline_lines(printout)
    assert len(headlines) == n, printout
    assert all(h.startswith(prefix) for h in headlines)


@then("every borrower line shows the analyst's call, the answer and a mark")
def borrower_lines_shape(printout: str) -> None:
    indented = [line for line in _lines(printout) if line[0].isspace()]
    assert indented
    assert all(BORROWER_LINE.match(line) for line in indented), printout


@then("every item has an overall line")
def overall_lines(printout: str, result: RunResult) -> None:
    assert len(_overall_lines(printout)) == result.summary.items


@then(parsers.parse('the accuracy line reads "{counts}" for the overall direction'))
def accuracy_reads(printout: str, counts: str) -> None:
    m = _accuracy(printout)
    assert f"{m['od']}/{m['ot']} correct" == counts


@then("no line is marked wrong")
def none_wrong(printout: str) -> None:
    assert "✗" not in printout


@then(parsers.parse('the accuracy line ends with "{tail}"'))
def accuracy_tail(printout: str, tail: str) -> None:
    assert _accuracy(printout)["tail"].endswith(tail)


@then("the lines marked wrong are exactly the calls that differ from the answer")
def marks_match(printout: str) -> None:
    lines = [*_borrower_lines(printout), *_overall_lines(printout)]
    assert lines
    assert any(m["mark"] == "✗" for m in lines), (
        "the scripted model should be wrong somewhere"
    )
    for m in lines:
        assert (m["mark"] == "✓") == (m["analyst"] == m["answer"]), m.group(0)


@then("the counts on the accuracy line match the marks printed above it")
def counts_match(printout: str) -> None:
    acc = _accuracy(printout)
    overall = _overall_lines(printout)
    borrowers = _borrower_lines(printout)
    assert int(acc["ot"]) == len(overall)
    assert int(acc["od"]) == sum(m["mark"] == "✓" for m in overall)
    assert int(acc["bt"]) == len(borrowers)
    assert int(acc["bd"]) == sum(m["mark"] == "✓" for m in borrowers)


@then("every printed answer is one of positive, negative or neutral")
def answers_valid(printout: str) -> None:
    lines = [*_borrower_lines(printout), *_overall_lines(printout)]
    assert lines
    assert all(m["answer"] in {"positive", "negative", "neutral"} for m in lines)


@then("an accuracy line is printed")
def accuracy_printed(printout: str) -> None:
    _accuracy(printout)


@then("the two printouts are identical apart from the run id")
def printouts_identical(result: RunResult, second_result: RunResult) -> None:
    def normal(r: RunResult) -> str:
        return r.output.replace(r.summary.run_id, "<run>")

    assert normal(result) == normal(second_result)


# --- stored results ------------------------------------------------------------------------------


def _jsonl(result: RunResult) -> list[dict[str, Any]]:
    path = result.dirs.runs_dir / result.summary.run_id / "assessments.jsonl"
    return [
        cast(dict[str, Any], json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
    ]


@then(parsers.parse('the run wrote a file "assessments.jsonl" with {n:d} lines'))
def run_wrote_file(result: RunResult, n: int) -> None:
    assert len(_jsonl(result)) == n


@then("every line has an assessment and a truth")
def lines_have_both(result: RunResult) -> None:
    assert all(line["assessment"] and line["truth"] for line in _jsonl(result))


@then(parsers.parse("the store holds {n:d} assessments, each with its answer"))
def store_holds(result: RunResult, n: int) -> None:
    assert result.store is not None
    assert len(result.store.saved) == n
    assert all(truth is not None for _, truth in result.store.saved)


@then("no run directory was created")
def no_run_directory(dirs: Dirs) -> None:
    assert not dirs.runs_dir.exists() or not any(dirs.runs_dir.iterdir())


@then(parsers.parse("the other {n:d} items were assessed and stored"))
def others_stored(result: RunResult, n: int) -> None:
    assert len(_jsonl(result)) == n


# --- logs (read from the JSON log file the run wrote) --------------------------------------------


def _log(dirs: Dirs) -> list[dict[str, Any]]:
    text = dirs.log_file.read_text(encoding="utf-8")
    return [cast(dict[str, Any], json.loads(line)) for line in text.splitlines()]


def _events(dirs: Dirs, name: str) -> list[dict[str, Any]]:
    return [e for e in _log(dirs) if e["event"] == name]


@then(parsers.parse('the log has "{a}" once and "{b}" once'))
def log_once(dirs: Dirs, a: str, b: str) -> None:
    assert len(_events(dirs, a)) == 1
    assert len(_events(dirs, b)) == 1


@then(
    parsers.parse(
        'the log has "{event}" {n:d} times, each with the run id, the item id and the analyst'
    )
)
def log_item_events(dirs: Dirs, event: str, n: int) -> None:
    events = _events(dirs, event)
    assert len(events) == n
    for e in events:
        assert e.get("run_id") and e.get("item_id") and e.get("analyst")


@then(parsers.parse('"{event}" reports {items:d} items and {failed:d} failed'))
def finished_counts(dirs: Dirs, event: str, items: int, failed: int) -> None:
    (e,) = _events(dirs, event)
    assert (e["items"], e["failed"]) == (items, failed)


@then(
    parsers.parse('the log has an error "{event}" for {n:d} item, with the exception')
)
def log_error(dirs: Dirs, event: str, n: int) -> None:
    events = _events(dirs, event)
    assert len(events) == n
    assert all(e["level"] == "error" for e in events)
    assert all("exception" in e or "exc_info" in e for e in events)


@then('every line of the log file is a JSON object with an "event" and a "level"')
def log_is_json_lines(dirs: Dirs) -> None:
    lines = dirs.log_file.read_text(encoding="utf-8").splitlines()
    assert lines
    for line in lines:
        record = json.loads(line)
        assert isinstance(record, dict)
        assert "event" in record
        assert "level" in record


@then("the key appears in neither the printout nor the log file")
def key_hidden(result: RunResult, dirs: Dirs) -> None:
    assert SENTINEL_KEY not in result.output
    assert SENTINEL_KEY not in dirs.log_file.read_text(encoding="utf-8")


@then("the log file contains no system prompt and no news body")
def no_prompt_in_log(
    result: RunResult,
    dirs: Dirs,
    model_spec: ModelSpec,
    portfolio: PortfolioRepository,
    params: RiskParams,
) -> None:
    text = dirs.log_file.read_text(encoding="utf-8")
    assert "source of truth" not in text
    source = SimulatedNewsSource(portfolio, seed=model_spec.seed, params=params)
    items: list[NewsItem] = list(source.fetch(model_spec.n))
    assert all(item.body not in text for item in items)


# --- the command ---------------------------------------------------------------------------------


@dataclass
class CliResult:
    code: int
    out: str
    err: str


@when(parsers.parse('I run "{command}"'), target_fixture="cli_result")
def run_command(command: str, capsys: pytest.CaptureFixture[str]) -> CliResult:
    tokens = shlex.split(command)
    assert tokens[0] == "credsim"
    try:
        code = cli.main(tokens[1:])
    except SystemExit as exit_:
        code = exit_.code if isinstance(exit_.code, int) else 1
    captured = capsys.readouterr()
    return CliResult(code, captured.out, captured.err)


@then("the command succeeds")
def command_succeeds(cli_result: CliResult) -> None:
    assert cli_result.code == 0, cli_result.err


@then("the command fails")
def command_fails(cli_result: CliResult) -> None:
    assert cli_result.code != 0


@then(parsers.parse('the error output names "{text}"'))
def error_names(cli_result: CliResult, text: str) -> None:
    assert text.lower() in cli_result.err.lower()


@then("nothing was printed to the standard output")
def nothing_printed(cli_result: CliResult) -> None:
    assert cli_result.out.strip() == ""


@then(parsers.parse('the run directory holds an "assessments.jsonl" with {n:d} lines'))
def cli_run_dir(dirs: Dirs, n: int) -> None:
    (path,) = list(dirs.runs_dir.glob("*/assessments.jsonl"))
    assert len(path.read_text(encoding="utf-8").splitlines()) == n


@then(parsers.parse('the log file has a "{event}" event'))
def cli_log_event(dirs: Dirs, event: str) -> None:
    assert _events(dirs, event)


@when(
    parsers.parse('I run the command as a separate process with "{args}"'),
    target_fixture="process",
)
def run_process(tmp_path: Path, args: str) -> subprocess.CompletedProcess[bytes]:
    # No PYTHONUTF8 / PYTHONIOENCODING here on purpose: a Windows pipe defaults to the ANSI code page,
    # and the marks must still print.
    return subprocess.run(
        [sys.executable, "-m", "credsim.cli", "run", *shlex.split(args)],
        cwd=tmp_path,
        capture_output=True,
        timeout=120,
        check=False,
    )


@then(parsers.parse("the process exits with code {code:d}"))
def process_exit(process: subprocess.CompletedProcess[bytes], code: int) -> None:
    assert process.returncode == code, process.stderr.decode("utf-8", "replace")


@then(parsers.parse('its output, read as UTF-8, contains the marks "{a}" or "{b}"'))
def process_marks(process: subprocess.CompletedProcess[bytes], a: str, b: str) -> None:
    text = process.stdout.decode("utf-8")
    assert a in text or b in text


@then(parsers.parse('its output starts the first headline with "{prefix}"'))
def process_headline(process: subprocess.CompletedProcess[bytes], prefix: str) -> None:
    text = process.stdout.decode("utf-8")
    assert _headline_lines(text)[0].startswith(prefix)
