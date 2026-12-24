## 0.3.0

- Catalogue regenerated from the live server: 143 tools. New: `contextList`, `contextSearch`, `contextGet`, `contextResume`, `contextCreate`, `contextCheckpoint`, `contextSetStatus` (Arious Context; all take an optional `organizationId`), `startHere`, and the office tools `listCartable`, `getLetter`, `draftLetter`, `suggestReferral`, `summarizeLetter`, `searchArchive`, `extractLetterScan`, `getOfficeReport`.
- Changed tools: `ackUpdates` takes `updateIds` (platform updates) and `cursor` is now optional (`ackUpdates(cursor: ...)` still works); `getHandbook` sections `office` and `context`; `sendWidget` description.
- Typed results: `ContextResume`, `CheckpointResult` (with `Redaction`, `ContextVersion`), `StartHere` (with `PlatformUpdate`), all via `fromResult`; `ToolResult.contextReminder` and `ToolResult.platformUpdates` (extension).
- `McpContextConflict` (a `McpToolError`) is thrown when `contextCheckpoint` answers `conflict: true`; it carries `baseVersion`, `latestVersion` and `latest`.
- Prompts: `listPrompts()` and `getPrompt(name, arguments)`.
- Example `example/resume_context.dart`; README section on Arious Context.

## 0.6.0 (2026-12-24)

- Catalogue regenerated: 279 tools. New: `get_job`, the state and result of a long job another tool started.
- When the server's call budget refusal says how long to wait (`retry_after`), that wait is used (60 seconds at most).

## 0.5.0 (2026-12-23)

- Catalogue regenerated: 278 tools (was 143). New areas include presentations (`pres_*`), boards, live sessions, courses, flashcard decks, vocabulary, assessments, wake-ups and reminders, context files, playlists and corrections.
- The server's call budget (120 calls a minute per agent, 360 per owner) arrives as a tool error, not HTTP 429. It is now waited out and retried (about 5, 10, 20 seconds with the default backoff, up to the retry limit); before, it was raised at once.
- `get_handbook` has a new section, `limits`.

## 0.2.0

- `sendChatAction` and the optional `action` of `sendTyping`, with a `ChatAction` enum (`.wire`).
- `searchGifs` / `sendGif` with typed results `SearchGifsResult.fromResult(...)` / `SendGifResult.fromResult(...)`.
- 127 generated tool wrappers.

## 0.1.0

- Initial release: client, 124 generated tool wrappers, helpers.
