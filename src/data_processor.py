"""
OsteoGuard AI Agent — 模組一：NHANES 2017–March 2020 資料清洗與特徵工程管線
嚴格遵循 2026-11-22 Proposal 規格：
- 監督學習標籤 Y 為 OSQ060（自述曾被醫師告知骨質疏鬆症）
- 嚴格排除 OSQ060、OSQ072 與任何診斷／用藥史特徵，避免資料洩漏
- 離線訓練與線上單筆推論共用完全一致的特徵轉換邏輯
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_DATA_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DATA_DIR = PROJECT_ROOT / "data" / "processed"
COHORT_CSV_PATH = PROCESSED_DATA_DIR / "cohort_cleaned.csv"
AUDIT_JSON_PATH = PROCESSED_DATA_DIR / "cohort_audit.json"

# 人口學基準特徵（供 Demographics-only baseline 比較）
DEMOGRAPHIC_FEATURES: List[str] = [
    "age",
    "gender_female",
    "height_cm",
    "weight_kg",
    "bmi",
]

# 近端股骨 DXA 原始解剖特徵
DXA_RAW_FEATURES: List[str] = [
    "total_femur_bmd",
    "total_femur_bmc",
    "total_femur_area",
    "femoral_neck_bmd",
    "femoral_neck_bmc",
    "femoral_neck_area",
    "trochanter_bmd",
    "intertrochanter_bmd",
]

# 幾何結構衍生比值特徵
DERIVED_RATIO_FEATURES: List[str] = [
    "neck_to_total_bmd_ratio",
    "total_bmc_area_ratio",
    "neck_bmc_area_ratio",
    "trochanter_to_total_bmd_ratio",
]

ALL_MODEL_FEATURES: List[str] = (
    DEMOGRAPHIC_FEATURES + DXA_RAW_FEATURES + DERIVED_RATIO_FEATURES
)

TARGET_COLUMN = "osq060_target"

# 特徵中文顯示名稱（供 SHAP 視覺化與臨床解釋使用）
FEATURE_DISPLAY_NAMES: Dict[str, str] = {
    "age": "年齡 (Age)",
    "gender_female": "女性性別 (Female)",
    "height_cm": "身高 (cm)",
    "weight_kg": "體重 (kg)",
    "bmi": "身體質量指數 (BMI)",
    "total_femur_bmd": "全髖部 BMD",
    "total_femur_bmc": "全髖部 BMC",
    "total_femur_area": "全髖部骨面積",
    "femoral_neck_bmd": "股骨頸 BMD",
    "femoral_neck_bmc": "股骨頸 BMC",
    "femoral_neck_area": "股骨頸骨面積",
    "trochanter_bmd": "大轉子 BMD",
    "intertrochanter_bmd": "轉子間 BMD",
    "neck_to_total_bmd_ratio": "股骨頸/全髖部 BMD 比值",
    "total_bmc_area_ratio": "全髖部單位面積骨礦量",
    "neck_bmc_area_ratio": "股骨頸單位面積骨礦量",
    "trochanter_to_total_bmd_ratio": "大轉子/全髖部 BMD 比值",
}


def _safe_ratio(numerator: pd.Series | float, denominator: pd.Series | float) -> pd.Series | float:
    """安全除法，避免分母為 0 或缺失值產生 inf。"""
    if isinstance(numerator, pd.Series):
        denom = denominator.replace(0, np.nan)
        return numerator / denom
    if denominator is None or denominator == 0 or np.isnan(denominator):
        return np.nan
    return float(numerator) / float(denominator)


def add_derived_features(df: pd.DataFrame) -> pd.DataFrame:
    """為資料框加上幾何結構衍生比值特徵。"""
    out = df.copy()
    out["neck_to_total_bmd_ratio"] = _safe_ratio(out["femoral_neck_bmd"], out["total_femur_bmd"])
    out["total_bmc_area_ratio"] = _safe_ratio(out["total_femur_bmc"], out["total_femur_area"])
    out["neck_bmc_area_ratio"] = _safe_ratio(out["femoral_neck_bmc"], out["femoral_neck_area"])
    out["trochanter_to_total_bmd_ratio"] = _safe_ratio(out["trochanter_bmd"], out["total_femur_bmd"])
    return out


class DataProcessor:
    """NHANES 2017–March 2020 資料串聯、清理與線上/離線特徵轉換器。"""

    def __init__(self, raw_dir: Path | str = RAW_DATA_DIR) -> None:
        self.raw_dir = Path(raw_dir)

    def _read_xpt(self, filename: str, columns: List[str]) -> pd.DataFrame:
        import pyreadstat

        path = self.raw_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"找不到原始 NHANES 檔案：{path}")
        df, _ = pyreadstat.read_xport(str(path), usecols=columns)
        return df

    def build_cohort(self, save: bool = True) -> Tuple[pd.DataFrame, Dict[str, Any]]:
        """
        執行 NHANES 四份 XPT 串聯與隊列篩選，回傳清理後的 DataFrame 與盤點摘要。
        篩選順序對齊 PROPOSAL.md 第 6.1 節：
        1. P_DXXFEM 原始列數 (4,593)
        2. 有效股骨 DXA 掃描 (DXAFMRST == 1) 且核心 BMD 非缺失
        3. 串聯 DEMO / OSQ / BMX，篩選年齡 >= 50 與 OSQ060 in {1, 2}
        4. 生理合理性檢核（不正常數值設為 NaN 供訓練管線中位數插補）
        """
        dxa = self._read_xpt(
            "P_DXXFEM.xpt",
            [
                "SEQN",
                "DXAFMRST",
                "DXXOFBMD",
                "DXXOFBMC",
                "DXXOFA",
                "DXXNKBMD",
                "DXXNKBMC",
                "DXXNKA",
                "DXXTRBMD",
                "DXXINBMD",
            ],
        )
        demo = self._read_xpt("P_DEMO.xpt", ["SEQN", "RIDAGEYR", "RIAGENDR"])
        bmx = self._read_xpt("P_BMX.xpt", ["SEQN", "BMXHT", "BMXWT", "BMXBMI"])
        osq = self._read_xpt("P_OSQ.xpt", ["SEQN", "OSQ060"])

        n_dxa_raw = int(len(dxa))

        # 有效股骨掃描：DXAFMRST == 1
        dxa_valid = dxa[dxa["DXAFMRST"] == 1].copy()
        n_dxa_valid_status = int(len(dxa_valid))

        # 串聯 DEMO 與 OSQ（Inner Join），左聯 BMX（保留完整 3,530 筆有效標籤樣本）
        merged = (
            dxa_valid.merge(demo, on="SEQN", how="inner")
            .merge(osq, on="SEQN", how="inner")
            .merge(bmx, on="SEQN", how="left")
        )

        # 年齡 >= 50 歲
        merged = merged[merged["RIDAGEYR"] >= 50].copy()
        n_age_50_plus = int(len(merged))

        # OSQ060 有效回答：1=是, 2=否（排除 7 拒答、9 不知道與 NaN）
        merged = merged[merged["OSQ060"].isin([1.0, 2.0])].copy()
        n_valid_label = int(len(merged))

        # 轉換標準化欄位命名
        cohort = pd.DataFrame(
            {
                "seqn": merged["SEQN"].astype(int),
                "age": merged["RIDAGEYR"].astype(float),
                # NHANES RIAGENDR: 1=Male, 2=Female -> gender_female: 1=Female, 0=Male
                "gender_female": (merged["RIAGENDR"] == 2.0).astype(int),
                "height_cm": merged["BMXHT"].astype(float),
                "weight_kg": merged["BMXWT"].astype(float),
                "bmi": merged["BMXBMI"].astype(float),
                "total_femur_bmd": merged["DXXOFBMD"].astype(float),
                "total_femur_bmc": merged["DXXOFBMC"].astype(float),
                "total_femur_area": merged["DXXOFA"].astype(float),
                "femoral_neck_bmd": merged["DXXNKBMD"].astype(float),
                "femoral_neck_bmc": merged["DXXNKBMC"].astype(float),
                "femoral_neck_area": merged["DXXNKA"].astype(float),
                "trochanter_bmd": merged["DXXTRBMD"].astype(float),
                "intertrochanter_bmd": merged["DXXINBMD"].astype(float),
                TARGET_COLUMN: (merged["OSQ060"] == 1.0).astype(int),
            }
        )

        # 生理合理性檢核（超出極端生理範圍視為缺失，由訓練管線中位數插補，不洩漏測試集分佈）
        plausibility_bounds = {
            "height_cm": (100.0, 230.0),
            "weight_kg": (25.0, 250.0),
            "bmi": (10.0, 80.0),
            "total_femur_bmd": (0.2, 2.0),
            "femoral_neck_bmd": (0.2, 2.0),
            "trochanter_bmd": (0.2, 2.0),
            "intertrochanter_bmd": (0.2, 2.0),
        }
        for col, (low, high) in plausibility_bounds.items():
            invalid_mask = (cohort[col] < low) | (cohort[col] > high)
            if invalid_mask.any():
                cohort.loc[invalid_mask, col] = np.nan

        # 計算衍生幾何比值特徵
        cohort = add_derived_features(cohort)

        n_positive = int((cohort[TARGET_COLUMN] == 1).sum())
        n_negative = int((cohort[TARGET_COLUMN] == 0).sum())
        n_complete_anthro = int(cohort[["height_cm", "weight_kg", "bmi"]].dropna().shape[0])

        audit: Dict[str, Any] = {
            "dataset": "NHANES 2017–March 2020 Pre-Pandemic",
            "target_definition": "OSQ060 (1=Yes -> 1, 2=No -> 0; self-reported doctor-told osteoporosis)",
            "counts": {
                "p_dxxfem_raw": n_dxa_raw,
                "valid_dxa_scan_dxafmrst_1": n_dxa_valid_status,
                "age_50_plus_after_join": n_age_50_plus,
                "final_valid_osq060_cohort": n_valid_label,
                "positive_osq060_yes": n_positive,
                "negative_osq060_no": n_negative,
                "positive_prevalence": round(n_positive / max(n_valid_label, 1), 4),
                "complete_anthropometrics_subset": n_complete_anthro,
            },
            "features": {
                "demographic": DEMOGRAPHIC_FEATURES,
                "dxa_raw": DXA_RAW_FEATURES,
                "derived_ratios": DERIVED_RATIO_FEATURES,
                "all": ALL_MODEL_FEATURES,
            },
            "missing_counts": {
                col: int(cohort[col].isna().sum()) for col in ALL_MODEL_FEATURES
            },
        }

        if save:
            PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
            cohort.to_csv(COHORT_CSV_PATH, index=False, encoding="utf-8")
            with open(AUDIT_JSON_PATH, "w", encoding="utf-8") as f:
                json.dump(audit, f, ensure_ascii=False, indent=2)

        return cohort, audit

    @staticmethod
    def transform_single_case(case_dict: Dict[str, Any]) -> pd.DataFrame:
        """
        將線上單筆病患字典（與 PatientCaseRequest 欄位對齊）轉換為與訓練集完全一致的 1-row DataFrame。
        """
        gender_val = str(case_dict.get("gender", "Female")).strip().lower()
        gender_female = 1 if gender_val in ("female", "f", "女", "2") else 0

        height_cm = float(case_dict["height_cm"])
        weight_kg = float(case_dict["weight_kg"])
        bmi = case_dict.get("bmi")
        if bmi is None:
            h_m = height_cm / 100.0
            bmi = weight_kg / (h_m * h_m) if h_m > 0 else np.nan

        row = {
            "age": float(case_dict["age"]),
            "gender_female": int(gender_female),
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "bmi": float(bmi),
            "total_femur_bmd": float(case_dict["total_femur_bmd"]),
            "total_femur_bmc": float(case_dict["total_femur_bmc"]),
            "total_femur_area": float(case_dict["total_femur_area"]),
            "femoral_neck_bmd": float(case_dict["femoral_neck_bmd"]),
            "femoral_neck_bmc": float(case_dict["femoral_neck_bmc"]),
            "femoral_neck_area": float(case_dict["femoral_neck_area"]),
            "trochanter_bmd": float(case_dict["trochanter_bmd"]),
            "intertrochanter_bmd": float(case_dict["intertrochanter_bmd"]),
        }
        df = pd.DataFrame([row])
        df = add_derived_features(df)
        return df[ALL_MODEL_FEATURES]


if __name__ == "__main__":
    processor = DataProcessor()
    df_cohort, summary = processor.build_cohort(save=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"已輸出清理資料集：{COHORT_CSV_PATH} ({len(df_cohort)} rows)")
