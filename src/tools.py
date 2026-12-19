"""
OsteoGuard AI Agent — 白名單工具註冊表、HITL 確認護欄與操作稽核日誌 (Tool Calling / MCP)

核心設計原則：
1. 嚴格白名單工具（Tool Allowlist）與 Pydantic 參數驗證，不允許任意函式或未授權操作。
2. 權限分級（Read vs. Write）：
   - Read（唯讀）：`get_patient_case`、`run_cdss_analysis` 可直接執行並回傳確定性結果。
   - Write（寫入）：`update_medication_date`、`schedule_followup_reminder` 強制產生
     待確認變更卡片（PendingToolAction），必須經由醫師／個管師呼叫確認端點核准後才寫入狀態。
3. 全程追蹤（trace_id）與操作稽核日誌（Audit Log）：涵蓋工具呼叫、待確認草稿、核准/駁回與安全攔截。
4. 神經符號邊界：所有臨床風險、WHO 診斷與健保第 5.6 節結論均由確定性引擎產出，工具不可覆寫。
"""
from __future__ import annotations

import copy
import re
import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple

from pydantic import BaseModel, Field, field_validator

from src.schemas import (
    AuditLogEntry,
    CDSSResponse,
    FollowupReminder,
    MedicationHistory,
    PatientCaseRequest,
    PendingToolAction,
    ToolCallTrace,
    ToolConfirmResponse,
    ToolSchemaDefinition,
)
from src.sequential_therapy import DRUG_INTERVAL_MONTHS, add_calendar_months

TAIPEI_TZ = timezone(timedelta(hours=8))

ALLOWED_DRUGS = ("None", "Prolia", "Evenity", "Forteo", "Aclasta")
ALLOWED_CHANNELS = ("LINE", "SMS", "Phone", "App", "Clinic_Counter")
PATIENT_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{2,40}$")
ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _now_timestamps() -> Tuple[str, str]:
    now_utc = datetime.now(timezone.utc)
    now_local = now_utc.astimezone(TAIPEI_TZ)
    return (
        now_utc.isoformat(timespec="seconds"),
        now_local.strftime("%Y-%m-%d %H:%M:%S (UTC+8)"),
    )


def generate_trace_id(prefix: str = "OG-TOOL") -> str:
    now_local = datetime.now(timezone.utc).astimezone(TAIPEI_TZ)
    return f"{prefix}-{now_local.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}"


def _validate_iso_date_str(v: str, field_name: str) -> str:
    cleaned = (v or "").strip()
    if not ISO_DATE_PATTERN.match(cleaned):
        raise ValueError(f"{field_name} 必須為 YYYY-MM-DD 格式，收到：{v!r}")
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError(f"{field_name} 不是有效的曆法日期：{v!r}") from exc
    return cleaned


# ==============================================================================
# 工具輸入驗證 Schema (Pydantic Models)
# ==============================================================================

class GetPatientCaseInput(BaseModel):
    patient_id: str = Field(..., description="病患編號／病歷號，例如 PT-DENTAL-5542")

    @field_validator("patient_id")
    @classmethod
    def validate_patient_id(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not PATIENT_ID_PATTERN.match(cleaned):
            raise ValueError("patient_id 格式不合法（僅允許英數、底線與連字號，長度 2–40）")
        return cleaned


class UpdateMedicationDateInput(BaseModel):
    patient_id: str = Field(..., description="病患編號／病歷號")
    drug: Literal["None", "Prolia", "Evenity", "Forteo", "Aclasta"] = Field(
        ..., description="骨鬆用藥名稱（限系統核准清單：None | Prolia | Evenity | Forteo | Aclasta）"
    )
    last_dose_date: str = Field(..., description="最近施打日期 (YYYY-MM-DD)")
    first_dose_date: Optional[str] = Field(None, description="首次施打日期 (YYYY-MM-DD，選填)")

    @field_validator("patient_id")
    @classmethod
    def validate_patient_id(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not PATIENT_ID_PATTERN.match(cleaned):
            raise ValueError("patient_id 格式不合法（僅允許英數、底線與連字號，長度 2–40）")
        return cleaned

    @field_validator("last_dose_date")
    @classmethod
    def validate_last_dose_date(cls, v: str) -> str:
        return _validate_iso_date_str(v, "last_dose_date")

    @field_validator("first_dose_date")
    @classmethod
    def validate_first_dose_date(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        return _validate_iso_date_str(str(v), "first_dose_date")


class RunCDSSAnalysisInput(BaseModel):
    case_payload: PatientCaseRequest = Field(..., description="完整個案臨床與 DXA 資料物件")


class ScheduleFollowupReminderInput(BaseModel):
    patient_id: str = Field(..., description="病患編號／病歷號")
    due_date: str = Field(..., description="排定回診或提醒日期 (YYYY-MM-DD)")
    channel: Literal["LINE", "SMS", "Phone", "App", "Clinic_Counter"] = Field(
        "LINE", description="通知管道：LINE | SMS | Phone | App | Clinic_Counter"
    )
    note: Optional[str] = Field(None, description="回診提醒臨床備註（例如 Prolia 6 個月回診施打）")

    @field_validator("patient_id")
    @classmethod
    def validate_patient_id(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not PATIENT_ID_PATTERN.match(cleaned):
            raise ValueError("patient_id 格式不合法（僅允許英數、底線與連字號，長度 2–40）")
        return cleaned

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: str) -> str:
        return _validate_iso_date_str(v, "due_date")


# ==============================================================================
# 白名單工具註冊表 (Whitelisted Tool Registry)
# ==============================================================================

TOOL_SPECS: Dict[str, Dict[str, Any]] = {
    "get_patient_case": {
        "description": "查詢既有骨鬆個案之臨床資料、DXA 數值與目前用藥紀錄（唯讀操作，直接執行）。",
        "permission": "read",
        "requires_hitl": False,
        "input_model": GetPatientCaseInput,
    },
    "update_medication_date": {
        "description": "草擬更新個案之骨鬆用藥與最近施打日期（寫入操作，強制產生 HITL 待確認卡片，核准後方可寫入並重跑 CDSS 分析）。",
        "permission": "write",
        "requires_hitl": True,
        "input_model": UpdateMedicationDateInput,
    },
    "run_cdss_analysis": {
        "description": "觸發確定性 CDSS 引擎（/api/analyze）重新執行 NHANES ML/SHAP 推論與五大臨床規則（WHO、圍術期、健保 5.6、接續用藥、MRONJ）。",
        "permission": "read",
        "requires_hitl": False,
        "input_model": RunCDSSAnalysisInput,
    },
    "schedule_followup_reminder": {
        "description": "草擬建立 Prolia 或接續用藥之回診提醒排程（寫入操作，強制產生 HITL 待確認卡片，核准後方可建立提醒）。",
        "permission": "write",
        "requires_hitl": True,
        "input_model": ScheduleFollowupReminderInput,
    },
}


def get_tool_definitions() -> List[ToolSchemaDefinition]:
    """回傳所有白名單工具之標準化 Schema（供 API、LLM Tool Calling 與 MCP tools/list 共用）。"""
    definitions: List[ToolSchemaDefinition] = []
    for name, spec in TOOL_SPECS.items():
        definitions.append(
            ToolSchemaDefinition(
                name=name,
                description=spec["description"],
                permission=spec["permission"],
                requires_hitl=spec["requires_hitl"],
                input_schema=spec["input_model"].model_json_schema(),
            )
        )
    return definitions


def get_openai_tools_schema() -> List[Dict[str, Any]]:
    """轉為 OpenAI Function / Tool Calling 標準格式。"""
    return [
        {
            "type": "function",
            "function": {
                "name": t.name,
                "description": f"[{t.permission.upper()}{' / HITL REQUIRED' if t.requires_hitl else ''}] {t.description}",
                "parameters": t.input_schema,
            },
        }
        for t in get_tool_definitions()
    ]


# ==============================================================================
# 個案、待確認變更、回診提醒與稽核日誌儲存層 (Thread-Safe In-Memory Store)
# ==============================================================================

def _default_seed_cases() -> Dict[str, PatientCaseRequest]:
    """預載 4 組標準示範個案，讓 get_patient_case 可立即查詢。"""
    seeds = [
        PatientCaseRequest(
            patient_id="PT-SPINE-2026",
            age=72,
            gender="Female",
            height_cm=152.0,
            weight_kg=46.0,
            total_femur_bmd=0.580,
            total_femur_bmc=19.5,
            total_femur_area=33.6,
            femoral_neck_bmd=0.470,
            femoral_neck_bmc=2.2,
            femoral_neck_area=4.8,
            trochanter_bmd=0.440,
            intertrochanter_bmd=0.650,
            lowest_t_score=-3.4,
            lowest_site="Femoral Neck",
            surgery_type="Spinal_Fusion",
            fracture_history=["L1_Compression_Fracture", "Multiple_Fractures"],
            comorbidities=["Osteoarthritis"],
            medication_history=MedicationHistory(current_drug="None", first_dose_date=None, last_dose_date=None),
            upcoming_dental_proc=False,
            recent_cardiovascular_event=False,
        ),
        PatientCaseRequest(
            patient_id="PT-SWITCH-8821",
            age=68,
            gender="Male",
            height_cm=165.0,
            weight_kg=58.0,
            total_femur_bmd=0.630,
            total_femur_bmc=22.8,
            total_femur_area=36.2,
            femoral_neck_bmd=0.510,
            femoral_neck_bmc=2.7,
            femoral_neck_area=5.3,
            trochanter_bmd=0.480,
            intertrochanter_bmd=0.710,
            lowest_t_score=-3.1,
            lowest_site="Femoral Neck",
            surgery_type="None",
            fracture_history=["L1_Compression_Fracture", "Wrist_Colles_Fracture"],
            comorbidities=["Hypertension"],
            medication_history=MedicationHistory(
                current_drug="Evenity", first_dose_date="2025-04-10", last_dose_date="2026-03-10"
            ),
            upcoming_dental_proc=False,
            recent_cardiovascular_event=False,
        ),
        PatientCaseRequest(
            patient_id="PT-DENTAL-5542",
            age=65,
            gender="Female",
            height_cm=158.0,
            weight_kg=50.0,
            total_femur_bmd=0.670,
            total_femur_bmc=23.5,
            total_femur_area=35.1,
            femoral_neck_bmd=0.540,
            femoral_neck_bmc=2.9,
            femoral_neck_area=5.4,
            trochanter_bmd=0.500,
            intertrochanter_bmd=0.740,
            lowest_t_score=-2.8,
            lowest_site="Femoral Neck",
            surgery_type="None",
            fracture_history=["Wrist_Colles_Fracture"],
            comorbidities=[],
            medication_history=MedicationHistory(
                current_drug="Prolia", first_dose_date="2025-01-15", last_dose_date="2025-08-15"
            ),
            upcoming_dental_proc=True,
            recent_cardiovascular_event=False,
        ),
        PatientCaseRequest(
            patient_id="PT-PRIMARY-1092",
            age=58,
            gender="Female",
            height_cm=160.0,
            weight_kg=53.0,
            total_femur_bmd=0.690,
            total_femur_bmc=24.5,
            total_femur_area=35.5,
            femoral_neck_bmd=0.560,
            femoral_neck_bmc=3.0,
            femoral_neck_area=5.3,
            trochanter_bmd=0.520,
            intertrochanter_bmd=0.770,
            lowest_t_score=-2.6,
            lowest_site="Femoral Neck",
            surgery_type="None",
            fracture_history=[],
            comorbidities=["Rheumatoid_Arthritis", "Steroid_Use"],
            medication_history=MedicationHistory(current_drug="None", first_dose_date=None, last_dose_date=None),
            upcoming_dental_proc=False,
            recent_cardiovascular_event=False,
        ),
    ]
    return {c.patient_id.upper(): c for c in seeds}


_STORE_LOCK = threading.Lock()
_PATIENT_CASES: Dict[str, PatientCaseRequest] = _default_seed_cases()
_PENDING_ACTIONS: Dict[str, PendingToolAction] = {}
_REMINDERS: List[FollowupReminder] = []
_AUDIT_LOGS: List[AuditLogEntry] = []


def reset_tool_stores() -> None:
    """重設記憶體儲存層（供自動化測試確保測試隔離）。"""
    with _STORE_LOCK:
        _PATIENT_CASES.clear()
        _PATIENT_CASES.update(_default_seed_cases())
        _PENDING_ACTIONS.clear()
        _REMINDERS.clear()
        _AUDIT_LOGS.clear()


def upsert_patient_case(case: PatientCaseRequest) -> None:
    """將目前個案同步至個案儲存庫。"""
    with _STORE_LOCK:
        _PATIENT_CASES[case.patient_id.upper()] = case.model_copy(deep=True)


def get_stored_patient_case(patient_id: str) -> Optional[PatientCaseRequest]:
    with _STORE_LOCK:
        found = _PATIENT_CASES.get((patient_id or "").strip().upper())
        return found.model_copy(deep=True) if found else None


def _append_audit_log(
    *,
    trace_id: str,
    tool_name: str,
    permission: str,
    status: str,
    patient_id: str,
    arguments: Dict[str, Any],
    summary: str,
    reviewer_name: Optional[str] = None,
) -> AuditLogEntry:
    ts_utc, ts_local = _now_timestamps()
    entry = AuditLogEntry(
        log_id=f"AUD-{uuid.uuid4().hex[:8].upper()}",
        trace_id=trace_id,
        timestamp_utc=ts_utc,
        timestamp_local=ts_local,
        tool_name=tool_name,
        permission=permission,
        status=status,
        patient_id=patient_id or "UNKNOWN",
        arguments=copy.deepcopy(arguments),
        reviewer_name=reviewer_name,
        summary=summary,
    )
    with _STORE_LOCK:
        _AUDIT_LOGS.append(entry)
    return entry


def record_security_block(
    *,
    trace_id: str,
    patient_id: str,
    message: str,
    reason: str,
    tool_name: str = "security_guard",
) -> AuditLogEntry:
    """將 Prompt Injection 或未授權工具嘗試寫入稽核日誌。"""
    return _append_audit_log(
        trace_id=trace_id,
        tool_name=tool_name,
        permission="security",
        status="blocked",
        patient_id=patient_id,
        arguments={"message_excerpt": (message or "")[:160]},
        summary=reason,
    )


def list_audit_logs(patient_id: Optional[str] = None, limit: int = 50) -> List[AuditLogEntry]:
    with _STORE_LOCK:
        logs = list(reversed(_AUDIT_LOGS))
    if patient_id:
        pid = patient_id.strip().upper()
        logs = [log for log in logs if log.patient_id.upper() == pid]
    return logs[: max(1, min(limit, 200))]


def list_pending_actions(patient_id: Optional[str] = None) -> List[PendingToolAction]:
    with _STORE_LOCK:
        actions = list(_PENDING_ACTIONS.values())
    if patient_id:
        pid = patient_id.strip().upper()
        actions = [a for a in actions if a.patient_id.upper() == pid]
    return actions


def list_reminders(patient_id: Optional[str] = None) -> List[FollowupReminder]:
    with _STORE_LOCK:
        items = list(reversed(_REMINDERS))
    if patient_id:
        pid = patient_id.strip().upper()
        items = [r for r in items if r.patient_id.upper() == pid]
    return items


# ==============================================================================
# 白名單工具執行器 (Whitelisted Tool Executor with Mandatory HITL)
# ==============================================================================

def _compute_preview_next_dose(drug: str, last_dose_date: str) -> Optional[str]:
    if drug not in DRUG_INTERVAL_MONTHS:
        return None
    try:
        dt = datetime.strptime(last_dose_date, "%Y-%m-%d").date()
        return add_calendar_months(dt, DRUG_INTERVAL_MONTHS[drug]).isoformat()
    except ValueError:
        return None


def execute_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    *,
    trace_id: Optional[str] = None,
    current_case: Optional[PatientCaseRequest] = None,
    analyze_fn: Optional[Callable[[PatientCaseRequest], CDSSResponse]] = None,
) -> Dict[str, Any]:
    """
    執行單一白名單工具：
    - 非白名單工具一律攔截並寫入 Audit Log。
    - 唯讀工具（Read）立即執行並回傳結構化結果。
    - 寫入工具（Write）絕對不直接修改資料庫，強制回傳 PendingToolAction（HITL Confirm Card）。
    """
    tid = trace_id or generate_trace_id()
    patient_id_hint = str(
        (arguments or {}).get("patient_id")
        or (current_case.patient_id if current_case else "UNKNOWN")
    )

    if tool_name not in TOOL_SPECS:
        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission="security",
            status="blocked",
            patient_id=patient_id_hint,
            arguments=arguments if isinstance(arguments, dict) else {},
            summary=f"攔截非白名單工具呼叫：{tool_name}",
        )
        raise ValueError(f"工具 '{tool_name}' 不在白名單授權清單內，已攔截並記錄稽核日誌。")

    spec = TOOL_SPECS[tool_name]
    permission = spec["permission"]
    input_model = spec["input_model"]

    try:
        validated = input_model.model_validate(arguments or {})
    except Exception as exc:
        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission=permission,
            status="error",
            patient_id=patient_id_hint,
            arguments=arguments if isinstance(arguments, dict) else {},
            summary=f"工具參數驗證失敗：{exc}",
        )
        raise ValueError(f"工具 '{tool_name}' 參數驗證失敗：{exc}") from exc

    # ------------------------------------------------------------------
    # 唯讀工具 1：get_patient_case
    # ------------------------------------------------------------------
    if tool_name == "get_patient_case":
        pid = validated.patient_id
        found = get_stored_patient_case(pid)
        if found is None and current_case and current_case.patient_id.upper() == pid.upper():
            found = current_case.model_copy(deep=True)
            upsert_patient_case(found)
        if found is None:
            summary = f"查無病患編號 {pid} 之既有個案資料。"
            _append_audit_log(
                trace_id=tid,
                tool_name=tool_name,
                permission="read",
                status="error",
                patient_id=pid,
                arguments={"patient_id": pid},
                summary=summary,
            )
            trace = ToolCallTrace(
                tool_name=tool_name,
                permission="read",
                status="error",
                arguments={"patient_id": pid},
                result_summary=summary,
                trace_id=tid,
            )
            return {"ok": False, "trace": trace, "data": None, "message": summary}

        summary = (
            f"已查詢個案 {found.patient_id}（{found.age} 歲 {found.gender}，"
            f"T-score={found.lowest_t_score:.1f}，用藥={found.medication_history.current_drug}，"
            f"最近施打={found.medication_history.last_dose_date or '未填寫'}）"
        )
        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission="read",
            status="executed",
            patient_id=found.patient_id,
            arguments={"patient_id": found.patient_id},
            summary=summary,
        )
        trace = ToolCallTrace(
            tool_name=tool_name,
            permission="read",
            status="executed",
            arguments={"patient_id": found.patient_id},
            result_summary=summary,
            trace_id=tid,
        )
        return {
            "ok": True,
            "trace": trace,
            "patient_case": found,
            "data": found.model_dump(),
            "message": summary,
        }

    # ------------------------------------------------------------------
    # 唯讀工具 2：run_cdss_analysis
    # ------------------------------------------------------------------
    if tool_name == "run_cdss_analysis":
        case_obj: PatientCaseRequest = validated.case_payload
        upsert_patient_case(case_obj)
        if analyze_fn is None:
            from src.cdss_service import run_cdss_analysis as default_analyze

            analyze_fn = default_analyze
        cdss_result = analyze_fn(case_obj)
        summary = (
            f"已完成 {case_obj.patient_id} CDSS 重跑分析："
            f"WHO={cdss_result.who_diagnosis.tier_display}、"
            f"健保={cdss_result.nhi_compliance.status_display}（{cdss_result.nhi_compliance.clause}）、"
            f"用藥狀態={cdss_result.sequential_therapy.alert_type}"
        )
        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission="read",
            status="executed",
            patient_id=case_obj.patient_id,
            arguments={
                "patient_id": case_obj.patient_id,
                "lowest_t_score": case_obj.lowest_t_score,
                "current_drug": case_obj.medication_history.current_drug,
                "last_dose_date": case_obj.medication_history.last_dose_date,
            },
            summary=summary,
        )
        trace = ToolCallTrace(
            tool_name=tool_name,
            permission="read",
            status="executed",
            arguments={
                "patient_id": case_obj.patient_id,
                "current_drug": case_obj.medication_history.current_drug,
                "last_dose_date": case_obj.medication_history.last_dose_date,
            },
            result_summary=summary,
            trace_id=tid,
        )
        return {
            "ok": True,
            "trace": trace,
            "patient_case": case_obj,
            "cdss_result": cdss_result,
            "data": cdss_result.model_dump(),
            "message": summary,
        }

    # ------------------------------------------------------------------
    # 寫入工具 1：update_medication_date (強制 HITL Confirm Card)
    # ------------------------------------------------------------------
    if tool_name == "update_medication_date":
        pid = validated.patient_id
        base_case = get_stored_patient_case(pid)
        if base_case is None and current_case and current_case.patient_id.upper() == pid.upper():
            base_case = current_case.model_copy(deep=True)
            upsert_patient_case(base_case)

        old_drug = base_case.medication_history.current_drug if base_case else "未紀錄"
        old_date = (base_case.medication_history.last_dose_date or "未紀錄") if base_case else "未紀錄"
        preview_next = _compute_preview_next_dose(validated.drug, validated.last_dose_date)

        _, ts_local = _now_timestamps()
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        args_dict = validated.model_dump(exclude_none=True)
        summary = (
            f"擬將個案 {pid} 用藥更新為 {validated.drug}，最近施打日期變更為 {validated.last_dose_date}"
            + (f"（預計下次施打日：{preview_next}）" if preview_next else "")
            + "；確認後將寫入個案資料並自動重跑 CDSS 分析。"
        )
        pending = PendingToolAction(
            action_id=action_id,
            trace_id=tid,
            tool_name=tool_name,
            permission="write",
            status="pending",
            patient_id=pid,
            title="待確認變更：更新骨鬆用藥與施打日期",
            summary=summary,
            arguments=args_dict,
            preview_diff={
                "current_drug": {"before": old_drug, "after": validated.drug},
                "last_dose_date": {"before": old_date, "after": validated.last_dose_date},
                "estimated_next_dose_date": preview_next or "無固定週期",
            },
            created_at_local=ts_local,
        )
        with _STORE_LOCK:
            _PENDING_ACTIONS[action_id] = pending

        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission="write",
            status="pending_confirmation",
            patient_id=pid,
            arguments=args_dict,
            summary=f"[HITL 待確認] {summary}",
        )
        trace = ToolCallTrace(
            tool_name=tool_name,
            permission="write",
            status="pending_confirmation",
            arguments=args_dict,
            result_summary=f"已產生待確認變更卡片 ({action_id})，等待醫師／個管師確認後執行。",
            trace_id=tid,
            action_id=action_id,
        )
        return {
            "ok": True,
            "trace": trace,
            "pending_action": pending,
            "data": pending.model_dump(),
            "message": summary,
        }

    # ------------------------------------------------------------------
    # 寫入工具 2：schedule_followup_reminder (強制 HITL Confirm Card)
    # ------------------------------------------------------------------
    if tool_name == "schedule_followup_reminder":
        pid = validated.patient_id
        _, ts_local = _now_timestamps()
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        note_text = validated.note or f"骨鬆針劑回診追蹤提醒（{validated.due_date}）"
        args_dict = {
            "patient_id": pid,
            "due_date": validated.due_date,
            "channel": validated.channel,
            "note": note_text,
        }
        summary = (
            f"擬為個案 {pid} 建立回診提醒：日期 {validated.due_date}、"
            f"通知管道 {validated.channel}（{note_text}）；須經醫師／個管師確認後排程發送。"
        )
        pending = PendingToolAction(
            action_id=action_id,
            trace_id=tid,
            tool_name=tool_name,
            permission="write",
            status="pending",
            patient_id=pid,
            title="待確認變更：建立回診追蹤提醒排程",
            summary=summary,
            arguments=args_dict,
            preview_diff={
                "due_date": validated.due_date,
                "channel": validated.channel,
                "note": note_text,
            },
            created_at_local=ts_local,
        )
        with _STORE_LOCK:
            _PENDING_ACTIONS[action_id] = pending

        _append_audit_log(
            trace_id=tid,
            tool_name=tool_name,
            permission="write",
            status="pending_confirmation",
            patient_id=pid,
            arguments=args_dict,
            summary=f"[HITL 待確認] {summary}",
        )
        trace = ToolCallTrace(
            tool_name=tool_name,
            permission="write",
            status="pending_confirmation",
            arguments=args_dict,
            result_summary=f"已產生回診提醒草稿 ({action_id})，等待醫師／個管師確認。",
            trace_id=tid,
            action_id=action_id,
        )
        return {
            "ok": True,
            "trace": trace,
            "pending_action": pending,
            "data": pending.model_dump(),
            "message": summary,
        }

    raise ValueError(f"未實作的工具：{tool_name}")


def confirm_pending_action(
    action_id: str,
    decision: str,
    *,
    reviewer_name: str = "主治醫師／個管師",
    current_case: Optional[PatientCaseRequest] = None,
    analyze_fn: Optional[Callable[[PatientCaseRequest], CDSSResponse]] = None,
) -> ToolConfirmResponse:
    """
    Human-in-the-Loop (HITL) 確認入口：
    - approve：寫入變更並（若是個案用藥異動）自動重跑確定性 CDSS 分析，回傳最新結果供前端同步刷新。
    - reject：駁回該變更，不更動任何系統資料。
    - 全程保留原始 trace_id 並寫入 Audit Log。
    """
    norm_decision = (decision or "").strip().lower()
    if norm_decision not in ("approve", "reject"):
        raise ValueError("decision 必須為 'approve' 或 'reject'")

    reviewer = (reviewer_name or "").strip() or "主治醫師／個管師"

    with _STORE_LOCK:
        action = _PENDING_ACTIONS.get(action_id)
        if action is None:
            raise KeyError(f"找不到待確認操作編號：{action_id}")
        if action.status != "pending":
            raise RuntimeError(f"操作 {action_id} 已處理完成（目前狀態：{action.status}），不可重複提交。")

    if norm_decision == "reject":
        with _STORE_LOCK:
            action.status = "rejected"
        audit_entry = _append_audit_log(
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            permission="write",
            status="rejected",
            patient_id=action.patient_id,
            arguments=action.arguments,
            reviewer_name=reviewer,
            summary=f"[HITL 已駁回] {reviewer} 取消執行 {action.tool_name}（{action.action_id}），未寫入任何資料。",
        )
        return ToolConfirmResponse(
            action_id=action.action_id,
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            status="rejected",
            message=f"已由 {reviewer} 駁回變更（{action.action_id}），系統資料維持不變。",
            audit_log=audit_entry,
        )

    # Approve & Execute
    if action.tool_name == "update_medication_date":
        pid = action.patient_id
        base_case = (
            current_case.model_copy(deep=True)
            if current_case and current_case.patient_id.upper() == pid.upper()
            else get_stored_patient_case(pid)
        )
        if base_case is None:
            base_case = current_case.model_copy(deep=True) if current_case else PatientCaseRequest(patient_id=pid)

        base_case.medication_history.current_drug = action.arguments["drug"]
        base_case.medication_history.last_dose_date = action.arguments["last_dose_date"]
        if action.arguments.get("first_dose_date"):
            base_case.medication_history.first_dose_date = action.arguments["first_dose_date"]
        upsert_patient_case(base_case)

        if analyze_fn is None:
            from src.cdss_service import run_cdss_analysis as default_analyze

            analyze_fn = default_analyze
        cdss_result = analyze_fn(base_case)

        with _STORE_LOCK:
            action.status = "approved_and_executed"

        msg = (
            f"已由 {reviewer} 確認寫入：{pid} 用藥更新為 {base_case.medication_history.current_drug} "
            f"（最近施打 {base_case.medication_history.last_dose_date}），"
            f"並同步重跑 CDSS 分析（用藥狀態：{cdss_result.sequential_therapy.alert_type}、"
            f"下次預計施打：{cdss_result.sequential_therapy.next_dose_date or '無'}）。"
        )
        audit_entry = _append_audit_log(
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            permission="write",
            status="approved_and_executed",
            patient_id=pid,
            arguments=action.arguments,
            reviewer_name=reviewer,
            summary=f"[HITL 已確認並執行] {msg}",
        )
        return ToolConfirmResponse(
            action_id=action.action_id,
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            status="approved_and_executed",
            message=msg,
            updated_patient_case=base_case,
            updated_cdss_result=cdss_result,
            audit_log=audit_entry,
        )

    if action.tool_name == "schedule_followup_reminder":
        _, ts_local = _now_timestamps()
        reminder = FollowupReminder(
            reminder_id=f"REM-{uuid.uuid4().hex[:8].upper()}",
            patient_id=action.patient_id,
            due_date=action.arguments["due_date"],
            channel=action.arguments["channel"],
            note=action.arguments.get("note", ""),
            status="scheduled",
            trace_id=action.trace_id,
            created_at_local=ts_local,
            confirmed_by=reviewer,
        )
        with _STORE_LOCK:
            _REMINDERS.append(reminder)
            action.status = "approved_and_executed"

        msg = (
            f"已由 {reviewer} 確認排程回診提醒（{reminder.reminder_id}）："
            f"個案 {reminder.patient_id} 將於 {reminder.due_date} 透過 {reminder.channel} 發送提醒。"
        )
        audit_entry = _append_audit_log(
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            permission="write",
            status="approved_and_executed",
            patient_id=action.patient_id,
            arguments=action.arguments,
            reviewer_name=reviewer,
            summary=f"[HITL 已確認並執行] {msg}",
        )
        return ToolConfirmResponse(
            action_id=action.action_id,
            trace_id=action.trace_id,
            tool_name=action.tool_name,
            status="approved_and_executed",
            message=msg,
            scheduled_reminder=reminder,
            audit_log=audit_entry,
        )

    raise ValueError(f"不支援的待確認工具：{action.tool_name}")
