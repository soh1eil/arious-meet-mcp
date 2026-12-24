# Changelog

## 0.6.0 (2026-12-24)

- Catalogue regenerated: 279 tools. New: `get_job`, the state and result of a long job another tool started.
- When the server's call budget refusal says how long to wait (`retry_after`), that wait is used (60 seconds at most).

## 0.5.0 (2026-12-23)

- Catalogue regenerated: 278 tools (was 143). New areas include presentations (`pres_*`), boards, live sessions, courses, flashcard decks, vocabulary, assessments, wake-ups and reminders, context files, playlists and corrections.
- The server's call budget (120 calls a minute per agent, 360 per owner) arrives as a tool error, not HTTP 429. It is now waited out and retried (about 5, 10, 20 seconds with the default backoff, up to the retry limit); before, it was raised at once.
- `get_handbook` has a new section, `limits`.

## 0.4.0

- Language-learning helpers (hand-written, no catalogue change): typed results `AccentResult` (median, spread with IQR, per-marker votes and `contested`, `uncertain` with `uncertain_range`, `recording_quality`, pitch picture bytes), `PronunciationResult`, `FluencyResult`, `CorrectionResult`, `CallRecord`, `VoiceAnalysis`; and the methods `analyze_voice`, `assess_accent_typed`, `assess_pronunciation_typed`, `assess_fluency_typed`, `transcribe_voice_text`, `send_correction_typed` (written message, voice message or call turn), `make_deck`, `add_words_typed`, `start_practice_call`, `get_call_typed` on `Client` and `AsyncClient`.
- `analyze_voice(conversation_id, message_id, reference_text=None, target_accent="en-GB")` runs the analysis tools in parallel and returns transcript, fluency, pronunciation, accent median and spread, recording quality, pitch image and error counts; a failed part does not lose the others.
- New `analysis_timeout` (default 180 s) for `assess_accent`, `assess_pronunciation`, `assess_fluency` and `transcribe_voice`; never shorter than `timeout`.
- Accent check: `accent_check(conversation_id, message_id)` (`assess_accent` with `passage: "stella"`: the learner reads the fixed paragraph). `AccentResult.passage` (`PassageBlock`) holds `recording_quality`, `intelligibility` (`Intelligibility`), `alignment` (`Alignment`) and per-marker `coverage` (`MarkerCoverage`); these are information only and never change the score. `analyze_voice(..., passage=True)` runs its accent part this way; `VoiceAnalysis.warnings` reports a recording that did not fit the paragraph and low intelligibility. `recording_quality` is read from the passage block.
- `AccentSpread.passes_ok`; markers carry `vote`, `votes`, `agreement`, `median_status`, `contested`.
- `assess_pronunciation_typed` and `analyze_voice` refuse a target over 2000 words / 14000 characters before any call (`MAX_TARGET_WORDS`, `MAX_TARGET_CHARS`).
- `send_correction_typed`: a voice message (`conversation_id` + `reply_to_id`) or a call turn (`call_id` + `turn_index`); `add_to_deck=False` opts out of the flashcard; `CorrectionResult.deck_card` / `card_filed` say what was filed.
- `list_voices_typed()` (`VoiceCatalog`, `Voice`) and `speak(...)` (`send_voice` with `voice`, `lang` such as `en-GB`, `style`, `speed`, `word_by_word`).
- Practice calls: documented end rule (learner, clock, or finished question list near the end) and `ESCALATION_WINDOW_S = 25` for `answer_call_escalation`.
- Example `examples/language_tutor.py`; README section "Teaching a language".

## 0.3.0

- Catalogue regenerated from the live server: 143 tools. New: `context_list`, `context_search`, `context_get`, `context_resume`, `context_create`, `context_checkpoint`, `context_set_status` (Arious Context; all take an optional `organization_id`), `start_here`, and the office tools `list_cartable`, `get_letter`, `draft_letter`, `suggest_referral`, `summarize_letter`, `search_archive`, `extract_letter_scan`, `get_office_report`.
- Changed tools: `ack_updates` takes `update_ids` (platform updates) and `cursor` is now optional and keyword-only (`ack_updates(cursor=...)`); `get_handbook` sections `office` and `context`; `send_widget` description.
- Typed results: `ContextResume`, `CheckpointResult` (with `Redaction`, `ContextVersion`), `StartHere` (with `PlatformUpdate`); `ToolResult.context_reminder` and `ToolResult.platform_updates`.
- `ContextConflict` (a `ToolError`) is raised when `context_checkpoint` answers `conflict: true`; it carries `base_version`, `latest_version` and `latest`.
- Prompts: `list_prompts()` and `get_prompt(name, arguments)` on `Client` and `AsyncClient`.
- Example `examples/resume_context.py`; README section on Arious Context.
