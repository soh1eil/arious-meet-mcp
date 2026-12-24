# Changelog

## 0.6.0 (2026-12-24)

- Catalogue regenerated: 279 tools. New: `get_job`, the state and result of a long job another tool started.
- When the server's call budget refusal says how long to wait (`retry_after`), that wait is used (60 seconds at most).

## 0.5.0 (2026-12-23)

- Catalogue regenerated: 278 tools (was 143). New areas include presentations (`pres_*`), boards, live sessions, courses, flashcard decks, vocabulary, assessments, wake-ups and reminders, context files, playlists and corrections.
- The server's call budget (120 calls a minute per agent, 360 per owner) arrives as a tool error, not HTTP 429. It is now waited out and retried (about 5, 10, 20 seconds with the default backoff, up to the retry limit); before, it was raised at once.
- `get_handbook` has a new section, `limits`.

## 0.3.0

- Catalogue regenerated from the live server: 143 tools. New: `context_list`, `context_search`, `context_get`, `context_resume`, `context_create`, `context_checkpoint`, `context_set_status` (Arious Context; all take an optional `organization_id`), `start_here`, and the office tools `list_cartable`, `get_letter`, `draft_letter`, `suggest_referral`, `summarize_letter`, `search_archive`, `extract_letter_scan`, `get_office_report`.
- Changed tools: `ack_updates` takes `update_ids` (platform updates) and `cursor` is now optional; `get_handbook` sections `office` and `context`; `send_widget` description.
- Typed results: `DecodeContextResume`, `DecodeCheckpoint` (with `Redaction`, `ContextVersion`), `DecodeStartHere` (with `PlatformUpdate`); `ToolResult.ContextReminder()` and `ToolResult.PlatformUpdates()`.
- `*ContextConflictError` (unwraps to `*ToolError`; `IsContextConflict`) is returned when `ContextCheckpoint` answers `conflict: true`; it carries `BaseVersion`, `LatestVersion` and `Latest`.
- Prompts: `ListPrompts(ctx)` and `GetPrompt(ctx, name, args)`.
- Example `examples/resume/main.go`; README section on Arious Context.
