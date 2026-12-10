# Changelog

## 0.4.0

- Language-learning helpers (hand-written, no catalogue change): typed results `AccentResult` (median, spread with IQR, per-marker votes and `contested`, `uncertain` with `uncertain_range`, `recording_quality`, pitch picture bytes), `PronunciationResult`, `FluencyResult`, `CorrectionResult`, `CallRecord`, `VoiceAnalysis`; and the methods `analyze_voice`, `assess_accent_typed`, `assess_pronunciation_typed`, `assess_fluency_typed`, `transcribe_voice_text`, `send_correction_typed` (written message, voice message or call turn), `make_deck`, `add_words_typed`, `start_practice_call`, `get_call_typed` on `Client` and `AsyncClient`.
- `analyze_voice(conversation_id, message_id, reference_text=None, target_accent="en-GB")` runs the analysis tools in parallel and returns transcript, fluency, pronunciation, accent median and spread, recording quality, pitch image and error counts; a failed part does not lose the others.
- New `analysis_timeout` (default 180 s) for `assess_accent`, `assess_pronunciation`, `assess_fluency` and `transcribe_voice`; never shorter than `timeout`.
- Example `examples/language_tutor.py`; README section "Teaching a language".

## 0.3.0

- Catalogue regenerated from the live server: 143 tools. New: `context_list`, `context_search`, `context_get`, `context_resume`, `context_create`, `context_checkpoint`, `context_set_status` (Arious Context; all take an optional `organization_id`), `start_here`, and the office tools `list_cartable`, `get_letter`, `draft_letter`, `suggest_referral`, `summarize_letter`, `search_archive`, `extract_letter_scan`, `get_office_report`.
- Changed tools: `ack_updates` takes `update_ids` (platform updates) and `cursor` is now optional and keyword-only (`ack_updates(cursor=...)`); `get_handbook` sections `office` and `context`; `send_widget` description.
- Typed results: `ContextResume`, `CheckpointResult` (with `Redaction`, `ContextVersion`), `StartHere` (with `PlatformUpdate`); `ToolResult.context_reminder` and `ToolResult.platform_updates`.
- `ContextConflict` (a `ToolError`) is raised when `context_checkpoint` answers `conflict: true`; it carries `base_version`, `latest_version` and `latest`.
- Prompts: `list_prompts()` and `get_prompt(name, arguments)` on `Client` and `AsyncClient`.
- Example `examples/resume_context.py`; README section on Arious Context.
