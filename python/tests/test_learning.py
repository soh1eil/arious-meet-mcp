"""Typed learning helpers against an in-process fake server (httpx.MockTransport)."""

import base64
import json

import httpx
import pytest

from arious_meet_mcp import (
    AccentResult,
    AsyncClient,
    CallRecord,
    Client,
    ConfigError,
    RecordingQuality,
    ToolError,
)

PNG = b"\x89PNG\r\n\x1a\nfake"

ACCENT = {
    "attachment_id": "att1",
    "accent": {
        "target_accent": "en-GB",
        "accent_similarity": 52,
        "uncertain": False,
        "accent_similarity_spread": {
            "passes": 5,
            "passes_requested": 5,
            "scores": [44, 48, 52, 55, 60],
            "min": 44,
            "max": 60,
            "median": 52,
            "q1": 48,
            "q3": 55,
            "iqr": 7,
            "uncertain": False,
        },
        "closest_accent": "Persian-accented English",
        "heard_text": "I can't ask her to start the car",
        "markers": [
            {
                "id": "trap_bath",
                "label": "TRAP-BATH",
                "status": "non_native",
                "evidence": ["ask"],
                "tip": "long a",
                "vote": "non_native 4/5",
                "votes": {"non_native": 4, "mixed": 1},
                "agreement": 0.8,
                "median_status": "non_native",
                "contested": False,
            },
            {
                "id": "th",
                "label": "th",
                "status": "mixed",
                "evidence": ["the"],
                "tip": "",
                "vote": "mixed 3/5",
                "agreement": 0.5,
                "contested": True,
            },
            {"id": "goat", "label": "GOAT", "status": "not_heard", "evidence": [], "tip": ""},
        ],
        "prosody": {"dsp": {"f0_mean_hz": 180}, "model": {}, "source": "x"},
        "l1_flags": [],
        "pitch_image": {"mime_type": "image/png", "reference": "native_tts"},
        "recording_quality": {
            "snr_db": 21.5,
            "clipping_pct": 0.0,
            "frames_kept_pct": 88.0,
            "level_db": -20.0,
            "mic_distance": "ok",
            "reverb": "low",
            "reliable": True,
            "tips": [],
        },
        "limits": "an estimate",
    },
}
UNCERTAIN = {
    "attachment_id": "att1",
    "accent": {
        "target_accent": "en-GB",
        "accent_similarity": None,
        "uncertain": True,
        "uncertain_range": {
            "median": 50,
            "q1": 38,
            "q3": 62,
            "min": 30,
            "max": 70,
            "reason": "the passes disagree",
        },
        "accent_similarity_spread": {
            "passes": 5,
            "scores": [30, 38, 50, 62, 70],
            "median": 50,
            "q1": 38,
            "q3": 62,
            "iqr": 24,
            "uncertain": True,
        },
        "markers": [],
    },
}
FLUENCY = {
    "attachment_id": "att1",
    "fluency": {
        "lang": "en-GB",
        "words": 8,
        "words_per_minute": 96.0,
        "total_seconds": 5.0,
        "speaking_seconds": 4.0,
        "speaking_ratio": 0.8,
        "recording_seconds": 5.0,
        "silent_pauses": {"count": 2, "long_count_1s_or_more": 1},
        "filled_pauses": {"count": 3, "forms": ["um"]},
        "self_repairs": {"count": 1, "listed": []},
    },
}
PRON = {
    "attachment_id": "att1",
    "assessment": {
        "lang": "en-GB",
        "overall_score": 71,
        "words": [
            {"index": 0, "target": "I", "heard": "I", "score": 95},
            {
                "index": 1,
                "target": "cant",
                "heard": "",
                "score": 10,
                "issues": [{"code": "not_heard", "note": "n"}],
            },
            {
                "index": 2,
                "target": "ask",
                "heard": "arks",
                "score": 40,
                "issues": [{"code": "different_word", "note": "n"}],
            },
            {"index": 3, "target": "her", "heard": "her", "score": 90},
        ],
        "worst_words": ["cant", "ask"],
        "extra_words": ["uh"],
        "word_confidence": True,
    },
}
MESSAGE = {
    "id": "m1",
    "conversation_id": "c1",
    "attachments": [{"id": "att1", "kind": "audio", "duration_ms": 5200}],
}


class Fake:
    def __init__(self, accent=ACCENT, fail=()):
        self.calls = []
        self.timeouts = {}
        self.accent = accent
        self.fail = set(fail)

    def tool(self, name, args):
        if name in self.fail:
            return {"content": [{"type": "text", "text": "boom"}], "isError": True}
        if name == "assess_accent":
            content = [{"type": "text", "text": "accent"}]
            if args.get("include_pitch_image"):
                content.append(
                    {
                        "type": "image",
                        "data": base64.b64encode(PNG).decode(),
                        "mimeType": "image/png",
                    }
                )
            return {"content": content, "structuredContent": self.accent}
        table = {
            "assess_fluency": FLUENCY,
            "assess_pronunciation": PRON,
            "get_message": MESSAGE,
            "get_attachment": {"duration_ms": 5200, "url": "u"},
            "send_correction": {
                "message_id": "m2",
                "conversation_id": "c1",
                "changes": 2,
                "correction": {"ops": []},
                "deck_card": {"filed": True, "action": "added", "deck_id": "d9", "card_id": "k1"},
            },
            "list_voices": {
                "voices": [
                    {"voice": "Kore", "gender": "female", "character": "firm", "age": "adult"},
                    {
                        "voice": "Puck",
                        "gender": "male",
                        "character": "upbeat",
                        "age": "young",
                        "british_pick": True,
                        "timbre": "light",
                    },
                ],
                "british": [{"voice": "Puck", "british_pick": True, "timbre": "light"}],
                "default_voice": "Kore",
                "british_lang": "en-GB",
                "note": "n",
            },
            "send_voice": {"message_id": "v1"},
            "create_deck": {"deck_id": "d1", "title": "T"},
            "add_cards": {"deck_id": "d1", "added": 2, "deck_total": 2},
            "add_words": {"added": 1},
            "call": {"call_id": "call1", "status": "ringing"},
            "get_call": {
                "call_id": "call1",
                "status": "ended",
                "transcript": [
                    {"index": 0, "speaker": "voice", "text": "Hola", "at": "t"},
                    {
                        "index": 1,
                        "speaker": "human",
                        "text": "yo quiero",
                        "at": "t",
                        "correction": {"ops": []},
                    },
                ],
                "practice": {"lang": "es-ES", "correction": "live"},
                "corrections": [{"said": "yo quiero", "corrected": "quiero", "at": "t"}],
            },
        }
        if name == "transcribe_voice":
            return {
                "content": [{"type": "text", "text": "I can't ask her"}],
                "structuredContent": {"attachment_id": "att1", "source_lang": "en"},
            }
        if name in table:
            return {"content": [{"type": "text", "text": "ok"}], "structuredContent": table[name]}
        return {"content": [{"type": "text", "text": "no such tool"}], "isError": True}

    def handler(self, request):
        body = json.loads(request.content)
        method = body.get("method")
        if method == "notifications/initialized":
            return httpx.Response(202)
        if method == "initialize":
            result = {"serverInfo": {"name": "fake"}, "capabilities": {}}
        elif method == "tools/call":
            name, args = body["params"]["name"], body["params"]["arguments"]
            self.calls.append((name, args))
            self.timeouts[name] = request.extensions["timeout"]["read"]
            result = self.tool(name, args)
        else:
            result = {}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body.get("id"), "result": result})


def client(fake, **kw):
    kw.setdefault("model_name", "Test Model")
    return Client(
        "tok", http_client=httpx.Client(transport=httpx.MockTransport(fake.handler)), **kw
    )


def aclient(fake, **kw):
    kw.setdefault("model_name", "Test Model")
    return AsyncClient(
        "tok", http_client=httpx.AsyncClient(transport=httpx.MockTransport(fake.handler)), **kw
    )


def test_accent_median_spread_votes_quality_and_picture():
    c = client(Fake())
    a = c.assess_accent_typed("c1", message_id="m1", reference_text="x", include_pitch_image=True)
    assert a.accent_similarity == 52 and a.median == 52 and a.iqr == 7 and not a.uncertain
    assert a.spread.scores == [44, 48, 52, 55, 60] and a.spread.passes == 5
    assert [m.id for m in a.firm_markers] == ["trap_bath"]  # th is contested, goat not heard
    m = a.markers[0]
    assert m.vote == "non_native 4/5" and m.votes["non_native"] == 4 and m.agreement == 0.8
    assert a.recording_quality.snr_db == 21.5 and a.recording_quality.is_poor is False
    assert a.pitch_png == PNG


def test_uncertain_accent_has_no_score_but_a_range():
    c = client(Fake(accent=UNCERTAIN))
    a = c.assess_accent_typed("c1", message_id="m1")
    assert a.uncertain and a.accent_similarity is None
    assert a.uncertain_range["q1"] == 38 and a.median == 50 and a.iqr == 24


def test_old_server_without_new_fields_still_parses():
    old = {
        "accent": {
            "target_accent": "en-GB",
            "accent_similarity": 40,
            "markers": [{"id": "th", "label": "th", "status": "mixed", "evidence": [], "tip": ""}],
        }
    }
    a = AccentResult.from_result(
        client(Fake(accent=old)).call_tool(
            "assess_accent", {"conversation_id": "c", "message_id": "m"}
        )
    )
    assert a.accent_similarity == 40 and a.spread is None and a.recording_quality is None
    assert a.median == 40 and a.markers[0].vote is None and a.markers[0].contested is False


def test_recording_quality_poor_flags():
    rq = RecordingQuality.from_wire(
        {"mic_distance": "too_far", "reliable": False, "tips": ["closer"]}
    )
    assert rq.is_poor and rq.tips == ["closer"]
    assert RecordingQuality.from_wire({}) is None


def test_analysis_tools_get_the_long_timeout_and_others_the_normal_one():
    f = Fake()
    c = client(f)
    c.assess_fluency_typed("c1", "en-GB", message_id="m1")
    c.make_deck("c1", "T", [{"front": "a", "back": "b"}])
    assert f.timeouts["assess_fluency"] == 180.0
    assert f.timeouts["create_deck"] == 60.0
    f2 = Fake()
    client(f2, timeout=10.0, analysis_timeout=300.0).assess_accent_typed("c1", message_id="m1")
    assert f2.timeouts["assess_accent"] == 300.0
    f3 = Fake()
    client(f3, timeout=400.0).assess_accent_typed("c1", message_id="m1")
    assert f3.timeouts["assess_accent"] == 400.0  # never shorter than the normal timeout


def test_arguments_are_validated_before_any_call():
    f = Fake()
    c = client(f)
    with pytest.raises(ConfigError):
        c.assess_accent_typed("c1", message_id="m1", target_accent="fr-FR")
    with pytest.raises(ConfigError):
        c.assess_fluency_typed("c1", "en-GB")  # neither message_id nor attachment_id
    with pytest.raises(ConfigError):
        c.send_correction_typed(
            "x", conversation_id="c1", reply_to_id="m", call_id="k", turn_index=0
        )
    with pytest.raises(ConfigError):
        c.send_correction_typed("x", call_id="k")
    with pytest.raises(ConfigError):
        c.send_correction_typed("x", conversation_id="c1")
    assert f.calls == []


def test_send_correction_targets_and_signing():
    f = Fake()
    c = client(f)
    r = c.send_correction_typed(
        "I can't ask her",
        conversation_id="c1",
        reply_to_id="m1",
        notes=[{"note": "a", "span": "ask"}],
    )
    assert r.message_id == "m2" and r.changes == 2
    r = c.send_correction_typed("quiero", call_id="call1", turn_index=1)
    name, args = f.calls[-1]
    assert name == "send_correction" and args == {
        "call_id": "call1",
        "turn_index": 1,
        "corrected_text": "quiero",
        "model_name": "Test Model",
    }
    assert f.calls[-2][1]["model_name"] == "Test Model"


def test_pronunciation_counts_and_fluency_fields():
    c = client(Fake())
    p = c.assess_pronunciation_typed("c1", "I cant ask her", "en-GB", message_id="m1")
    assert (
        p.overall_score == 71
        and p.count_issue("not_heard") == 1
        and p.worst_words == ["cant", "ask"]
    )
    f = c.assess_fluency_typed("c1", "en-GB", message_id="m1")
    assert f.words_per_minute == 96.0 and f.filled_pause_count == 3 and f.self_repair_count == 1
    assert f.long_pause_count == 1 and f.recording_seconds == 5.0


def test_deck_call_and_words_helpers():
    f = Fake()
    c = client(f)
    deck = c.make_deck("c1", "Bath vowel", [{"front": "ask", "back": "/ɑːsk/"}], lang="en")
    assert deck["deck_id"] == "d1" and deck["added"] == 2
    assert f.calls[-1] == (
        "add_cards",
        {"deck_id": "d1", "cards": [{"front": "ask", "back": "/ɑːsk/"}]},
    )
    cid = c.start_practice_call("c1", "es-ES", topic="At a cafe", level="A2", minutes=5)
    assert cid == "call1"
    name, args = f.calls[-1]
    assert args["mode"] == "practice" and args["brief"] == {"goal": "At a cafe", "context": "A2"}
    rec = c.get_call_typed(cid)
    assert isinstance(rec, CallRecord) and rec.status == "ended"
    assert [t.index for t in rec.human_turns] == [1] and rec.human_turns[0].correction == {
        "ops": []
    }
    assert rec.corrections[0]["corrected"] == "quiero"
    c.add_words_typed("c1", [{"lemma": "ask", "lang": "en"}], lesson_label="Bath vowel")
    assert f.calls[-1][0] == "add_words"


def test_analyze_voice_runs_everything_and_reports_fields():
    f = Fake()
    c = client(f)
    v = c.analyze_voice("c1", "m1", "I can't ask her", "en-GB")
    names = sorted(n for n, _ in f.calls)
    assert names == [
        "assess_accent",
        "assess_fluency",
        "assess_pronunciation",
        "get_message",
        "transcribe_voice",
    ]
    assert v.transcript == "I can't ask her" and v.transcript_lang == "en"
    assert v.accent_median == 52 and v.accent_iqr == 7 and not v.accent_uncertain
    assert v.recording_quality.mic_distance == "ok" and v.pitch_png == PNG
    assert v.fluency.words_per_minute == 96.0 and v.pronunciation.overall_score == 71
    assert v.attachment_duration_s == 5.2 and v.possibly_truncated is False
    er = v.error_rates
    assert er["words_not_heard"] == 1 and er["words_different"] == 1 and er["extra_words"] == 1
    assert er["word_mismatch_rate"] == 0.75 and er["filled_pauses"] == 3
    assert v.errors == {} and v.warnings == []
    # the transcript used the attachment id found on the message, and said it cannot listen
    t = [a for n, a in f.calls if n == "transcribe_voice"][0]
    assert t == {
        "conversation_id": "c1",
        "attachment_id": "att1",
        "confirm_cannot_process_audio": True,
    }
    acc = [a for n, a in f.calls if n == "assess_accent"][0]
    assert acc["include_pitch_image"] is True and acc["reference_text"] == "I can't ask her"


def test_analyze_voice_without_reference_skips_pronunciation_and_a_failed_part_is_kept_apart():
    f = Fake(fail=("assess_fluency",))
    v = client(f).analyze_voice("c1", "m1", with_transcript=False, attachment_id="att1")
    names = sorted(n for n, _ in f.calls)
    assert names == ["assess_accent", "assess_fluency", "get_attachment"]
    assert v.pronunciation is None and v.fluency is None and "assess_fluency" not in v.errors
    assert "fluency" in v.errors and v.accent_median == 52


def test_analyze_voice_flags_a_truncated_file_and_poor_or_uncertain_results():
    f = Fake(accent=UNCERTAIN)
    orig = f.tool

    def tool(name, args):
        r = orig(name, args)
        if name == "assess_fluency":
            r = {
                **r,
                "structuredContent": {
                    "attachment_id": "a",
                    "fluency": {**FLUENCY["fluency"], "recording_seconds": 2.0},
                },
            }
        return r

    f.tool = tool
    v = client(f).analyze_voice("c1", "m1", with_transcript=False)
    assert v.possibly_truncated is True and v.accent_uncertain and v.accent_median == 50
    assert any("cut short" in w for w in v.warnings) and any(
        "could not be scored" in w for w in v.warnings
    )


def test_a_tool_error_from_a_helper_raises():
    with pytest.raises(ToolError):
        client(Fake(fail=("assess_accent",))).assess_accent_typed("c1", message_id="m1")


async def test_async_analyze_voice_and_helpers():
    f = Fake()
    async with aclient(f) as c:
        v = await c.analyze_voice("c1", "m1", "I can't ask her")
        assert (
            v.accent_median == 52
            and v.transcript == "I can't ask her"
            and v.pronunciation is not None
        )
        r = await c.send_correction_typed("x y", conversation_id="c1", reply_to_id="m1")
        assert r.message_id == "m2"
        deck = await c.make_deck("c1", "T", [{"front": "a", "back": "b"}])
        assert deck["deck_total"] == 2
        assert (await c.get_call_typed("call1")).status == "ended"
    assert f.timeouts["assess_accent"] == 180.0


def _passage_accent():
    acc = json.loads(json.dumps(ACCENT))
    a = acc["accent"]
    del a["recording_quality"]
    a["accent_similarity_spread"]["passes_ok"] = 5
    a["passage"] = {
        "id": "stella",
        "text": "Please call Stella.",
        "markers": [{"id": "trap_bath", "expected_words": [{"word": "ask", "index": 3}]}],
        "measurements": True,
        "information_only": "never changes the score",
        "recording_quality": {
            "snr_db": 12.0,
            "mic_distance": "too_far",
            "reliable": False,
            "tips": ["closer"],
        },
        "intelligibility": {
            "score": 55,
            "level": "low",
            "flagged_words": ["store"],
            "alignment_confidence": 0.4,
            "tips": ["speak in full"],
        },
        "alignment": {"aligned": False, "decoy_ratio": 0.95, "reason": "wrong text"},
        "coverage": [
            {
                "marker": "trap_bath",
                "words_tested": 2,
                "usable_tokens": 2,
                "min_tokens": 3,
                "sufficient": False,
            },
            {
                "marker": "goat",
                "words_tested": 3,
                "usable_tokens": 3,
                "min_tokens": 3,
                "sufficient": True,
            },
        ],
    }
    return acc


def test_accent_check_sends_passage_and_parses_the_block():
    f = Fake(accent=_passage_accent())
    a = client(f).accent_check("c1", "m1")
    name, args = f.calls[-1]
    assert name == "assess_accent" and args["passage"] == "stella" and "reference_text" not in args
    assert a.median == 52 and a.spread.passes_ok == 5 and a.spread.passes_requested == 5
    p = a.passage
    assert p.measurements and p.id == "stella" and p.intelligibility.level == "low"
    assert p.alignment.aligned is False and p.alignment.decoy_ratio == 0.95
    assert p.sufficient_markers == ["goat"]
    assert a.recording_quality.mic_distance == "too_far" and a.recording_quality.is_poor


def test_analyze_voice_in_passage_mode_uses_the_block_for_warnings():
    f = Fake(accent=_passage_accent())
    v = client(f).analyze_voice("c1", "m1", passage=True)
    acc_args = dict(f.calls)["assess_accent"]
    assert acc_args["passage"] == "stella" and "reference_text" not in acc_args
    assert v.passage is v.accent.passage and v.accent_passes_ok == 5
    assert v.recording_quality.tips == ["closer"]
    text = " | ".join(v.warnings)
    assert "did not fit the paragraph" in text and "low intelligibility" in text
    assert "poor recording quality" in text


def test_pronunciation_target_cap_is_checked_before_the_call():
    f = Fake()
    c = client(f)
    with pytest.raises(ConfigError):
        c.assess_pronunciation_typed("c1", "word " * 2001, "en-GB", message_id="m1")
    with pytest.raises(ConfigError):
        c.assess_pronunciation_typed("c1", "x" * 14001, "en-GB", message_id="m1")
    c.assess_pronunciation_typed("c1", "word " * 2000, "en-GB", message_id="m1")
    assert [n for n, _ in f.calls] == ["assess_pronunciation"]


def test_send_correction_deck_card_and_opt_out():
    f = Fake()
    c = client(f)
    r = c.send_correction_typed("a b", conversation_id="c1", reply_to_id="vm1", add_to_deck=False)
    assert f.calls[-1][1]["add_to_deck"] is False
    assert r.card_filed and r.deck_card["card_id"] == "k1"
    c.send_correction_typed("a b", conversation_id="c1", reply_to_id="vm1")
    assert "add_to_deck" not in f.calls[-1][1]


def test_list_voices_and_speak():
    f = Fake()
    c = client(f)
    cat = c.list_voices_typed()
    assert cat.default_voice == "Kore" and [v.voice for v in cat.british] == ["Puck"]
    assert cat.voices[1].british_pick and cat.voices[1].timbre == "light"
    c.speak("c1", "Hello", voice="Puck", lang="en-GB", speed=0.8, word_by_word=True)
    name, args = f.calls[-1]
    assert name == "send_voice" and args["lang"] == "en-GB" and args["mode"] == "word_by_word"
    assert args["model_name"] == "Test Model" and args["speed"] == 0.8
    with pytest.raises(ConfigError):
        c.speak("c1", "Hello", speed=2.0)


async def test_async_accent_check_and_voices():
    f = Fake(accent=_passage_accent())
    async with aclient(f) as c:
        a = await c.accent_check("c1", "m1")
        assert a.passage is not None and a.passage.coverage[1].sufficient
        assert (await c.list_voices_typed()).british[0].voice == "Puck"
        await c.speak("c1", "Hi", voice="Puck", lang="en-GB")
        assert f.calls[-1][1]["lang"] == "en-GB"
