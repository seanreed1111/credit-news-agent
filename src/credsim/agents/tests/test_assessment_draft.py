"""``AssessmentDraft`` must accept exactly what the forced ``record_assessment`` tool lets the model send."""

from __future__ import annotations

from typing import Any, cast

import pytest
from pydantic import ValidationError

from credsim.agents.state import AssessmentDraft
from credsim.contracts import RECORD_ASSESSMENT_TOOL

TOOL_SCHEMA = RECORD_ASSESSMENT_TOOL.input_schema
TOOL_ITEM = TOOL_SCHEMA["properties"]["impacts"]["items"]


def _draft_item_schema() -> dict[str, Any]:
    schema = AssessmentDraft.model_json_schema()
    ref = schema["properties"]["impacts"]["items"]["$ref"]
    return cast(dict[str, Any], schema["$defs"][ref.rsplit("/", 1)[-1]])


def test_the_draft_and_the_tool_have_the_same_top_level_shape() -> None:
    schema = AssessmentDraft.model_json_schema()
    assert set(schema["properties"]) == set(TOOL_SCHEMA["properties"]) == {"impacts"}
    assert schema["required"] == TOOL_SCHEMA["required"] == ["impacts"]


def test_the_draft_and_the_tool_agree_on_the_fields_of_one_impact() -> None:
    item = _draft_item_schema()
    assert set(item["properties"]) == set(TOOL_ITEM["properties"])
    assert set(item["required"]) == set(TOOL_ITEM["required"])


def test_the_draft_and_the_tool_agree_on_the_allowed_directions() -> None:
    direction = _draft_item_schema()["properties"]["direction"]
    assert direction["enum"] == TOOL_ITEM["properties"]["direction"]["enum"]


def test_arguments_the_tool_allows_are_accepted() -> None:
    draft = AssessmentDraft.model_validate(
        {"impacts": [{"obligor_id": "apple", "direction": "negative", "reason": "r"}]}
    )
    assert draft.impacts[0].direction == "negative"


def test_an_empty_impact_list_is_valid() -> None:
    assert AssessmentDraft.model_validate({"impacts": []}).impacts == []


def test_unexpected_extra_keys_are_ignored_not_fatal() -> None:
    draft = AssessmentDraft.model_validate(
        {
            "impacts": [
                {
                    "obligor_id": "apple",
                    "direction": "neutral",
                    "reason": "r",
                    "confidence": 0.9,
                }
            ],
            "note": "extra",
        }
    )
    assert len(draft.impacts) == 1


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"impacts": [{"obligor_id": "apple", "direction": "bullish", "reason": "r"}]},
        {"impacts": [{"obligor_id": "apple", "direction": "positive"}]},
        {"impacts": "apple"},
    ],
    ids=["missing impacts", "unknown direction", "missing reason", "not a list"],
)
def test_arguments_the_tool_forbids_are_rejected(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        AssessmentDraft.model_validate(bad)
