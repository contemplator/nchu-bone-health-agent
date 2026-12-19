"""
OsteoGuard AI Agent — 跨模組 CDSS 整合編排服務 (CDSS Orchestrator)
串聯：
- 模組一：NHANES OSQ060 ML 模型與 SHAP 局部歸因（若模型檔尚未建立則自動降級）
- 模組二：WHO/ISCD 分級、圍術期螺釘鬆脫預警、健保第 5.6 節引擎、接續用藥甘特排程、MRONJ 護欄與 LLM Copilot
"""
from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone, timedelta
from typing import Dict, Any

from src.agent import ask_copilot, generate_copilot_draft, get_llm_status
from src.ml_models import BEST_MODEL_PATH, predict_bone_risk
from src.nhi_engine import evaluate_nhi_5_6, get_nhi_rules_metadata
from src.patient_safety import evaluate_patient_safety
from src.retrieval import verify_registry_integrity
from src.schemas import (
    CDSSResponse,
    CopilotChatRequest,
    CopilotChatResponse,
    MLPrediction,
    PatientCaseRequest,
    SHAPFeature,
    TraceInfo,
)
from src.sequential_therapy import evaluate_sequential_therapy
from src.surgical_advisor import evaluate_surgical_risk
from src.tools import get_tool_definitions, upsert_patient_case
from src.who_rules import evaluate_who_diagnosis

logger = logging.getLogger(__name__)


def _run_ml_prediction(case: PatientCaseRequest) -> MLPrediction:
    """執行模組一真實 ML + SHAP 推論；若模型檔不存在則優雅降級至 Mock。"""
    try:
        payload: Dict[str, Any] = {
            "age": case.age,
            "gender": case.gender,
            "height_cm": case.height_cm,
            "weight_kg": case.weight_kg,
            "bmi": case.bmi,
            "total_femur_bmd": case.total_femur_bmd,
            "total_femur_bmc": case.total_femur_bmc,
            "total_femur_area": case.total_femur_area,
            "femoral_neck_bmd": case.femoral_neck_bmd,
            "femoral_neck_bmc": case.femoral_neck_bmc,
            "femoral_neck_area": case.femoral_neck_area,
            "trochanter_bmd": case.trochanter_bmd,
            "intertrochanter_bmd": case.intertrochanter_bmd,
        }
        res = predict_bone_risk(payload, top_k_shap=5)
        return MLPrediction(
            risk_probability=res["risk_probability"],
            risk_tier=res["risk_tier"],
            model_name=res["model_name"],
            top_shap_features=[SHAPFeature(**item) for item in res["top_shap_features"]],
        )
    except Exception as exc:
        logger.warning("ML 模型推論降級為 Mock 模式：%s", exc)
        from src.mock_service import run_cdss_analysis as run_mock

        return run_mock(case).ml_prediction


def run_cdss_analysis(case: PatientCaseRequest) -> CDSSResponse:
    """執行端到端 CDSS 分析（模組一真實 ML/SHAP + 模組二確定性規則與 Copilot）。"""
    # 同步最新個案資料至工具儲存庫，供 get_patient_case / HITL 變更對照使用
    upsert_patient_case(case)

    # 1. 模組一：NHANES OSQ060 ML 告知史參考機率與 SHAP 歸因（獨立於臨床 DXA 診斷）
    ml_pred = _run_ml_prediction(case)

    # 2. 模組二：各臨床規則工具獨立執行
    who_diag = evaluate_who_diagnosis(case)
    surgical_alert = evaluate_surgical_risk(case)
    nhi_comp = evaluate_nhi_5_6(case)
    seq_therapy = evaluate_sequential_therapy(case)
    safety = evaluate_patient_safety(case)

    # 3. 模組二：Copilot 生成 SOAP 病歷草稿與病患白話衛教圖卡
    copilot_draft = generate_copilot_draft(
        case=case,
        ml_pred=ml_pred,
        who_diag=who_diag,
        surgical_alert=surgical_alert,
        nhi_comp=nhi_comp,
        seq_therapy=seq_therapy,
        safety=safety,
    )

    # 4. 建立簡要 trace 稽核資訊（模型版本、健保規則版本與時間戳記）
    now_utc = datetime.now(timezone.utc)
    taipei_tz = timezone(timedelta(hours=8))
    now_local = now_utc.astimezone(taipei_tz)
    nhi_meta = get_nhi_rules_metadata()
    llm_status = get_llm_status()
    trace_llm_label = (
        f"{llm_status['provider']} ({llm_status['model']})"
        if llm_status["provider"] != "mock" and llm_status["configured"]
        else "mock"
    )
    trace = TraceInfo(
        trace_id=f"OG-{now_local.strftime('%Y%m%d')}-{uuid.uuid4().hex[:8].upper()}",
        timestamp_utc=now_utc.isoformat(timespec="seconds"),
        timestamp_local=now_local.strftime("%Y-%m-%d %H:%M:%S (UTC+8)"),
        app_version="1.0.0",
        ml_model_version=ml_pred.model_name,
        nhi_rules_version=nhi_meta["version"],
        nhi_rules_effective_date=nhi_meta["effective_date"],
        llm_provider=trace_llm_label,
    )

    return CDSSResponse(
        patient_id=case.patient_id,
        calculated_bmi=case.bmi,
        ml_prediction=ml_pred,
        who_diagnosis=who_diag,
        surgical_alert=surgical_alert,
        nhi_compliance=nhi_comp,
        sequential_therapy=seq_therapy,
        patient_safety=safety,
        copilot_draft=copilot_draft,
        trace=trace,
    )


def chat_with_copilot(req: CopilotChatRequest) -> CopilotChatResponse:
    """串接完整規則上下文與白名單 Tool Calling，執行多輪臨床 Copilot 問答與系統操作。"""
    case = req.patient_case
    upsert_patient_case(case)
    ml_pred = _run_ml_prediction(case)
    who_diag = evaluate_who_diagnosis(case)
    surgical_alert = evaluate_surgical_risk(case)
    nhi_comp = evaluate_nhi_5_6(case)
    seq_therapy = evaluate_sequential_therapy(case)
    safety = evaluate_patient_safety(case)

    return ask_copilot(
        case=case,
        message=req.message,
        ml_pred=ml_pred,
        who_diag=who_diag,
        surgical_alert=surgical_alert,
        nhi_comp=nhi_comp,
        seq_therapy=seq_therapy,
        safety=safety,
        as_of_date=req.as_of_date,
        analyze_fn=run_cdss_analysis,
    )


def get_engine_status() -> Dict[str, Any]:
    """回報底層 ML 模型、臨床規則引擎、版本化 RAG 來源庫與 MCP 工具就緒狀態（供 /api/health 使用）。"""
    rag_integrity = verify_registry_integrity()
    tools = get_tool_definitions()
    return {
        "ml_model_ready": BEST_MODEL_PATH.exists(),
        "clinical_rules_engine": "active (WHO/ISCD, CNS Surgical, NHI 5.6, Sequential Therapy, AAOMS MRONJ)",
        "rag_registry": rag_integrity,
        "mcp_tools_count": len(tools),
    }
