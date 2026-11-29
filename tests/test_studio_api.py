import importlib
import json
import os

import pytest
from fastapi.testclient import TestClient

from studio_api.auth import hash_token

ADMIN, OPER, VIEW, SVC = "adm-" + "a" * 40, "op-" + "b" * 40, "vw-" + "c" * 40, "s" * 40


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DB_PATH", str(tmp_path / "studio.db"))
    monkeypatch.setenv("STUDIO_SANDBOX_DIR", str(tmp_path / "sandbox"))
    monkeypatch.setenv("STUDIO_OPERATOR_TOKENS", f"admin:{hash_token(ADMIN)},operator:{hash_token(OPER)},viewer:{hash_token(VIEW)}")
    monkeypatch.setenv("STUDIO_SERVICE_TOKEN", SVC)
    monkeypatch.setenv("LIVEKIT_API_KEY", "devkey")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "x" * 40)
    monkeypatch.delenv("STUDIO_WEBHOOK_URL", raising=False)
    import studio_api.app as appmod

    importlib.reload(appmod)
    return TestClient(appmod.app), appmod


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def test_operator_routes_fail_closed_without_tokens(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DB_PATH", str(tmp_path / "x.db"))
    monkeypatch.delenv("STUDIO_OPERATOR_TOKENS", raising=False)
    import studio_api.app as appmod

    importlib.reload(appmod)
    c = TestClient(appmod.app)
    r = c.get("/v1/agents", headers=H("anything"))
    assert r.status_code == 503 and r.json()["error"]["code"] == "auth_not_configured"
    assert c.get("/readyz").status_code == 503


def test_roles_enforced(client):
    c, _ = client
    assert c.get("/v1/agents").status_code == 401
    assert c.get("/v1/agents", headers=H("wrong")).status_code == 401
    assert c.get("/v1/agents", headers=H(VIEW)).status_code == 200
    assert c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(VIEW)).status_code == 403
    assert c.post("/v1/agents/civic-grievance/publish", json={"revision": 1}, headers=H(OPER)).status_code == 403


def test_internal_routes_need_service_token(client):
    c, _ = client
    assert c.get("/internal/calls/x/snapshot").status_code == 401
    assert c.get("/internal/calls/x/snapshot", headers=H(ADMIN)).status_code == 401


def test_call_token_is_server_minted_with_dispatch_and_snapshot(client):
    c, _ = client
    r = c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(OPER))
    assert r.status_code == 200, r.text
    out = r.json()
    import jwt as _  # noqa: F401  (pyjwt ships with livekit-api)
    from livekit.api import TokenVerifier

    claims = TokenVerifier("devkey", "x" * 40).verify(out["token"])
    assert claims.video.room == out["room"]
    disp = claims.room_config.agents[0]
    assert disp.agent_name == "studio-runtime" and json.loads(disp.metadata)["call_id"] == out["call_id"]
    snap = c.get(f"/internal/calls/{out['call_id']}/snapshot", headers=H(SVC)).json()
    assert snap["config"]["architecture"] == "civic_flow" and snap["revision"] == 1


def test_publish_gate_blocks_without_eval_and_versions_diff(client):
    c, appmod = client
    r = c.post("/v1/agents/civic-grievance/publish", json={"revision": 1}, headers=H(ADMIN))
    assert r.status_code == 409 and "no finished eval run" in r.json()["error"]["message"]
    cfg = c.get("/v1/agents/civic-grievance/versions/1", headers=H(VIEW)).json()["config"]
    cfg["tts"]["pace"] = 0.9
    r2 = c.post("/v1/agents/civic-grievance/versions", json={"config": cfg, "note": "slower"}, headers=H(OPER))
    assert r2.status_code == 200 and r2.json()["revision"] == 2
    d = c.get("/v1/agents/civic-grievance/diff?a=1&b=2", headers=H(VIEW)).json()
    assert d["changes"] == [{"key": "tts.pace", "a": 1.0, "b": 0.9}]
    bad = dict(cfg, turn={**cfg["turn"], "preemptive_generation": True})
    assert c.post("/v1/agents/civic-grievance/versions", json={"config": bad}, headers=H(OPER)).status_code == 422


def test_publish_after_passing_eval(client):
    c, appmod = client
    rep = {"scored": 4, "skipped": 0, "pass_rate": 1.0}
    for suite in ("civic_golden", "civic_consent", "civic_e2e", "civic_repair", "civic_understanding"):
        appmod.db.x("INSERT INTO eval_runs(id, agent_id, revision, suite, repeat, status, pass_rate, report, created_at, finished_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"e-{suite}", "civic-grievance", 1, suite, 1, "done", 1.0, json.dumps(rep), 1, 2))
    r = c.post("/v1/agents/civic-grievance/publish", json={"revision": 1}, headers=H(ADMIN))
    assert r.status_code == 200, r.text
    assert c.get("/v1/agents/civic-grievance", headers=H(VIEW)).json()["published_revision"] == 1


def _events(call_id, evs, c):
    r = c.post(f"/internal/calls/{call_id}/events", json={"events": evs}, headers=H(SVC))
    assert r.status_code == 200, r.text


def test_ingest_builds_turns_seals_case_and_postcall_sends_sandbox_only(client, tmp_path):
    c, appmod = client
    from postcall.engine import claim_completion, claim_outbox, deliver, run_completion

    call = c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(OPER)).json()
    cid = call["call_id"]
    sealed = {"case_id": "CASE-TEST00001", "slots": {"issue": "streetlight", "phone": "9" * 10}, "formal_petition": "petition",
              "channel_id": "gcc_pgrs", "confirmation_count": 2}
    evs = [
        {"seq": 1, "kind": "call_started", "at": 100.0, "data": {"providers": {"stt": {"class": "x"}}}},
        {"seq": 2, "kind": "message", "at": 101.0, "data": {"role": "assistant", "text": "greeting", "metrics": {}}},
        {"seq": 3, "kind": "message", "at": 102.0, "data": {"role": "user", "text": "aama", "metrics": {"end_of_turn_delay": 0.4}}},
        {"seq": 4, "kind": "decision", "at": 102.1, "data": {"kind": "consent_granted"}},
        {"seq": 5, "kind": "message", "at": 102.5, "data": {"role": "assistant", "text": "sollunga", "metrics": {"e2e_latency": 0.8}}},
        {"seq": 6, "kind": "message", "at": 103.0, "data": {"role": "user", "text": "urudhi", "metrics": {}}},
        {"seq": 7, "kind": "decision", "at": 103.1, "data": {"kind": "flow_turn", "case_status": "APPROVED", "case_id": "CASE-TEST00001", "sealed_case": sealed}},
        {"seq": 8, "kind": "message", "at": 103.5, "data": {"role": "assistant", "text": "sealed", "interrupted": True, "metrics": {"e2e_latency": 3.1}}},
        {"seq": 9, "kind": "closed", "at": 104.0, "data": {"reason": "participant_disconnected"}},
    ]
    _events(cid, evs, c)
    _events(cid, evs[:3], c)  # recorder retry: duplicates must be ignored
    turns = c.get(f"/v1/calls/{cid}/turns", headers=H(VIEW)).json()["items"]
    assert [t["n"] for t in turns] == [0, 1, 2]
    assert turns[1]["user_text"] == "aama" and turns[1]["agent_text"] == "sollunga"
    assert turns[2]["interrupted"] is True and turns[2]["decision"]["case_status"] == "APPROVED"
    case = c.get("/v1/cases/CASE-TEST00001", headers=H(VIEW)).json()
    assert case["status"] == "SEALED" and case["slots"]["phone"] == "[REDACTED]"

    claim = claim_completion(appmod.db)
    assert claim and claim[0] == cid
    assert run_completion(appmod.db, *claim, webhook_url="") == []
    callv = c.get(f"/v1/calls/{cid}", headers=H(VIEW)).json()
    assert callv["status"] == "ended" and callv["disposition"] == "sealed"
    assert "agent_interrupted" in callv["flags"] and "slow_turn" in callv["flags"] and callv["qa_sampled"]

    item = claim_outbox(appmod.db)
    assert item["kind"] == "case_delivery"
    assert deliver(appmod.db, item, sandbox_dir=str(tmp_path / "sbx")) == "sent"
    case = c.get("/v1/cases/CASE-TEST00001", headers=H(VIEW)).json()
    assert case["status"] == "SENT" and case["sandbox"] == 1 and case["office_reference"] is None
    assert [t["to_status"] for t in case["transitions"]] == ["SEALED", "QUEUED", "SENT"]
    rec = c.get(f"/v1/calls/{cid}", headers=H(VIEW)).json()["receipts"]
    assert rec[0]["sandbox"] == 1 and rec[0]["external_reference"] is None
    written = json.loads((tmp_path / "sbx" / "CASE-TEST00001.json").read_text(encoding="utf-8"))
    assert written["sandbox"] is True and written["slots"]["phone"] == "[REDACTED]"
    assert claim_outbox(appmod.db) is None  # nothing sent twice


def test_no_code_path_sets_verified_or_invents_a_reference():
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parent.parent
    for p in list((root / "studio_api").glob("*.py")) + list((root / "postcall").glob("*.py")) + list((root / "runtime").rglob("*.py")):
        s = p.read_text(encoding="utf-8")
        assert not re.search(r"[\"']VERIFIED[\"']", s), p
        assert not re.search(r"SBX-", s), p


def test_acknowledged_needs_office_reference(client):
    c, appmod = client
    from studio_api.cases import TransitionError, create_sealed_case, transition

    create_sealed_case(appmod.db, case={"case_id": "CASE-X", "slots": {}}, call_id="c", agent_id="a", sandbox=True)
    transition(appmod.db, "CASE-X", "QUEUED", actor="t", reason="t")
    transition(appmod.db, "CASE-X", "SENT", actor="t", reason="t")
    with pytest.raises(TransitionError):
        transition(appmod.db, "CASE-X", "ACKNOWLEDGED", actor="t", reason="no ref")
    with pytest.raises(TransitionError):
        transition(appmod.db, "CASE-X", "SEALED", actor="t", reason="backwards")


def test_completion_resumes_after_crash_and_lease_loss(client):
    c, appmod = client
    from postcall import engine

    call = c.post("/v1/calls", json={"agent_id": "helpline-guide"}, headers=H(OPER)).json()
    engine.enqueue_completion(appmod.db, call["call_id"])
    cid, tok, steps = engine.claim_completion(appmod.db, lease_s=60)
    assert engine.checkpoint(appmod.db, cid, tok, "summary")
    # worker dies here; a second worker can't take the job while the lease is live
    assert engine.claim_completion(appmod.db) is None
    appmod.db.x("UPDATE completion_jobs SET lease_until=0 WHERE call_id=?", (cid,))
    cid2, tok2, steps2 = engine.claim_completion(appmod.db)
    assert cid2 == cid and steps2 == ["summary"]
    assert not engine.checkpoint(appmod.db, cid, tok, "qa")  # the old worker's lease is gone
    assert engine.run_completion(appmod.db, cid2, tok2, steps2, webhook_url="") == []
    job = appmod.db.one("SELECT status, steps FROM completion_jobs WHERE call_id=?", (cid,))
    assert job["status"] == "done" and json.loads(job["steps"]) == ["summary", "qa", "case_outbox", "webhook", "done"]


class _Resp:
    def __init__(self, code):
        self.status_code = code


class _Http:
    def __init__(self, codes):
        self.codes = list(codes)
        self.calls = 0

    def post(self, *a, **k):
        self.calls += 1
        return _Resp(self.codes.pop(0))


def test_webhook_backoff_dead_letter_and_retry(client):
    c, appmod = client
    from postcall import engine

    db = appmod.db
    oid = engine.enqueue_outbox(db, kind="webhook", call_id="c1", case_id=None, target="http://hook", key="k1", payload={"phone": "1"}, max_attempts=2)
    assert engine.enqueue_outbox(db, kind="webhook", call_id="c1", case_id=None, target="http://hook", key="k1", payload={}) is None  # idempotent
    item = engine.claim_outbox(db)
    assert engine.deliver(db, item, http=_Http([503])) == "pending"
    db.x("UPDATE outbox SET next_attempt_at=0 WHERE id=?", (oid,))
    item = engine.claim_outbox(db)
    assert engine.deliver(db, item, http=_Http([503])) == "dead"
    assert engine.retry_dead(db, oid)
    item = engine.claim_outbox(db)
    assert engine.deliver(db, item, http=_Http([200])) == "sent"
    oid2 = engine.enqueue_outbox(db, kind="webhook", call_id="c1", case_id=None, target="http://hook", key="k2", payload={})
    item = engine.claim_outbox(db)
    assert engine.deliver(db, item, http=_Http([404])) == "dead"  # permanent 4xx: no retries


def test_live_delivery_refuses_without_adapter(client, monkeypatch):
    c, appmod = client
    from postcall import engine
    from studio_api.cases import create_sealed_case

    monkeypatch.setenv("STUDIO_DELIVERY_LIVE", "1")
    create_sealed_case(appmod.db, case={"case_id": "CASE-L", "slots": {}}, call_id="c", agent_id="a", sandbox=False)
    engine.enqueue_outbox(appmod.db, kind="case_delivery", call_id="c", case_id="CASE-L", target="x", key="L", payload={})
    item = engine.claim_outbox(appmod.db)
    assert engine.deliver(appmod.db, item) == "dead"
    assert appmod.db.one("SELECT outcome FROM receipts WHERE outbox_id=?", (item["id"],))["outcome"] == "refused"


def test_coverage_view_reads_blueprint(client):
    c, _ = client
    r = c.get("/v1/coverage", headers=H(VIEW))
    assert r.status_code == 200
    d = r.json()
    assert len(d["concepts"]) == 253 and set(d["agents"]) == {"civic-grievance", "helpline-guide"}


def test_text_test_panel_civic(client):
    c, _ = client
    r = c.post("/v1/agents/civic-grievance/test-text", json={"text": "aama"}, headers=H(OPER)).json()
    assert r["decision"]["kind"] == "consent_granted"
    r2 = c.post("/v1/agents/civic-grievance/test-text", json={"text": "Anna Nagar Tower Park streetlight eriyala", "session": r["session"]}, headers=H(OPER)).json()
    assert r2["decision"]["kind"] == "flow_turn" and r2["reply"]


def test_ingest_decision_before_user_message_stays_on_its_turn(client):
    """Code-driven agents decide inside llm_node, before LiveKit adds the user message (seen in the first live call)."""
    c, _ = client
    cid = c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(OPER)).json()["call_id"]
    _events(cid, [
        {"seq": 1, "kind": "message", "at": 1, "data": {"role": "assistant", "text": "consent?", "metrics": {}}},
        {"seq": 2, "kind": "decision", "at": 2, "data": {"kind": "consent_granted", "user_text": "aama"}},
        {"seq": 3, "kind": "message", "at": 2, "data": {"role": "user", "text": "aama", "metrics": {"end_of_turn_delay": 0.5}}},
        {"seq": 4, "kind": "message", "at": 3, "data": {"role": "assistant", "text": "sollunga", "metrics": {"e2e_latency": 0.7}}},
        {"seq": 5, "kind": "decision", "at": 4, "data": {"kind": "flow_turn", "user_text": "streetlight"}},
        {"seq": 6, "kind": "message", "at": 4, "data": {"role": "user", "text": "streetlight", "metrics": {}}},
        {"seq": 7, "kind": "message", "at": 5, "data": {"role": "assistant", "text": "readback", "metrics": {}}},
    ], c)
    t = c.get(f"/v1/calls/{cid}/turns", headers=H(VIEW)).json()["items"]
    assert [(x["n"], x["user_text"], x["agent_text"], (x["decision"] or {}).get("kind")) for x in t] == [
        (0, None, "consent?", None), (1, "aama", "sollunga", "consent_granted"), (2, "streetlight", "readback", "flow_turn")]
    assert "_awaiting_user_msg" not in t[1]["metrics"] and t[1]["metrics"]["e2e_latency"] == 0.7


def test_ingest_interrupted_reply_is_not_merged_into_the_next_turn(client):
    """Owner's first call (synthetic look-alike): a reply interrupted by typed text arrived after the typed turn
    opened, and was glued onto that turn's reply (one stored agent_text held two replies)."""
    c, _ = client
    cid = c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(OPER)).json()["call_id"]
    _events(cid, [
        {"seq": 1, "kind": "message", "at": 1, "data": {"role": "assistant", "text": "consent?", "metrics": {}}},
        {"seq": 2, "kind": "decision", "at": 2, "data": {"kind": "meta_greeting", "user_text": "hello", "tts_text": "vanakkam, ketkuthu. problem enna?"}},
        {"seq": 3, "kind": "message", "at": 2, "data": {"role": "user", "text": "hello", "metrics": {}}},
        # the caller types while that reply plays: the typed turn opens before the interrupted reply is recorded
        {"seq": 4, "kind": "screen_action", "at": 3, "data": {"action": "text"}},
        {"seq": 5, "kind": "decision", "at": 3, "data": {"kind": "meta_hear_check", "user_text": "kekkudha", "tts_text": "aama, nalla ketkuthu. problem enna?"}},
        {"seq": 6, "kind": "message", "at": 3, "data": {"role": "user", "text": "kekkudha", "metrics": {}}},
        {"seq": 7, "kind": "message", "at": 3, "data": {"role": "assistant", "text": "vanakkam, ketkuthu.", "interrupted": True, "metrics": {}}},
        {"seq": 8, "kind": "message", "at": 5, "data": {"role": "assistant", "text": "aama, nalla ketkuthu. problem enna?", "metrics": {}}},
        {"seq": 9, "kind": "message", "at": 9, "data": {"role": "assistant", "text": "nudge?", "metrics": {}}},
    ], c)
    t = c.get(f"/v1/calls/{cid}/turns", headers=H(VIEW)).json()["items"]
    assert [(x["n"], x["user_text"], x["agent_text"], x["interrupted"]) for x in t] == [
        (0, None, "consent?", 0), (1, "hello", "vanakkam, ketkuthu.", 1),
        (2, "kekkudha", "aama, nalla ketkuthu. problem enna?", 0), (3, None, "nudge?", 0)]


def test_public_case_status_is_status_only_and_says_sandbox(client):
    c, appmod = client
    cid = c.post("/v1/calls", json={"agent_id": "civic-grievance"}, headers=H(OPER)).json()["call_id"]
    _events(cid, [
        {"seq": 1, "kind": "decision", "at": 1, "data": {"kind": "flow_turn", "user_text": "x", "sealed_case": {
            "case_id": "CASE-ABCDEF1234", "slots": {"category": "streetlight", "contact_phone": "9" * 10}, "confirmation_count": 2}}},
    ], c)
    r = c.get("/v1/public/cases/CASE-ABCDEF1234")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "SEALED" and body["sandbox"] is True and body["timeline"][0]["by"] == "caller"
    assert "slots" not in body and "petition" not in body and "call_id" not in body and "9999" not in r.text
    assert c.get("/v1/public/cases/not-a-case").status_code == 404
    assert c.get("/v1/public/cases/CASE-000000").status_code == 404
    # operator view: routing evidence without personal fields for a viewer
    v = c.get("/v1/cases/CASE-ABCDEF1234", headers=H(VIEW)).json()
    assert v["routing"] == {"category": "streetlight"} and v["petition"] is None


def test_runtime_facts_and_hazard_tester(client):
    c, _ = client
    r = c.get("/v1/agents/civic-grievance/runtime", headers=H(VIEW)).json()
    assert r["hazard_rules"] and any(t["name"] == "seal_grievance_draft" for t in r["tools"]) and r["slots"]
    h = c.post("/v1/agents/civic-grievance/hazard-test", json={"text": "வீட்டுல gas leak ஆகுது"}, headers=H(OPER)).json()
    assert h["triggered"] and h["priority"] == "P0"
    assert not c.post("/v1/agents/civic-grievance/hazard-test", json={"text": "தீர்த்து வையுங்க"}, headers=H(OPER)).json()["triggered"]
    o = c.get("/v1/overview", headers=H(VIEW)).json()
    assert [f["step"] for f in o["funnel"]][0] == "Civic calls started" and isinstance(o["alerts"], list)
