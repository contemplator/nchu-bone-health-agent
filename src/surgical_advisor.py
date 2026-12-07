"""
OsteoGuard AI Agent — 模組二：骨科與神經外科圍術期螺釘鬆脫預警引擎 (Surgical Advisor)
依據 CNS 2021 脊椎術前骨質評估指引與骨科圍術期生物力學建議：
- 脊椎融合術 (Spinal_Fusion) / 椎體成形術 (Vertebroplasty) 合併骨鬆 (T <= -2.5) -> 觸發螺釘鬆脫/鄰近節段骨折預警
- 關節置換 (Joint_Replacement / THA / TKA) -> 不觸發椎弓根螺釘警報，改提供假體周圍骨折與骨整合評估清單
- 無手術計畫或骨質正常 -> 回傳常規追蹤，不觸發誤報
"""
from __future__ import annotations

from src.schemas import PatientCaseRequest, SurgicalAlert


SPINAL_SURGERIES = {"Spinal_Fusion", "Vertebroplasty", "spinal_fusion", "vertebroplasty"}
JOINT_SURGERIES = {"Joint_Replacement", "THA", "TKA", "joint_replacement"}


def evaluate_surgical_risk(case: PatientCaseRequest) -> SurgicalAlert:
    """依預計術式與最低 T-score 產出圍術期骨質風險預警與對策清單。"""
    surgery = (case.surgery_type or "None").strip()
    t_score = float(case.lowest_t_score)
    has_fracture = len(case.fracture_history) > 0

    # 1. 脊椎融合術：骨鬆 (T <= -2.5) 觸發椎弓根螺釘鬆脫 CRITICAL 警報
    if surgery.lower() == "spinal_fusion":
        if t_score <= -2.5:
            return SurgicalAlert(
                has_alert=True,
                risk_level="CRITICAL",
                title="椎弓根螺釘鬆脫與內固定失敗高風險警訊",
                subtitle=f"預計施行脊椎融合術且最低 T-score = {t_score:.1f}（≤ -2.5），屬極高機械性併發症風險",
                recommendations=[
                    "【術前骨質優化】非緊急手術建議術前 1–3 個月優先評估促骨生成劑（Anabolic Agent，如 Teriparatide / Romosozumab）提升骨小梁強度（CNS 2021）。",
                    "【術中固定強化】強烈建議評估使用骨水泥強化螺釘（Fenestrated Cement-Augmented Pedicle Screw）或皮質骨軌道螺釘（CBT Screw）以提升拔出力。",
                    "【鄰近節段保護】注意近端交界性後凸（PJK）與融合失敗風險，術後應無縫銜接系統性抗骨鬆治療與定期影像追蹤。",
                    "【檢驗補件】術前確認血清 25(OH)D、血鈣、副甲狀腺素與腎功能指標，排除次發性骨質疏鬆。",
                ],
            )
        if t_score < -1.0:
            return SurgicalAlert(
                has_alert=True,
                risk_level="WARNING",
                title="脊椎手術骨量偏低（Osteopenia）圍術期注意",
                subtitle=f"預計施行脊椎融合術且最低 T-score = {t_score:.1f}，建議術前完整評估骨質品質",
                recommendations=[
                    "建議確認術前腰椎 CT Hounsfield Unit (HU) 數值（若 HU < 110 仍具螺釘鬆脫風險）。",
                    "評估術中螺釘軌跡最佳化，術後持續追蹤骨密度並補足鈣質與維生素 D。",
                ],
            )
        return SurgicalAlert(
            has_alert=False,
            risk_level="NORMAL",
            title="脊椎融合術骨密基準正常",
            subtitle=f"最低 T-score = {t_score:.1f}（≥ -1.0），無明顯骨鬆相關螺釘鬆脫預警",
            recommendations=[
                "維持標準脊椎手術圍術期照護流程，術後定期追蹤融合進度。",
            ],
        )

    # 2. 椎體成形術 / 駝背矯正術 (Vertebroplasty)
    if surgery.lower() == "vertebroplasty":
        if t_score <= -2.5 or has_fracture:
            return SurgicalAlert(
                has_alert=True,
                risk_level="CRITICAL" if t_score <= -2.5 else "WARNING",
                title="椎體成形術後鄰近節段再骨折高風險警訊",
                subtitle=f"最低 T-score = {t_score:.1f}，骨水泥灌注後鄰近椎體承受應力轉移風險顯著上升",
                recommendations=[
                    "術中控制骨水泥灌注量並避免滲漏至椎間盤或椎管。",
                    "術後務必盡早啟動系統性抗骨鬆藥物治療，以降低鄰近節段新發壓迫性骨折風險。",
                    "配合護腰支具保護與防跌衛教，嚴禁過度脊椎前屈或搬重物。",
                ],
            )

    # 3. 人工關節置換術 (Joint_Replacement / THA / TKA) — 嚴格不出椎弓根螺釘提醒
    if surgery in JOINT_SURGERIES:
        if t_score <= -2.5:
            return SurgicalAlert(
                has_alert=True,
                risk_level="WARNING",
                title="人工關節置換術圍術期假體周圍骨折與鬆脫風險提醒",
                subtitle=f"最低 T-score = {t_score:.1f}（≤ -2.5），建議評估骨水泥固定型假體與術後骨整合",
                recommendations=[
                    "【固定方式評估】高齡嚴重骨鬆患者施行髖／膝關節置換時，可依術中骨質評估是否採骨水泥型假體以降低術中假體周圍骨折風險。",
                    "【術後抗骨鬆治療】術後銜接抗流失或促骨生成藥物有助減少假體周圍骨質流失（Periprosthetic Bone Loss）。",
                    "【防跌復健】強化術後步態平衡與居家防跌措施，避免早期跌倒導致假體周圍骨折。",
                ],
            )
        return SurgicalAlert(
            has_alert=False,
            risk_level="NORMAL",
            title="人工關節置換術常規骨質評估",
            subtitle=f"最低 T-score = {t_score:.1f}，依常規關節置換圍術期流程執行",
            recommendations=[
                "維持足量鈣質與維生素 D 補充，配合術後復健計畫。",
            ],
        )

    # 4. 無手術計畫 (None / outpatient_followup)
    return SurgicalAlert(
        has_alert=False,
        risk_level="NORMAL",
        title="目前無安排高危骨科／神經外科手術",
        subtitle="門診常規骨健康追蹤與藥物治療管理",
        recommendations=[
            "維持規律門診追蹤，每 1–2 年複查 DXA 骨密度並評估跌倒風險。",
        ],
    )
