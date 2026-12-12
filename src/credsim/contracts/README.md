# Live contracts

Everything credsim sends to or receives from a system it does not control is described here, as frozen
dataclasses, so an agent (or a test) can build a realistic request or response without a connection.
Code outside this directory should depend on these types, not on a vendor SDK's.

Rules: standard library only, nothing imported from `credsim`, no behaviour beyond converting to and from
the raw JSON. A new live integration adds a module here, a fixture, and a scenario in
`contracts/tests/bdd/features/`.

## Index

| Contract | Module | Direction | Source of truth | Fixtures |
|---|---|---|---|---|
| LLM request | `llm.py` `LlmRequest` (+ `LlmMessage`, `LlmToolSpec`) | out | Anthropic Messages API, `POST /v1/messages` | `anthropic_messages_request_forced_tool.json`, `..._request_multi_turn.json` |
| LLM response | `llm.py` `LlmResponse` (+ `TextBlock`, `ToolUseBlock`, `Usage`) | in | Same, the `Message` object | `anthropic_messages_response_tool_use.json`, `..._text_only.json`, `..._unsupported_block.json`, `..._text_and_tool_use.json`, `..._two_tool_calls.json` |
| RSS news item | not built (deferred, full spec §4.1) | in | RSS 2.0 / Atom feed entries | |
| Assessment JSONL line | defined by `adapters/storage/tests/bdd/features/storage.feature` (`{"assessment": ..., "truth": ...}`) | out (disk) | credsim itself | |

## LLM: how credsim uses the Messages API

- One call per news item that has at least one candidate borrower (`docs/intent.md` §6).
- Structured output is a **forced tool call**: `tools=[record_assessment]` plus
  `tool_choice={"type": "tool", "name": "record_assessment"}`. The answer is the `input` of the
  `tool_use` block, validated by `AssessmentDraft`.
- Not used: streaming, extended thinking, prompt caching, server tools, multi-turn history.
- Fields we read from the response: `id`, `model`, `stop_reason`, `content[]` (`text` and `tool_use`
  blocks), `usage.input_tokens`, `usage.output_tokens`. Everything else the API sends is ignored.
- A content block of any other type (for example `thinking`) raises `ValueError` in `from_api`. The
  contract fails loudly instead of dropping data silently.

### Where each field comes from

| Dataclass field | API field |
|---|---|
| `LlmRequest.model`, `.max_tokens`, `.system` | `model`, `max_tokens`, `system` |
| `LlmRequest.messages[]` | `messages[]` (`role`, `content` as a string) |
| `LlmRequest.tool` | `tools[0]` and `tool_choice` (forced) |
| `LlmResponse.id`, `.model`, `.stop_reason` | `id`, `model`, `stop_reason` |
| `LlmResponse.content[]` | `content[]` |
| `LlmResponse.usage` | `usage.input_tokens`, `usage.output_tokens` |

## Provenance and drift

- The fixtures are **SDK-shaped, not live captures**: nobody has recorded a real response yet, because
  that is a paid call. They are validated against the installed `anthropic` package's `Message` model
  (`contracts/tests/bdd/features/llm_contract.feature`), so an SDK change that breaks the shape fails a test with
  no network.
- When a real capture is made (with a key, and the developer's OK), add it as a new fixture file and
  point a scenario at it. Do not edit the existing ones.
- Model ids and fields change. Check the Anthropic API docs (or the `claude-api` skill) before changing
  `StopReason` or adding a block type.
