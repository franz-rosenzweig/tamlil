"""Speech to timed lines with faster-whisper, on the CPU, or on a GPU helper when one is set.

Hebrew goes to ivrit.ai's Hebrew fine-tune; everything else to large-v3-turbo.
Only one model stays loaded at a time, to keep memory down.

The GPU helper (tools/whisper-gpu) runs this same file on another machine's NVIDIA card. The worker
sends it the audio and the settings, and the helper refuses the job if its copy of this file differs,
so both places always produce the same lines. If the helper is off, busy failing or out of date, the
worker transcribes on its own CPU as before.
"""

import hashlib
import http.client
import json
import logging
import os
import re
from pathlib import Path
from urllib.parse import urlencode, urlparse

from . import config

log = logging.getLogger("tamlil.transcribe")
CODE = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()

_loaded = {"name": None, "model": None}

# Lines Whisper is known to invent over silence and music.
_PHANTOM = re.compile(
    r"^(thanks? (you )?for watching|thank you\.?|subtitles? by|please subscribe|תודה רבה\.?|תודה שצפיתם)[.!]*$",
    re.IGNORECASE,
)


def _model(name: str):
    if _loaded["name"] != name:
        from faster_whisper import WhisperModel

        _loaded["model"] = None
        _loaded["model"] = WhisperModel(
            name, device=config.WHISPER_DEVICE, compute_type=config.WHISPER_COMPUTE,
            cpu_threads=config.WHISPER_THREADS,
        )
        _loaded["name"] = name
    return _loaded["model"]


def model_for(lang: str | None) -> str:
    return config.WHISPER_MODEL_HE if lang == "he" else config.WHISPER_MODEL


SR = 16000
WHOLE = 30 * 60     # audio up to this long goes to Whisper in one go
PIECE = 20 * 60     # longer audio goes in pieces about this long (1h44 in one go needed more than 6 GB)


def _pieces(audio) -> list[tuple[int, int]]:
    """(start, end) sample ranges covering the audio, each cut at the quietest moment within
    30 seconds of the mark, so the cut falls between words."""
    import numpy as np

    n, out, start = len(audio), [], 0
    frame = SR // 20                                   # 50 ms
    while n - start > WHOLE * SR:
        lo = start + (PIECE - 30) * SR
        win = audio[lo : lo + 60 * SR]
        win = win[: len(win) // frame * frame].reshape(-1, frame)
        cut = lo + int(np.square(win).mean(axis=1).argmin()) * frame + frame // 2
        out.append((start, cut))
        start = cut
    out.append((start, n))
    return out


def detect_language(path, audio=None) -> str | None:
    from faster_whisper.audio import decode_audio

    if audio is None:
        audio = decode_audio(str(path), sampling_rate=SR)
    # Three half-minutes, at a quarter, half and three quarters of the way: one can be all music.
    votes: dict[str, float] = {}
    for at in (0.25, 0.5, 0.75):
        start = max(0, int(len(audio) * at) - 15 * SR)
        _, info = _model(config.WHISPER_MODEL).transcribe(audio[start : start + 30 * SR], language=None,
                                                          vad_filter=True)
        votes[info.language] = votes.get(info.language, 0) + (info.language_probability or 0)
    heard = max(votes, key=votes.get)
    return "he" if heard in ("he", "iw") else heard


class HelperError(Exception):
    pass


def settings() -> dict:
    """What decides the lines, sent along so the helper works exactly like this worker."""
    return {"beam": config.WHISPER_BEAM, "model": config.WHISPER_MODEL, "model_he": config.WHISPER_MODEL_HE}


def _helper(path, lang, prompt, progress):
    """Hand the whole job to the GPU helper. Raises HelperError or OSError when it can't do it."""
    url = urlparse(config.WHISPER_HELPER)
    query = urlencode({"lang": lang or "", "prompt": prompt[:220], "ext": Path(path).suffix})
    conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=10)
    try:
        conn.connect()                  # a helper that's off fails here, in 10 seconds at most
        conn.sock.settimeout(900)       # then wait as long as a model download or a long piece takes
        with open(path, "rb") as f:
            conn.request("POST", "/transcribe?" + query, body=f, headers={
                "Content-Type": "application/octet-stream",
                "Content-Length": str(os.path.getsize(path)),
                "X-Tamlil-Code": CODE,
                "X-Tamlil-Settings": json.dumps(settings()),
            })
        resp = conn.getresponse()
        if resp.status != 200:
            raise HelperError(f"{resp.status}: {resp.read(300).decode(errors='replace').strip()}")
        for raw in resp:
            msg = json.loads(raw)
            if "progress" in msg:
                if progress:
                    progress(msg["progress"])
            elif "segments" in msg:
                return msg["segments"], msg["lang"], msg["model"]
            elif "error" in msg:
                raise HelperError(msg["error"])
        raise HelperError("it stopped without an answer")
    finally:
        conn.close()


def transcribe(path, lang: str | None, prompt: str = "", progress=None):
    """Return (segments, lang, model_name). progress(fraction) is called as it goes."""
    if config.WHISPER_HELPER:
        try:
            return _helper(path, lang, prompt, progress)
        except (OSError, http.client.HTTPException, ValueError, KeyError, HelperError) as e:
            log.warning("GPU helper couldn't take it (%s); transcribing on this CPU", e)
    return _here(path, lang, prompt, progress)


def _here(path, lang: str | None, prompt: str = "", progress=None):
    from faster_whisper.audio import decode_audio

    audio = decode_audio(str(path), sampling_rate=SR)
    if not lang:
        lang = detect_language(path, audio)
    name = model_for(lang)
    total = len(audio) / SR
    out, last = [], None
    for a, b in _pieces(audio):
        offset = a / SR
        segments, _ = _model(name).transcribe(
            audio[a:b],
            language=lang,
            task="transcribe",
            beam_size=config.WHISPER_BEAM,
            vad_filter=True,
            condition_on_previous_text=False,
            initial_prompt=prompt[:220] or None,
        )
        for s in segments:
            start, end = s.start + offset, s.end + offset
            text = s.text.strip()
            if progress and total:
                progress(min(1.0, end / total))
            if not text or text == last or _PHANTOM.match(text):
                continue
            if s.no_speech_prob > 0.6 and s.avg_logprob < -1.0:
                continue
            out.append({"start_ms": int(start * 1000), "end_ms": int(end * 1000), "text": text})
            last = text
    return out, lang, name
