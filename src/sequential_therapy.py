"""
OsteoGuard AI Agent — 模組二：接續治療換藥甘特圖時程演算法 (Sequential Therapy)
- 採用 python-dateutil relativedelta 實作精確曆月加法與月底截斷（例如 2026-08-31 + 6 個月 -> 2027-02-28）
- Prolia (Denosumab)：每 6 個月施打一次，逾期 > 30 天（超過 7 個月）觸發反彈性脊椎骨折危急警報
- Evenity (Romosozumab)：療程上限 12 個月，滿 11 個月或期滿時強制提醒無縫轉接抗流失劑 (Prolia/Bisphosphonate)
- Forteo (Teriparatide)：療程上限 24 個月，滿 22 個月或期滿時強制提醒接續抗流失劑
- Aclasta (Zoledronic acid)：每 12 個月施打一次
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from dateutil.relativedelta import relativedelta

from src.schemas import PatientCaseRequest, SequentialTherapy, SwitchSchedule


DRUG_INTERVAL_MONTHS = {
    "Prolia": 6,
    "Evenity": 1,
    "Forteo": 1,
    "Aclasta": 12,
}

DRUG_MAX_DURATION_MONTHS = {
    "Evenity": (12, "Prolia (Denosumab 60mg Q6M) 或雙磷酸鹽類抗流失劑"),
    "Forteo": (24, "Prolia (Denosumab 60mg Q6M) 或 Aclasta (Zoledronic acid)"),
}


def _parse_iso_date(date_str: Optional[str]) -> Optional[date]:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def add_calendar_months(base_date: date, months: int) -> date:
    """精確曆月加減（自動月底截斷，如 2026-08-31 + 6 個月 -> 2027-02-28）。"""
    return base_date + relativedelta(months=months)


def _elapsed_months(start_date: date, ref_date: date) -> int:
    """計算兩個日期之間已經過之完整曆月數。"""
    if ref_date < start_date:
        return 0
    rd = relativedelta(ref_date, start_date)
    return rd.years * 12 + rd.months


def evaluate_sequential_therapy(
    case: PatientCaseRequest,
    reference_date: Optional[date] = None,
) -> SequentialTherapy:
    """計算下次施打日、剩餘／逾期天數、Prolia 反彈警報與促骨生成劑接續換藥甘特排程。"""
    today = reference_date or date.today()
    med = case.medication_history
    drug = (med.current_drug or "None").strip()

    if drug == "None" or drug not in DRUG_INTERVAL_MONTHS:
        return SequentialTherapy(
            current_drug="None",
            next_dose_date=None,
            days_remaining=None,
            alert_type="NORMAL",
            alert_message="目前尚未啟動固定抗骨鬆針劑治療；若經醫師評估啟動用藥，系統將自動建立曆月追蹤時間軸。",
            switch_schedule=None,
        )

    last_dose = _parse_iso_date(med.last_dose_date)
    first_dose = _parse_iso_date(med.first_dose_date)
    interval_months = DRUG_INTERVAL_MONTHS[drug]

    next_dose_date_str: Optional[str] = None
    days_remaining: Optional[int] = None
    if last_dose is not None:
        next_dose = add_calendar_months(last_dose, interval_months)
        next_dose_date_str = next_dose.isoformat()
        days_remaining = (next_dose - today).days

    # 1. 計算促骨生成劑 (Evenity / Forteo) 療程上限與換藥甘特排程
    switch_schedule: Optional[SwitchSchedule] = None
    if drug in DRUG_MAX_DURATION_MONTHS:
        max_months, next_drug_rec = DRUG_MAX_DURATION_MONTHS[drug]
        if first_dose is not None:
            months_used = min(max(_elapsed_months(first_dose, today), 1), max_months)
        else:
            # 未提供首次施打日時，依最近施打日推估（預設接近療程後期以提醒醫師核對累積劑數）
            months_used = max_months - 1 if drug == "Evenity" else max_months - 2
        switch_required = months_used >= (max_months - 1)
        switch_schedule = SwitchSchedule(
            max_duration_months=max_months,
            months_used=months_used,
            recommended_next_drug=next_drug_rec,
            switch_action_required=switch_required,
        )

    # 2. 判定警示等級與臨床訊息
    alert_type = "NORMAL"
    alert_message = f"目前穩定使用 {drug}，依曆月週期（每 {interval_months} 個月）持續追蹤。"

    if drug == "Prolia":
        if days_remaining is not None and days_remaining < -30:
            overdue_days = abs(days_remaining)
            alert_type = "OVERDUE_CRITICAL"
            alert_message = (
                f"【危急斷藥警報】Prolia 已逾期 {overdue_days} 天（超過 7 個月安全窗口），"
                "存在極高「反彈性脊椎骨折（Rebound Vertebral Fracture）」風險！請立即安排補打或由醫師評估銜接雙磷酸鹽類藥物。"
            )
        elif days_remaining is not None and days_remaining < 0:
            overdue_days = abs(days_remaining)
            alert_type = "UPCOMING"
            alert_message = (
                f"Prolia 已逾期 {overdue_days} 天（尚未超過 30 天臨界值），請儘速安排回診施打以避免骨密度快速反彈流失。"
            )
        elif days_remaining is not None and days_remaining <= 30:
            alert_type = "UPCOMING"
            alert_message = f"距離下次 Prolia 施打僅剩 {days_remaining} 天（{next_dose_date_str}），請預約門診與抽血確認血鈣正常。"
        elif next_dose_date_str:
            alert_message = f"Prolia 用藥進度正常，下次預計施打日為 {next_dose_date_str}（尚餘 {days_remaining} 天）。"

    elif drug in ("Evenity", "Forteo"):
        assert switch_schedule is not None
        if switch_schedule.switch_action_required:
            alert_type = "UPCOMING"
            alert_message = (
                f"{drug} 已使用約 {switch_schedule.months_used}/{switch_schedule.max_duration_months} 個月，"
                f"即將屆滿療程上限！停藥後若未接續抗流失劑骨密度將快速回落，請立即規劃無縫轉換為「{switch_schedule.recommended_next_drug}」。"
            )
        elif days_remaining is not None and days_remaining < 0:
            alert_type = "UPCOMING"
            alert_message = f"{drug} 最近一次預計施打日已逾期 {abs(days_remaining)} 天，請確認實際領藥與施打紀錄。"
        else:
            alert_message = (
                f"{drug} 治療中（第 {switch_schedule.months_used}/{switch_schedule.max_duration_months} 個月），"
                f"下次預計施打日：{next_dose_date_str or '待補填日期'}。"
            )

    elif drug == "Aclasta":
        if days_remaining is not None and days_remaining < 0:
            alert_type = "UPCOMING"
            alert_message = f"Aclasta 年度靜脈輸注已逾期 {abs(days_remaining)} 天，請安排回診評估腎功能（eGFR ≥ 35）後補打。"
        elif days_remaining is not None and days_remaining <= 30:
            alert_type = "UPCOMING"
            alert_message = f"Aclasta 將於 {days_remaining} 天後（{next_dose_date_str}）屆滿年度輸注期，請預約腎功能與血鈣檢驗。"

    return SequentialTherapy(
        current_drug=drug,
        next_dose_date=next_dose_date_str,
        days_remaining=days_remaining,
        alert_type=alert_type,
        alert_message=alert_message,
        switch_schedule=switch_schedule,
    )
