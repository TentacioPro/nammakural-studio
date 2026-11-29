"""System Tools, Human Transfer, Subagent Transfer (Multi-Agent), Webhook Tools & MCP Registry.

Covers ElevenAgents-style extensibility without code edits:
- Built-in System Tools: end_call, skip_turn, play_dtmf, flag_for_review,
  transfer_to_human (HITL / PSTN warm transfer with whisper summary),
  transfer_to_agent (subagent routing preserving session slots & audit trail)
- Webhook Tools: configurable HTTP POST/GET tools invoked via DynamicToolEngine
- MCP (Model Context Protocol) Server Registry: JSON-RPC 2.0 tool discovery & execution
  with approval_policy ('auto' | 'require_approval')
"""

from __future__ import annotations

import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import httpx


@dataclass
class SubagentProfile:
    agent_id: str
    name: str
    specialty: str
    system_prompt: str
    voice_rate: float = 1.0
    allowed_tools: List[str] = field(default_factory=list)


@dataclass
class MCPServerConfig:
    server_id: str
    name: str
    url: str
    transport: str = "http_jsonrpc"  # http_jsonrpc | sse
    approval_policy: str = "require_approval"  # auto | require_approval
    enabled: bool = True
    auth_header: str = ""
    discovered_tools: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class WebhookToolConfig:
    tool_id: str
    name: str
    description: str
    url: str
    method: str = "POST"
    side_effect_class: str = "read_only"  # read_only | mutation
    enabled: bool = True


class AgentToolsAndMCPManager:
    def __init__(self) -> None:
        # Default specialist subagents for grievance workflows
        self.subagents: Dict[str, SubagentProfile] = {
            "intake_primary": SubagentProfile(
                agent_id="intake_primary",
                name="Primary Civic Intake Agent",
                specialty="General citizen grievance collection, slot validation, and draft preparation",
                system_prompt="Warm, concise civic intake assistant collecting grievance slots in <= 2 sentences.",
                allowed_tools=["lookup_jurisdiction", "check_duplicate_cases", "transfer_to_agent", "transfer_to_human"],
            ),
            "emergency_triage": SubagentProfile(
                agent_id="emergency_triage",
                name="Emergency Safety Triage Subagent",
                specialty="Immediate P0/P1 hazard guidance and direct emergency escalation",
                system_prompt="Calm, urgent life-safety triage agent directing caller to verified emergency services.",
                voice_rate=0.92,
                allowed_tools=["transfer_to_human", "flag_for_review", "end_call"],
            ),
            "status_tracker": SubagentProfile(
                agent_id="status_tracker",
                name="Case Status & Follow-Up Subagent",
                specialty="Lookup existing grievance status, handoff receipts, and cluster updates",
                system_prompt="Concise status assistant reading back verified case status and reference IDs at 0.75x speed.",
                voice_rate=0.85,
                allowed_tools=["lookup_case_status", "transfer_to_agent", "transfer_to_human"],
            ),
        }
        self.active_agent_by_session: Dict[str, str] = {}
        self.mcp_servers: Dict[str, MCPServerConfig] = {}
        self.webhook_tools: Dict[str, WebhookToolConfig] = {}
        self.pending_mcp_approvals: Dict[str, Dict[str, Any]] = {}
        self.transfer_history: List[Dict[str, Any]] = []

    def get_active_agent(self, session_id: str) -> SubagentProfile:
        aid = self.active_agent_by_session.get(session_id, "intake_primary")
        return self.subagents.get(aid, self.subagents["intake_primary"])

    def register_subagent(self, profile: SubagentProfile) -> None:
        self.subagents[profile.agent_id] = profile

    def transfer_to_agent(self, session_id: str, target_agent_id: str, reason: str, carried_slots: Dict[str, Any]) -> Dict[str, Any]:
        if target_agent_id not in self.subagents:
            raise KeyError(f"Unknown subagent: {target_agent_id}")
        prev = self.active_agent_by_session.get(session_id, "intake_primary")
        self.active_agent_by_session[session_id] = target_agent_id
        record = {
            "transfer_id": f"XFER-{uuid.uuid4().hex[:8].upper()}",
            "type": "agent_transfer",
            "session_id": session_id,
            "from_agent": prev,
            "to_agent": target_agent_id,
            "reason": reason,
            "carried_slot_keys": list(carried_slots.keys()),
            "ts_utc": time.time(),
        }
        self.transfer_history.append(record)
        return record

    def register_human_transfer(
        self, session_id: str, target_queue: str, whisper_summary: str, phone_number: Optional[str] = None
    ) -> Dict[str, Any]:
        record = {
            "transfer_id": f"HITL-{uuid.uuid4().hex[:8].upper()}",
            "type": "human_transfer",
            "session_id": session_id,
            "target_queue": target_queue,
            "phone_number": phone_number or "",
            "whisper_summary": whisper_summary,
            "ts_utc": time.time(),
        }
        self.transfer_history.append(record)
        return record

    # --- Webhook Tools ---
    def register_webhook_tool(self, tool: WebhookToolConfig) -> None:
        self.webhook_tools[tool.tool_id] = tool

    async def execute_webhook_tool(self, tool_id: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if tool_id not in self.webhook_tools:
            raise KeyError(f"Webhook tool not found: {tool_id}")
        tool = self.webhook_tools[tool_id]
        if not tool.enabled:
            raise RuntimeError(f"Webhook tool disabled: {tool_id}")
        async with httpx.AsyncClient(timeout=5.0) as client:
            if tool.method.upper() == "GET":
                resp = await client.get(tool.url, params=arguments)
            else:
                resp = await client.post(tool.url, json=arguments)
            resp.raise_for_status()
            return {"status_code": resp.status_code, "data": resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text}

    # --- MCP (Model Context Protocol) JSON-RPC 2.0 Registry & Approval Gate ---
    def register_mcp_server(self, cfg: MCPServerConfig) -> None:
        self.mcp_servers[cfg.server_id] = cfg

    async def discover_mcp_tools(self, server_id: str) -> List[Dict[str, Any]]:
        if server_id not in self.mcp_servers:
            raise KeyError(f"MCP server not found: {server_id}")
        srv = self.mcp_servers[server_id]
        payload = {"jsonrpc": "2.0", "id": f"disc-{uuid.uuid4().hex[:6]}", "method": "tools/list", "params": {}}
        headers = {"Content-Type": "application/json"}
        if srv.auth_header:
            headers["Authorization"] = srv.auth_header
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.post(srv.url, json=payload, headers=headers)
                resp.raise_for_status()
                tools = resp.json().get("result", {}).get("tools", [])
                srv.discovered_tools = tools
                return tools
        except Exception as exc:
            return [{"error": f"discovery_unreachable:{exc}"}]

    async def call_mcp_tool(
        self,
        session_id: str,
        server_id: str,
        tool_name: str,
        arguments: Dict[str, Any],
        approved: bool = False,
    ) -> Dict[str, Any]:
        if server_id not in self.mcp_servers:
            raise KeyError(f"MCP server not found: {server_id}")
        srv = self.mcp_servers[server_id]
        if not srv.enabled:
            raise RuntimeError(f"MCP server disabled: {server_id}")

        if srv.approval_policy == "require_approval" and not approved:
            approval_id = f"MCPA-{uuid.uuid4().hex[:8].upper()}"
            req = {
                "approval_id": approval_id,
                "status": "awaiting_approval",
                "session_id": session_id,
                "server_id": server_id,
                "tool_name": tool_name,
                "arguments": arguments,
                "created_at_utc": time.time(),
            }
            self.pending_mcp_approvals[approval_id] = req
            return req

        payload = {
            "jsonrpc": "2.0",
            "id": f"call-{uuid.uuid4().hex[:6]}",
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        headers = {"Content-Type": "application/json"}
        if srv.auth_header:
            headers["Authorization"] = srv.auth_header
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.post(srv.url, json=payload, headers=headers)
                resp.raise_for_status()
                return {"status": "success", "result": resp.json().get("result")}
        except Exception as exc:
            return {"status": "failure", "error": str(exc)}

    async def resolve_mcp_approval(self, approval_id: str, approve: bool) -> Dict[str, Any]:
        req = self.pending_mcp_approvals.pop(approval_id, None)
        if not req:
            raise KeyError(f"Approval ID not found: {approval_id}")
        if not approve:
            return {"approval_id": approval_id, "status": "rejected"}
        return await self.call_mcp_tool(
            session_id=req["session_id"],
            server_id=req["server_id"],
            tool_name=req["tool_name"],
            arguments=req["arguments"],
            approved=True,
        )

    def snapshot_state(self) -> Dict[str, Any]:
        return {
            "system_tools": [
                "end_call",
                "skip_turn",
                "play_dtmf",
                "flag_for_review",
                "transfer_to_human",
                "transfer_to_agent",
            ],
            "subagents": {k: asdict(v) for k, v in self.subagents.items()},
            "mcp_servers": {k: asdict(v) for k, v in self.mcp_servers.items()},
            "webhook_tools": {k: asdict(v) for k, v in self.webhook_tools.items()},
            "pending_mcp_approvals": list(self.pending_mcp_approvals.values()),
            "recent_transfers": self.transfer_history[-20:],
        }
