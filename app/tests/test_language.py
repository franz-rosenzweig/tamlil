import json
from types import SimpleNamespace

from tamlil import config, db as dbm, fetch, transcribe, worker

DUBS = ["ar-orig", "de-orig", "en-orig", "iw-orig", "ru-orig"]
HEBREW = ["en", "fr", "iw", "iw-orig"]           # a Hebrew video: its ASR track, and translations of it


def test_a_dubbed_video_speaks_its_original_language():
    info = {"language": "ar", "formats": [
        {"language": "ar", "format_note": "Arabic, low"},
        {"language": "en-US", "format_note": "English (US) original (default), low"},
    ]}
    assert fetch.spoken(info) == "en-US"
    assert fetch.spoken({"language": "iw", "formats": [{"format_note": "medium"}]}) == "iw"


def test_which_captions():
    assert fetch.pick_track(None, [], DUBS) == (None, None)                 # dubs say nothing
    assert fetch.pick_track(None, [], ["en-orig", "en", "fr"]) == (("youtube_auto", "en-orig"), "en")
    assert fetch.pick_track("en", [], DUBS) == (("youtube_auto", "en-orig"), "en")
    assert fetch.pick_track("en", [], ["en", "fr"]) == (("youtube_auto", "en"), "en")
    assert fetch.pick_track("en", [], HEBREW) == (None, "en")               # that "en" is a translation
    assert fetch.pick_track(None, [], HEBREW) == (None, "he")               # Hebrew: never YouTube's ASR
    assert fetch.heard(HEBREW) == "he" and fetch.heard(DUBS) is None


def _setup(tmp_path, monkeypatch, told):
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "TMP", tmp_path / "tmp")
    monkeypatch.setattr(fetch, "download_audio", lambda vid, work: work / "a.m4a")

    def whisper(path, lang, prompt="", progress=None):
        told.append(lang)
        return [{"start_ms": 0, "end_ms": 1000, "text": "שלום"}], lang or "he", "m"
    monkeypatch.setattr(transcribe, "transcribe", whisper)
    db = dbm.connect()
    db.execute("insert into source(url, lang) values ('https://www.youtube.com/@a', 'auto')")
    db.execute("insert into source(url, lang) values ('https://www.youtube.com/@b', 'he')")
    return db


def test_with_detect_whisper_gets_the_best_evidence(tmp_path, monkeypatch):
    told = []
    db = _setup(tmp_path, monkeypatch, told)
    add = lambda vid, src, lang, auto, day: db.execute(
        "insert into video(id, source_id, state, lang, tracks, upload_date) values (?, ?, 'new', ?, ?, ?)",
        (vid, src, lang, json.dumps({"manual": [], "auto": auto}), day))
    add("c14", 1, "en", HEBREW, "4")      # a wrong label, but YouTube heard Hebrew
    add("dub", 1, "en", DUBS, "3")        # dubbed: the original audio track says English
    add("none", 1, None, [], "2")         # nothing to go by: Whisper decides
    add("he", 2, None, [], "1")           # a source set to עברית
    vtt = "WEBVTT\n\n" + "".join(f"00:00:0{i}.000 --> 00:00:0{i}.900\nline {i}\n\n" for i in range(3))
    monkeypatch.setattr(fetch, "download_captions", lambda *a: vtt)
    while worker.process_next(db):
        pass
    assert told == ["he", None, "he"]     # the dubbed one took YouTube's English captions
    assert db.execute("select origin, lang from video where id='dub'").fetchone()[:] == ("youtube_auto", "en")


def test_redo_uses_whisper_even_with_captions(tmp_path, monkeypatch):
    told = []
    db = _setup(tmp_path, monkeypatch, told)
    monkeypatch.setattr(fetch, "download_captions", lambda *a: (_ for _ in ()).throw(AssertionError("captions")))
    db.execute("insert into video(id, source_id, state, lang, origin, tracks, upload_date) values"
               " ('v', 1, 'ready', 'en', 'uploader', ?, '1')", (json.dumps({"manual": ["en"], "auto": []}),))
    db.execute("insert into segment(video_id, idx, start_ms, end_ms, text) values ('v', 0, 0, 1, 'old')")
    assert not worker.process_next(db)                          # nothing to do
    db.execute("update video set redo='he'")
    assert worker.process_next(db)
    assert told == ["he"]
    assert db.execute("select state, origin, lang, redo from video").fetchone()[:] == ("ready", "whisper", "he", None)
    assert [r[0] for r in db.execute("select text from segment")] == ["שלום"]


def test_whisper_votes_on_three_places(monkeypatch):
    import numpy as np
    heard = iter([("en", 0.6), ("he", 0.95), ("he", 0.9)])           # the first quarter is a song in English

    class Fake:
        def transcribe(self, clip, **kw):
            lang, p = next(heard)
            return [], SimpleNamespace(language=lang, language_probability=p)
    monkeypatch.setattr(transcribe, "_model", lambda name: Fake())
    assert transcribe.detect_language(None, np.zeros(600 * transcribe.SR, dtype=np.float32)) == "he"
