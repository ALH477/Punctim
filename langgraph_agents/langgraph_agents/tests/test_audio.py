# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Audio grabbers, VAD gating, clipping/mic-spam, STT hook."""
import struct
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "python" / "MCP"))

from langgraph_agents.audio_pipeline import (
    AudioFloodDetector,
    FrameAudioGrabber,
    HostAudioGrabber,
    NullTranscriber,
    make_transcriber,
    persist_raw_audio,
    prescreen_pcm,
    vad_active,
    windows_from_frames,
)
from wirelab_core import encode


def _pcm(samples):
    return struct.pack("<" + "h" * len(samples), *samples)


def test_vad_gates_silence():
    silence = _pcm([0] * 160)
    voice = _pcm([2000] * 160)
    assert not vad_active(silence)
    assert vad_active(voice)
    assert prescreen_pcm(silence)["vad"] is False


def test_clipping_detected():
    clipped = _pcm([32767] * 160)
    ev = prescreen_pcm(clipped, peer_id="0003")
    assert ev["kind"] == "clipping"


def test_mic_spam_burst():
    det = AudioFloodDetector(burst=3)
    voice = prescreen_pcm(_pcm([3000] * 80), peer_id="0004")
    assert det.feed(voice) is None
    assert det.feed(voice) is None
    spam = det.feed(voice)
    assert spam and spam["kind"] == "mic_spam"


def test_frame_grabber_reassembles_payloads():
    frames = [encode(0, i, 7, 1, bytes([i, 0, 1, 2]), 0) for i in range(8)]
    windows = windows_from_frames(frames, window_bytes=16)
    assert windows and windows[0][0] == 7
    assert len(windows[0][1]) == 16
    grab = FrameAudioGrabber(window_bytes=8)
    assert grab.push_frame(frames[0]) == []
    out = grab.push_frame(frames[1])
    assert out and len(out[0][1]) == 8


def test_wav_and_fifo_grabber(tmp_path):
    wav = tmp_path / "clip.wav"
    pcm = _pcm([1500] * 200)
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(pcm)
    grab = HostAudioGrabber.from_wav(str(wav))
    chunk = grab.read_window(40)
    assert len(chunk) == 40
    fifo = tmp_path / "pipe.pcm"
    fifo.write_bytes(pcm)
    host = HostAudioGrabber(source="fifo", path=str(fifo))
    assert host.read_window(10) == pcm[:10]


def test_null_stt_and_privacy_default(monkeypatch):
    monkeypatch.delenv("PUNCTIM_STT", raising=False)
    monkeypatch.delenv("PUNCTIM_PERSIST_AUDIO", raising=False)
    stt = make_transcriber()
    assert isinstance(stt, NullTranscriber)
    assert stt.transcribe(b"\x00\x00") == ""
    assert persist_raw_audio() is False


def test_http_stt_selected(monkeypatch):
    monkeypatch.setenv("PUNCTIM_STT", "http")
    monkeypatch.setenv("PUNCTIM_STT_BASE_URL", "http://127.0.0.1:8080/v1")
    stt = make_transcriber()
    assert stt.status()["stt"] == "http"


def test_faster_whisper_selected(monkeypatch):
    monkeypatch.setenv("PUNCTIM_STT", "faster-whisper")
    stt = make_transcriber()
    assert stt.status()["stt"] == "faster-whisper"
    assert stt.transcribe(b"") == ""


def test_stt_hook_feeds_prescreen(monkeypatch):
    from langgraph_agents.moderation import load_policy, route_backend, screen_text

    class FakeSTT:
        def transcribe(self, pcm: bytes) -> str:
            return "how old are you"

    policy = load_policy("family-safe")
    text = FakeSTT().transcribe(_pcm([2000] * 80))
    flags = screen_text(text, policy, peer_id="0005")
    assert any(f.get("child_safety") for f in flags)
    assert route_backend(flags, policy) == "escalate"
