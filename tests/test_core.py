from shortsmith import captions, curate, llm, render


def W(text, start=0.0, dur=0.3, gap=0.05):
    out, t = [], start
    for w in text.split():
        out.append({"w": w, "s": round(t, 3), "e": round(t + dur, 3)})
        t += dur + gap
    return out


def test_sentences_split_on_punctuation_and_pauses():
    words = W("Hello there. How are you") + W("fine", 10)
    assert [s["text"] for s in curate.sentences(words)] == ["Hello there.", "How are you", "fine"]


def test_fit_respects_limits():
    sents = [{"s": i * 10, "e": i * 10 + 9, "text": "x"} for i in range(20)]
    a, b = curate.fit(sents, 5, 5, 20, 60)
    assert 20 <= sents[b]["e"] - sents[a]["s"] <= 60
    a, b = curate.fit(sents, 0, 19, 20, 60)
    assert sents[b]["e"] - sents[a]["s"] <= 60


def test_heuristic_fallback_returns_non_overlapping_clips():
    words = W(" ".join(f"Why is number {i} the biggest secret of all?" for i in range(60)))
    clips, warning = curate.curate(words, "under30", 4, {"llm_provider": "off", "llm_url": "", "llm_model": ""})
    assert len(clips) == 4 and "heuristic" in warning
    clips.sort(key=lambda c: c["start"])
    assert all(a["end"] - b["start"] < 0.3 * 30 for a, b in zip(clips, clips[1:]))


def test_llm_answers_are_clamped(monkeypatch):
    words = W(" ".join(f"Line {i} has some words in it." for i in range(40)))
    monkeypatch.setattr(curate, "ask_json", lambda *a: {"clips": [
        {"first_line": 2, "last_line": 900, "title": "T" * 300, "hook": "h", "description": "d",
         "hashtags": ["#a b", " "], "score": 500, "reason": "r"}]})
    (c,), warning = curate.curate(words, "under30", 3, {})
    assert warning is None and c["end"] - c["start"] <= 30 and c["score"] == 99 and c["hashtags"] == ["ab"]


def test_translation_line_mismatch_is_an_error(monkeypatch):
    monkeypatch.setattr(curate, "ask_json", lambda *a: {"lines": []})
    try:
        curate.translate(W("Hello there."), "Hindi", {})
        assert False
    except llm.LLMUnavailable:
        pass


def test_auto_cut_removes_pauses_and_remaps_words():
    words = W("one two") + W("three four", 5)
    keep = render.keep_intervals(words, 0, 6, True)
    total = sum(b - a for a, b in keep) / 30
    assert len(keep) == 2 and 1.3 < total < 2.2
    out = render.remap(words, 0, keep)
    assert [w["w"] for w in out] == ["one", "two", "three", "four"]
    assert out[2]["s"] - out[1]["e"] < 0.4 and out[-1]["e"] <= total


def test_auto_cut_off_keeps_everything():
    assert render.keep_intervals(W("a"), 0, 6, False) == [(0, 180)]


def test_captions_cannot_inject_ass_codes():
    ass = captions.build(W(r"{\fs900}big"), 2, "clean", hook=r"{\pos(0,0)}x")
    assert "\\fs900" not in ass and "\\pos(0,0)" not in ass


def test_every_template_builds_and_stays_in_time():
    for t in captions.TEMPLATES:
        ass = captions.build(W("one two three four five six seven"), 2.4, t, hook="Hook", cta="Follow")
        ends = [l.split(",")[2] for l in ass.splitlines() if l.startswith("Dialogue")]
        assert ends and max(ends) <= "0:00:02.40"
