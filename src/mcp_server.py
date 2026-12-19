"""
OsteoGuard AI Agent — Model Context Protocol (MCP) JSON-RPC 2.0 Server & Tool/HITL API Router

提供雙重標準介面：
1. 標準 MCP JSON-RPC 2.0 端點 (`POST /mcp`)：
   - `initialize`
   - `ping`
   - `tools/list`（含 Read / Write 權限與 HITL annotations）
   - `tools/call`（執行白名單工具；寫入操作強制回傳 HITL 待確認卡片，不直接寫入）
2. REST 工具與 HITL 確認管理端點：
   - `GET /api/tools`：檢視白名單工具 Schema 與權限分級
   - `POST /api/tools/confirm`：醫師／個管師核准或駁回寫入類變更卡片（並同步重跑 CDSS）
   - `GET /api/audit/logs`：查詢含 trace_id 之工具呼叫與安全攔截稽核日誌
   - `GET /api/reminders`：查詢已核准建立之病患回診提醒排程
"""
from __future__ import annotations

import json
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from src.schemas import ToolConfirmRequest, ToolConfirmResponse
from src.tools import (
    confirm_pending_action,
    execute_tool,
    generate_trace_id,
    get_tool_definitions,
    list_audit_logs,
    list_pending_actions,
    list_reminders,
)

MCP_PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {
    "name": "osteoguard-cdss-mcp",
    "version": "1.0.0",
}

mcp_router = APIRouter(tags=["Tool Calling & MCP"])


def _jsonrpc_result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str, data: Optional[Any] = None) -> Dict[str, Any]:
    err: Dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def handle_mcp_request(payload: Dict[str, Any]) -> Dict[str, Any]:
    """處理單筆標準 MCP JSON-RPC 2.0 請求。"""
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _jsonrpc_error(None, -32600, "Invalid Request: jsonrpc must be '2.0'")

    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}

    if not isinstance(method, str):
        return _jsonrpc_error(req_id, -32600, "Invalid Request: missing method")

    if method == "initialize":
        return _jsonrpc_result(
            req_id,
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": SERVER_INFO,
            },
        )

    if method == "ping":
        return _jsonrpc_result(req_id, {})

    if method == "tools/list":
        tools = []
        for tool in get_tool_definitions():
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description,
                    "inputSchema": tool.input_schema,
                    "annotations": {
                        "permission": tool.permission,
                        "readOnlyHint": tool.permission == "read",
                        "requiresHitlConfirmation": tool.requires_hitl,
                    },
                }
            )
        return _jsonrpc_result(req_id, {"tools": tools})

    if method == "tools/call":
        tool_name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(tool_name, str) or not tool_name.strip():
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'name' is required")
        if not isinstance(arguments, dict):
            return _jsonrpc_error(req_id, -32602, "Invalid params: 'arguments' must be an object")

        trace_id = generate_trace_id("OG-MCP")
        try:
            outcome = execute_tool(tool_name.strip(), arguments, trace_id=trace_id)
            structured = {
                "ok": outcome["ok"],
                "trace_id": trace_id,
                "trace": outcome["trace"].model_dump(),
                "message": outcome["message"],
                "data": outcome.get("data"),
            }
            if outcome.get("pending_action") is not None:
                structured["pending_action"] = outcome["pending_action"].model_dump()
            return _jsonrpc_result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(structured, ensure_ascii=False),
                        }
                    ],
                    "structuredContent": structured,
                    "isError": not outcome["ok"],
                },
            )
        except ValueError as exc:
            return _jsonrpc_result(
                req_id,
                {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            )

    return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")


# ==============================================================================
# FastAPI Routes
# ==============================================================================

@mcp_router.post("/mcp")
async def mcp_endpoint(payload: Dict[str, Any]):
    """Model Context Protocol (MCP) JSON-RPC 2.0 端點。"""
    return JSONResponse(content=handle_mcp_request(payload))


@mcp_router.get("/api/tools")
async def list_tools():
    """回傳白名單工具清單、JSON Schema 與 Read/Write 權限分級。"""
    return {
        "server": SERVER_INFO,
        "protocol_version": MCP_PROTOCOL_VERSION,
        "tools": [t.model_dump() for t in get_tool_definitions()],
    }


@mcp_router.post("/api/tools/confirm", response_model=ToolConfirmResponse)
async def confirm_tool_action(req: ToolConfirmRequest):
    """Human-in-the-Loop (HITL) 確認端點：核准或駁回寫入類工具變更卡片。"""
    try:
        return confirm_pending_action(
            action_id=req.action_id,
            decision=req.decision,
            reviewer_name=req.reviewer_name,
            current_case=req.current_patient_case,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@mcp_router.get("/api/audit/logs")
async def get_audit_logs(
    patient_id: Optional[str] = Query(None, description="依病患編號篩選"),
    limit: int = Query(50, ge=1, le=200),
):
    """查詢工具呼叫、HITL 核准／駁回與安全攔截稽核日誌。"""
    return {
        "logs": [entry.model_dump() for entry in list_audit_logs(patient_id=patient_id, limit=limit)],
        "pending_actions": [
            action.model_dump() for action in list_pending_actions(patient_id=patient_id)
        ],
    }


@mcp_router.get("/api/reminders")
async def get_reminders(
    patient_id: Optional[str] = Query(None, description="依病患編號篩選"),
):
    """查詢已核准建立之病患回診提醒排程。"""
    return {
        "reminders": [r.model_dump() for r in list_reminders(patient_id=patient_id)],
    }
