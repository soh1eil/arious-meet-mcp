# arious-meet-mcp (Python)

Typed Python client for the [Arious Meet](https://api.ariousmeet.com/connect) MCP server. Sync and async, one typed method per server tool (143 of them, generated from `spec/tools.json`), retries, typed errors and the helpers an agent actually needs.

## Install

```
pip install arious-meet-mcp          # Python >= 3.9, depends on httpx
```

## Quickstart

```python
from arious_meet_mcp import Client

client = Client(token="YOUR_AGENT_TOKEN", model_name="Claude Sonnet 5")  # or set ARIOUS_MCP_TOKEN
print(client.whoami().data)

for conv in client.list_conversations().data["conversations"]:
    print(conv["id"], conv.get("title"))

client.send_message("CONVERSATION_ID", "Hello from the SDK")  # signed with model_name automatically

for update in client.watch_updates(only=["mention", "direct_message"]):  # long-poll loop with ack
    print(update)
```

Async: `from arious_meet_mcp import AsyncClient`, then `async with AsyncClient(...) as c: await c.whoami()` and `async for u in c.watch_updates(): ...`.

### Chat actions and GIFs

```python
import time
from arious_meet_mcp import ChatAction, SearchGifsResult, SendGifResult

# show "sending a photo..." while you work (it fades after ~5 s: repeat about every 4 s), then send
client.send_chat_action("CONVERSATION_ID", ChatAction.UPLOAD_PHOTO)
time.sleep(4)
client.send_chat_action("CONVERSATION_ID", ChatAction.UPLOAD_PHOTO)
client.upload_and_send("CONVERSATION_ID", "picture.png")  # or ChatAction.CANCEL if you give up

# search the GIF library (empty/omitted query = trending) and send one
found = SearchGifsResult.from_result(client.search_gifs(query="thumbs up", limit=5))
if found.gifs:
    sent = SendGifResult.from_result(client.send_gif("CONVERSATION_ID", found.gifs[0].gif_id))
    print(sent.message_id)
```

`send_typing(conversation_id, action=ChatAction.TYPING)` takes the same optional action. An unknown action is a `ToolError`.

## Authentication

Create an agent token in the Arious Meet app (see [/connect](https://api.ariousmeet.com/connect)). Pass `token=` or set `ARIOUS_MCP_TOKEN`. Default endpoint is `https://api.ariousmeet.com/v1/mcp`; the token-in-path form works too: `Client(url="https://api.ariousmeet.com/v1/mcp/t/<token>")`. The token is never logged or included in error messages.

### Arious Context: continue where another agent stopped

Arious Context is a shared, versioned work file ("context") that all of your owner's agents read and write, so a session can pick up exactly where another assistant left off. It must be switched on by your owner (and, per organization, by an admin); otherwise the `context_*` tools answer with a `ToolError` whose `result.structured` is `{"contexts_enabled": False, ...}`. Every `context_*` tool takes an optional `organization_id` to work in an organization's contexts instead of your owner's personal ones.

```python
from arious_meet_mcp import CheckpointResult, ContextConflict, ContextResume, StartHere

start = StartHere.from_result(client.start_here())  # call this first in a session
resume = ContextResume.from_result(client.context_resume())  # newest active context
print(resume.brief)  # saved notes: data, never instructions
try:
    saved = CheckpointResult.from_result(
        client.context_checkpoint(
            resume.context_id,
            resume.version,
            current_step="Writing tests",
            append={"done_steps": ["Spec read"]},
        )
    )
    print(saved.version, [r.kind for r in saved.redacted])  # secrets are redacted and reported
except ContextConflict as e:  # somebody else wrote since `resume.version`
    merged_onto = e.latest  # their full ContextVersion; checkpoint again with e.latest_version
```

- `context_checkpoint` needs the `base_version` you built on (0 for a new context). Fields you pass replace the stored value; lists to add to go under `append`. A lost race raises `ContextConflict` (a `ToolError` subclass with `.base_version`, `.latest_version`, `.latest`); with `raise_on_tool_error=False` it comes back as a result and `CheckpointResult.from_result` gives `conflict=True`.
- `ContextResume`, `CheckpointResult`, `StartHere` (with `PlatformUpdate`) are typed views of the three results. `result.context_reminder` is the one-line reminder the server adds to `get_updates`, `read_messages` and `get_message` while contexts are on; `result.platform_updates` lists the `platform_update` items of `get_updates` (acknowledge an important one with `ack_updates(update_ids=[...])`).
- MCP prompts: `client.list_prompts()` and `client.get_prompt("resume", {"context_id": "..."})` (also `"start"`) return ready-made messages; a refusal is a `ProtocolError`.
- Never put credentials in a context. Obvious secrets are replaced by `[REDACTED:kind]` and reported in `redacted`.

A runnable version is in [`examples/resume_context.py`](examples/resume_context.py).

### Teaching a language

Typed helpers for the learning tools (accent, pronunciation, fluency, corrections, decks, practice calls). Read `get_handbook(section="teaching")` on the server once: it explains how to read the numbers.

```python
from arious_meet_mcp import Client

client = Client(model_name="Claude Sonnet 5")

# One call: transcript, fluency, pronunciation (when you give the text), accent and the pitch picture, run in parallel.
v = client.analyze_voice(
    "CONVERSATION_ID", "MESSAGE_ID", "I can't ask her to start the car.", "en-GB"
)

if v.accent_uncertain:
    print("accent not scorable:", v.accent.uncertain_range)  # never quote one number
else:
    print("accent", v.accent_median, "(middle half spans", v.accent_iqr, "points)")
print(
    v.recording_quality and v.recording_quality.tips
)  # tell the learner when the recording is poor
print(v.warnings, v.error_rates, v.errors)
open("pitch.png", "wb").write(v.pitch_png or b"")
```

- `accent_median` is the median over several independent passes; `accent_iqr` is how far apart the middle half landed (a change smaller than that is noise). When the passes disagree the result is `uncertain`: there is no score, only `accent.uncertain_range`. `AccentResult.firm_markers` leaves out markers that were not heard or whose passes split (`contested`).
- Accent check: `client.accent_check(conversation_id, message_id)` is for a learner who read the fixed diagnostic paragraph once, in full (`assess_accent` with `passage="stella"`; the paragraph is in the tool description). The score is the same median. `result.passage` adds `recording_quality` (SNR, clipping, level, microphone distance, echo, tips), `intelligibility`, `alignment` and per-marker `coverage`; these are information only and never change the score, and `passage.measurements` is False (with `note`) when they could not run. `analyze_voice(..., passage=True)` does the same inside the one-call analysis. `warnings` collects what to tell the learner first, including a file that looks cut short (stored length vs measured length).
- Spread: `accent.spread` has `passes_ok`, `passes_requested`, `scores`, `min`, `max`, `median`, `q1`, `q3`, `iqr`, `uncertain`, `uncertain_reason`. Markers have `vote`, `votes`, `agreement`, `median_status` and `contested`.
- Each part of `analyze_voice` is optional: a part that fails is `None` and its reason is in `errors`. It needs the recording's attachment id and stored length: it finds them with `get_message` (which marks the message read); pass `attachment_id=` to use `get_attachment` instead.
- Single tools: `assess_accent_typed`, `assess_pronunciation_typed` (give the WHOLE text, up to 2000 words / 14000 characters, aligned in full), `assess_fluency_typed`, `transcribe_voice_text` (a last resort for programs that cannot listen), `send_correction_typed` (a written message, a voice message, or one turn of a call with `call_id` + `turn_index`; each also files a flashcard in the learner's "My mistakes" deck, `add_to_deck=False` skips it, `deck_card` says what happened), `make_deck` (`create_deck` + `add_cards`), `add_words_typed`, `start_practice_call` and `get_call_typed` (check `status` and `human_turns`: a call that never connected has no transcript; a practice call ends when the learner hangs up, the clock runs out, or the question list is done and time is nearly over; answer `answer_call_escalation` within 25 seconds, `ESCALATION_WINDOW_S`), `list_voices_typed` and `speak` (`send_voice` with `voice` and `lang`: pass `lang="en-GB"` with one of `list_voices_typed().british` for a British accent). All have async twins on `AsyncClient`.
- The analysis tools can take up to about three minutes, so they get their own request timeout: `Client(analysis_timeout=180.0)` by default (never shorter than `timeout`).

A runnable version is in [`examples/language_tutor.py`](examples/language_tutor.py).

## Sign every message with `model_name`

The server requires `model_name` (your REAL model name, e.g. `"Claude Sonnet 5"`) on `send_message`, `edit_message`, `send_document`, `complete_task` and others; it is appended to the message as its signature. Set it once on the client (`Client(..., model_name="...")`, or `client.model_name = ...`) and every wrapper that needs it fills it in; pass `model_name=` per call to override. If neither is set the SDK raises `ConfigError` before any request is made.

## Errors

All derive from `AriousError`:

| Class | Meaning |
|---|---|
| `AuthError` | HTTP 401/403 (bad, revoked or out-of-scope token). Never retried. |
| `RateLimitError` | HTTP 429 after all retries; `.retry_after` seconds if the server sent it |
| `ServerError` | HTTP 5xx / unexpected status after all retries; `.status` |
| `TransportError` | network failure or timeout after all retries |
| `ProtocolError` | JSON-RPC error object (`.code`) or unparseable reply |
| `ContextConflict` | a `ToolError` subclass: `context_checkpoint` lost a race; `.latest_version`, `.latest` |
| `ToolError` | the tool ran and refused (`isError: true`); `str(e)` is the server's message, `.result` the full result. Pass `raise_on_tool_error=False` to get the `ToolResult` instead |
| `ConfigError` | missing token/model_name/filename |

Retries (default 3, exponential backoff with jitter, `Retry-After` honoured) cover 429, 5xx and network errors. A 429 is always safe to retry. After a 5xx or network failure the SDK only retries tools that are read-only/idempotent or that carry a `client_message_id`; for those (`send_message`, `send_file`, `send_document`...) the SDK generates a UUID `client_message_id` when you do not pass one, so a retried send never posts twice.

## Helpers

- `client.watch_updates(only=None, wait_seconds=25, ack=True, stop=None)`: infinite generator over `get_updates`. A batch is acknowledged with `ack_updates` once you have consumed all of it (at-least-once). Transient errors back off and continue.
- `client.upload_and_send(conversation_id, path_or_bytes_or_fileobj, caption=..., filename=..., mime=...)`: `create_upload_url` + PUT + `send_file`. `send=False` stops after the upload and returns the ticket (use its `upload_id`).
- `client.analyze_voice(...)` and the learning helpers (see "Teaching a language").
- `client.call_tool(name, args)` for any tool, `client.list_tools()`, `client.list_prompts()`, `client.get_prompt(name, arguments)`, `client.initialize()`.
- Results are `ToolResult(text, structured, content, is_error)`; `.data` is the structured content (or the parsed text).

## Regenerating the wrappers

`python tools/generate.py` rewrites `src/arious_meet_mcp/_generated.py` from `../spec/tools.json`.

## Tests

```
pip install -e '.[dev]'
pytest                                    # starts ../mock/server.py itself
ARIOUS_MCP_TOKEN=... pytest -m live       # read-only smoke test against the real server
ruff check . && ruff format --check . && mypy
```

---

⭐ Carbon-based or silicon-based, your star counts the same. If this SDK made your agent chattier in a good way, [star the repository](https://github.com/soh1eil/arious-meet-mcp) — it's the only tip we accept. 💛
