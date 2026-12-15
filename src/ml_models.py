"""
OsteoGuard AI Agent — 模組一：多模型訓練、5-Fold 分層交叉驗證與線上推論引擎
- 監督學習目標：OSQ060（自述曾被醫師告知骨鬆），輸出命名為 p_history（與臨床 DXA T-score 診斷分離）
- 比較模型：Logistic Regression, Random Forest, XGBoost
- 基準對照：Demographics-only vs Demographics + Proximal Femur DXA + Geometric Ratios
- 主要評選指標：5-Fold CV PR-AUC (Average Precision, AP)，另報 ROC-AUC、F1、Accuracy、Brier Score
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from src.data_processor import (
    ALL_MODEL_FEATURES,
    COHORT_CSV_PATH,
    DEMOGRAPHIC_FEATURES,
    TARGET_COLUMN,
    DataProcessor,
)
from src.explainability import SHAPExplainerEngine


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"
BEST_MODEL_PATH = MODELS_DIR / "best_model.joblib"
FEATURE_COLUMNS_PATH = MODELS_DIR / "feature_columns.json"
METRICS_JSON_PATH = MODELS_DIR / "metrics.json"

RANDOM_SEED = 42


def _find_optimal_f1_threshold(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    """在 OOF 預測機率上尋找陽性類別 F1 最佳閾值。"""
    best_thresh = 0.5
    best_f1 = -1.0
    for thresh in np.linspace(0.08, 0.70, 63):
        preds = (y_prob >= thresh).astype(int)
        score = f1_score(y_true, preds, zero_division=0)
        if score > best_f1:
            best_f1 = score
            best_thresh = float(thresh)
    return round(best_thresh, 3)


def _compute_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float) -> Dict[str, float]:
    """計算 Proposal 規範之完整分類與校準指標。"""
    y_pred = (y_prob >= threshold).astype(int)
    return {
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "positive_precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "positive_recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "positive_f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "threshold": round(float(threshold), 3),
    }


def _build_candidate_pipelines() -> Dict[str, Pipeline]:
    """建立三個標準候選模型管線（含中位數插補，避免資料洩漏）。"""
    from xgboost import XGBClassifier

    return {
        "Logistic_Regression": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                (
                    "clf",
                    LogisticRegression(
                        C=0.5,
                        max_iter=1000,
                        random_state=RANDOM_SEED,
                    ),
                ),
            ]
        ),
        "Random_Forest": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=300,
                        max_depth=6,
                        min_samples_leaf=8,
                        max_features="sqrt",
                        random_state=RANDOM_SEED,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
        "XGBoost": Pipeline(
            steps=[
                ("imputer", SimpleImputer(strategy="median")),
                (
                    "clf",
                    XGBClassifier(
                        n_estimators=200,
                        max_depth=3,
                        learning_rate=0.04,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        min_child_weight=5,
                        reg_lambda=2.0,
                        eval_metric="logloss",
                        random_state=RANDOM_SEED,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
    }


def train_and_evaluate(rebuild_data: bool = False) -> Dict[str, Any]:
    """
    執行完整訓練與評估流程：
    1. 載入（或重建）NHANES 3,530 筆有效 OSQ060 隊列
    2. 80/20 分層切分（seed=42）
    3. 比較 Demographics-only 與 Full (Demographics + DXA + Ratios) 模型
    4. 依訓練集 5-Fold CV PR-AUC 選定最佳模型並於保留測試集評估
    5. 儲存 best_model.joblib、feature_columns.json 與 metrics.json
    """
    if rebuild_data or not COHORT_CSV_PATH.exists():
        processor = DataProcessor()
        df, _ = processor.build_cohort(save=True)
    else:
        df = pd.read_csv(COHORT_CSV_PATH, encoding="utf-8")

    X_all = df[ALL_MODEL_FEATURES].copy()
    y = df[TARGET_COLUMN].astype(int).to_numpy()

    X_train, X_test, y_train, y_test = train_test_split(
        X_all,
        y,
        test_size=0.20,
        stratify=y,
        random_state=RANDOM_SEED,
    )

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_SEED)

    # 1. Demographics-only 基準對照（量化加入 DXA 的特徵增益）
    demo_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(C=0.5, max_iter=1000, random_state=RANDOM_SEED)),
        ]
    )
    demo_oof = cross_val_predict(
        demo_pipe,
        X_train[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float),
        y_train,
        cv=cv,
        method="predict_proba",
    )[:, 1]
    demo_thresh = _find_optimal_f1_threshold(y_train, demo_oof)
    demo_pipe.fit(X_train[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float), y_train)
    demo_test_prob = demo_pipe.predict_proba(X_test[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float))[:, 1]

    metrics_report: Dict[str, Any] = {
        "target": "OSQ060 (self-reported doctor-told osteoporosis history)",
        "split": {
            "total_samples": int(len(df)),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "train_positives": int(y_train.sum()),
            "test_positives": int(y_test.sum()),
            "random_seed": RANDOM_SEED,
        },
        "baseline_demographics_only": {
            "model": "Logistic_Regression (Demographics Only)",
            "features": DEMOGRAPHIC_FEATURES,
            "cv_5fold": _compute_metrics(y_train, demo_oof, demo_thresh),
            "holdout_test": _compute_metrics(y_test, demo_test_prob, demo_thresh),
        },
        "full_feature_models": {},
    }

    # 2. 全特徵（Demographics + DXA + Ratios）三模型 5-Fold CV 比較
    X_train_np = X_train.to_numpy(dtype=float)
    X_test_np = X_test.to_numpy(dtype=float)

    best_model_name: Optional[str] = None
    best_cv_pr_auc = -1.0
    best_pipeline: Optional[Pipeline] = None
    best_threshold = 0.25

    for name, pipe in _build_candidate_pipelines().items():
        oof_prob = cross_val_predict(
            pipe, X_train_np, y_train, cv=cv, method="predict_proba"
        )[:, 1]
        opt_thresh = _find_optimal_f1_threshold(y_train, oof_prob)
        cv_metrics = _compute_metrics(y_train, oof_prob, opt_thresh)

        pipe.fit(X_train_np, y_train)
        test_prob = pipe.predict_proba(X_test_np)[:, 1]
        test_metrics = _compute_metrics(y_test, test_prob, opt_thresh)

        metrics_report["full_feature_models"][name] = {
            "cv_5fold": cv_metrics,
            "holdout_test": test_metrics,
        }

        if cv_metrics["pr_auc"] > best_cv_pr_auc:
            best_cv_pr_auc = cv_metrics["pr_auc"]
            best_model_name = name
            best_pipeline = pipe
            best_threshold = opt_thresh

    assert best_pipeline is not None and best_model_name is not None

    # 準備 SHAP 背景樣本（轉換至分類器輸入空間，最多取 200 筆訓練集代表樣本）
    bg_arr = X_train_np[: min(200, len(X_train_np))]
    for _, step_obj in best_pipeline.steps[:-1]:
        bg_arr = step_obj.transform(bg_arr)

    demo_pr_auc = metrics_report["baseline_demographics_only"]["holdout_test"]["pr_auc"]
    best_test_pr_auc = metrics_report["full_feature_models"][best_model_name]["holdout_test"]["pr_auc"]
    metrics_report["selected_model"] = {
        "model_name": best_model_name,
        "selection_criterion": "Highest 5-fold CV PR-AUC (Average Precision)",
        "cv_pr_auc": best_cv_pr_auc,
        "holdout_test_pr_auc": best_test_pr_auc,
        "dxa_pr_auc_gain_over_demographics_only": round(best_test_pr_auc - demo_pr_auc, 4),
        "optimal_f1_threshold": best_threshold,
    }

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    artifact = {
        "model_name": best_model_name,
        "pipeline": best_pipeline,
        "feature_columns": ALL_MODEL_FEATURES,
        "optimal_threshold": best_threshold,
        "background_X": bg_arr,
        "metrics_summary": metrics_report["selected_model"],
    }
    joblib.dump(artifact, BEST_MODEL_PATH)

    with open(FEATURE_COLUMNS_PATH, "w", encoding="utf-8") as f:
        json.dump(ALL_MODEL_FEATURES, f, ensure_ascii=False, indent=2)

    with open(METRICS_JSON_PATH, "w", encoding="utf-8") as f:
        json.dump(metrics_report, f, ensure_ascii=False, indent=2)

    return metrics_report


# ==============================================================================
# 線上單筆推論單例服務 (Online Inference Singleton)
# ==============================================================================

_CACHED_ARTIFACT: Optional[Dict[str, Any]] = None
_CACHED_EXPLAINER: Optional[SHAPExplainerEngine] = None


def _load_inference_bundle() -> Tuple[Dict[str, Any], SHAPExplainerEngine]:
    global _CACHED_ARTIFACT, _CACHED_EXPLAINER
    if _CACHED_ARTIFACT is None or _CACHED_EXPLAINER is None:
        if not BEST_MODEL_PATH.exists():
            raise FileNotFoundError(
                f"找不到訓練完成之模型檔 {BEST_MODEL_PATH}，請先執行 `python -m src.ml_models`。"
            )
        _CACHED_ARTIFACT = joblib.load(BEST_MODEL_PATH)
        _CACHED_EXPLAINER = SHAPExplainerEngine(
            pipeline=_CACHED_ARTIFACT["pipeline"],
            model_name=_CACHED_ARTIFACT["model_name"],
            feature_columns=_CACHED_ARTIFACT["feature_columns"],
            background_X=_CACHED_ARTIFACT.get("background_X"),
        )
    return _CACHED_ARTIFACT, _CACHED_EXPLAINER


def predict_bone_risk(patient_dict: Dict[str, Any], top_k_shap: int = 5) -> Dict[str, Any]:
    """
    對外標準推論介面（供模組三 FastAPI / CDSS 引擎調用）：
    - 輸入：個案生理與近端股骨 DXA 數據字典（對齊 PatientCaseRequest）
    - 輸出：p_history (risk_probability)、risk_tier、model_name 與 top_shap_features
    """
    artifact, explainer = _load_inference_bundle()
    case_df = DataProcessor.transform_single_case(patient_dict)

    pipeline = artifact["pipeline"]
    prob = float(pipeline.predict_proba(case_df.to_numpy(dtype=float))[0, 1])
    prob = round(min(max(prob, 0.0), 1.0), 4)

    opt_thresh = float(artifact.get("optimal_threshold", 0.25))
    if prob >= max(opt_thresh, 0.35):
        risk_tier = "High_Risk"
    elif prob >= opt_thresh * 0.6:
        risk_tier = "Moderate_Risk"
    else:
        risk_tier = "Low_Risk"

    top_shap = explainer.explain_single_case(case_df, top_k=top_k_shap)
    # 僅保留 SHAPFeature schema 所需欄位
    shap_features = [
        {
            "feature": item["feature"],
            "value": item["value"],
            "contribution": item["contribution"],
            "interpretation": item["interpretation"],
        }
        for item in top_shap
    ]

    model_label = f"{artifact['model_name'].replace('_', ' ')} (NHANES 2017–2020 OSQ060 Validated)"
    return {
        "risk_probability": prob,
        "risk_tier": risk_tier,
        "model_name": model_label,
        "top_shap_features": shap_features,
    }


if __name__ == "__main__":
    report = train_and_evaluate(rebuild_data=False)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"\n最佳模型已儲存至：{BEST_MODEL_PATH}")
