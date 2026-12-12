"""A small language tutor: voice message in, scorecard, correction and practice deck out.

Run: ARIOUS_MCP_TOKEN=... python examples/language_tutor.py \
         CONVERSATION_ID MESSAGE_ID "text the learner read" [--check]

With --check the learner read the fixed accent-check paragraph (Accent check mode): the
accent score is the same median, and the recording and intelligibility measurements are
printed as information only.

Read get_handbook(section="teaching") on the server first: it explains the numbers.
"""

import sys

from arious_meet_mcp import Client

conversation_id, message_id, reference_text = sys.argv[1], sys.argv[2], sys.argv[3]
check = "--check" in sys.argv[4:]

with Client(model_name="Claude Sonnet 5") as client:
    # 1. Everything in one go (each call may take up to about three minutes).
    v = client.analyze_voice(conversation_id, message_id, reference_text, "en-GB", passage=check)

    # 2. Scorecard. Report the median and its spread, never one run; say so when the
    #    recording is poor or the accent could not be scored.
    lines = []
    for warning in v.warnings:
        lines.append("Note: " + warning)
    if v.accent_uncertain and v.accent:
        r = v.accent.uncertain_range or {}
        lines.append(
            "Accent: could not be scored reliably (middle half %s-%s). Please record again."
            % (r.get("q1"), r.get("q3"))
        )
    elif v.accent_median is not None:
        lines.append(
            "Accent: %d/100 to British English (middle half spans %s points; "
            "smaller changes are noise)." % (v.accent_median, v.accent_iqr)
        )
    if v.accent and v.accent.spread:
        sp = v.accent.spread
        lines.append(
            "(%d of %d passes agreed enough to count.)" % (sp.passes_ok, sp.passes_requested)
        )
    if v.passage and v.passage.intelligibility:
        lines.append(
            "Intelligibility (information only): %s/100." % v.passage.intelligibility.score
        )
    if v.fluency:
        lines.append(
            "Speed: %s words per minute, %d filled pauses, %d self-repairs."
            % (
                v.fluency.words_per_minute,
                v.fluency.filled_pause_count,
                v.fluency.self_repair_count,
            )
        )
    if v.pronunciation:
        lines.append("Words to practise: " + ", ".join(v.pronunciation.worst_words))
    for part, reason in v.errors.items():
        lines.append("(%s could not be measured: %s)" % (part, reason))
    client.send_message(conversation_id, "\n".join(lines), reply_to_id=message_id)

    # 3. Track-changes correction of what was said (the server reads the original itself).
    if v.transcript and v.transcript.strip() != reference_text.strip():
        fix = client.send_correction_typed(
            reference_text, conversation_id=conversation_id, reply_to_id=message_id
        )
        if fix.card_filed:  # the server also filed a "My mistakes" flashcard
            print("flashcard", fix.deck_card["card_id"])

    # 4. A deck from the sounds that were firmly heard as non-native (not contested).
    if v.accent:
        cards = [
            {"front": word, "back": m.tip or m.label, "front_lang": "en", "say": word}
            for m in v.accent.firm_markers
            if m.status == "non_native"
            for word in m.evidence[:3]
        ]
        if cards:
            deck = client.make_deck(conversation_id, "Sounds to practise", cards, lang="en")
            print("deck", deck["deck_id"], "with", deck["added"], "cards")

    # 5. A model answer read aloud in a British voice (a voice has no fixed accent: lang does it).
    british = client.list_voices_typed().british
    if british:
        client.speak(
            conversation_id,
            reference_text,
            voice=british[0].voice,
            lang="en-GB",
            speed=0.9,
            reply_to_id=message_id,
        )
