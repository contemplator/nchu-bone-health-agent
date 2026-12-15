"""
OsteoGuard AI Agent — 獨立 /guide 系統導覽與方法學頁面路由模組 (APIRouter)

設計原則：
- 與主儀表板 (app.py) 完全解耦，集中管理 /guide 頁面與評估圖表白名單端點
- 支援環境變數開關 ENABLE_GUIDE_PAGE（預設開啟 true）；設為 false/0/off/no 時：
  1. 主儀表板頂部導覽列自動隱藏「系統指南」按鈕
  2. /guide 與 /guide/assets/{filename} 回傳 404
- 動態讀取 source_registry.json、nhi_rules.json、cohort_audit.json 與 module1_bootstrap_eval.json，
  並即時核對白名單來源檔案之 SHA-256 校驗狀態
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates


PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = PROJECT_ROOT / "templates"
KB_DIR = PROJECT_ROOT / "src" / "knowledge_base"
OUTPUT_DIR = PROJECT_ROOT / "output"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# 白名單評估圖表（嚴格限制檔名，防範路徑遍歷與暴露非公開輸出檔）
ALLOWED_GUIDE_CHARTS: Dict[str, Dict[str, str]] = {
    "pr_roc_curves.png": {
        "title": "PR-AUC 與 ROC-AUC 曲線比較（含 1,000 次 Bootstrap 95% CI）",
        "caption": "在陽性率僅 10.76%（76/706）的不平衡資料上，PR-AUC 比 ROC-AUC 更能真實反映陽性辨識品質。",
    },
    "calibration_curve.png": {
        "title": "機率校準曲線（Reliability Diagram）與 Brier Score",
        "caption": "檢驗模型輸出機率 p_history 與實際陽性比例的一致性；Brier Score 越低代表機率估計越可靠。",
    },
    "shap_summary.png": {
        "title": "全域 SHAP Beeswarm 特徵歸因圖（Holdout Test, n=706）",
        "caption": "顯示各特徵值高低如何以 log-odds 尺度推動模型預測分數（LinearExplainer）。",
    },
    "shap_feature_importance.png": {
        "title": "全域平均 |SHAP| 特徵重要度排序",
        "caption": "前五大驅動因子依序為女性性別、年齡、轉子間 BMD、BMI 與股骨頸單位面積骨礦量。",
    },
}

CATEGORY_META: Dict[str, Dict[str, str]] = {
    "reimbursement": {
        "label": "健保給付法規",
        "badge_class": "bg-emerald-50 text-emerald-800 border-emerald-200",
    },
    "clinical": {
        "label": "國際臨床指引",
        "badge_class": "bg-cyan-50 text-cyan-800 border-cyan-200",
    },
    "data_definition": {
        "label": "官方資料字典",
        "badge_class": "bg-amber-50 text-amber-800 border-amber-200",
    },
}

FEATURE_GROUPS: List[Dict[str, Any]] = [
    {
        "group_name": "人口學基準特徵（5 維）",
        "badge": "Demographics-only Baseline",
        "badge_class": "bg-slate-100 text-slate-700 border-slate-200",
        "items": [
            ("age", "年齡 (Age)", "歲；僅納入 ≥50 歲族群"),
            ("gender_female", "女性性別 (Female)", "二元指標（1=女性，0=男性）"),
            ("height_cm", "身高 (cm)", "BMXHT 人體計測量值"),
            ("weight_kg", "體重 (kg)", "BMXWT 人體計測量值"),
            ("bmi", "身體質量指數 (BMI)", "BMXBMI (kg/m²)"),
        ],
    },
    {
        "group_name": "近端股骨 DXA 原始解剖特徵（8 維）",
        "badge": "NHANES P_DXXFEM",
        "badge_class": "bg-cyan-50 text-cyan-800 border-cyan-200",
        "items": [
            ("total_femur_bmd", "全髖部 BMD", "DXXOFBMD (g/cm²)"),
            ("total_femur_bmc", "全髖部 BMC", "DXXOFBMC (g)"),
            ("total_femur_area", "全髖部骨面積", "DXXOFA (cm²)"),
            ("femoral_neck_bmd", "股骨頸 BMD", "DXXNKBMD (g/cm²)"),
            ("femoral_neck_bmc", "股骨頸 BMC", "DXXNKBMC (g)"),
            ("femoral_neck_area", "股骨頸骨面積", "DXXNKA (cm²)"),
            ("trochanter_bmd", "大轉子 BMD", "DXXTRBMD (g/cm²)"),
            ("intertrochanter_bmd", "轉子間 BMD", "DXXINBMD (g/cm²)"),
        ],
    },
    {
        "group_name": "幾何結構衍生比值特徵（4 維）",
        "badge": "Domain Feature Engineering",
        "badge_class": "bg-indigo-50 text-indigo-800 border-indigo-200",
        "items": [
            ("neck_to_total_bmd_ratio", "股骨頸／全髖部 BMD 比值", "捕捉股骨頸局部脆弱度相對全髖部的落差"),
            ("total_bmc_area_ratio", "全髖部單位面積骨礦量", "total_femur_bmc / total_femur_area"),
            ("neck_bmc_area_ratio", "股骨頸單位面積骨礦量", "femoral_neck_bmc / femoral_neck_area"),
            ("trochanter_to_total_bmd_ratio", "大轉子／全髖部 BMD 比值", "反映近端股骨不同解剖區域骨密分布比例"),
        ],
    },
]

guide_router = APIRouter(tags=["guide"])


def is_guide_page_enabled() -> bool:
    """檢查 ENABLE_GUIDE_PAGE 環境變數開關（預設開啟 True）。"""
    raw = os.getenv("ENABLE_GUIDE_PAGE", "true").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _load_json_safe(path: Path) -> Dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _compute_file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def load_whitelist_sources() -> Dict[str, Any]:
    """動態讀取 source_registry.json 並即時驗證各核准檔案的 SHA-256 完整性。"""
    registry = _load_json_safe(KB_DIR / "source_registry.json")
    raw_sources = registry.get("sources") or []
    enriched_sources: List[Dict[str, Any]] = []
    verified_count = 0

    for item in raw_sources:
        rel_path = item.get("file_path", "")
        full_path = KB_DIR / rel_path if rel_path else None
        expected_sha = (item.get("sha256") or "").strip().lower()
        actual_sha = _compute_file_sha256(full_path) if full_path else None
        sha_verified = bool(expected_sha and actual_sha and actual_sha == expected_sha)
        if sha_verified:
            verified_count += 1

        cat = item.get("category", "clinical")
        cat_meta = CATEGORY_META.get(
            cat,
            {"label": cat, "badge_class": "bg-slate-100 text-slate-700 border-slate-200"},
        )
        enriched_sources.append(
            {
                "source_id": item.get("source_id", ""),
                "category": cat,
                "category_label": cat_meta["label"],
                "category_badge_class": cat_meta["badge_class"],
                "title": item.get("title", ""),
                "version": item.get("version", ""),
                "publisher": item.get("publisher", ""),
                "effective_from": item.get("effective_from", ""),
                "effective_to": item.get("effective_to") or "現行有效",
                "retrieved_at": item.get("retrieved_at", ""),
                "url": item.get("url", ""),
                "review_status": item.get("review_status", ""),
                "drug_scope": item.get("drug_scope") or [],
                "sha256_short": expected_sha[:12] if expected_sha else "N/A",
                "sha256_verified": sha_verified,
            }
        )

    return {
        "registry_version": registry.get("registry_version", "1.0.0"),
        "retrieval_config_version": registry.get("retrieval_config_version", "hybrid-bm25-tfidf-v1"),
        "updated_at": registry.get("updated_at", ""),
        "governance_policy": registry.get("governance_policy") or {},
        "total_sources": len(enriched_sources),
        "verified_count": verified_count,
        "sources": enriched_sources,
    }


def build_guide_context() -> Dict[str, Any]:
    """組裝 /guide 頁面四大分區所需之結構化資料。"""
    cohort_audit = _load_json_safe(PROCESSED_DIR / "cohort_audit.json")
    bootstrap_eval = _load_json_safe(OUTPUT_DIR / "module1_bootstrap_eval.json")
    nhi_rules = _load_json_safe(KB_DIR / "nhi_rules.json")
    registry_summary = load_whitelist_sources()

    available_charts = []
    for filename, meta in ALLOWED_GUIDE_CHARTS.items():
        if (OUTPUT_DIR / filename).is_file():
            available_charts.append(
                {
                    "filename": filename,
                    "url": f"/guide/assets/{filename}",
                    "title": meta["title"],
                    "caption": meta["caption"],
                }
            )

    return {
        "app_name": "OsteoGuard AI Agent",
        "cohort_audit": cohort_audit,
        "feature_groups": FEATURE_GROUPS,
        "bootstrap_eval": bootstrap_eval,
        "nhi_rules": nhi_rules,
        "registry": registry_summary,
        "charts": available_charts,
    }


@guide_router.get("/guide", response_class=HTMLResponse)
async def serve_guide_page(request: Request):
    """渲染 /guide 系統導覽與方法學透明化頁面。"""
    if not is_guide_page_enabled():
        raise HTTPException(status_code=404, detail="Guide page is disabled")
    return templates.TemplateResponse(
        request=request,
        name="guide.html",
        context=build_guide_context(),
    )


@guide_router.get("/guide/assets/{filename}")
async def serve_guide_chart(filename: str):
    """安全提供白名單內之模型評估圖表 PNG（僅允許 ALLOWED_GUIDE_CHARTS）。"""
    if not is_guide_page_enabled():
        raise HTTPException(status_code=404, detail="Guide page is disabled")
    if filename not in ALLOWED_GUIDE_CHARTS:
        raise HTTPException(status_code=404, detail="Asset not found")
    file_path = OUTPUT_DIR / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Asset file missing")
    return FileResponse(
        path=str(file_path),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=3600"},
    )
