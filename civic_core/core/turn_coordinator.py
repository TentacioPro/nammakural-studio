"""Turn-taking, endpointing, barge-in physics, and epoch cancellation guard.

Implements Pillar 2 (Concepts #9-#17):
- Dynamic per-slot endpointing hangover budgets
- Speaker-paced EMA pause cadence + bounded low-confidence hangover extension (<= 1500 ms)
- Pause-and-resume hold window (250-350 ms) before committing barge-in
- Context-aware backchannel handling (punctuation-stripped; binding in confirmation/consent states)
- Two-way listening cues after > 5.5s continuous caller speech without flipping to SPEAKING
- Explicit stop-cue matcher + monotonic epoch cancellation
- Strict TurnCoordinator invariants (preserve TOOL_PENDING on backchannels; block AI wakeups in HUMAN_HANDOFF)
"""

from __future__ import annotations

import re
import time
from typing import Dict, Iterable, Optional, Set

from civic_core.core.contracts import SlotKind, TurnEvent, TurnState

_PUNCT_RE = re.compile(r"[^\w\s\u0B80-\u0BFF]+", re.UNICODE)


def strip_punctuation(text: str) -> str:
    return _PUNCT_RE.sub("", text or "").strip().lower()


class TurnCoordinator:
    def __init__(self, locale_cfg: Dict) -> None:
        self.state: TurnState = TurnState.LISTENING
        self.epoch: int = 1
        self.active_slot_kind: SlotKind = SlotKind.FREE_TEXT
        self.in_critical_confirmation: bool = False

        ep = locale_cfg.get("endpointing_ms", {})
        self.endpointing_ms: Dict[SlotKind, int] = {
            SlotKind.YES_NO: int(ep.get("YES_NO", 200)),
            SlotKind.SHORT_CHOICE: int(ep.get("SHORT_CHOICE", 420)),
            SlotKind.FREE_TEXT: int(ep.get("FREE_TEXT", 700)),
            SlotKind.DIGITS: int(ep.get("DIGITS", 1000)),
            SlotKind.ADDRESS: int(ep.get("ADDRESS", 1050)),
        }
        self.max_low_conf_extension_ms: int = min(int(ep.get("max_low_conf_extension_ms", 1500)), 1500)

        self.backchannels: Set[str] = {strip_punctuation(x) for x in locale_cfg.get("backchannels", [])}
        self.stop_cues: Set[str] = {strip_punctuation(x) for x in locale_cfg.get("stop_cues", [])}
        self.listening_cues = list(locale_cfg.get("listening_cues", ["Mm-hmm."]))

        # Timing / cadence state
        self.pause_hold_window_ms: int = 300
        self.listening_cue_after_ms: int = 5500
        self.ema_pause_ms: float = 450.0
        self.ema_alpha: float = 0.25

        self._speech_start_ns: Optional[int] = None
        self._silence_start_ns: Optional[int] = None
        self._barge_hold_start_ns: Optional[int] = None
        self._playback_paused: bool = False
        self._last_listening_cue_ns: int = 0

    def set_slot_context(self, slot_kind: SlotKind, in_critical_confirmation: bool = False) -> None:
        self.active_slot_kind = slot_kind
        self.in_critical_confirmation = in_critical_confirmation

    def bump_epoch(self, reason: str = "cancel") -> int:
        self.epoch += 1
        self._playback_paused = False
        self._barge_hold_start_ns = None
        return self.epoch

    def is_epoch_current(self, epoch: int) -> bool:
        return epoch == self.epoch

    def enter_thinking(self) -> None:
        if self.state == TurnState.HUMAN_HANDOFF:
            return
        self.state = TurnState.THINKING

    def on_playback_finished(self) -> None:
        if self.state == TurnState.SPEAKING:
            self.state = TurnState.LISTENING
            self._playback_paused = False
            self._barge_hold_start_ns = None

    def enter_speaking(self) -> None:
        if self.state == TurnState.HUMAN_HANDOFF:
            return
        self.state = TurnState.SPEAKING
        self._playback_paused = False
        self._barge_hold_start_ns = None

    def enter_tool_pending(self) -> None:
        if self.state == TurnState.HUMAN_HANDOFF:
            return
        self.state = TurnState.TOOL_PENDING

    def enter_human_handoff(self) -> int:
        self.state = TurnState.HUMAN_HANDOFF
        return self.bump_epoch("human_handoff")

    def resume_from_handoff(self) -> int:
        if self.state != TurnState.HUMAN_HANDOFF:
            return self.epoch
        self.state = TurnState.LISTENING
        return self.bump_epoch("resume_from_handoff")

    def is_backchannel(self, text: str) -> bool:
        cleaned = strip_punctuation(text)
        if not cleaned:
            return False
        # In confirmation/consent/readback states, acknowledgements are binding answers, NOT backchannels
        if self.in_critical_confirmation:
            return False
        return cleaned in self.backchannels

    def is_stop_cue(self, text: str) -> bool:
        cleaned = strip_punctuation(text)
        if not cleaned:
            return False
        if cleaned in self.stop_cues:
            return True
        return any(f" {cue} " in f" {cleaned} " for cue in self.stop_cues if len(cue) >= 4)

    def effective_hangover_ms(self, asr_confidence: float = 1.0, semantic_eot_prob: float = 0.5) -> int:
        base = self.endpointing_ms.get(self.active_slot_kind, 700)
        # Blend with caller's EMA pause rhythm (bounded)
        cadence_adjusted = int(0.75 * base + 0.25 * min(self.ema_pause_ms, 1200.0))
        # Semantic EOT shortening when high confidence completion
        if semantic_eot_prob >= 0.85:
            cadence_adjusted = int(cadence_adjusted * 0.8)
        elif semantic_eot_prob <= 0.25:
            cadence_adjusted = int(cadence_adjusted * 1.25)
        # Bounded low-confidence hangover extension (<= 1500 ms)
        if asr_confidence < 0.65:
            cadence_adjusted = min(cadence_adjusted + 300, self.max_low_conf_extension_ms)
        floor_ms = 900 if self.active_slot_kind in (SlotKind.FREE_TEXT, SlotKind.ADDRESS) else (200 if self.active_slot_kind == SlotKind.YES_NO and base < 400 else 600)
        return max(floor_ms, min(cadence_adjusted, self.max_low_conf_extension_ms))

    def record_caller_pause_ms(self, pause_ms: float) -> None:
        if 50.0 <= pause_ms <= 2000.0:
            self.ema_pause_ms = (1.0 - self.ema_alpha) * self.ema_pause_ms + self.ema_alpha * pause_ms

    def on_audio_activity(
        self,
        speech_prob: float,
        semantic_eot_prob: float = 0.5,
        asr_confidence: float = 1.0,
        partial_text: str = "",
        now_ns: Optional[int] = None,
    ) -> TurnEvent:
        now = now_ns if now_ns is not None else time.monotonic_ns()

        # Invariant: HUMAN_HANDOFF blocks all AI wakeups until explicit resume_from_handoff()
        if self.state == TurnState.HUMAN_HANDOFF:
            return TurnEvent(
                state=self.state,
                epoch=self.epoch,
                slot_kind=self.active_slot_kind,
                speech_prob=speech_prob,
                semantic_eot_prob=semantic_eot_prob,
                action="noop",
                reason="blocked_by_human_handoff",
                timestamp_ns=now,
            )

        is_speech = speech_prob >= 0.45

        # Explicit stop-cue during SPEAKING or THINKING commits immediate barge-in
        if partial_text and self.is_stop_cue(partial_text) and self.state in (TurnState.SPEAKING, TurnState.THINKING):
            self.bump_epoch("explicit_stop_cue")
            self.state = TurnState.LISTENING
            return TurnEvent(
                state=self.state,
                epoch=self.epoch,
                slot_kind=self.active_slot_kind,
                speech_prob=speech_prob,
                semantic_eot_prob=semantic_eot_prob,
                action="commit_barge_in",
                reason="explicit_stop_cue",
                timestamp_ns=now,
            )

        # Invariant: Preserve TOOL_PENDING on non-interrupting backchannels
        if self.state == TurnState.TOOL_PENDING:
            if partial_text and self.is_backchannel(partial_text):
                return TurnEvent(
                    state=self.state,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="noop",
                    reason="preserved_tool_pending_on_backchannel",
                    timestamp_ns=now,
                )
            if partial_text and self.is_stop_cue(partial_text):
                self.bump_epoch("stop_cue_during_tool")
                self.state = TurnState.LISTENING
                return TurnEvent(
                    state=self.state,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="commit_barge_in",
                    reason="stop_cue_during_tool",
                    timestamp_ns=now,
                )
            return TurnEvent(
                state=self.state,
                epoch=self.epoch,
                slot_kind=self.active_slot_kind,
                speech_prob=speech_prob,
                semantic_eot_prob=semantic_eot_prob,
                action="noop",
                reason="tool_pending",
                timestamp_ns=now,
            )

        # Pause-and-resume hold window during SPEAKING
        if self.state == TurnState.SPEAKING:
            if is_speech:
                if self._barge_hold_start_ns is None:
                    self._barge_hold_start_ns = now
                    self._playback_paused = True
                    # Do NOT increment epoch yet during hold window
                    return TurnEvent(
                        state=self.state,
                        epoch=self.epoch,
                        slot_kind=self.active_slot_kind,
                        speech_prob=speech_prob,
                        semantic_eot_prob=semantic_eot_prob,
                        action="pause_hold",
                        reason="barge_in_hold_started",
                        timestamp_ns=now,
                    )
                held_ms = (now - self._barge_hold_start_ns) / 1_000_000.0
                if held_ms >= self.pause_hold_window_ms:
                    # Check if it's only a backchannel (when not in critical confirmation)
                    if partial_text and self.is_backchannel(partial_text):
                        self._barge_hold_start_ns = None
                        self._playback_paused = False
                        return TurnEvent(
                            state=self.state,
                            epoch=self.epoch,
                            slot_kind=self.active_slot_kind,
                            speech_prob=speech_prob,
                            semantic_eot_prob=semantic_eot_prob,
                            action="resume_playback",
                            reason="non_interrupting_backchannel",
                            timestamp_ns=now,
                        )
                    self.bump_epoch("committed_barge_in")
                    self.state = TurnState.LISTENING
                    self._speech_start_ns = now
                    self._silence_start_ns = None
                    return TurnEvent(
                        state=self.state,
                        epoch=self.epoch,
                        slot_kind=self.active_slot_kind,
                        speech_prob=speech_prob,
                        semantic_eot_prob=semantic_eot_prob,
                        action="commit_barge_in",
                        reason="sustained_speech_past_hold_window",
                        timestamp_ns=now,
                    )
                return TurnEvent(
                    state=self.state,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="pause_hold",
                    reason="barge_in_holding",
                    timestamp_ns=now,
                )
            else:
                if self._playback_paused:
                    # Transient cough / horn ended within hold window -> resume playback without bumping epoch
                    self._playback_paused = False
                    self._barge_hold_start_ns = None
                    return TurnEvent(
                        state=self.state,
                        epoch=self.epoch,
                        slot_kind=self.active_slot_kind,
                        speech_prob=speech_prob,
                        semantic_eot_prob=semantic_eot_prob,
                        action="resume_playback",
                        reason="transient_noise_cleared",
                        timestamp_ns=now,
                    )
                return TurnEvent(
                    state=self.state,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="noop",
                    timestamp_ns=now,
                )

        # LISTENING / ENDPOINTING states
        if is_speech:
            if self._silence_start_ns is not None:
                pause_ms = (now - self._silence_start_ns) / 1_000_000.0
                self.record_caller_pause_ms(pause_ms)
                self._silence_start_ns = None
            if self._speech_start_ns is None:
                self._speech_start_ns = now
            self.state = TurnState.LISTENING

            # Subtle listening cue when caller speaks continuously > 5.5s without flipping to SPEAKING
            spoken_ms = (now - self._speech_start_ns) / 1_000_000.0
            since_last_cue_ms = (now - self._last_listening_cue_ns) / 1_000_000.0
            if spoken_ms >= self.listening_cue_after_ms and since_last_cue_ms >= self.listening_cue_after_ms:
                self._last_listening_cue_ns = now
                return TurnEvent(
                    state=TurnState.LISTENING,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="emit_listening_cue",
                    reason="continuous_speech_listening_cue",
                    timestamp_ns=now,
                )
            return TurnEvent(
                state=self.state,
                epoch=self.epoch,
                slot_kind=self.active_slot_kind,
                speech_prob=speech_prob,
                semantic_eot_prob=semantic_eot_prob,
                action="noop",
                timestamp_ns=now,
            )

        # Silence while LISTENING or ENDPOINTING
        if self._speech_start_ns is not None:
            if self._silence_start_ns is None:
                self._silence_start_ns = now
                self.state = TurnState.ENDPOINTING
            silence_ms = (now - self._silence_start_ns) / 1_000_000.0
            hangover_ms = self.effective_hangover_ms(asr_confidence=asr_confidence, semantic_eot_prob=semantic_eot_prob)
            if silence_ms >= hangover_ms:
                self._speech_start_ns = None
                self._silence_start_ns = None
                self.state = TurnState.THINKING
                return TurnEvent(
                    state=self.state,
                    epoch=self.epoch,
                    slot_kind=self.active_slot_kind,
                    speech_prob=speech_prob,
                    semantic_eot_prob=semantic_eot_prob,
                    action="end_of_turn",
                    reason=f"silence_{int(silence_ms)}ms_ge_hangover_{hangover_ms}ms",
                    timestamp_ns=now,
                )
            return TurnEvent(
                state=TurnState.ENDPOINTING,
                epoch=self.epoch,
                slot_kind=self.active_slot_kind,
                speech_prob=speech_prob,
                semantic_eot_prob=semantic_eot_prob,
                action="noop",
                reason="endpointing_hangover",
                timestamp_ns=now,
            )

        return TurnEvent(
            state=self.state,
            epoch=self.epoch,
            slot_kind=self.active_slot_kind,
            speech_prob=speech_prob,
            semantic_eot_prob=semantic_eot_prob,
            action="noop",
            timestamp_ns=now,
        )
