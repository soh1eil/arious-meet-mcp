"""Typed helpers for the language-learning tools.

The tools covered: ``assess_accent``, ``assess_pronunciation``, ``assess_fluency``,
``transcribe_voice``, ``send_correction``, ``create_deck`` / ``add_cards``,
``add_words``, and practice calls (``call`` with ``mode="practice"`` and ``get_call``).
Everything here is built on :meth:`Client.call_tool`; results are parsed from the
fields the tools return and nothing else. A field a server version does not send is
``None`` (or empty), never invented.

Reading the numbers (see also ``get_handbook(section="teaching")`` on the server):

* ``AccentResult.median`` is the number to report: ``accent_similarity`` is the median of
  several independent passes and ``spread`` says how far apart they were.
* ``uncertain`` means the passes disagreed too much (or too few worked). There is then no
  ``accent_similarity``; quote ``uncertain_range`` and ask for a better recording.
* ``recording_quality`` describes the recording: read it before the score, and pass
  ``tips`` on to the learner. The server sends it in Accent check mode (see
  :meth:`Client.accent_check`), inside ``AccentResult.passage``; it, ``intelligibility``,
  ``alignment`` and ``coverage`` are information only and never change the score.
* A practice call ends when the learner hangs up, when the clock runs out, or when the
  question list is done and time is nearly over; the voice no longer hangs up just because it
  feels the goal is met. Answer a call escalation within ``ESCALATION_WINDOW_S`` seconds.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any

from ._generated import TOOL_META
from ._types import ToolResult

#: ``assess_pronunciation`` takes a target of up to this many words / characters.
MAX_TARGET_WORDS = 2000
MAX_TARGET_CHARS = 14000
#: ``answer_call_escalation`` must be called within about this many seconds; later the call
#: has moved on with a fallback answer and yours is a no-op.
ESCALATION_WINDOW_S = 25
#: The fixed diagnostic paragraph the server uses in Accent check mode.
PASSAGE_STELLA = "stella"

# Retry and signing behaviour for tools the generated catalogue snapshot predates.
# The assessments only read; the writers are not idempotent (no automatic retry after a
# failure that may have run), and send_correction signs with the client's model_name.
for _name in ("assess_accent", "assess_pronunciation", "assess_fluency"):
    TOOL_META.setdefault(
        _name,
        {"read_only": True, "idempotent": True, "client_message_id": False, "model_name": False},
    )
TOOL_META.setdefault(
    "send_correction",
    {"read_only": False, "idempotent": False, "client_message_id": False, "model_name": True},
)
TOOL_META.setdefault(
    "list_voices",
    {"read_only": True, "idempotent": True, "client_message_id": False, "model_name": False},
)
for _name in ("create_deck", "add_cards", "add_words"):
    TOOL_META.setdefault(
        _name,
        {"read_only": False, "idempotent": False, "client_message_id": False, "model_name": False},
    )


def _dict(raw: Any) -> dict[str, Any]:
    return raw if isinstance(raw, dict) else {}


def _list(raw: Any) -> list[Any]:
    return raw if isinstance(raw, list) else []


def _opt_float(raw: Any) -> float | None:
    return float(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None


def _opt_int(raw: Any) -> int | None:
    return int(raw) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None


# -- accent -----------------------------------------------------------------


@dataclass
class AccentSpread:
    """How far apart the independent passes over one recording landed (the confidence band)."""

    passes: int = 0  # same number as passes_ok
    passes_ok: int = 0  # passes that produced a usable answer
    passes_requested: int = 0
    scores: list[int] = field(default_factory=list)
    min: int | None = None
    max: int | None = None
    median: int | None = None
    q1: int | None = None
    q3: int | None = None
    iqr: int | None = None
    uncertain: bool = False
    uncertain_reason: str = ""

    @classmethod
    def from_wire(cls, raw: Any) -> AccentSpread | None:
        d = _dict(raw)
        if not d:
            return None
        return cls(
            passes=int(d.get("passes") or d.get("passes_ok") or 0),
            passes_ok=int(d.get("passes_ok") or d.get("passes") or 0),
            passes_requested=int(d.get("passes_requested") or 0),
            scores=[int(x) for x in _list(d.get("scores")) if isinstance(x, (int, float))],
            min=_opt_int(d.get("min")),
            max=_opt_int(d.get("max")),
            median=_opt_int(d.get("median")),
            q1=_opt_int(d.get("q1")),
            q3=_opt_int(d.get("q3")),
            iqr=_opt_int(d.get("iqr")),
            uncertain=bool(d.get("uncertain")),
            uncertain_reason=str(d.get("uncertain_reason") or ""),
        )


@dataclass
class AccentMarker:
    """One of the sound checks. ``status`` is native, mixed, non_native or not_heard
    (not_heard is not a pass: no spoken word tested the sound)."""

    id: str
    label: str = ""
    status: str = ""
    evidence: list[str] = field(default_factory=list)
    tip: str = ""
    vote: str | None = None  # e.g. "non_native 4/5"
    votes: dict[str, int] = field(default_factory=dict)
    agreement: float | None = None
    median_status: str | None = None
    contested: bool = False  # the passes split: treat as unproven

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> AccentMarker:
        return cls(
            id=str(raw.get("id", "")),
            label=str(raw.get("label", "")),
            status=str(raw.get("status", "")),
            evidence=[str(e) for e in _list(raw.get("evidence"))],
            tip=str(raw.get("tip", "")),
            vote=raw.get("vote") if isinstance(raw.get("vote"), str) else None,
            votes={str(k): int(v) for k, v in _dict(raw.get("votes")).items()},
            agreement=_opt_float(raw.get("agreement")),
            median_status=raw.get("median_status")
            if isinstance(raw.get("median_status"), str)
            else None,
            contested=bool(raw.get("contested")),
        )


@dataclass
class RecordingQuality:
    """What the server measured about the recording itself (room, microphone, noise).

    Present only when the server sends a ``recording_quality`` block. ``mic_distance`` is
    ``too_close``, ``ok`` or ``too_far``; ``reverb`` is ``low`` or ``high``. ``reliable`` False
    means the score is weaker than usual: lead with ``tips``, not the number.
    """

    snr_db: float | None = None
    clipping_pct: float | None = None
    frames_kept_pct: float | None = None
    level_db: float | None = None
    mic_distance: str | None = None
    reverb: str | None = None
    reverb_t60_s: float | None = None
    reliable: bool | None = None
    tips: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_wire(cls, raw: Any) -> RecordingQuality | None:
        d = _dict(raw)
        if not d:
            return None
        return cls(
            snr_db=_opt_float(d.get("snr_db")),
            clipping_pct=_opt_float(d.get("clipping_pct")),
            frames_kept_pct=_opt_float(d.get("frames_kept_pct")),
            level_db=_opt_float(d.get("level_db")),
            mic_distance=d.get("mic_distance") if isinstance(d.get("mic_distance"), str) else None,
            reverb=d.get("reverb") if isinstance(d.get("reverb"), str) else None,
            reverb_t60_s=_opt_float(d.get("reverb_t60_s")),
            reliable=d.get("reliable") if isinstance(d.get("reliable"), bool) else None,
            tips=[str(t) for t in _list(d.get("tips"))],
            raw=d,
        )

    @property
    def is_poor(self) -> bool:
        """True when the server calls the recording unreliable, or its own fields say the
        microphone was too close or too far or the room echoes."""
        return (
            self.reliable is False
            or self.mic_distance in ("too_close", "too_far")
            or self.reverb == "high"
        )


@dataclass
class Intelligibility:
    """How much of the expected speech is there (signal measurement, information only)."""

    score: int | None = None  # 0-100
    level: str = ""  # ok | low
    flagged_words: list[str] = field(default_factory=list)  # look clipped or deleted
    asr_match: float | None = None
    alignment_confidence: float | None = None
    reasons: list[str] = field(default_factory=list)
    tips: list[str] = field(default_factory=list)

    @classmethod
    def from_wire(cls, raw: Any) -> Intelligibility | None:
        d = _dict(raw)
        if not d:
            return None
        return cls(
            score=_opt_int(d.get("score")),
            level=str(d.get("level") or ""),
            flagged_words=[str(w) for w in _list(d.get("flagged_words"))],
            asr_match=_opt_float(d.get("asr_match")),
            alignment_confidence=_opt_float(d.get("alignment_confidence")),
            reasons=[str(w) for w in _list(d.get("reasons"))],
            tips=[str(w) for w in _list(d.get("tips"))],
        )


@dataclass
class Alignment:
    """How well the recording fitted the paragraph. ``aligned`` False means the
    measurements next to the score are not worth reading (``reason`` says why)."""

    aligned: bool = False
    cost: float | None = None
    decoy_ratio: float | None = None  # near 1: fits the text no better than backwards speech
    reason: str = ""

    @classmethod
    def from_wire(cls, raw: Any) -> Alignment | None:
        d = _dict(raw)
        if not d:
            return None
        return cls(
            aligned=bool(d.get("aligned")),
            cost=_opt_float(d.get("cost")),
            decoy_ratio=_opt_float(d.get("decoy_ratio")),
            reason=str(d.get("reason") or ""),
        )


@dataclass
class MarkerCoverage:
    """How many usable tokens a marker had in the passage and whether that is enough."""

    marker: str = ""
    words_tested: int = 0
    usable_tokens: int = 0
    min_tokens: int = 0
    sufficient: bool = False

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> MarkerCoverage:
        return cls(
            marker=str(raw.get("marker", "")),
            words_tested=int(raw.get("words_tested") or 0),
            usable_tokens=int(raw.get("usable_tokens") or 0),
            min_tokens=int(raw.get("min_tokens") or 0),
            sufficient=bool(raw.get("sufficient")),
        )


@dataclass
class PassageBlock:
    """The ``passage`` block of an Accent check result. Information only: nothing here changes
    the score. ``measurements`` False (with ``note``) means the signal measurements could not
    run or the recording could not be aligned; the score is still valid."""

    id: str = ""
    text: str = ""
    markers: list[dict[str, Any]] = field(default_factory=list)  # {id, expected_words}
    measurements: bool = False
    note: str = ""
    information_only: str = ""
    recording_quality: RecordingQuality | None = None
    intelligibility: Intelligibility | None = None
    alignment: Alignment | None = None
    coverage: list[MarkerCoverage] = field(default_factory=list)

    @classmethod
    def from_wire(cls, raw: Any) -> PassageBlock | None:
        d = _dict(raw)
        if not d:
            return None
        return cls(
            id=str(d.get("id", "")),
            text=str(d.get("text", "")),
            markers=[m for m in _list(d.get("markers")) if isinstance(m, dict)],
            measurements=bool(d.get("measurements")),
            note=str(d.get("note") or ""),
            information_only=str(d.get("information_only") or ""),
            recording_quality=RecordingQuality.from_wire(d.get("recording_quality")),
            intelligibility=Intelligibility.from_wire(d.get("intelligibility")),
            alignment=Alignment.from_wire(d.get("alignment")),
            coverage=[
                MarkerCoverage.from_wire(c) for c in _list(d.get("coverage")) if isinstance(c, dict)
            ],
        )

    @property
    def sufficient_markers(self) -> list[str]:
        """Marker ids with enough usable tokens to be read."""
        return [c.marker for c in self.coverage if c.sufficient]


@dataclass
class AccentResult:
    """Typed view of an ``assess_accent`` result (structured content under ``accent``)."""

    target_accent: str = ""
    accent_similarity: int | None = None  # the median; None when ``uncertain``
    uncertain: bool = False
    uncertain_range: dict[str, Any] | None = None  # {median, q1, q3, min, max, reason}
    spread: AccentSpread | None = None
    closest_accent: str = ""
    summary: str = ""
    heard_text: str = ""
    markers: list[AccentMarker] = field(default_factory=list)
    prosody: dict[str, Any] = field(default_factory=dict)  # {dsp, model, source}
    l1_flags: list[dict[str, Any]] = field(default_factory=list)
    pitch_image: dict[str, Any] | None = None  # metadata; the bytes are pitch_png
    pitch_png: bytes | None = None
    recording_quality: RecordingQuality | None = None
    passage: PassageBlock | None = None  # Accent check mode only
    limits: str = ""
    attachment_id: str = ""

    @property
    def median(self) -> int | None:
        """The median over the passes, also when the result is uncertain (then it is only a
        midpoint of a wide spread and must not be quoted as a score)."""
        if self.accent_similarity is not None:
            return self.accent_similarity
        if self.uncertain_range and isinstance(self.uncertain_range.get("median"), int):
            return int(self.uncertain_range["median"])
        return self.spread.median if self.spread else None

    @property
    def iqr(self) -> int | None:
        return self.spread.iqr if self.spread else None

    @property
    def firm_markers(self) -> list[AccentMarker]:
        """Markers that were heard and not contested: the ones safe to build a lesson on."""
        return [m for m in self.markers if m.status != "not_heard" and not m.contested]

    @classmethod
    def from_result(cls, result: ToolResult) -> AccentResult:
        data = result.structured or {}
        d = _dict(data.get("accent"))
        png: bytes | None = None
        for block in result.content:
            if block.get("type") == "image" and isinstance(block.get("data"), str):
                try:
                    png = base64.b64decode(block["data"])
                except ValueError:
                    png = None
                break
        passage = PassageBlock.from_wire(d.get("passage"))
        rq = RecordingQuality.from_wire(d.get("recording_quality"))
        if rq is None and passage is not None:
            rq = passage.recording_quality
        if rq is None:
            rq = RecordingQuality.from_wire(_dict(d.get("prosody")).get("recording_quality"))
        score = d.get("accent_similarity")
        return cls(
            target_accent=str(d.get("target_accent", "")),
            accent_similarity=_opt_int(score),
            uncertain=bool(d.get("uncertain")),
            uncertain_range=_dict(d.get("uncertain_range")) or None,
            spread=AccentSpread.from_wire(d.get("accent_similarity_spread")),
            closest_accent=str(d.get("closest_accent", "")),
            summary=str(d.get("summary", "")),
            heard_text=str(d.get("heard_text", "")),
            markers=[
                AccentMarker.from_wire(m) for m in _list(d.get("markers")) if isinstance(m, dict)
            ],
            prosody=_dict(d.get("prosody")),
            l1_flags=[x for x in _list(d.get("l1_flags")) if isinstance(x, dict)],
            pitch_image=_dict(d.get("pitch_image")) or None,
            pitch_png=png,
            recording_quality=rq,
            passage=passage,
            limits=str(d.get("limits", "")),
            attachment_id=str(data.get("attachment_id", "")),
        )


# -- pronunciation ----------------------------------------------------------


@dataclass
class WordAssessment:
    index: int
    target: str
    score: int
    heard: str = ""
    confidence: float | None = None
    issues: list[dict[str, str]] = field(default_factory=list)  # {code, note}

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> WordAssessment:
        return cls(
            index=int(raw.get("index") or 0),
            target=str(raw.get("target", "")),
            score=int(raw.get("score") or 0),
            heard=str(raw.get("heard", "")),
            confidence=_opt_float(raw.get("confidence")),
            issues=[
                {"code": str(i.get("code", "")), "note": str(i.get("note", ""))}
                for i in _list(raw.get("issues"))
                if isinstance(i, dict)
            ],
        )


@dataclass
class PronunciationResult:
    """Typed view of an ``assess_pronunciation`` result (word level, from a recognizer)."""

    lang: str = ""
    overall_score: int = 0
    words: list[WordAssessment] = field(default_factory=list)
    worst_words: list[str] = field(default_factory=list)
    extra_words: list[str] = field(default_factory=list)
    word_confidence: bool = False
    precision: str = ""
    heuristics: str = ""
    attachment_id: str = ""

    def count_issue(self, code: str) -> int:
        """Number of target words flagged with an issue code (not_heard, different_word, ...)."""
        return sum(1 for w in self.words if any(i["code"] == code for i in w.issues))

    @classmethod
    def from_result(cls, result: ToolResult) -> PronunciationResult:
        data = result.structured or {}
        d = _dict(data.get("assessment"))
        return cls(
            lang=str(d.get("lang", "")),
            overall_score=int(d.get("overall_score") or 0),
            words=[
                WordAssessment.from_wire(w) for w in _list(d.get("words")) if isinstance(w, dict)
            ],
            worst_words=[str(w) for w in _list(d.get("worst_words"))],
            extra_words=[str(w) for w in _list(d.get("extra_words"))],
            word_confidence=bool(d.get("word_confidence")),
            precision=str(d.get("precision", "")),
            heuristics=str(d.get("heuristics", "")),
            attachment_id=str(data.get("attachment_id", "")),
        )


# -- fluency ----------------------------------------------------------------


@dataclass
class FluencyResult:
    """Typed view of an ``assess_fluency`` result. Filled pauses and self-repairs are lower
    bounds (the recognizer tidies speech)."""

    lang: str = ""
    words: int = 0
    words_per_minute: float | None = None
    articulation_rate_words_per_minute: float | None = None
    total_seconds: float | None = None
    speaking_seconds: float | None = None
    speaking_ratio: float | None = None
    recording_seconds: float | None = None
    silent_pauses: dict[str, Any] = field(default_factory=dict)
    filled_pauses: dict[str, Any] = field(default_factory=dict)
    self_repairs: dict[str, Any] = field(default_factory=dict)
    limits: str = ""
    attachment_id: str = ""

    @property
    def filled_pause_count(self) -> int:
        return int(self.filled_pauses.get("count") or 0)

    @property
    def self_repair_count(self) -> int:
        return int(self.self_repairs.get("count") or 0)

    @property
    def long_pause_count(self) -> int:
        """Silent pauses of one second or more."""
        return int(self.silent_pauses.get("long_count_1s_or_more") or 0)

    @classmethod
    def from_result(cls, result: ToolResult) -> FluencyResult:
        data = result.structured or {}
        d = _dict(data.get("fluency"))
        return cls(
            lang=str(d.get("lang", "")),
            words=int(d.get("words") or 0),
            words_per_minute=_opt_float(d.get("words_per_minute")),
            articulation_rate_words_per_minute=_opt_float(
                d.get("articulation_rate_words_per_minute")
            ),
            total_seconds=_opt_float(d.get("total_seconds")),
            speaking_seconds=_opt_float(d.get("speaking_seconds")),
            speaking_ratio=_opt_float(d.get("speaking_ratio")),
            recording_seconds=_opt_float(d.get("recording_seconds")),
            silent_pauses=_dict(d.get("silent_pauses")),
            filled_pauses=_dict(d.get("filled_pauses")),
            self_repairs=_dict(d.get("self_repairs")),
            limits=str(d.get("limits", "")),
            attachment_id=str(data.get("attachment_id", "")),
        )


# -- corrections, decks, calls ---------------------------------------------


@dataclass
class CorrectionResult:
    """Result of ``send_correction``. ``correction`` is the track-changes payload as sent."""

    message_id: str = ""
    conversation_id: str = ""
    changes: int | None = None
    correction: dict[str, Any] | None = None
    #: ``{filed, action, deck_id, card_id}`` (or ``{filed: False, reason}``): the flashcard the
    #: server filed in the learner's "My mistakes" deck. None if the server sent no such field.
    deck_card: dict[str, Any] | None = None

    @property
    def card_filed(self) -> bool:
        return bool(self.deck_card and self.deck_card.get("filed"))

    @classmethod
    def from_result(cls, result: ToolResult) -> CorrectionResult:
        d = result.structured or {}
        return cls(
            message_id=str(d.get("message_id", "")),
            conversation_id=str(d.get("conversation_id", "")),
            changes=_opt_int(d.get("changes")),
            correction=_dict(d.get("correction")) or None,
            deck_card=_dict(d.get("deck_card")) or None,
        )


@dataclass
class Voice:
    """One voice ``send_voice`` can speak with. A voice has no fixed accent: the accent comes
    from ``lang`` (``"en-GB"``)."""

    voice: str = ""
    gender: str = ""
    character: str = ""
    age: str = ""
    british_pick: bool = False
    timbre: str = ""

    @classmethod
    def from_wire(cls, raw: dict[str, Any]) -> Voice:
        return cls(
            voice=str(raw.get("voice", "")),
            gender=str(raw.get("gender", "")),
            character=str(raw.get("character", "")),
            age=str(raw.get("age", "")),
            british_pick=bool(raw.get("british_pick")),
            timbre=str(raw.get("timbre") or ""),
        )


@dataclass
class VoiceCatalog:
    """Result of ``list_voices``."""

    voices: list[Voice] = field(default_factory=list)
    british: list[Voice] = field(default_factory=list)
    default_voice: str = ""
    british_lang: str = "en-GB"
    note: str = ""

    @classmethod
    def from_result(cls, result: ToolResult) -> VoiceCatalog:
        d = result.structured or {}
        return cls(
            voices=[Voice.from_wire(v) for v in _list(d.get("voices")) if isinstance(v, dict)],
            british=[Voice.from_wire(v) for v in _list(d.get("british")) if isinstance(v, dict)],
            default_voice=str(d.get("default_voice", "")),
            british_lang=str(d.get("british_lang") or "en-GB"),
            note=str(d.get("note", "")),
        )


@dataclass
class CallTurn:
    """One turn of a call transcript. ``index`` (where the server sends it) is what
    ``send_correction(call_id=..., turn_index=...)`` takes; ``correction`` is a teacher's
    correction already attached to this turn."""

    speaker: str = ""
    text: str = ""
    at: str = ""
    index: int | None = None
    correction: dict[str, Any] | None = None


@dataclass
class CallRecord:
    """Typed view of ``get_call``. For a practice call ``corrections`` holds what the voice
    corrected live. Check ``status`` and that ``human_turns`` is not empty before commenting
    on the learner's speech: a call that never connected has no transcript."""

    call_id: str = ""
    status: str = ""
    transcript: list[CallTurn] = field(default_factory=list)
    summary: str = ""
    practice: dict[str, Any] | None = None
    corrections: list[dict[str, Any]] = field(default_factory=list)
    engine: str = ""
    engine_reason: str = ""
    transcript_source: str = ""

    @property
    def human_turns(self) -> list[CallTurn]:
        return [t for t in self.transcript if t.speaker == "human"]

    @classmethod
    def from_result(cls, result: ToolResult) -> CallRecord:
        d = result.structured or {}
        turns = []
        for t in _list(d.get("transcript")):
            if isinstance(t, dict):
                turns.append(
                    CallTurn(
                        speaker=str(t.get("speaker", "")),
                        text=str(t.get("text", "")),
                        at=str(t.get("at", "")),
                        index=_opt_int(t.get("index")),
                        correction=_dict(t.get("correction")) or None,
                    )
                )
        return cls(
            call_id=str(d.get("call_id", "")),
            status=str(d.get("status", "")),
            transcript=turns,
            summary=str(d.get("summary", "")),
            practice=_dict(d.get("practice")) or None,
            corrections=[c for c in _list(d.get("corrections")) if isinstance(c, dict)],
            engine=str(d.get("engine", "")),
            engine_reason=str(d.get("engine_reason", "")),
            transcript_source=str(d.get("transcript_source", "")),
        )


# -- the one-call analysis --------------------------------------------------

DEFAULT_TARGET_ACCENT = "en-GB"

# A recording whose attachment length and measured length differ by more than this many
# seconds AND this share is flagged as possibly cut short (an Android recorder can truncate).
DURATION_TOLERANCE_S = 2.0
DURATION_TOLERANCE_SHARE = 0.25


@dataclass
class VoiceAnalysis:
    """Everything the analysis tools returned for one voice message.

    A part that failed is ``None`` and its reason is in ``errors`` (a failed part never
    discards the others). ``accent_median`` and ``accent_iqr`` are the numbers to report;
    when ``accent_uncertain`` is True there is no score, only ``accent.uncertain_range``.
    """

    conversation_id: str
    message_id: str
    target_accent: str
    transcript: str | None = None
    transcript_lang: str | None = None
    fluency: FluencyResult | None = None
    pronunciation: PronunciationResult | None = None
    accent: AccentResult | None = None
    errors: dict[str, str] = field(default_factory=dict)
    attachment_duration_s: float | None = None

    @property
    def accent_median(self) -> int | None:
        return self.accent.median if self.accent else None

    @property
    def accent_iqr(self) -> int | None:
        return self.accent.iqr if self.accent else None

    @property
    def accent_uncertain(self) -> bool:
        return bool(self.accent and self.accent.uncertain)

    @property
    def recording_quality(self) -> RecordingQuality | None:
        return self.accent.recording_quality if self.accent else None

    @property
    def pitch_png(self) -> bytes | None:
        return self.accent.pitch_png if self.accent else None

    @property
    def passage(self) -> PassageBlock | None:
        """The Accent check block (information only), when ``analyze_voice(passage=True)``."""
        return self.accent.passage if self.accent else None

    @property
    def accent_passes_ok(self) -> int | None:
        s = self.accent.spread if self.accent else None
        return s.passes_ok if s else None

    @property
    def possibly_truncated(self) -> bool | None:
        """True when the stored attachment length and the measured speech length disagree
        enough that the file may have been cut short; None when either is unknown."""
        a, b = (
            self.attachment_duration_s,
            (self.fluency.recording_seconds if self.fluency else None),
        )
        if not a or not b:
            return None
        diff = abs(a - b)
        return diff > DURATION_TOLERANCE_S and diff > DURATION_TOLERANCE_SHARE * max(a, b)

    @property
    def error_rates(self) -> dict[str, Any]:
        """Error-count fields, each from a tool's own fields. ``word_mismatch_rate`` is the one
        derived value: words not heard, said as a different word, or extra, over the target
        words (an approximation from a recognizer, not a phoneme-level error rate)."""
        out: dict[str, Any] = {}
        p = self.pronunciation
        if p is not None:
            total = len(p.words)
            not_heard = p.count_issue("not_heard")
            different = p.count_issue("different_word")
            out.update(
                pronunciation_overall_score=p.overall_score,
                target_words=total,
                words_not_heard=not_heard,
                words_different=different,
                extra_words=len(p.extra_words),
                worst_words=list(p.worst_words),
                word_mismatch_rate=round((not_heard + different + len(p.extra_words)) / total, 3)
                if total
                else None,
            )
        f = self.fluency
        if f is not None:
            out.update(
                filled_pauses=f.filled_pause_count,
                self_repairs=f.self_repair_count,
                long_pauses_1s_or_more=f.long_pause_count,
                words_per_minute=f.words_per_minute,
            )
        return out

    @property
    def warnings(self) -> list[str]:
        """Things to tell the learner before the score."""
        out: list[str] = []
        if self.possibly_truncated:
            out.append(
                "the recording may have been cut short (stored length %.1f s, measured %.1f s): "
                "ask for a new one"
                % (self.attachment_duration_s or 0.0, self.fluency.recording_seconds or 0.0)  # type: ignore[union-attr]
            )
        rq = self.recording_quality
        if rq is not None:
            if rq.is_poor:
                out.append("poor recording quality: the score is weaker than usual")
            out.extend(rq.tips)
        p = self.passage
        if p is not None:
            if p.note:
                out.append("accent check measurements: " + p.note)
            if p.alignment is not None and not p.alignment.aligned:
                out.append(
                    "the recording did not fit the paragraph (%s): ask for it to be read in full"
                    % (p.alignment.reason or "not aligned")
                )
            if p.intelligibility is not None and p.intelligibility.level == "low":
                out.append("low intelligibility: " + "; ".join(p.intelligibility.tips[:2]))
        if self.accent_uncertain:
            out.append("the accent could not be scored reliably: report the range, not one number")
        return out


def resolve_voice_attachment(
    result: ToolResult, via_message: bool
) -> tuple[str | None, float | None]:
    """``(attachment_id, seconds)`` of the voice recording, from ``get_message`` (its first
    attachment: ``id``, ``duration_ms``) or from ``get_attachment`` (``duration_ms``)."""
    data = result.structured or {}
    att_id: str | None = None
    if via_message:
        atts = [a for a in _list(data.get("attachments")) if isinstance(a, dict)]
        data = atts[0] if atts else {}
        att_id = str(data["id"]) if data.get("id") else None
    ms = _opt_float(data.get("duration_ms"))
    return att_id, (round(ms / 1000.0, 2) if ms else None)


def target_lang(target_accent: str) -> str:
    """The BCP-47 language the assessments take for an accent target (en-GB -> en-GB)."""
    return target_accent or DEFAULT_TARGET_ACCENT


def check_target_accent(target_accent: str) -> str:
    if target_accent not in ("en-GB", "en-US"):
        from .errors import ConfigError

        raise ConfigError('target_accent must be "en-GB" or "en-US"')
    return target_accent


def check_target_text(target_text: str) -> str:
    """``assess_pronunciation`` takes up to 2000 words / 14000 characters; refuse more before
    spending a call."""
    from .errors import ConfigError

    if not target_text.strip():
        raise ConfigError("target_text is empty")
    if len(target_text) > MAX_TARGET_CHARS or len(target_text.split()) > MAX_TARGET_WORDS:
        raise ConfigError(
            "target_text is too long: at most %d words / %d characters"
            % (MAX_TARGET_WORDS, MAX_TARGET_CHARS)
        )
    return target_text


def voice_args(
    conversation_id: str, message_id: str | None, attachment_id: str | None
) -> dict[str, Any]:
    if not (message_id or attachment_id):
        from .errors import ConfigError

        raise ConfigError("give message_id or attachment_id")
    return {
        "conversation_id": conversation_id,
        "message_id": message_id,
        "attachment_id": attachment_id,
    }


def attachment_lookup(
    conversation_id: str, message_id: str, attachment_id: str | None
) -> tuple[str, dict[str, Any], bool]:
    """The cheap lookup that finds the recording's attachment id and stored length:
    ``(tool, arguments, via_message)``."""
    if attachment_id:
        return (
            "get_attachment",
            {"conversation_id": conversation_id, "attachment_id": attachment_id},
            False,
        )
    return "get_message", {"conversation_id": conversation_id, "message_id": message_id}, True


def analysis_jobs(
    conversation_id: str,
    message_id: str,
    reference_text: str | None,
    target_accent: str,
    spoken: str,
    include_pitch_image: bool,
    passage: bool = False,
) -> dict[str, tuple[str, dict[str, Any]]]:
    """The assessment calls ``analyze_voice`` runs in parallel, keyed by result part."""
    base = {"conversation_id": conversation_id, "message_id": message_id}
    jobs: dict[str, tuple[str, dict[str, Any]]] = {
        "fluency": ("assess_fluency", {**base, "lang": spoken}),
        "accent": (
            "assess_accent",
            {
                **base,
                "target_accent": target_accent,
                "reference_text": None if passage else reference_text,
                "passage": PASSAGE_STELLA if passage else None,
                "include_pitch_image": include_pitch_image or None,
            },
        ),
    }
    if reference_text:
        check_target_text(reference_text)
        jobs["pronunciation"] = (
            "assess_pronunciation",
            {**base, "target_text": reference_text, "lang": spoken},
        )
    return jobs


def build_analysis(
    conversation_id: str,
    message_id: str,
    target_accent: str,
    parts: dict[str, Any],
    errors: dict[str, str],
    attachment_seconds: float | None = None,
) -> VoiceAnalysis:
    """Assemble a VoiceAnalysis from the raw ToolResults keyed transcript / fluency /
    pronunciation / accent (a part may be missing)."""
    out = VoiceAnalysis(
        conversation_id=conversation_id,
        message_id=message_id,
        target_accent=target_accent,
        errors=dict(errors),
    )
    t = parts.get("transcript")
    if t is not None:
        out.transcript = t.text
        lang = (t.structured or {}).get("source_lang")
        out.transcript_lang = lang if isinstance(lang, str) and lang else None
    if parts.get("fluency") is not None:
        out.fluency = FluencyResult.from_result(parts["fluency"])
    if parts.get("pronunciation") is not None:
        out.pronunciation = PronunciationResult.from_result(parts["pronunciation"])
    if parts.get("accent") is not None:
        out.accent = AccentResult.from_result(parts["accent"])
    out.attachment_duration_s = attachment_seconds
    return out


# -- tool methods (mixed into Client / AsyncClient) -------------------------


def _accent_args(
    conversation_id: str,
    message_id: str | None,
    attachment_id: str | None,
    target_accent: str,
    reference_text: str | None,
    include_pitch_image: bool,
    passage: bool = False,
) -> dict[str, Any]:
    args = voice_args(conversation_id, message_id, attachment_id)
    args.update(
        target_accent=check_target_accent(target_accent),
        reference_text=None if passage else reference_text,
        passage=PASSAGE_STELLA if passage else None,
        include_pitch_image=include_pitch_image or None,
    )
    return args


def _speak_args(
    conversation_id: str,
    text: str,
    voice: str | None,
    lang: str | None,
    style: str | None,
    speed: float | None,
    word_by_word: bool,
    reply_to_id: str | None,
    caption: str | None,
    topic_id: str | None,
    silent: bool | None,
    client_message_id: str | None,
    model_name: str | None,
) -> dict[str, Any]:
    from .errors import ConfigError

    if speed is not None and not 0.5 <= speed <= 1.5:
        raise ConfigError("speed must be between 0.5 and 1.5")
    return {
        "conversation_id": conversation_id,
        "text": text,
        "voice": voice,
        "lang": lang,
        "style": style,
        "speed": speed,
        "mode": "word_by_word" if word_by_word else None,
        "reply_to_id": reply_to_id,
        "caption": caption,
        "topic_id": topic_id,
        "silent": silent,
        "client_message_id": client_message_id,
        "model_name": model_name,
    }


def _correction_args(
    conversation_id: str | None,
    reply_to_id: str | None,
    call_id: str | None,
    turn_index: int | None,
    corrected_text: str,
    notes: list[dict[str, Any]] | None,
    model_name: str | None,
    add_to_deck: bool | None = None,
) -> dict[str, Any]:
    from .errors import ConfigError

    if call_id and (conversation_id or reply_to_id):
        raise ConfigError("name one target: call_id + turn_index, or conversation_id + reply_to_id")
    if call_id and turn_index is None:
        raise ConfigError(
            "turn_index is required with call_id (the `index` of a human turn in get_call)"
        )
    if not call_id and not (conversation_id and reply_to_id):
        raise ConfigError("give conversation_id + reply_to_id, or call_id + turn_index")
    return {
        "conversation_id": conversation_id,
        "reply_to_id": reply_to_id,
        "call_id": call_id,
        "turn_index": turn_index,
        "corrected_text": corrected_text,
        "notes": notes,
        "add_to_deck": add_to_deck,
        "model_name": model_name,
    }


class LearningMixin:
    """Sync helpers for the learning tools (mixed into :class:`Client`)."""

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        raise NotImplementedError  # provided by Client

    def assess_accent_typed(
        self,
        conversation_id: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        reference_text: str | None = None,
        include_pitch_image: bool = False,
        passage: bool = False,
    ) -> AccentResult:
        """``assess_accent``: median score and spread, marker votes, ``uncertain``,
        the pitch picture when asked for. ``passage=True`` is Accent check mode (see
        :meth:`accent_check`); it takes no ``reference_text``."""
        res = self.call_tool(
            "assess_accent",
            _accent_args(
                conversation_id,
                message_id,
                attachment_id,
                target_accent,
                reference_text,
                include_pitch_image,
                passage,
            ),
        )
        return AccentResult.from_result(res)

    def assess_pronunciation_typed(
        self,
        conversation_id: str,
        target_text: str,
        lang: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
    ) -> PronunciationResult:
        """``assess_pronunciation``: give the WHOLE text the learner read (up to 2000 words /
        14000 characters, aligned in full; a cut makes later words count as extra)."""
        args = voice_args(conversation_id, message_id, attachment_id)
        args.update(target_text=check_target_text(target_text), lang=lang)
        return PronunciationResult.from_result(self.call_tool("assess_pronunciation", args))

    def assess_fluency_typed(
        self,
        conversation_id: str,
        lang: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
    ) -> FluencyResult:
        """``assess_fluency``: speed, pauses, fillers and self-repairs, no target text."""
        args = voice_args(conversation_id, message_id, attachment_id)
        args["lang"] = lang
        return FluencyResult.from_result(self.call_tool("assess_fluency", args))

    def transcribe_voice_text(
        self, conversation_id: str, attachment_id: str
    ) -> tuple[str, str | None]:
        """``transcribe_voice`` (a last resort for programs that cannot listen themselves):
        returns ``(text, source_lang)``."""
        res = self.call_tool(
            "transcribe_voice",
            {
                "conversation_id": conversation_id,
                "attachment_id": attachment_id,
                "confirm_cannot_process_audio": True,
            },
        )
        lang = (res.structured or {}).get("source_lang")
        return res.text, lang if isinstance(lang, str) and lang else None

    def send_correction_typed(
        self,
        corrected_text: str,
        *,
        conversation_id: str | None = None,
        reply_to_id: str | None = None,
        call_id: str | None = None,
        turn_index: int | None = None,
        notes: list[dict[str, Any]] | None = None,
        model_name: str | None = None,
        add_to_deck: bool | None = None,
    ) -> CorrectionResult:
        """``send_correction`` as track changes. Targets (exactly one): a written message
        (``conversation_id`` + ``reply_to_id``), a voice message (the same, with the voice
        message as ``reply_to_id``) or one human turn of a call you placed (``call_id`` +
        ``turn_index``, the ``index`` in :class:`CallRecord`). The server reads the original
        itself; send the WHOLE corrected text. The last two targets need a server that has
        them; an older one refuses with a ToolError. Every correction also files a flashcard in the
        learner's "My mistakes" deck; ``add_to_deck=False`` opts out and the result's
        ``deck_card`` says what happened."""
        args = _correction_args(
            conversation_id,
            reply_to_id,
            call_id,
            turn_index,
            corrected_text,
            notes,
            model_name,
            add_to_deck,
        )
        return CorrectionResult.from_result(self.call_tool("send_correction", args))

    def accent_check(
        self,
        conversation_id: str,
        message_id: str,
        *,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        include_pitch_image: bool = False,
    ) -> AccentResult:
        """Accent check: the learner read the fixed diagnostic paragraph once, in full and in
        order (its text is in the ``assess_accent`` tool description). The score is the usual
        median of the model passes; ``result.passage`` adds ``recording_quality``,
        ``intelligibility``, ``alignment`` and per-marker ``coverage``, which are information
        only and never change the score."""
        return self.assess_accent_typed(
            conversation_id,
            message_id=message_id,
            target_accent=target_accent,
            include_pitch_image=include_pitch_image,
            passage=True,
        )

    def list_voices_typed(self) -> VoiceCatalog:
        """``list_voices``: the voices ``send_voice`` can speak with and a British-English set."""
        return VoiceCatalog.from_result(self.call_tool("list_voices", {}))

    def speak(
        self,
        conversation_id: str,
        text: str,
        *,
        voice: str | None = None,
        lang: str | None = None,
        style: str | None = None,
        speed: float | None = None,
        word_by_word: bool = False,
        reply_to_id: str | None = None,
        caption: str | None = None,
        topic_id: str | None = None,
        silent: bool | None = None,
        client_message_id: str | None = None,
        model_name: str | None = None,
    ) -> ToolResult:
        """``send_voice`` with every option the server takes. A voice has no fixed accent: for
        British English pass ``lang="en-GB"`` with one of ``list_voices_typed().british``.
        ``speed`` is 0.5 to 1.5; ``word_by_word`` leaves silence after each word for repeating."""
        return self.call_tool(
            "send_voice",
            _speak_args(
                conversation_id,
                text,
                voice,
                lang,
                style,
                speed,
                word_by_word,
                reply_to_id,
                caption,
                topic_id,
                silent,
                client_message_id,
                model_name,
            ),
        )

    def make_deck(
        self,
        conversation_id: str,
        title: str,
        cards: list[dict[str, Any]],
        *,
        lang: str | None = None,
        owner_username: str | None = None,
        topic_id: str | None = None,
    ) -> dict[str, Any]:
        """``create_deck`` then ``add_cards`` (cards: ``{front, back, front_lang?, back_lang?,
        say?}``, up to the server's per-call limit). Returns ``{deck_id, added, deck_total, ...}``.
        Not retried after an uncertain failure: repeating ``add_cards`` adds the cards again."""
        deck = self.call_tool(
            "create_deck",
            {
                "conversation_id": conversation_id,
                "title": title,
                "lang": lang,
                "owner_username": owner_username,
                "topic_id": topic_id,
            },
        ).data
        deck_id = deck["deck_id"]
        added = self.call_tool("add_cards", {"deck_id": deck_id, "cards": cards}).data
        return {**deck, **(added if isinstance(added, dict) else {})}

    def add_words_typed(
        self,
        conversation_id: str,
        words: list[dict[str, Any]],
        *,
        lang: str | None = None,
        meaning_lang: str | None = None,
        lesson_label: str | None = None,
        owner_username: str | None = None,
        no_card: bool | None = None,
    ) -> ToolResult:
        """``add_words``: up to 100 words per call (call once per batch, not per word)."""
        return self.call_tool(
            "add_words",
            {
                "conversation_id": conversation_id,
                "words": words,
                "lang": lang,
                "meaning_lang": meaning_lang,
                "lesson_label": lesson_label,
                "owner_username": owner_username,
                "no_card": no_card,
            },
        )

    def start_practice_call(
        self,
        conversation_id: str,
        lang: str,
        *,
        topic: str,
        level: str | None = None,
        minutes: int = 10,
        correction: str = "live",
        questions: list[str] | None = None,
        model_name: str | None = None,
    ) -> str:
        """Place a spoken practice call (``call`` with ``mode="practice"``) and return the
        call id. ``topic`` is the situation to talk about, ``level`` the learner's level and
        interests; ``correction`` is ``"live"`` or ``"end"``. Then poll :meth:`get_call_typed`.
        The call ends when the learner hangs up, when the clock runs out, or when the question
        list is done and time is nearly over; the voice does not hang up on its own because it
        feels the goal is met, so an early end means the list was finished or someone dropped.
        If the voice escalates a question to you, answer within ``ESCALATION_WINDOW_S`` seconds."""
        brief: dict[str, Any] = {"goal": topic, "context": level, "questions": questions}
        res = self.call_tool(
            "call",
            {
                "conversation_id": conversation_id,
                "mode": "practice",
                "lang": lang,
                "minutes": minutes,
                "correction": correction,
                "brief": {k: v for k, v in brief.items() if v is not None},
                "model_name": model_name,
            },
        )
        return str((res.structured or {}).get("call_id", ""))

    def get_call_typed(self, call_id: str) -> CallRecord:
        """``get_call``: status, human/voice turns (with ``index`` and any correction),
        and, for a practice call, the live corrections."""
        return CallRecord.from_result(self.call_tool("get_call", {"call_id": call_id}))

    def analyze_voice(
        self,
        conversation_id: str,
        message_id: str,
        reference_text: str | None = None,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        *,
        attachment_id: str | None = None,
        lang: str | None = None,
        include_pitch_image: bool = True,
        with_transcript: bool = True,
        passage: bool = False,
        max_workers: int = 4,
    ) -> VoiceAnalysis:
        """Run the analysis tools for one voice message IN PARALLEL and return one object.

        Runs ``transcribe_voice`` (set ``with_transcript=False`` to skip it; the accent
        result still carries ``heard_text``), ``assess_fluency``, ``assess_accent`` (with
        the pitch picture) and ``assess_pronunciation`` when ``reference_text`` is given.
        ``passage=True`` runs the accent part as an Accent check (the learner read the fixed
        paragraph; see :meth:`accent_check`): ``reference_text`` is then only for the
        pronunciation part, and ``result.passage`` carries the information-only measurements.
        Before them one cheap lookup finds the recording's attachment id and stored length
        (``get_message``, which marks the message read; pass ``attachment_id`` to use
        ``get_attachment`` instead). A part that fails is left ``None`` and its reason goes
        in ``errors``; the rest is still returned. Each analysis call may take up to about
        3 minutes (``analysis_timeout``).
        """
        from concurrent.futures import ThreadPoolExecutor

        check_target_accent(target_accent)
        spoken = lang or target_lang(target_accent)
        jobs = analysis_jobs(
            conversation_id,
            message_id,
            reference_text,
            target_accent,
            spoken,
            include_pitch_image,
            passage,
        )
        parts: dict[str, ToolResult] = {}
        errs: dict[str, str] = {}
        att_id, seconds = attachment_id, None
        try:
            tool, args, via_message = attachment_lookup(conversation_id, message_id, attachment_id)
            found, seconds = resolve_voice_attachment(self.call_tool(tool, args), via_message)
            att_id = attachment_id or found
        except Exception as e:  # noqa: BLE001 - the assessments below do not need it
            errs["attachment"] = "%s: %s" % (type(e).__name__, e)

        def run(key: str) -> None:
            name, args = jobs[key]
            try:
                parts[key] = self.call_tool(name, args)
            except Exception as e:  # noqa: BLE001 - one failed part must not lose the others
                errs[key] = "%s: %s" % (type(e).__name__, e)

        def run_transcript() -> None:
            try:
                if not att_id:
                    raise ValueError("no attachment id for this message")
                text, src = self.transcribe_voice_text(conversation_id, att_id)
                parts["transcript"] = ToolResult(text=text, structured={"source_lang": src})
            except Exception as e:  # noqa: BLE001
                errs["transcript"] = "%s: %s" % (type(e).__name__, e)

        with ThreadPoolExecutor(max_workers=max(1, max_workers)) as pool:
            futures = [pool.submit(run, k) for k in jobs]
            if with_transcript:
                futures.append(pool.submit(run_transcript))
            for f in futures:
                f.result()
        return build_analysis(conversation_id, message_id, target_accent, parts, errs, seconds)


class AsyncLearningMixin:
    """Async twin of :class:`LearningMixin` (mixed into :class:`AsyncClient`)."""

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> ToolResult:
        raise NotImplementedError  # provided by AsyncClient

    async def assess_accent_typed(
        self,
        conversation_id: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        reference_text: str | None = None,
        include_pitch_image: bool = False,
        passage: bool = False,
    ) -> AccentResult:
        res = await self.call_tool(
            "assess_accent",
            _accent_args(
                conversation_id,
                message_id,
                attachment_id,
                target_accent,
                reference_text,
                include_pitch_image,
                passage,
            ),
        )
        return AccentResult.from_result(res)

    async def assess_pronunciation_typed(
        self,
        conversation_id: str,
        target_text: str,
        lang: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
    ) -> PronunciationResult:
        args = voice_args(conversation_id, message_id, attachment_id)
        args.update(target_text=check_target_text(target_text), lang=lang)
        return PronunciationResult.from_result(await self.call_tool("assess_pronunciation", args))

    async def assess_fluency_typed(
        self,
        conversation_id: str,
        lang: str,
        *,
        message_id: str | None = None,
        attachment_id: str | None = None,
    ) -> FluencyResult:
        args = voice_args(conversation_id, message_id, attachment_id)
        args["lang"] = lang
        return FluencyResult.from_result(await self.call_tool("assess_fluency", args))

    async def transcribe_voice_text(
        self, conversation_id: str, attachment_id: str
    ) -> tuple[str, str | None]:
        res = await self.call_tool(
            "transcribe_voice",
            {
                "conversation_id": conversation_id,
                "attachment_id": attachment_id,
                "confirm_cannot_process_audio": True,
            },
        )
        lang = (res.structured or {}).get("source_lang")
        return res.text, lang if isinstance(lang, str) and lang else None

    async def send_correction_typed(
        self,
        corrected_text: str,
        *,
        conversation_id: str | None = None,
        reply_to_id: str | None = None,
        call_id: str | None = None,
        turn_index: int | None = None,
        notes: list[dict[str, Any]] | None = None,
        model_name: str | None = None,
        add_to_deck: bool | None = None,
    ) -> CorrectionResult:
        args = _correction_args(
            conversation_id,
            reply_to_id,
            call_id,
            turn_index,
            corrected_text,
            notes,
            model_name,
            add_to_deck,
        )
        return CorrectionResult.from_result(await self.call_tool("send_correction", args))

    async def accent_check(
        self,
        conversation_id: str,
        message_id: str,
        *,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        include_pitch_image: bool = False,
    ) -> AccentResult:
        """Accent check: the learner read the fixed diagnostic paragraph once, in full and in
        order (its text is in the ``assess_accent`` tool description). The score is the usual
        median of the model passes; ``result.passage`` adds ``recording_quality``,
        ``intelligibility``, ``alignment`` and per-marker ``coverage``, which are information
        only and never change the score."""
        return await self.assess_accent_typed(
            conversation_id,
            message_id=message_id,
            target_accent=target_accent,
            include_pitch_image=include_pitch_image,
            passage=True,
        )

    async def list_voices_typed(self) -> VoiceCatalog:
        """``list_voices``: the voices ``send_voice`` can speak with and a British-English set."""
        return VoiceCatalog.from_result(await self.call_tool("list_voices", {}))

    async def speak(
        self,
        conversation_id: str,
        text: str,
        *,
        voice: str | None = None,
        lang: str | None = None,
        style: str | None = None,
        speed: float | None = None,
        word_by_word: bool = False,
        reply_to_id: str | None = None,
        caption: str | None = None,
        topic_id: str | None = None,
        silent: bool | None = None,
        client_message_id: str | None = None,
        model_name: str | None = None,
    ) -> ToolResult:
        """``send_voice`` with every option the server takes. A voice has no fixed accent: for
        British English pass ``lang="en-GB"`` with one of ``list_voices_typed().british``.
        ``speed`` is 0.5 to 1.5; ``word_by_word`` leaves silence after each word for repeating."""
        return await self.call_tool(
            "send_voice",
            _speak_args(
                conversation_id,
                text,
                voice,
                lang,
                style,
                speed,
                word_by_word,
                reply_to_id,
                caption,
                topic_id,
                silent,
                client_message_id,
                model_name,
            ),
        )

    async def make_deck(
        self,
        conversation_id: str,
        title: str,
        cards: list[dict[str, Any]],
        *,
        lang: str | None = None,
        owner_username: str | None = None,
        topic_id: str | None = None,
    ) -> dict[str, Any]:
        deck = (
            await self.call_tool(
                "create_deck",
                {
                    "conversation_id": conversation_id,
                    "title": title,
                    "lang": lang,
                    "owner_username": owner_username,
                    "topic_id": topic_id,
                },
            )
        ).data
        added = (
            await self.call_tool("add_cards", {"deck_id": deck["deck_id"], "cards": cards})
        ).data
        return {**deck, **(added if isinstance(added, dict) else {})}

    async def add_words_typed(
        self,
        conversation_id: str,
        words: list[dict[str, Any]],
        *,
        lang: str | None = None,
        meaning_lang: str | None = None,
        lesson_label: str | None = None,
        owner_username: str | None = None,
        no_card: bool | None = None,
    ) -> ToolResult:
        return await self.call_tool(
            "add_words",
            {
                "conversation_id": conversation_id,
                "words": words,
                "lang": lang,
                "meaning_lang": meaning_lang,
                "lesson_label": lesson_label,
                "owner_username": owner_username,
                "no_card": no_card,
            },
        )

    async def start_practice_call(
        self,
        conversation_id: str,
        lang: str,
        *,
        topic: str,
        level: str | None = None,
        minutes: int = 10,
        correction: str = "live",
        questions: list[str] | None = None,
        model_name: str | None = None,
    ) -> str:
        brief: dict[str, Any] = {"goal": topic, "context": level, "questions": questions}
        res = await self.call_tool(
            "call",
            {
                "conversation_id": conversation_id,
                "mode": "practice",
                "lang": lang,
                "minutes": minutes,
                "correction": correction,
                "brief": {k: v for k, v in brief.items() if v is not None},
                "model_name": model_name,
            },
        )
        return str((res.structured or {}).get("call_id", ""))

    async def get_call_typed(self, call_id: str) -> CallRecord:
        return CallRecord.from_result(await self.call_tool("get_call", {"call_id": call_id}))

    async def analyze_voice(
        self,
        conversation_id: str,
        message_id: str,
        reference_text: str | None = None,
        target_accent: str = DEFAULT_TARGET_ACCENT,
        *,
        attachment_id: str | None = None,
        lang: str | None = None,
        include_pitch_image: bool = True,
        with_transcript: bool = True,
        passage: bool = False,
    ) -> VoiceAnalysis:
        """Async :meth:`LearningMixin.analyze_voice`: the tools run concurrently."""
        import asyncio

        check_target_accent(target_accent)
        spoken = lang or target_lang(target_accent)
        jobs = analysis_jobs(
            conversation_id,
            message_id,
            reference_text,
            target_accent,
            spoken,
            include_pitch_image,
            passage,
        )
        parts: dict[str, ToolResult] = {}
        errs: dict[str, str] = {}
        att_id, seconds = attachment_id, None
        try:
            tool, args, via_message = attachment_lookup(conversation_id, message_id, attachment_id)
            found, seconds = resolve_voice_attachment(await self.call_tool(tool, args), via_message)
            att_id = attachment_id or found
        except Exception as e:  # noqa: BLE001
            errs["attachment"] = "%s: %s" % (type(e).__name__, e)

        async def run(key: str) -> None:
            name, args = jobs[key]
            try:
                parts[key] = await self.call_tool(name, args)
            except Exception as e:  # noqa: BLE001
                errs[key] = "%s: %s" % (type(e).__name__, e)

        async def run_transcript() -> None:
            try:
                if not att_id:
                    raise ValueError("no attachment id for this message")
                text, src = await self.transcribe_voice_text(conversation_id, att_id)
                parts["transcript"] = ToolResult(text=text, structured={"source_lang": src})
            except Exception as e:  # noqa: BLE001
                errs["transcript"] = "%s: %s" % (type(e).__name__, e)

        tasks = [run(k) for k in jobs]
        if with_transcript:
            tasks.append(run_transcript())
        await asyncio.gather(*tasks)
        return build_analysis(conversation_id, message_id, target_accent, parts, errs, seconds)
