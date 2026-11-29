"""Synthetic voice caller: a real LiveKit participant that speaks scripted Tamil (Sarvam TTS, a different
voice from the agent), listens to the agent's audio, and can talk over it to measure barge-in.

    python -m scripts.voice_probe --agent civic-grievance --api http://localhost:8000 --token-file data/admin-token.txt

It goes through the whole production path: server-minted token -> LiveKit SFU -> worker -> Sarvam STT/TTS.
It prints a JSON report (timings measured on this client's clock) and writes it to evidence/voice-probe-*.json.
No audio is saved.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import aiohttp
import httpx
import numpy as np
from livekit import rtc

SR = 24000
FRAME_MS = 20
SPEAK_RMS = 350.0  # int16 RMS above this = agent audio playing

SCRIPTS = {
    # wait: "agent_done" = wait for the agent's reply to start and finish; "none" = go straight to the next step
    # barge_in: wait until the agent is replying, then talk over it after `after_s`
    "civic-grievance": [
        {"action": "consent", "wait": "agent_done"},
        {"say": "அண்ணா நகர் டவர் பார்க் பின்னாடி தெருவிளக்கு ரெண்டு நாளா எரியல", "wait": "agent_done"},
        {"action": "confirm", "wait": "agent_done"},
        {"say": "உறுதி", "wait": "agent_done"},
        {"say": "நன்றி, போதும்", "wait": "agent_done"},
    ],
    "civic-grievance-bargein": [
        {"say": "ஆமா", "wait": "agent_done"},
        {"say": "அண்ணா நகர் டவர் பார்க் பின்னாடி தெருவிளக்கு ரெண்டு நாளா எரியல", "wait": "none"},
        {"say": "இல்ல இல்ல, மூணு நாளா எரியல", "barge_in": True, "after_s": 1.5},
        {"say": "உறுதி", "wait": "agent_done"},
        {"say": "உறுதி", "wait": "agent_done"},
        {"say": "நன்றி, போதும்", "wait": "agent_done"},
    ],
    "helpline-guide": [
        {"say": "சென்னையில எங்க தெருவுல மூணு நாளா குப்பை எடுக்கல, யாரை கூப்பிடணும்?", "wait": "none"},
        {"say": "இல்ல, தண்ணி வரல, அதுக்கு என்ன நம்பர்?", "barge_in": True, "after_s": 1.5},
        {"say": "சரி நன்றி", "wait": "agent_done"},
    ],
}


class AgentEar:
    """Tracks when the agent's audio is audible, on this client's clock."""

    def __init__(self) -> None:
        self.speaking = False
        self.last_loud = 0.0
        self.segments: List[List[float]] = []  # [start, end]
        self.got_audio = asyncio.Event()

    async def listen(self, track: rtc.Track) -> None:
        stream = rtc.AudioStream(track, sample_rate=SR, num_channels=1)
        async for ev in stream:
            a = np.frombuffer(ev.frame.data, dtype=np.int16)
            rms = float(np.sqrt(np.mean(a.astype(np.float32) ** 2))) if a.size else 0.0
            t = time.monotonic()
            self.got_audio.set()
            if rms > SPEAK_RMS:
                self.last_loud = t
                if not self.speaking:
                    self.speaking = True
                    self.segments.append([t, t])
                self.segments[-1][1] = t
            elif self.speaking and t - self.last_loud > 0.6:
                self.speaking = False

    async def wait_done(self, after_segment: int = 0, timeout: float = 25.0, min_silence: float = 1.2) -> bool:
        """Wait until a segment newer than `after_segment` has started and then ended."""
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if len(self.segments) > after_segment and not self.speaking and time.monotonic() - self.last_loud > min_silence:
                return True
            await asyncio.sleep(0.05)
        return False

    async def wait_speaking(self, after: float, since: Optional[int] = None, timeout: float = 20.0) -> bool:
        n0 = len(self.segments) if since is None else since
        t0 = time.monotonic()
        while time.monotonic() - t0 < timeout:
            if len(self.segments) > n0 and self.speaking:
                await asyncio.sleep(after)
                return self.speaking
            await asyncio.sleep(0.02)
        return False


class Mouth:
    def __init__(self, source: rtc.AudioSource) -> None:
        self.source = source
        self.queue: asyncio.Queue[np.ndarray] = asyncio.Queue()
        self.talking = False

    async def pump(self) -> None:
        """Continuous 20 ms frames: queued speech, otherwise silence (a live mic never stops sending)."""
        n = SR * FRAME_MS // 1000
        silence = np.zeros(n, dtype=np.int16)
        buf = np.zeros(0, dtype=np.int16)
        next_t = time.monotonic()
        while True:
            if buf.size < n and not self.queue.empty():
                buf = np.concatenate([buf, self.queue.get_nowait()])
            chunk, buf = (buf[:n], buf[n:]) if buf.size >= n else (silence, buf)
            self.talking = chunk is not silence
            frame = rtc.AudioFrame(chunk.tobytes(), SR, 1, n)
            await self.source.capture_frame(frame)
            next_t += FRAME_MS / 1000
            await asyncio.sleep(max(0.0, next_t - time.monotonic()))

    async def say(self, pcm: np.ndarray) -> float:
        start = time.monotonic()
        await self.queue.put(pcm)
        return start


CIVIC_ANSWERS = {
    "category": "தெருவிளக்கு எரியல",
    "location_address": "அண்ணா நகர் டவர் பார்க் பின்னாடி",
    "issue_description": "தெருவிளக்கு ரெண்டு நாளா எரியல",
}


DEFAULT_DESCRIBE = "அண்ணா நகர் டவர் பார்க் பின்னாடி தெருவிளக்கு ரெண்டு நாளா எரியல"


async def adaptive_civic(report, ear, mouth, control, control_text, cards, http, max_steps: int = 14, describe: str = DEFAULT_DESCRIBE) -> None:
    """A caller with a goal: consent on screen, describe the problem, answer what the card says is missing,
    confirm once on screen and once by voice. After 2 failed spoken tries on the same field it types instead
    (the page's type box), as a real caller would when speech isn't understood."""

    async def say(text: str, label: str) -> None:
        n0 = len(ear.segments)
        pcm = await tts_pcm(text, http)
        start = await mouth.say(pcm)
        await asyncio.sleep(len(pcm) / SR)
        ok = await ear.wait_done(n0, timeout=25)
        new = ear.segments[n0:]
        report["steps"].append({"say": text, "why": label, "reply_heard": ok and bool(new),
                                "reply_start_after_speech_end_ms": round((new[0][0] - (start + len(pcm) / SR - 0.2)) * 1000) if new else None})

    async def act(action: str, label: str, text: str = "") -> None:
        n0 = len(ear.segments)
        resp = await control(action) if not text else await control_text(text)
        ok = await ear.wait_done(n0, timeout=25)
        report["steps"].append({"action": action, "why": label, "rpc": resp, "reply_heard": ok, **({"typed": text} if text else {})})

    # meta turns from the owner's first human call (synthetic look-alikes): answered, then bridged back
    await say("நீங்க என்ன செய்ய முடியும்?", "meta: help at consent")
    await act("consent", "consent on screen")
    await say("ஹலோ, கேக்குதா?", "meta: line check")
    await say(describe, "describe the problem")
    tries: Dict[str, int] = {}
    for _ in range(max_steps):
        await asyncio.sleep(0.3)
        card = cards[-1] if cards else {}
        stage = card.get("stage")
        if stage == "sealed":
            report["sealed_by"] = "voice+screen"
            await say("நன்றி, போதும்", "goodbye")
            return
        if stage == "confirm":
            if not card.get("screen_confirm_used"):
                await act("confirm", "screen confirm (1 of 2)")
            else:
                k = "seal"
                tries[k] = tries.get(k, 0) + 1
                word = "உறுதி" if tries[k] <= 2 else "confirm"
                await say(word, f"spoken confirm (2 of 2), try {tries[k]}")
                if tries[k] >= 4:
                    report["gave_up"] = "seal word not understood 4 times"
                    return
            continue
        missing = [m["key"] for m in card.get("missing", [])]
        field = missing[0] if missing else "location_address"  # disambiguation asks for the place again
        tries[field] = tries.get(field, 0) + 1
        answer = CIVIC_ANSWERS.get(field, "அண்ணா நகர் டவர் பார்க்")
        if tries[field] > 2:
            await act("text", f"typed {field} after {tries[field]-1} spoken tries", text=answer)
        else:
            await say(answer, f"answer {field}")
    report["gave_up"] = "step limit"


async def tts_pcm(text: str, session: aiohttp.ClientSession) -> np.ndarray:
    from livekit.plugins import sarvam

    tts = sarvam.TTS(target_language_code="ta-IN", model="bulbul:v3", speaker="rahul", speech_sample_rate=SR, http_session=session)
    parts = []
    async for ev in tts.synthesize(text):
        parts.append(np.frombuffer(ev.frame.data, dtype=np.int16))
    pcm = np.concatenate(parts) if parts else np.zeros(SR // 2, dtype=np.int16)
    return np.concatenate([pcm, np.zeros(SR // 5, dtype=np.int16)])


async def run(agent: str, api: str, token: str, out_dir: Path, describe: str = DEFAULT_DESCRIBE) -> Dict[str, Any]:
    H = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(timeout=15) as c:
        call = (await c.post(f"{api}/v1/calls", json={"agent_id": agent.replace("-bargein", ""), "test": True}, headers=H)).raise_for_status().json()
    report: Dict[str, Any] = {"agent": agent, "call_id": call["call_id"], "revision": call["revision"], "steps": [],
                              "clock": "probe client monotonic", "started_at": time.time()}
    async with aiohttp.ClientSession() as http:
        script = SCRIPTS[agent]
        pcms = {s["say"]: await tts_pcm(s["say"], http) for s in script if s.get("say") and agent != "civic-grievance"}
        cards: List[Dict[str, Any]] = []
        room = rtc.Room()
        ear = AgentEar()

        @room.on("track_subscribed")
        def _sub(track, pub, participant):
            if track.kind == rtc.TrackKind.KIND_AUDIO:
                asyncio.ensure_future(ear.listen(track))

        @room.on("data_received")
        def _data(pkt):
            if pkt.topic == "nk.card":
                try:
                    cards.append(json.loads(pkt.data.decode()))
                except ValueError:
                    pass

        async def control_text(text: str) -> str:
            agent_id = next((p.identity for p in room.remote_participants.values() if "lk.agent.state" in p.attributes), None)
            return await room.local_participant.perform_rpc(destination_identity=agent_id, method="nk.control", payload=json.dumps({"action": "text", "text": text}, ensure_ascii=False))

        async def control(action: str) -> str:
            agent_id = next((p.identity for p in room.remote_participants.values() if (p.kind == rtc.ParticipantKind.Value("PARTICIPANT_KIND_AGENT") or "lk.agent.state" in p.attributes)), None)
            return await room.local_participant.perform_rpc(destination_identity=agent_id, method="nk.control", payload=json.dumps({"action": action}))

        t_connect = time.monotonic()
        await room.connect(call["livekit_url"], call["token"])
        source = rtc.AudioSource(SR, 1)
        await room.local_participant.publish_track(rtc.LocalAudioTrack.create_audio_track("mic", source),
                                                   rtc.TrackPublishOptions(source=rtc.TrackSource.SOURCE_MICROPHONE))
        mouth = Mouth(source)
        pump = asyncio.create_task(mouth.pump())
        try:
            await asyncio.wait_for(ear.got_audio.wait(), 30)
            greeted = await ear.wait_done(0, timeout=30)
            report["greeting"] = {"heard": greeted, "first_audio_after_connect_s": round(ear.segments[0][0] - t_connect, 2) if ear.segments else None}
            barge_mark = len(ear.segments)
            if agent == "civic-grievance":
                script = []  # goal-directed caller below instead of a fixed script
                await adaptive_civic(report, ear, mouth, control, control_text, cards, http, describe=describe)
            for step in script:
                if step.get("action"):
                    n_before = len(ear.segments)
                    resp = await control(step["action"])
                    ok = await ear.wait_done(n_before, timeout=25)
                    report["steps"].append({"action": step["action"], "rpc": resp, "reply_heard": ok})
                    continue
                rec: Dict[str, Any] = {"say": step["say"], "barge_in": bool(step.get("barge_in"))}
                if step.get("barge_in"):
                    rec["agent_was_speaking"] = await ear.wait_speaking(step.get("after_s", 1.0), since=barge_mark)
                n_before = len(ear.segments)
                seg_at_start = ear.segments[-1][:] if ear.segments else None
                start = await mouth.say(pcms[step["say"]])
                dur = len(pcms[step["say"]]) / SR
                if step.get("barge_in"):
                    # how long the agent's audio kept going after we started talking over it
                    await asyncio.sleep(dur + 0.3)
                    cur = ear.segments[n_before - 1] if n_before else None
                    if cur and seg_at_start and cur[0] == seg_at_start[0]:
                        rec["agent_audio_stopped_after_ms"] = round((cur[1] - start) * 1000)
                    await ear.wait_done(len(ear.segments), timeout=25)
                elif step.get("wait") == "none":
                    await asyncio.sleep(dur)
                    barge_mark = len(ear.segments)
                else:
                    await asyncio.sleep(dur)
                    ok = await ear.wait_done(n_before, timeout=25)
                    new = ear.segments[n_before:]
                    rec["reply_heard"] = ok and bool(new)
                    if new:
                        rec["reply_start_after_speech_end_ms"] = round((new[0][0] - (start + dur - 0.2)) * 1000)
                report["steps"].append(rec)
        finally:
            await asyncio.sleep(1.0)
            pump.cancel()
            await room.disconnect()
    report["ended_at"] = time.time()
    report["cards_received"] = len(cards)
    report["last_card"] = cards[-1] if cards else None
    # let the worker and post-call worker finish
    async with httpx.AsyncClient(timeout=15) as c:
        for _ in range(40):
            d = (await c.get(f"{api}/v1/calls/{call['call_id']}", headers=H)).json()
            if d.get("disposition"):
                break
            await asyncio.sleep(1.0)
        turns = (await c.get(f"{api}/v1/calls/{call['call_id']}/turns", headers=H)).json()["items"]
    report["server"] = {"status": d.get("status"), "disposition": d.get("disposition"), "flags": d.get("flags"),
                        "cases": d.get("cases"), "receipts": d.get("receipts"), "end_reason": d.get("end_reason")}
    report["server_turns"] = [{"n": t["n"], "caller": t["user_text"], "agent": t["agent_text"], "interrupted": t["interrupted"],
                               "e2e_ms": round(t["metrics"]["e2e_latency"] * 1000) if t["metrics"].get("e2e_latency") else None,
                               "eot_ms": round(t["metrics"]["end_of_turn_delay"] * 1000) if t["metrics"].get("end_of_turn_delay") else None,
                               "stt_ms": round(t["metrics"]["transcription_delay"] * 1000) if t["metrics"].get("transcription_delay") else None,
                               "kind": (t["decision"] or {}).get("kind"), "case_status": (t["decision"] or {}).get("case_status")} for t in turns]
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"voice-probe-{agent}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    p.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    report["written_to"] = str(p)
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="civic-grievance")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--token-file", default="data/admin-token.txt")
    ap.add_argument("--out", default="evidence/voice")
    ap.add_argument("--describe", default=DEFAULT_DESCRIBE, help="the caller's first complaint sentence (civic)")
    a = ap.parse_args()
    if not os.environ.get("SARVAM_API_KEY"):
        raise SystemExit("SARVAM_API_KEY is needed for the probe's own caller voice")
    tok = Path(a.token_file).read_text(encoding="utf-8").strip()
    rep = asyncio.run(run(a.agent, a.api.rstrip("/"), tok, Path(a.out), a.describe))
    print(json.dumps(rep, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
