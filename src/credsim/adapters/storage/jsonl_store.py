"""``AssessmentStore`` writing ``runs/<run_id>/assessments.jsonl`` (docs/intent.md section 7).

One line per item: ``{"assessment": {...}, "truth": {...} | null}``. Saving appends, so a run can be read
back and scored later. The run directory is created on the first save.
"""

from __future__ import annotations

import json
from pathlib import Path

from credsim.domain.models import Assessment, GroundTruth

FILE_NAME = "assessments.jsonl"


class JsonlAssessmentStore:
    def __init__(self, runs_dir: Path, run_id: str) -> None:
        self._path = runs_dir / run_id / FILE_NAME

    @property
    def path(self) -> Path:
        return self._path

    def save(self, a: Assessment, truth: GroundTruth | None) -> None:
        line = json.dumps(
            {
                "assessment": a.model_dump(mode="json"),
                "truth": None if truth is None else truth.model_dump(mode="json"),
            },
            ensure_ascii=False,
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line + "\n")
