---
id: 001
title: LiveKit runtime and turn-taking
status: done
effort: high
allowed_paths:
  - runtime/worker.py
  - runtime/factory.py
  - runtime/recorder.py
  - livekit.yaml
  - docker-compose.yml
---
# 001 LiveKit runtime and turn-taking

## Goal
One generic LiveKit Agents worker (`studio-runtime`, explicit dispatch) serves every agent from a frozen per-call config snapshot. It uses Sarvam streaming STT/TTS, Silero VAD and LiveKit turn handling: endpointing 0.5–3.0 s, VAD interruption with `min_words` 0, false-interruption resume after 2 s, and two silence nudges. Every session event goes through the PII firewall to the API. Fixes build 5 root causes 1, 2, 3 and 9.

## Non-goals
No LiveKit Cloud features (adaptive interruption, inference). No semantic turn model for Tamil (none exists). No SIP. No egress recording.

## Interfaces
Dispatch metadata `{call_id}` → `GET /internal/calls/{id}/snapshot`. Recorder → `POST /internal/calls/{id}/events` `{events:[{seq,kind,at,data}]}`, with kinds `call_started`, `user_final`, `message`, `decision`, `agent_state`, `user_state`, `false_interruption`, `nudge`, `screen_action`, `error`, `closed`, `call_finished`. RPC `nk.control` and data topic `nk.card` (civic only, spec 008).

## Invariants touched
I4 (scrubbed events), I7, I8 (no client-chosen sessions).

## Tempting but wrong
Enabling preemptive generation for civic, because state mutates per turn. Using the LiveKit turn detector for ta-IN (it has no Tamil). Registering RPC before `session.start()`, because the room isn't connected yet.

## Acceptance tests
- voice probe: agent audio stops ≤1 s after the caller talks over it (859/828 ms recorded)
- server reply p50 under 1 s for civic (707 ms overall)
- lone short answers transcribed with `high_vad_sensitivity`
- worker logs show no errors except data-channel teardown after hang-up
