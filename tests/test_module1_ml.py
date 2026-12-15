"""
OsteoGuard AI Agent — 模組一單元測試（NHANES 清洗、OSQ060 ML 模型與 SHAP 推論）
"""
import json
import pandas as pd

from src.data_processor import (
    ALL_MODEL_FEATURES,
    COHORT_CSV_PATH,
    TARGET_COLUMN,
    DataProcessor,
)
from src.ml_models import (
    BEST_MODEL_PATH,
    METRICS_JSON_PATH,
    predict_bone_risk,
)


def test_cleaned_cohort_exact_counts():
    """驗證清洗後之 NHANES 隊列精準對齊 Proposal 盤點數值（3,530 筆：380 陽性 / 3,150 陰性）。"""
    assert COHORT_CSV_PATH.exists()
    df = pd.read_csv(COHORT_CSV_PATH)
    assert len(df) == 3530
    assert int((df[TARGET_COLUMN] == 1).sum()) == 380
    assert int((df[TARGET_COLUMN] == 0).sum()) == 3150
    for col in ALL_MODEL_FEATURES:
        assert col in df.columns


def test_metrics_and_model_artifacts_exist():
    """驗證最佳模型與評估指標 JSON 已產生，且加入 DXA 特徵較純人口學基準具備 PR-AUC 增益。"""
    assert BEST_MODEL_PATH.exists()
    assert METRICS_JSON_PATH.exists()
    with open(METRICS_JSON_PATH, "r", encoding="utf-8") as f:
        metrics = json.load(f)
    demo_cv_pr = metrics["baseline_demographics_only"]["cv_5fold"]["pr_auc"]
    best_cv_pr = metrics["selected_model"]["cv_pr_auc"]
    assert best_cv_pr > demo_cv_pr


def test_single_case_transform_and_shap_prediction():
    """驗證單筆線上推論與局部 SHAP 歸因輸出符合 Schema 契約。"""
    sample = {
        "age": 72,
        "gender": "Female",
        "height_cm": 152.0,
        "weight_kg": 46.0,
        "total_femur_bmd": 0.580,
        "total_femur_bmc": 19.5,
        "total_femur_area": 33.6,
        "femoral_neck_bmd": 0.470,
        "femoral_neck_bmc": 2.2,
        "femoral_neck_area": 4.8,
        "trochanter_bmd": 0.440,
        "intertrochanter_bmd": 0.650,
    }
    df_row = DataProcessor.transform_single_case(sample)
    assert list(df_row.columns) == ALL_MODEL_FEATURES
    assert len(df_row) == 1

    res = predict_bone_risk(sample, top_k_shap=5)
    assert 0.0 <= res["risk_probability"] <= 1.0
    assert res["risk_tier"] in ("Low_Risk", "Moderate_Risk", "High_Risk")
    assert "OSQ060" in res["model_name"]
    assert len(res["top_shap_features"]) == 5
    for feat in res["top_shap_features"]:
        assert isinstance(feat["contribution"], float)
        assert feat["feature"]
        assert feat["interpretation"]


def test_module1_notebooks_and_bootstrap_artifacts():
    """驗證 Issue #7 產出之研究筆記本、全域 SHAP/評估圖表與 1,000 次分層 Bootstrap 95% CI 報告。"""
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    for nb_name in ("01_eda_and_cleaning.ipynb", "02_model_training_shap.ipynb"):
        nb_path = root / "notebooks" / nb_name
        assert nb_path.exists()
        nb_data = json.loads(nb_path.read_text(encoding="utf-8"))
        assert nb_data["nbformat"] == 4
        assert len(nb_data["cells"]) >= 6

    for png_name in (
        "shap_summary.png",
        "shap_feature_importance.png",
        "pr_roc_curves.png",
        "calibration_curve.png",
    ):
        png_path = root / "output" / png_name
        assert png_path.exists()
        assert png_path.stat().st_size > 10_000

    boot_path = root / "output" / "module1_bootstrap_eval.json"
    assert boot_path.exists()
    boot = json.loads(boot_path.read_text(encoding="utf-8"))
    assert boot["n_bootstrap"] == 1000
    assert len(boot["models"]) == 4
    assert boot["misclassification_analysis"]["confusion_matrix"]["TP"] > 0
    assert (root / "output" / "module1_evaluation_summary.md").exists()
