# Copyright (C) 2026 DeMoD LLC
# SPDX-License-Identifier: LGPL-3.0-only
"""Audio grabbers and a zero-token VAD / mic-spam pre-screen.

Raw PCM is not persisted unless ``PUNCTIM_PERSIST_AUDIO=1``. Transcripts
and anomaly metadata go to the moderation pipeline.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import wave
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Protocol

FRAME_LEN = 17
PAYLOAD_OFF = 8
PAYLOAD_LEN = 4


def _samples_s16le(pcm: bytes) -> list[int]:
    n = len(pcm) // 2
    if n == 0:
        return []
    return list(struct.unpack("<" + "h" * n, pcm[: n * 2]))


def rms_level(pcm: bytes) -> float:
    samples = _samples_s16le(pcm)
    if not samples:
        return 0.0
    acc = sum(s * s for s in samples) / len(samples)
    return acc ** 0.5


def clipping_ratio(pcm: bytes, threshold: int = 32000) -> float:
    samples = _samples_s16le(pcm)
    if not samples:
        return 0.0
    hits = sum(1 for s in samples if abs(s) >= threshold)
    return hits / len(samples)


def vad_active(pcm: bytes, rms_gate: float | None = None) -> bool:
    gate = float(os.environ.get("PUNCTIM_VAD_RMS", "400")) if rms_gate is None else rms_gate
    return rms_level(pcm) >= gate


class AudioGrabber(Protocol):
    def read_window(self) -> bytes: ...
    def status(self) -> dict[str, Any]: ...


class FrameAudioGrabber:
    """Reassemble 4-byte DeMoDFrame payloads into sliding PCM windows."""

    def __init__(self, window_bytes: int = 320) -> None:
        self.window_bytes = window_bytes
        self._buf: dict[int, bytearray] = defaultdict(bytearray)

    def push_frame(self, frame: bytes) -> list[tuple[int, bytes]]:
        if len(frame) != FRAME_LEN:
            return []
        src = int.from_bytes(frame[4:6], "big")
        self._buf[src].extend(frame[PAYLOAD_OFF:PAYLOAD_OFF + PAYLOAD_LEN])
        out = []
        while len(self._buf[src]) >= self.window_bytes:
            chunk = bytes(self._buf[src][: self.window_bytes])
            del self._buf[src][: self.window_bytes]
            out.append((src, chunk))
        return out

    def status(self) -> dict[str, Any]:
        return {"source": "demodframe", "peers": len(self._buf)}


class HostAudioGrabber:
    """PCM/WAV from bytes, a file/FIFO, stdin, or an optional capture tool."""

    def __init__(self, source: str = "bytes", path: str = "", pcm: bytes = b"") -> None:
        self.source = source
        self.path = path
        self._pcm = pcm
        self._proc: subprocess.Popen | None = None

    @classmethod
    def from_wav(cls, path: str) -> "HostAudioGrabber":
        with wave.open(path, "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
        return cls(source="wav", path=path, pcm=pcm)

    @classmethod
    def from_capture(cls) -> "HostAudioGrabber":
        for tool, args in (
            ("parec", ["parec", "--format=s16le", "--rate=16000", "--channels=1"]),
            ("pw-record", ["pw-record", "--format=s16", "--rate=16000", "--channels=1", "-"]),
            ("arecord", ["arecord", "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw"]),
        ):
            if shutil.which(tool):
                grab = cls(source=tool)
                grab._proc = subprocess.Popen(args, stdout=subprocess.PIPE)
                return grab
        raise RuntimeError("no capture tool found (parec, pw-record, arecord)")

    def read_window(self, n: int = 320) -> bytes:
        if self._proc and self._proc.stdout:
            return self._proc.stdout.read(n) or b""
        if self.path and self.source in ("file", "fifo") and not self._pcm:
            self._pcm = Path(self.path).read_bytes()
        chunk, self._pcm = self._pcm[:n], self._pcm[n:]
        return chunk

    def status(self) -> dict[str, Any]:
        return {"source": self.source, "path": self.path, "queued": len(self._pcm)}


class Transcriber(Protocol):
    def transcribe(self, pcm: bytes) -> str: ...


class NullTranscriber:
    def transcribe(self, pcm: bytes) -> str:
        return ""

    def status(self) -> dict[str, Any]:
        return {"stt": "disabled"}


class HttpTranscriber:
    """OpenAI-compatible ``/v1/audio/transcriptions`` endpoint."""

    def __init__(self, base_url: str = "", api_key: str = "", model: str = "whisper-1") -> None:
        self.base_url = (base_url or os.environ.get("PUNCTIM_STT_BASE_URL", "")).rstrip("/")
        self.api_key = api_key or os.environ.get("PUNCTIM_STT_API_KEY", "")
        self.model = model or os.environ.get("PUNCTIM_STT_MODEL", "whisper-1")

    def transcribe(self, pcm: bytes) -> str:
        if not self.base_url or not pcm:
            return ""
        import httpx
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        files = {"file": ("window.pcm", pcm, "application/octet-stream")}
        resp = httpx.post(
            f"{self.base_url}/audio/transcriptions",
            headers=headers,
            data={"model": self.model},
            files=files,
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data.get("text") or "")

    def status(self) -> dict[str, Any]:
        return {"stt": "http", "base_url": self.base_url}


class FasterWhisperTranscriber:
    """Local FOSS STT via the ``faster_whisper`` package when installed."""

    def __init__(self, model: str = "") -> None:
        self.model_name = model or os.environ.get("PUNCTIM_STT_MODEL", "tiny")
        self._model = None

    def transcribe(self, pcm: bytes) -> str:
        if not pcm:
            return ""
        try:
            from faster_whisper import WhisperModel
        except ImportError:
            return ""
        if self._model is None:
            self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
        import io
        import wave
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(pcm)
        buf.seek(0)
        segments, _info = self._model.transcribe(buf)
        return " ".join(seg.text.strip() for seg in segments).strip()

    def status(self) -> dict[str, Any]:
        return {"stt": "faster-whisper", "model": self.model_name}


class WhisperCppTranscriber:
    def __init__(self, binary: str = "", model: str = "") -> None:
        self.binary = binary or os.environ.get("WHISPER_CPP_BIN", "whisper-cli")
        self.model = model or os.environ.get("WHISPER_CPP_MODEL", "")

    def transcribe(self, pcm: bytes) -> str:
        if not pcm or not shutil.which(self.binary) or not self.model:
            return ""
        # whisper.cpp wants a wav; write a temp file only for the call.
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".wav") as tmp:
            with wave.open(tmp.name, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(pcm)
            out = subprocess.check_output(
                [self.binary, "-m", self.model, "-f", tmp.name, "-nt"],
                stderr=subprocess.DEVNULL,
            )
        return out.decode("utf-8", errors="replace").strip()

    def status(self) -> dict[str, Any]:
        return {"stt": "whisper.cpp", "bin": self.binary}


def make_transcriber() -> Transcriber:
    kind = os.environ.get("PUNCTIM_STT", "disabled").lower()
    if kind in ("", "disabled", "null", "off"):
        return NullTranscriber()
    if kind in ("http", "openai"):
        return HttpTranscriber()
    if kind in ("faster-whisper", "faster_whisper"):
        return FasterWhisperTranscriber()
    if kind in ("whisper.cpp", "whispercpp"):
        return WhisperCppTranscriber()
    return NullTranscriber()


def prescreen_pcm(pcm: bytes, peer_id: str = "") -> dict[str, Any]:
    """Zero-token audio screen. Silence is gated; floods/clipping flag."""
    event: dict[str, Any] = {
        "kind": "audio",
        "peer_id": peer_id,
        "rms": round(rms_level(pcm), 2),
        "clip": round(clipping_ratio(pcm), 4),
        "vad": vad_active(pcm),
        "bytes": len(pcm),
    }
    if event["clip"] >= 0.25:
        event["kind"] = "clipping"
        event["severity"] = "warn"
    return event


class AudioFloodDetector:
    def __init__(self, burst: int = 8) -> None:
        self.burst = burst
        self._voiced = 0

    def feed(self, event: dict[str, Any]) -> dict[str, Any] | None:
        if event.get("vad"):
            self._voiced += 1
        else:
            self._voiced = 0
        if self._voiced >= self.burst:
            self._voiced = 0
            return {
                "kind": "mic_spam",
                "peer_id": event.get("peer_id", ""),
                "severity": "high",
            }
        return None


def persist_raw_audio() -> bool:
    return os.environ.get("PUNCTIM_PERSIST_AUDIO", "") == "1"


def windows_from_frames(frames: Iterable[bytes], window_bytes: int = 320) -> list[tuple[int, bytes]]:
    grab = FrameAudioGrabber(window_bytes=window_bytes)
    out: list[tuple[int, bytes]] = []
    for frame in frames:
        out.extend(grab.push_frame(frame))
    return out
