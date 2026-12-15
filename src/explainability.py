"""
OsteoGuard AI Agent — 模組一：SHAP 可解釋性分析引擎 (Explainable AI)
支援 TreeExplainer (Random Forest / XGBoost) 與 LinearExplainer (Logistic Regression)，
提供單筆個案之局部 SHAP 歸因貢獻值與白話臨床解釋（嚴守非因果邊界）。
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import shap

from src.data_processor import ALL_MODEL_FEATURES, FEATURE_DISPLAY_NAMES


def _format_feature_value(feature_name: str, val: float) -> str:
    """將原始特徵值格式化為易讀字串。"""
    if pd.isna(val):
        return "缺失 (以中位數插補)"
    if feature_name == "gender_female":
        return "女性" if int(round(val)) == 1 else "男性"
    if feature_name == "age":
        return f"{int(round(val))} 歲"
    if feature_name == "height_cm":
        return f"{val:.1f} cm"
    if feature_name == "weight_kg":
        return f"{val:.1f} kg"
    if feature_name == "bmi":
        return f"{val:.1f} kg/m²"
    if feature_name.endswith("_bmd"):
        return f"{val:.3f} g/cm²"
    if feature_name.endswith("_bmc"):
        return f"{val:.2f} g"
    if feature_name.endswith("_area"):
        return f"{val:.2f} cm²"
    if feature_name.endswith("_ratio"):
        return f"{val:.3f}"
    return f"{val:.3f}"


def _build_clinical_interpretation(feature_name: str, val: float, shap_val: float) -> str:
    """產出不宣稱因果關係的 SHAP 歸因白話說明。"""
    direction = "推升" if shap_val >= 0 else "降低"
    display = FEATURE_DISPLAY_NAMES.get(feature_name, feature_name)
    if feature_name == "gender_female":
        sex_txt = "女性" if int(round(val)) == 1 else "男性"
        return f"在 NHANES 50 歲以上樣本中，{sex_txt}身份使模型對骨鬆告知史的預測機率{direction}"
    if feature_name.endswith("_bmd"):
        return f"{display}數值（{val:.3f} g/cm²）於模型統計關聯上{direction}骨鬆告知史預測分數（非因果判定）"
    if feature_name == "age":
        return f"年齡 {int(round(val))} 歲於統計上{direction}曾被診斷骨鬆之機率"
    if feature_name == "bmi":
        return f"BMI {val:.1f} kg/m² 於統計上{direction}骨鬆告知史預測機率"
    return f"{display}（{_format_feature_value(feature_name, val)}）{direction}模型輸出之骨鬆告知史分數"


class SHAPExplainerEngine:
    """封裝 sklearn Pipeline 內的模型並計算單筆局部 SHAP 歸因。"""

    def __init__(
        self,
        pipeline: Any,
        model_name: str,
        feature_columns: List[str] = ALL_MODEL_FEATURES,
        background_X: Optional[np.ndarray] = None,
    ) -> None:
        self.pipeline = pipeline
        self.model_name = model_name
        self.feature_columns = list(feature_columns)
        self.clf = pipeline.named_steps["clf"]
        self.background_X = background_X
        self.explainer = self._init_explainer()

    def _transform_until_clf(self, X_df: pd.DataFrame) -> np.ndarray:
        """執行 Pipeline 中分類器之前的所有前處理步驟（Imputer / Scaler）。"""
        arr = X_df[self.feature_columns].to_numpy(dtype=float)
        for step_name, step_obj in self.pipeline.steps[:-1]:
            arr = step_obj.transform(arr)
        return arr

    def _init_explainer(self) -> Any:
        clf_name = type(self.clf).__name__
        if clf_name in ("XGBClassifier", "RandomForestClassifier", "ExtraTreesClassifier"):
            return shap.TreeExplainer(self.clf)
        if clf_name == "LogisticRegression":
            bg = self.background_X
            if bg is None:
                bg = np.zeros((1, len(self.feature_columns)), dtype=float)
            return shap.LinearExplainer(self.clf, bg)
        # Fallback: Kernel / general Explainer
        bg = self.background_X if self.background_X is not None else np.zeros((1, len(self.feature_columns)))
        return shap.Explainer(self.clf.predict_proba, bg)

    def _extract_positive_shap_1d(self, shap_values: Any) -> np.ndarray:
        """統一不同模型與 SHAP 版本的輸出維度，取得陽性類別 (class=1) 的 1D SHAP 向量。"""
        if hasattr(shap_values, "values"):
            vals = np.asarray(shap_values.values)
        elif isinstance(shap_values, list):
            vals = np.asarray(shap_values[1] if len(shap_values) > 1 else shap_values[0])
        else:
            vals = np.asarray(shap_values)

        if vals.ndim == 3:
            # shape: (n_samples, n_features, n_classes) -> 取 class 1
            vals = vals[0, :, 1]
        elif vals.ndim == 2:
            vals = vals[0, :]
        return vals.astype(float)

    def explain_single_case(
        self,
        case_df: pd.DataFrame,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        """
        計算單筆個案的局部 SHAP 特徵歸因，依絕對貢獻度排序回傳前 top_k 名。
        輸出格式完全對齊 src/schemas.py 之 SHAPFeature。
        """
        X_proc = self._transform_until_clf(case_df)
        raw_shap = self.explainer.shap_values(X_proc)
        shap_vec = self._extract_positive_shap_1d(raw_shap)

        raw_row = case_df.iloc[0]
        records: List[Dict[str, Any]] = []
        for feat, phi in zip(self.feature_columns, shap_vec):
            val = float(raw_row[feat]) if pd.notna(raw_row[feat]) else float("nan")
            records.append(
                {
                    "feature": FEATURE_DISPLAY_NAMES.get(feat, feat),
                    "raw_feature": feat,
                    "value": _format_feature_value(feat, val),
                    "contribution": round(float(phi), 4),
                    "interpretation": _build_clinical_interpretation(feat, val, float(phi)),
                }
            )

        records.sort(key=lambda r: abs(r["contribution"]), reverse=True)
        return records[:top_k]
