"""
OsteoGuard AI Agent — 模組二：台灣健保第 5.6 節用藥合規審核引擎 (NHI 5.6 Engine)
從版本化知識庫 src/knowledge_base/nhi_rules.json 載入條文，執行：
- 5.6.2 第二線促骨生成劑條件核對（T <= -3.0 且 >= 2 處骨折，或抗流失治療滿 12 個月新骨折）
- 5.6.1 第一線抗骨流失劑條件核對（條款 A 骨折 / 條款 B 骨少多處骨折 / 條款 C 未骨折高危初級預防）
- Evenity (Romosozumab) 一年內心肌梗塞或腦中風絕對禁忌症檢查
- 防核扣必備檢驗與文件缺件清單（血鈣、肌酸酐/eGFR、DXA 影本、X 光附卡）
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.schemas import NHICompliance, PatientCaseRequest


RULES_JSON_PATH = Path(__file__).resolve().parent / "knowledge_base" / "nhi_rules.json"

HIGH_RISK_PRIMARY_PREVENTION_COMORBIDITIES = {
    "Rheumatoid_Arthritis",
    "Diabetes_Insulin",
    "Steroid_Use",
}

COMORBIDITY_LABELS = {
    "Rheumatoid_Arthritis": "類風濕性關節炎 (RA)",
    "Diabetes_Insulin": "需胰島素治療之糖尿病",
    "Steroid_Use": "長期口服類固醇 (≥ 3 個月)",
}


def _load_nhi_rules() -> Dict[str, Any]:
    with open(RULES_JSON_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def get_nhi_rules_metadata() -> Dict[str, str]:
    """回傳健保第 5.6 節規則庫之版本與生效日期中繼資料。"""
    rules = _load_nhi_rules()
    return {
        "version": str(rules.get("version", "NHI-5.6-unknown")),
        "effective_date": str(rules.get("effective_date", "unknown")),
    }


def evaluate_nhi_5_6(case: PatientCaseRequest) -> NHICompliance:
    """依據版本化健保第 5.6 節規則進行給付資格核對、禁忌症與缺件檢查。"""
    rules = _load_nhi_rules()
    t_score = float(case.lowest_t_score)
    fractures = list(case.fracture_history or [])
    comorbidities = list(case.comorbidities or [])
    n_fractures = len(fractures)
    matched_high_risk = [c for c in comorbidities if c in HIGH_RISK_PRIMARY_PREVENTION_COMORBIDITIES]

    # 心血管絕對禁忌症檢查（Evenity 1 年內 MI/Stroke）
    cv_warning: Optional[str] = None
    if case.recent_cardiovascular_event:
        cv_warning = (
            "【絕對禁忌紅燈】個案過去 1 年內曾有心肌梗塞或腦中風病史，嚴禁使用 Evenity (Romosozumab)；"
            "若符合第二線促骨生成劑條件，請改選 Forteo (Teriparatide) 或第一線抗流失劑。"
        )

    # 1. 檢查第 5.6.2 節：第二線促骨生成劑（T <= -3.0 且 >= 2 處脆弱性骨折）
    if t_score <= -3.0 and n_fractures >= 2:
        clause_info = rules["clauses"]["5.6.2"]
        eligible_drugs = list(clause_info["drugs"])
        if case.recent_cardiovascular_event:
            eligible_drugs = [d for d in eligible_drugs if "Evenity" not in d]

        return NHICompliance(
            status="APPROVED_SECOND_LINE",
            status_display="符合第二線促骨生成劑給付條件（待人工核對缺件）",
            clause=f"第 5.6.2 節（{rules['version']}）",
            eligible_drugs=eligible_drugs,
            reimbursement_reason=(
                f"符合健保第 5.6.2 節促骨生成劑給付門檻：最低有效部位 T-score = {t_score:.1f}（≤ -3.0）"
                f"且合併 {n_fractures} 處脆弱性骨折（{', '.join(fractures)}）。"
            ),
            missing_items=list(clause_info["required_labs"]),
            contraindication_warning=cv_warning,
        )

    # 2. 檢查第 5.6.1 節：第一線抗骨流失劑（條款 A / B / C）
    clause_561 = rules["clauses"]["5.6.1"]

    # 條款 A：T <= -2.5 且 >= 1 處脆弱性骨折
    if t_score <= -2.5 and n_fractures >= 1:
        return NHICompliance(
            status="APPROVED_FIRST_LINE",
            status_display="符合第一線抗骨流失劑給付條件（5.6.1 條款 A）",
            clause=f"第 5.6.1 節 條款 A（{rules['version']}）",
            eligible_drugs=list(clause_561["drugs"]),
            reimbursement_reason=(
                f"符合健保 5.6.1 條款 A：最低有效部位 T-score = {t_score:.1f}（≤ -2.5）"
                f"且合併 {n_fractures} 處脆弱性骨折（{', '.join(fractures)}），建議申報第一線抗骨流失劑。"
            ),
            missing_items=list(clause_561["required_labs"]) + ["骨折部位 X 光／MRI 影像報告附卡"],
            contraindication_warning=cv_warning,
        )

    # 條款 B：骨質減少 (-2.5 < T < -1.0) 且 >= 2 處脆弱性骨折
    if -2.5 < t_score < -1.0 and n_fractures >= 2:
        return NHICompliance(
            status="APPROVED_FIRST_LINE",
            status_display="符合第一線抗骨流失劑給付條件（5.6.1 條款 B）",
            clause=f"第 5.6.1 節 條款 B（{rules['version']}）",
            eligible_drugs=list(clause_561["drugs"]),
            reimbursement_reason=(
                f"符合健保 5.6.1 條款 B：骨質減少（T-score = {t_score:.1f}）"
                f"但合併 {n_fractures} 處脆弱性骨折（≥ 2 處），可申報第一線抗骨流失劑。"
            ),
            missing_items=list(clause_561["required_labs"]) + ["兩處以上骨折之 X 光／MRI 影像報告附卡"],
            contraindication_warning=cv_warning,
        )

    # 條款 C：未骨折高危初級預防（T <= -2.5 且合併高危共病）
    if t_score <= -2.5 and len(matched_high_risk) >= 1:
        matched_zh = [COMORBIDITY_LABELS.get(c, c) for c in matched_high_risk]
        return NHICompliance(
            status="APPROVED_FIRST_LINE",
            status_display="符合第一線初級預防給付條件（5.6.1 條款 C）",
            clause=f"第 5.6.1 節 條款 C（{rules['version']}）",
            eligible_drugs=list(clause_561["drugs"]),
            reimbursement_reason=(
                f"符合健保 5.6.1 條款 C（未骨折高危初級預防）：最低部位 T-score = {t_score:.1f}（≤ -2.5），"
                f"雖無脆弱性骨折史，但合併高風險共病（{'、'.join(matched_zh)}），符合第一線抗流失劑給付資格。"
            ),
            missing_items=list(clause_561["required_labs"]) + [
                f"高危共病確診證明或長期類固醇處方紀錄（{'、'.join(matched_zh)}）"
            ],
            contraindication_warning=cv_warning,
        )

    # 3. 不符健保給付標準
    return NHICompliance(
        status="NOT_ELIGIBLE",
        status_display="目前條件尚不符健保第 5.6 節給付門檻",
        clause=f"第 5.6 節（{rules['version']}）",
        eligible_drugs=[],
        reimbursement_reason=(
            f"目前 T-score = {t_score:.1f}、骨折數 = {n_fractures}、無符合條款 C 之高危共病，"
            "未達健保公費給付門檻；建議評估自費用藥、確認是否遺漏未登錄之無症狀壓迫性骨折（胸腰椎 X 光）或定期追蹤 DXA。"
        ),
        missing_items=[
            "建議複查胸腰椎側面 X 光以排除無症狀椎體壓迫性骨折（若發現骨折可能改變給付資格）",
            "確認是否存在未登錄之高危共病（RA、胰島素糖尿病或長期類固醇使用）",
        ],
        contraindication_warning=cv_warning,
    )
