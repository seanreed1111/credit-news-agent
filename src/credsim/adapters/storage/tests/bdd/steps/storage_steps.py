"""Steps for ../features/storage.feature."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from pytest_bdd import given, parsers, then, when

from credsim.adapters.storage.jsonl_store import JsonlAssessmentStore
from credsim.domain.models import Assessment
from credsim.tests.builders import make_assessment, make_truth


@dataclass
class StoreCtx:
    runs_dir: Path
    store: JsonlAssessmentStore
    saved: list[Assessment] = field(default_factory=list)

    def lines(self, relative: str) -> list[dict[str, Any]]:
        text = (self.runs_dir / relative).read_text(encoding="utf-8")
        return [cast(dict[str, Any], json.loads(line)) for line in text.splitlines()]

    def last_file_lines(self) -> list[dict[str, Any]]:
        files = sorted(self.runs_dir.glob("*/assessments.jsonl"))
        return [
            cast(dict[str, Any], json.loads(line))
            for line in files[0].read_text(encoding="utf-8").splitlines()
        ]


@given(
    parsers.parse('an empty run directory for the run "{run_id}"'),
    target_fixture="ctx",
)
def empty_run_dir(tmp_path: Path, run_id: str) -> StoreCtx:
    runs_dir = tmp_path / "runs"
    (runs_dir / run_id).mkdir(parents=True)
    return StoreCtx(runs_dir, JsonlAssessmentStore(runs_dir, run_id))


@given(
    parsers.parse('the run directory for "{run_id}" does not exist'),
    target_fixture="ctx",
)
def missing_run_dir(tmp_path: Path, run_id: str) -> StoreCtx:
    runs_dir = tmp_path / "runs"
    assert not runs_dir.exists()
    return StoreCtx(runs_dir, JsonlAssessmentStore(runs_dir, run_id))


@when(
    parsers.parse('I save the assessment for "{item_id}" with the answer "{overall}"')
)
def save_with_answer(ctx: StoreCtx, item_id: str, overall: str) -> None:
    assessment = make_assessment(item_id, overall=overall)
    ctx.saved.append(assessment)
    ctx.store.save(assessment, make_truth(overall))


@when(parsers.parse('I save the assessment for "{item_id}" with no answer'))
def save_without_answer(ctx: StoreCtx, item_id: str) -> None:
    assessment = make_assessment(item_id)
    ctx.saved.append(assessment)
    ctx.store.save(assessment, None)


@then(parsers.parse('the file "{relative}" has {n:d} line'))
@then(parsers.parse('the file "{relative}" has {n:d} lines'))
def file_has_lines(ctx: StoreCtx, relative: str, n: int) -> None:
    assert len(ctx.lines(relative)) == n


@then(
    parsers.parse(
        'line {n:d} has the assessment for "{item_id}" and the truth overall "{overall}"'
    )
)
def line_has(ctx: StoreCtx, n: int, item_id: str, overall: str) -> None:
    line = ctx.last_file_lines()[n - 1]
    assert line["assessment"]["item_id"] == item_id
    assert line["truth"]["overall"] == overall


@then(parsers.parse("line {n:d} has a null truth"))
def line_null_truth(ctx: StoreCtx, n: int) -> None:
    assert ctx.last_file_lines()[n - 1]["truth"] is None


@then(parsers.parse("line {n:d} reads back as the saved assessment"))
def line_round_trip(ctx: StoreCtx, n: int) -> None:
    line = ctx.last_file_lines()[n - 1]
    assert Assessment.model_validate(line["assessment"]) == ctx.saved[n - 1]
