"""
OsteoGuard AI Agent — 模組二：病患安全護欄（牙科 MRONJ、分級運動紅綠燈與營養指引）
依據 AAOMS 2022 MRONJ 指引與 BHOF 2022 骨鬆照護共識。
"""
from __future__ import annotations

from src.schemas import PatientCaseRequest, PatientSafety


ANTIRESORPTIVE_DRUGS = {"Prolia", "Aclasta", "Evenity"}


def evaluate_patient_safety(case: PatientCaseRequest) -> PatientSafety:
    """產出牙科拔牙 MRONJ 安全照會建議、運動紅綠燈清單與每日鈣質／維生素 D 營養目標。"""
    drug = (case.medication_history.current_drug or "None").strip()
    t_score = float(case.lowest_t_score)
    has_fracture = len(case.fracture_history) > 0
    high_risk_bone = (t_score <= -2.5) or has_fracture

    # 1. 牙科拔牙 / 植牙 MRONJ 護欄（AAOMS 2022）
    if case.upcoming_dental_proc:
        if drug == "Prolia":
            dental_guard = (
                "【牙科 MRONJ 安全照會提醒】個案使用 Prolia 且近期有拔牙／植牙計畫："
                "依 AAOMS 2022 指引，骨鬆劑量之顎骨壞死（MRONJ）發生率極低（<0.1%），"
                "切勿因恐慌自行擅自停藥導致反彈性脊椎骨折！建議安排於上一劑施打後約第 4–5 個月（下一劑前 1 個月）執行牙科處置，"
                "並由骨科與牙科共同確認傷口完全癒合後準時施打下一劑。"
            )
        elif drug in ANTIRESORPTIVE_DRUGS:
            dental_guard = (
                f"【牙科 MRONJ 安全照會提醒】個案使用 {drug} 且近期有侵入性牙科處置計畫："
                "建議術前由牙科醫師評估口腔衛生與顎骨壞死（MRONJ）風險，優先完成必要拔牙或牙周治療並追蹤傷口黏膜癒合，"
                "切勿未經主治醫師同意自行中斷抗骨鬆治療。"
            )
        else:
            dental_guard = (
                "【牙科事前整備建議】個案近期有拔牙／植牙計畫：建議在啟動抗骨流失劑（如 Prolia、雙磷酸鹽類）之前，"
                "優先完成侵入性牙科處置並待傷口癒合，可進一步降低未來 MRONJ 風險。"
            )
    else:
        dental_guard = (
            "目前無近期拔牙或植牙計畫；建議每 6 個月定期洗牙與維持良好口腔衛生，未來若有侵入性牙科處置請主動告知牙醫師目前使用之骨鬆藥物。"
        )

    # 2. 分級運動紅綠燈（BHOF 2022）
    if high_risk_bone:
        exercise_contraindications = [
            "禁止高衝擊跳躍動作（如跳繩、開合跳、劇烈跑步跳躍）",
            "禁止脊椎過度前屈與扭轉（如仰臥起坐、彎腰摸腳趾、全力高爾夫揮桿、搬重物彎腰）",
            "禁止易跌倒之不穩定高風險運動（如濕滑路面快走、無護具登高）",
        ]
        exercise_recommendations = [
            "低衝擊負重健走（每日 20–30 分鐘，穿著防滑支撐鞋）",
            "下肢肌力訓練（扶椅微深蹲、坐站練習、彈力帶大腿肌訓練）",
            "平衡防跌訓練（太極拳、扶牆單腳站立訓練，每週 2–3 次）",
            "脊椎伸展與背肌強化（靠牆站姿校正、俯臥微抬胸等中立位訓練）",
        ]
    else:
        exercise_contraindications = [
            "避免過度負重且姿勢不正確之腰椎彎曲動作",
        ]
        exercise_recommendations = [
            "規律負重有氧運動（快走、爬樓梯、健行，每週 150 分鐘）",
            "漸進式肌力阻力訓練（每週 2–3 次，強化髖部與核心肌群）",
            "平衡與柔軟度練習（瑜珈中立位伸展、太極）",
        ]

    # 3. 基礎營養代謝指引
    nutrition_guidelines = (
        "每日總鈣質攝取目標 1,000–1,200 mg（優先由天然飲食如乳製品、小魚乾、深綠色蔬菜攝取，不足再以鈣片分次補充，單次不超過 500 mg）；"
        "每日維生素 D 建議補充 800–1,000 IU（目標血清 25(OH)D ≥ 30 ng/mL），並確保足量蛋白質（約 1.0–1.2 g/kg/day）以預防肌少症與跌倒。"
    )

    return PatientSafety(
        dental_guard=dental_guard,
        exercise_contraindications=exercise_contraindications,
        exercise_recommendations=exercise_recommendations,
        nutrition_guidelines=nutrition_guidelines,
    )
