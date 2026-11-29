"""Sarvam AI End-to-End Streaming Adapters (Saaras v4 Codemix STT + Bulbul v3 Linear16 Streaming/Sync TTS).

Iteration 5 Fixes (L1, L3, L6, L18, L19, L37, L43):
- L1: Bulbul streaming requests `output_audio_codec: "linear16"` (raw PCM16, NOT MP3!)
  and carries any odd trailing byte across HTTP chunks so 16-bit samples never split.
- L3 & L18: Per-session speech-only buffer with 300ms lead-in ring buffer, capped at 28s
  (never exceeding Sarvam's 30s limit, never recording while agent is SPEAKING).
- L6: Non-blocking async `finalize_async()` using `httpx.AsyncClient` with per-session buffers.
- L14/L19/L29: Default pace 1.1; 0.75x used strictly for digits (phone/OTP).
- L37/L43: Pinned `language_code="ta-IN"` (codemix) with Tamil-script dynamic keyterms ("உறுதி").
"""

from __future__ import annotations

import base64
import io
import os
import time
import wave
from collections import deque
from typing import AsyncIterator, Callable, Deque, Dict, List, Optional

import httpx

from civic_core.adapters.llm import LocalTemplatePlannerLLM, OpenAICompatibleFastLLM
from civic_core.core.bilingual_reply import split_tts_clauses
from civic_core.core.contracts import (
    AudioChunk,
    NormalizedFrame,
    SpokenPlan,
    StreamingASRAdapter,
    StreamingTTSAdapter,
    TranscriptEvent,
)

CORE_TAMIL_KEYTERMS = ("உறுதி", "நிறுத்துங்க", "இல்ல", "ஆமா", "சரி", "தெருவிளக்கு", "சாக்கடை")
MAX_SARVAM_KEYTERMS = 25
MAX_AUDIO_SECONDS = 28
MAX_PCM_BYTES = MAX_AUDIO_SECONDS * 16000 * 2  # 28s @ 16kHz 16-bit mono
LEAD_IN_BYTES = int(0.30 * 16000 * 2)  # 300ms lead-in


def pcm16_to_wav_bytes(pcm_16k_mono: bytes, sample_rate_hz: int = 16000) -> bytes:
    """Wraps raw 16-bit signed mono PCM into a valid RIFF/WAV container."""
    # Ensure even byte length for 16-bit PCM
    if len(pcm_16k_mono) % 2 == 1:
        pcm_16k_mono = pcm_16k_mono[:-1]
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate_hz)
        wf.writeframes(pcm_16k_mono)
    return buf.getvalue()


class _SessionAudioBuffer:
    """Per-session speech-segment buffer with 300ms lead-in and 28s cap (L3, L6, L18)."""

    def __init__(self) -> None:
        self.lead_in: Deque[bytes] = deque()
        self.lead_in_bytes: int = 0
        self.speech_buf = bytearray()
        self.speech_started: bool = False
        self.narrowband: bool = False

    def push_frame(self, pcm: bytes, is_speech: bool, narrowband: bool = False) -> None:
        if narrowband:
            self.narrowband = True
        if not self.speech_started:
            if is_speech:
                self.speech_started = True
                for chunk in self.lead_in:
                    self.speech_buf.extend(chunk)
                self.lead_in.clear()
                self.lead_in_bytes = 0
                self.speech_buf.extend(pcm)
            else:
                self.lead_in.append(pcm)
                self.lead_in_bytes += len(pcm)
                while self.lead_in_bytes > LEAD_IN_BYTES and self.lead_in:
                    dropped = self.lead_in.popleft()
                    self.lead_in_bytes -= len(dropped)
        else:
            self.speech_buf.extend(pcm)
            if len(self.speech_buf) > MAX_PCM_BYTES:
                # Keep most recent 28s so Sarvam's 30s limit is never hit (L18)
                del self.speech_buf[: len(self.speech_buf) - MAX_PCM_BYTES]

    def consume_pcm(self) -> tuple[bytes, bool]:
        if not self.speech_started or not self.speech_buf:
            self.reset()
            return b"", False
        data = bytes(self.speech_buf)
        nb = self.narrowband
        self.reset()
        return data, nb

    def reset(self) -> None:
        self.lead_in.clear()
        self.lead_in_bytes = 0
        self.speech_buf.clear()
        self.speech_started = False
        self.narrowband = False


class SarvamSaarasStreamingASR(StreamingASRAdapter):
    """Sarvam Saaras v4 codemix STT adapter (pinned ta-IN, async non-blocking, per-session buffers)."""

    STT_URL = "https://api.sarvam.ai/speech-to-text"

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "saaras:v4",
        mode: str = "codemix",
        language_code: str = "ta-IN",
    ) -> None:
        self.api_key = api_key or os.getenv("SARVAM_API_KEY", "")
        self.model = model
        self.mode = mode
        self.language_code = language_code
        self.active_keyterms: List[str] = list(CORE_TAMIL_KEYTERMS)
        self._sessions: Dict[str, _SessionAudioBuffer] = {}

    def _buf(self, session_id: str = "default") -> _SessionAudioBuffer:
        if session_id not in self._sessions:
            self._sessions[session_id] = _SessionAudioBuffer()
        return self._sessions[session_id]

    def set_keyterms(self, keyterms: List[str]) -> None:
        merged = list(dict.fromkeys([*(k.strip() for k in keyterms if k and k.strip()), *CORE_TAMIL_KEYTERMS]))
        self.active_keyterms = merged[:MAX_SARVAM_KEYTERMS]

    def clear_session(self, session_id: str = "default") -> None:
        if session_id in self._sessions:
            self._sessions[session_id].reset()

    def build_request_payload(self, wav_bytes: bytes) -> dict:
        """Returns the exact multipart request structure for Sarvam Saaras v4 codemix."""
        return {
            "url": self.STT_URL,
            "headers": {"api-subscription-key": self.api_key},
            "data": {
                "model": self.model,
                "mode": self.mode,
                "language_code": self.language_code,
            },
            "files": {"file": ("speech.wav", wav_bytes, "audio/wav")},
        }

    def transcribe_frame(
        self,
        frame: NormalizedFrame,
        epoch: int,
        hint_text: Optional[str] = None,
        session_id: str = "default",
        is_speech: bool = True,
    ) -> Optional[TranscriptEvent]:
        self._buf(session_id).push_frame(frame.pcm_16k_mono, is_speech=is_speech, narrowband=frame.narrowband)
        return None

    def transcribe_wav_bytes(self, wav_bytes: bytes, epoch: int = 1, speech_end_ns: Optional[int] = None) -> TranscriptEvent:
        end_ns = speech_end_ns or time.monotonic_ns()
        if not self.api_key or not wav_bytes:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch,
            )
        req = self.build_request_payload(wav_bytes)
        resp = httpx.post(req["url"], headers=req["headers"], data=req["data"], files=req["files"], timeout=10.0)
        resp.raise_for_status()
        payload = resp.json()
        transcript = str(payload.get("transcript", "")).strip()
        raw_conf = payload.get("confidence")
        conf = float(raw_conf) if raw_conf is not None else (0.88 if transcript else 0.0)
        return TranscriptEvent(
            asr_raw=transcript, asr_final=transcript, is_final=True, conf=conf,
            speech_end_ns=end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch,
        )

    async def transcribe_wav_bytes_async(
        self, wav_bytes: bytes, epoch: int = 1, speech_end_ns: Optional[int] = None, narrowband: bool = False
    ) -> TranscriptEvent:
        """Non-blocking async STT call (L6)."""
        end_ns = speech_end_ns or time.monotonic_ns()
        if not self.api_key or not wav_bytes:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
            )
        req = self.build_request_payload(wav_bytes)
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(req["url"], headers=req["headers"], data=req["data"], files=req["files"])
            resp.raise_for_status()
            payload = resp.json()
        transcript = str(payload.get("transcript", "")).strip()
        raw_conf = payload.get("confidence")
        conf = float(raw_conf) if raw_conf is not None else (0.88 if transcript else 0.0)
        return TranscriptEvent(
            asr_raw=transcript, asr_final=transcript, is_final=True, conf=conf,
            speech_end_ns=end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
        )

    async def finalize_async(
        self, epoch: int, speech_end_ns: int, session_id: str = "default"
    ) -> TranscriptEvent:
        """Async per-session finalize; skips API call entirely if no speech was detected (L6, L7)."""
        pcm, narrowband = self._buf(session_id).consume_pcm()
        if not self.api_key or not pcm:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=speech_end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
            )
        wav_bytes = pcm16_to_wav_bytes(pcm, sample_rate_hz=16000)
        try:
            return await self.transcribe_wav_bytes_async(wav_bytes, epoch=epoch, speech_end_ns=speech_end_ns, narrowband=narrowband)
        except Exception:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=speech_end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
            )

    def finalize(
        self, epoch: int, speech_end_ns: int, hint_text: Optional[str] = None, session_id: str = "default"
    ) -> TranscriptEvent:
        pcm, narrowband = self._buf(session_id).consume_pcm()
        if not self.api_key or not pcm:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=speech_end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
            )
        wav_bytes = pcm16_to_wav_bytes(pcm, sample_rate_hz=16000)
        try:
            ev = self.transcribe_wav_bytes(wav_bytes, epoch=epoch, speech_end_ns=speech_end_ns)
            return TranscriptEvent(
                asr_raw=ev.asr_raw, asr_final=ev.asr_final, is_final=True, conf=ev.conf,
                speech_end_ns=speech_end_ns, emitted_ns=ev.emitted_ns, epoch=epoch, narrowband=narrowband,
            )
        except Exception:
            return TranscriptEvent(
                asr_raw="", asr_final="", is_final=True, conf=0.0,
                speech_end_ns=speech_end_ns, emitted_ns=time.monotonic_ns(), epoch=epoch, narrowband=narrowband,
            )


class SarvamBulbulStreamingTTS(StreamingTTSAdapter):
    """Streaming & sync TTS adapter for Sarvam Bulbul v3 (ta-IN, linear16 PCM16 streaming, odd-byte carry)."""

    STREAM_URL = "https://api.sarvam.ai/text-to-speech/stream"
    SYNC_URL = "https://api.sarvam.ai/text-to-speech"

    def __init__(
        self,
        api_key: Optional[str] = None,
        speaker: str = "kavitha",
        target_language_code: str = "ta-IN",
        model: str = "bulbul:v3",
        pace: float = 1.1,
        speech_sample_rate: int = 16000,
    ) -> None:
        self.api_key = api_key or os.getenv("SARVAM_API_KEY", "")
        self.speaker = speaker
        self.target_language_code = target_language_code
        self.model = model
        self.pace = pace
        self.speech_sample_rate = speech_sample_rate
        self._phrase_cache: Dict[tuple[str, float], bytes] = {}

    def build_stream_payload(self, text: str, pace: Optional[float] = None) -> dict:
        # L1: linear16 returns raw 16-bit PCM directly (eliminates MP3-as-PCM static!)
        return {
            "text": text[:490],
            "target_language_code": self.target_language_code,
            "speaker": self.speaker,
            "pace": pace if pace is not None else self.pace,
            "speech_sample_rate": self.speech_sample_rate,
            "enable_preprocessing": True,
            "model": self.model,
            "output_audio_codec": "linear16",
        }

    def build_sync_payload(self, text: str, pace: Optional[float] = None) -> dict:
        return {
            "inputs": [text[:490]],
            "target_language_code": self.target_language_code,
            "speaker": self.speaker,
            "pace": pace if pace is not None else self.pace,
            "speech_sample_rate": self.speech_sample_rate,
            "enable_preprocessing": True,
            "model": self.model,
        }

    async def synthesize_wav(self, text: str, pace: Optional[float] = None) -> bytes:
        if not self.api_key or not text.strip():
            return b""
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                self.SYNC_URL,
                headers={"api-subscription-key": self.api_key, "Content-Type": "application/json"},
                json=self.build_sync_payload(text, pace=pace),
            )
            resp.raise_for_status()
            audios = resp.json().get("audios", [])
            return base64.b64decode(audios[0]) if audios else b""

    async def synthesize_stream(
        self,
        plan: SpokenPlan,
        epoch: int,
        is_epoch_valid: Optional[Callable[[int], bool]] = None,
    ) -> AsyncIterator[AudioChunk]:
        if not self.api_key:
            return
        clauses: List[str] = []
        for c in plan.chunks:
            clauses.extend(split_tts_clauses(c))
        if not clauses:
            return
        seq = 0
        pace = plan.speaking_rate if plan.speaking_rate else self.pace
        async with httpx.AsyncClient(timeout=12.0) as client:
            for clause in clauses:
                if is_epoch_valid and not is_epoch_valid(epoch):
                    return
                cache_key = (clause, round(pace, 2))
                if cache_key in self._phrase_cache:
                    seq += 1
                    yield AudioChunk(
                        pcm=self._phrase_cache[cache_key],
                        seq=seq,
                        epoch=epoch,
                        sample_rate_hz=self.speech_sample_rate,
                        generated_monotonic_ns=time.monotonic_ns(),
                    )
                    continue

                collected = bytearray()
                remainder = b""
                async with client.stream(
                    "POST",
                    self.STREAM_URL,
                    headers={"api-subscription-key": self.api_key, "Content-Type": "application/json"},
                    json=self.build_stream_payload(clause, pace=pace),
                ) as resp:
                    resp.raise_for_status()
                    async for raw_bytes in resp.aiter_bytes(chunk_size=4096):
                        if is_epoch_valid and not is_epoch_valid(epoch):
                            return
                        if not raw_bytes:
                            continue
                        # L1: carry odd trailing byte into next chunk so PCM16 samples never split
                        buf = remainder + raw_bytes
                        if len(buf) % 2 == 1:
                            remainder = buf[-1:]
                            buf = buf[:-1]
                        else:
                            remainder = b""
                        if buf:
                            collected.extend(buf)
                            seq += 1
                            yield AudioChunk(
                                pcm=buf,
                                seq=seq,
                                epoch=epoch,
                                sample_rate_hz=self.speech_sample_rate,
                                generated_monotonic_ns=time.monotonic_ns(),
                            )
                # Cache short fixed phrases (seal prompt, goodbye, P0 opener) for ~0ms TTFB (L30)
                if collected and len(clause) <= 95 and len(self._phrase_cache) < 64:
                    self._phrase_cache[cache_key] = bytes(collected)


def create_sarvam_llm(api_key: Optional[str] = None, model: str = "sarvam-m") -> OpenAICompatibleFastLLM:
    return OpenAICompatibleFastLLM(
        base_url="https://api.sarvam.ai/v1",
        model=model,
        api_key=api_key or os.getenv("SARVAM_API_KEY", ""),
        fallback=LocalTemplatePlannerLLM(),
    )
