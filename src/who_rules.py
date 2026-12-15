"""
OsteoGuard AI Agent — 模組二：WHO / ISCD 骨質疏鬆診斷與最低部位原則 (WHO Rules)
- 嚴格遵循 ISCD 2023 成人骨密度判讀原則：
  1. 依最低部位原則（Lowest Site Rule），僅採納有效臨床部位（股骨頸、全髖部、腰椎）之最低 T-score
  2. 大轉子（Trochanter）與轉子間（Intertrochanter）僅作 ML 特徵，不進臨床 DXA 診斷
  3. 本模組輸出完全獨立於 ML 模型之 p_history（告知史預測機率）
"""
from __future__ import annotations

from typing import List

from src.schemas import PatientCaseRequest, WHODiagnosis


VALID_DXA_SITES = {
    "Femoral Neck": "股骨頸 (Femoral Neck)",
    "Total Femur": "全髖部 (Total Femur)",
    "Lumbar Spine": "腰椎 (Lumbar Spine)",
}


def evaluate_who_diagnosis(case: PatientCaseRequest) -> WHODiagnosis:
    """依據 WHO / ISCD 2023 標準執行骨密度分級判定。"""
    t_score = float(case.lowest_t_score)
    site_raw = case.lowest_site
    site_zh = VALID_DXA_SITES.get(site_raw, site_raw)
    has_fracture = len(case.fracture_history) > 0

    if t_score <= -2.5 and has_fracture:
        tier = "Severe_Osteoporosis"
        tier_display = "嚴重骨質疏鬆症 (Severe Osteoporosis)"
        summary = (
            f"依 WHO/ISCD 最低部位原則，{site_zh} T-score = {t_score:.1f}（≤ -2.5）"
            f"且合併 {len(case.fracture_history)} 處脆弱性骨折史，符合嚴重骨質疏鬆診斷（極高骨折風險族群）。"
        )
    elif t_score <= -2.5:
        tier = "Osteoporosis"
        tier_display = "骨質疏鬆症 (Osteoporosis)"
        summary = (
            f"依 WHO/ISCD 最低部位原則，{site_zh} T-score = {t_score:.1f}（≤ -2.5），"
            "符合骨質疏鬆症診斷；目前無紀錄脆弱性骨折，建議評估初級預防用藥與防跌介入。"
        )
    elif -2.5 < t_score < -1.0:
        tier = "Osteopenia"
        tier_display = "骨質減少 (Osteopenia)"
        if has_fracture:
            summary = (
                f"{site_zh} T-score = {t_score:.1f} 屬骨質減少範圍，但合併脆弱性骨折史，"
                "臨床上仍具顯著再骨折風險，需進一步核對健保條款 B 與次發性病因。"
            )
        else:
            summary = (
                f"{site_zh} T-score = {t_score:.1f} 屬骨質減少（-2.5 < T < -1.0），"
                "建議強化鈣質／維生素 D 營養補充、肌力防跌訓練並定期追蹤 DXA。"
            )
    else:
        tier = "Normal"
        tier_display = "骨質正常 (Normal BMD)"
        summary = (
            f"{site_zh} T-score = {t_score:.1f}（≥ -1.0）位於正常參考範圍，"
            "建議維持規律負重運動與足量鈣質攝取。"
        )

    # 針對未滿 50 歲族群加註 ISCD 適用性提示（T-score 主要適用於停經後婦女與 ≥50 歲男性）
    if case.age < 50:
        summary += "【ISCD 提示：未滿 50 歲族群建議改以 Z-score 判讀並由醫師人工確認】"

    return WHODiagnosis(
        tier=tier,
        tier_display=tier_display,
        lowest_t_score=t_score,
        site=site_raw,
        summary=summary,
    )
