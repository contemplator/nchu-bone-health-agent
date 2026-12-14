"""
OsteoGuard AI Agent — 模組一：Holdout Test 完整視覺化評估、1,000 次分層 Bootstrap 95% CI、
全域 SHAP 摘要圖與誤分類案例分析產出腳本（對齊 Issue #7 與 PROPOSAL.md §6.2）。

產出檔案：
- output/shap_summary.png                (測試集全域 SHAP Beeswarm 摘要圖)
- output/shap_feature_importance.png     (測試集全域平均 |SHAP| 特徵重要度排序圖)
- output/pr_roc_curves.png               (Holdout Test PR-AUC 與 ROC-AUC 曲線比較圖)
- output/calibration_curve.png           (Holdout Test 校準圖 Reliability Diagram)
- output/module1_bootstrap_eval.json     (完整指標、Bootstrap 95% CI 與誤分類統計 JSON)
- output/module1_evaluation_summary.md   (論文與簡報用 Markdown 比較表與誤分類案例摘要)
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.calibration import calibration_curve
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.data_processor import (
    ALL_MODEL_FEATURES,
    COHORT_CSV_PATH,
    DEMOGRAPHIC_FEATURES,
    FEATURE_DISPLAY_NAMES,
    TARGET_COLUMN,
)
from src.ml_models import (
    BEST_MODEL_PATH,
    RANDOM_SEED,
    _build_candidate_pipelines,
    _find_optimal_f1_threshold,
)

OUTPUT_DIR = PROJECT_ROOT / "output"
N_BOOTSTRAP = 1000


def _configure_matplotlib_fonts() -> None:
    plt.rcParams["font.sans-serif"] = [
        "PingFang TC",
        "Heiti TC",
        "Arial Unicode MS",
        "Noto Sans CJK TC",
        "DejaVu Sans",
    ]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.dpi"] = 300


def stratified_bootstrap_ci(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
    n_bootstrap: int = N_BOOTSTRAP,
    seed: int = RANDOM_SEED,
) -> Dict[str, Dict[str, float]]:
    """
    依 PROPOSAL.md §6.2：於保留測試集上按陽性／陰性分層 Bootstrap 1,000 次（seed=42），
    計算 PR-AUC、ROC-AUC、Recall、F1 與 Brier Score 之 95% 信賴區間。
    """
    rng = np.random.default_rng(seed)
    pos_idx = np.where(y_true == 1)[0]
    neg_idx = np.where(y_true == 0)[0]

    samples: Dict[str, List[float]] = {
        "pr_auc": [],
        "roc_auc": [],
        "recall": [],
        "f1": [],
        "brier": [],
    }

    for _ in range(n_bootstrap):
        b_pos = rng.choice(pos_idx, size=len(pos_idx), replace=True)
        b_neg = rng.choice(neg_idx, size=len(neg_idx), replace=True)
        b_idx = np.concatenate([b_pos, b_neg])

        yt = y_true[b_idx]
        yp = y_prob[b_idx]
        yhat = (yp >= threshold).astype(int)

        samples["pr_auc"].append(float(average_precision_score(yt, yp)))
        samples["roc_auc"].append(float(roc_auc_score(yt, yp)))
        samples["recall"].append(float(recall_score(yt, yhat, zero_division=0)))
        samples["f1"].append(float(f1_score(yt, yhat, zero_division=0)))
        samples["brier"].append(float(brier_score_loss(yt, yp)))

    ci_out: Dict[str, Dict[str, float]] = {}
    for metric, vals in samples.items():
        arr = np.asarray(vals, dtype=float)
        ci_out[metric] = {
            "mean": round(float(arr.mean()), 4),
            "ci_low": round(float(np.percentile(arr, 2.5)), 4),
            "ci_high": round(float(np.percentile(arr, 97.5)), 4),
        }
    return ci_out


def _compute_holdout_shap(
    artifact: Dict[str, Any], X_test_df: pd.DataFrame
) -> Tuple[np.ndarray, np.ndarray, str]:
    """計算最佳模型於保留測試集上的全域 SHAP 值矩陣 (n_test, n_features)。"""
    pipeline = artifact["pipeline"]
    feature_cols = artifact["feature_columns"]
    clf = pipeline.named_steps["clf"]
    bg_X = artifact.get("background_X")

    X_proc = X_test_df[feature_cols].to_numpy(dtype=float)
    for _, step_obj in pipeline.steps[:-1]:
        X_proc = step_obj.transform(X_proc)

    clf_name = type(clf).__name__
    if clf_name in ("XGBClassifier", "RandomForestClassifier", "ExtraTreesClassifier"):
        explainer = shap.TreeExplainer(clf)
        raw = explainer.shap_values(X_proc)
        scale = "log-odds / margin (TreeExplainer)"
    else:
        bg = bg_X if bg_X is not None else X_proc[: min(100, len(X_proc))]
        explainer = shap.LinearExplainer(clf, bg)
        raw = explainer.shap_values(X_proc)
        scale = "log-odds / margin (LinearExplainer)"

    if hasattr(raw, "values"):
        vals = np.asarray(raw.values)
    elif isinstance(raw, list):
        vals = np.asarray(raw[1] if len(raw) > 1 else raw[0])
    else:
        vals = np.asarray(raw)

    if vals.ndim == 3:
        vals = vals[:, :, 1]
    return vals.astype(float), X_proc, scale


def _plot_shap_figures(
    shap_vals: np.ndarray,
    X_test_df: pd.DataFrame,
    feature_cols: List[str],
    model_name: str,
) -> List[Dict[str, Any]]:
    """產出 output/shap_summary.png（Beeswarm）與 output/shap_feature_importance.png（平均 |SHAP| 排序）。"""
    display_labels = [FEATURE_DISPLAY_NAMES.get(f, f) for f in feature_cols]

    # 1. 全域 SHAP Beeswarm Summary Plot
    plt.figure(figsize=(10, 6.8))
    shap.summary_plot(
        shap_vals,
        features=X_test_df[feature_cols].to_numpy(dtype=float),
        feature_names=display_labels,
        show=False,
        max_display=len(feature_cols),
    )
    plt.title(
        f"Holdout Test 全域 SHAP 歸因摘要 — {model_name.replace('_', ' ')} (n={len(X_test_df)})\n"
        "目標：OSQ060 自述骨鬆告知史（統計關聯歸因，非生理因果）",
        fontsize=11,
        pad=12,
    )
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "shap_summary.png", dpi=300, bbox_inches="tight")
    plt.close()

    # 2. 全域特徵重要度排序長條圖 (Mean |SHAP|)
    mean_abs = np.abs(shap_vals).mean(axis=0)
    order = np.argsort(mean_abs)[::-1]
    ranking = [
        {
            "rank": rank + 1,
            "feature": feature_cols[idx],
            "display_name": display_labels[idx],
            "mean_abs_shap": round(float(mean_abs[idx]), 4),
        }
        for rank, idx in enumerate(order)
    ]

    fig, ax = plt.subplots(figsize=(9.5, 6.2))
    y_pos = np.arange(len(order))
    vals_sorted = [mean_abs[i] for i in order][::-1]
    names_sorted = [display_labels[i] for i in order][::-1]
    bars = ax.barh(y_pos, vals_sorted, color="#0f766e", alpha=0.88, edgecolor="#115e59")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(names_sorted, fontsize=9.5)
    ax.set_xlabel("平均絕對 SHAP 貢獻值  mean(|SHAP|)", fontsize=10)
    ax.set_title(
        f"NHANES 保留測試集特徵重要度排序 — {model_name.replace('_', ' ')} (n={len(X_test_df)})",
        fontsize=11.5,
        pad=10,
    )
    ax.grid(axis="x", linestyle="--", alpha=0.35)
    for bar, v in zip(bars, vals_sorted):
        ax.text(v + max(vals_sorted) * 0.015, bar.get_y() + bar.get_height() / 2, f"{v:.4f}", va="center", fontsize=8.5)
    ax.set_xlim(0, max(vals_sorted) * 1.18)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "shap_feature_importance.png", dpi=300, bbox_inches="tight")
    plt.close()

    return ranking


def _plot_pr_roc_and_calibration(
    y_test: np.ndarray,
    model_results: List[Dict[str, Any]],
) -> None:
    """產出 PR-AUC / ROC-AUC 比較圖與校準圖 (Reliability Diagram)。"""
    palette = ["#64748b", "#0f766e", "#2563eb", "#d97706"]

    # 1. Side-by-side PR & ROC curves
    fig, (ax_pr, ax_roc) = plt.subplots(1, 2, figsize=(13, 5.4))
    prevalence = float(y_test.mean())
    ax_pr.axhline(prevalence, color="#94a3b8", linestyle=":", linewidth=1.2, label=f"隨機基準 (Prevalence={prevalence:.3f})")
    ax_roc.plot([0, 1], [0, 1], color="#94a3b8", linestyle=":", linewidth=1.2, label="隨機基準 (AUC=0.500)")

    for color, m in zip(palette, model_results):
        prec, rec, _ = precision_recall_curve(y_test, m["y_prob"])
        fpr, tpr, _ = roc_curve(y_test, m["y_prob"])
        pr_ci = m["bootstrap_ci"]["pr_auc"]
        roc_ci = m["bootstrap_ci"]["roc_auc"]
        ax_pr.plot(
            rec,
            prec,
            color=color,
            linewidth=2.0,
            label=f"{m['label']} (AP={m['test_pr_auc']:.3f}, 95% CI {pr_ci['ci_low']:.3f}–{pr_ci['ci_high']:.3f})",
        )
        ax_roc.plot(
            fpr,
            tpr,
            color=color,
            linewidth=2.0,
            label=f"{m['label']} (AUC={m['test_roc_auc']:.3f}, 95% CI {roc_ci['ci_low']:.3f}–{roc_ci['ci_high']:.3f})",
        )

    ax_pr.set_title("Holdout Test Precision-Recall 曲線 (主要指標)", fontsize=11.5)
    ax_pr.set_xlabel("Recall (靈敏度)")
    ax_pr.set_ylabel("Precision (精確率)")
    ax_pr.set_xlim(0, 1)
    ax_pr.set_ylim(0, 1.02)
    ax_pr.grid(alpha=0.3, linestyle="--")
    ax_pr.legend(loc="upper right", fontsize=8)

    ax_roc.set_title("Holdout Test ROC 曲線", fontsize=11.5)
    ax_roc.set_xlabel("False Positive Rate (1 - 特異度)")
    ax_roc.set_ylabel("True Positive Rate (靈敏度)")
    ax_roc.set_xlim(0, 1)
    ax_roc.set_ylim(0, 1.02)
    ax_roc.grid(alpha=0.3, linestyle="--")
    ax_roc.legend(loc="lower right", fontsize=8)

    plt.suptitle("NHANES 2017–2020 OSQ060 保留測試集模型比較 (n=706, 1,000× Stratified Bootstrap 95% CI)", fontsize=12)
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "pr_roc_curves.png", dpi=300, bbox_inches="tight")
    plt.close()

    # 2. Reliability Diagram (Calibration Curve)
    fig, (ax_cal, ax_hist) = plt.subplots(
        2, 1, figsize=(8.2, 6.8), gridspec_kw={"height_ratios": [3, 1]}, sharex=True
    )
    ax_cal.plot([0, 1], [0, 1], color="#64748b", linestyle="--", linewidth=1.2, label="完美校準線 (Perfectly Calibrated)")
    for color, m in zip(palette, model_results):
        prob_true, prob_pred = calibration_curve(y_test, m["y_prob"], n_bins=8, strategy="quantile")
        brier_ci = m["bootstrap_ci"]["brier"]
        ax_cal.plot(
            prob_pred,
            prob_true,
            marker="o",
            linewidth=1.9,
            color=color,
            label=f"{m['label']} (Brier={m['test_brier']:.4f}, CI {brier_ci['ci_low']:.4f}–{brier_ci['ci_high']:.4f})",
        )
        ax_hist.hist(m["y_prob"], bins=20, range=(0, 0.8), histtype="step", linewidth=1.5, color=color, label=m["label"])

    ax_cal.set_ylabel("實際陽性比例 (Fraction of Positives)")
    ax_cal.set_title("Holdout Test 機率校準圖 (Reliability Diagram, 8 Quantile Bins, n=706)", fontsize=11.5)
    ax_cal.grid(alpha=0.3, linestyle="--")
    ax_cal.legend(loc="upper left", fontsize=8.2)

    ax_hist.set_xlabel("模型預測告知史機率 p_history")
    ax_hist.set_ylabel("樣本數")
    ax_hist.grid(alpha=0.25, linestyle="--")
    plt.tight_layout()
    plt.savefig(OUTPUT_DIR / "calibration_curve.png", dpi=300, bbox_inches="tight")
    plt.close()


def _analyze_misclassifications(
    df_test: pd.DataFrame,
    y_test: np.ndarray,
    y_prob: np.ndarray,
    threshold: float,
) -> Dict[str, Any]:
    """產出 Holdout Test 混淆矩陣與誤分類（FN / FP）族群統計特徵摘要。"""
    y_pred = (y_prob >= threshold).astype(int)
    analysis_df = df_test.copy()
    analysis_df["y_true"] = y_test
    analysis_df["y_prob"] = y_prob
    analysis_df["y_pred"] = y_pred

    def _group_stats(sub: pd.DataFrame) -> Dict[str, Any]:
        if len(sub) == 0:
            return {"count": 0}
        return {
            "count": int(len(sub)),
            "mean_age": round(float(sub["age"].mean()), 1),
            "female_pct": round(float(sub["gender_female"].mean() * 100.0), 1),
            "mean_bmi": round(float(sub["bmi"].mean()), 1),
            "mean_femoral_neck_bmd": round(float(sub["femoral_neck_bmd"].mean()), 3),
            "mean_total_femur_bmd": round(float(sub["total_femur_bmd"].mean()), 3),
            "mean_p_history": round(float(sub["y_prob"].mean()), 3),
        }

    tp = analysis_df[(analysis_df["y_true"] == 1) & (analysis_df["y_pred"] == 1)]
    fn = analysis_df[(analysis_df["y_true"] == 1) & (analysis_df["y_pred"] == 0)]
    fp = analysis_df[(analysis_df["y_true"] == 0) & (analysis_df["y_pred"] == 1)]
    tn = analysis_df[(analysis_df["y_true"] == 0) & (analysis_df["y_pred"] == 0)]

    # 挑選最具代表性之 FN（高 BMD 或男性仍自述骨鬆）與 FP（高風險預測但自述未曾被告知）
    top_fn = fn.sort_values("y_prob", ascending=True).head(3)
    top_fp = fp.sort_values("y_prob", ascending=False).head(3)

    def _sample_rows(sub: pd.DataFrame) -> List[Dict[str, Any]]:
        rows = []
        for _, r in sub.iterrows():
            rows.append(
                {
                    "seqn": int(r["SEQN"]) if "SEQN" in r else None,
                    "age": int(round(r["age"])),
                    "gender": "Female" if int(round(r["gender_female"])) == 1 else "Male",
                    "bmi": round(float(r["bmi"]), 1),
                    "femoral_neck_bmd": round(float(r["femoral_neck_bmd"]), 3),
                    "total_femur_bmd": round(float(r["total_femur_bmd"]), 3),
                    "p_history": round(float(r["y_prob"]), 3),
                }
            )
        return rows

    return {
        "threshold": threshold,
        "confusion_matrix": {"TP": len(tp), "FN": len(fn), "FP": len(fp), "TN": len(tn)},
        "group_profiles": {
            "TP": _group_stats(tp),
            "FN": _group_stats(fn),
            "FP": _group_stats(fp),
            "TN": _group_stats(tn),
        },
        "representative_fn_cases": _sample_rows(top_fn),
        "representative_fp_cases": _sample_rows(top_fp),
    }


def _render_markdown_summary(report: Dict[str, Any]) -> str:
    lines = [
        "# 模組一：NHANES 2017–2020 OSQ060 模型評估、Bootstrap 95% CI 與誤分類分析摘要",
        "",
        f"- **目標變數**：`OSQ060`（自述曾被醫師告知骨鬆，與臨床 DXA 診斷嚴格分離）",
        f"- **樣本切分**：總樣本 {report['split']['total_samples']} 筆（訓練集 {report['split']['train_samples']}／保留測試集 {report['split']['test_samples']}，陽性 {report['split']['test_positives']} 筆，seed={report['split']['random_seed']}）",
        f"- **信賴區間方法**：保留測試集分層 Bootstrap **{report['n_bootstrap']} 次**（seed={report['split']['random_seed']}）",
        f"- **選定部署模型**：`{report['selected_model']}`（依 5-Fold CV PR-AUC 選定；SHAP 尺度：`{report['shap_scale']}`）",
        "",
        "## 一、Demographics-only 與 Full 特徵模型比較表（含 95% CI）",
        "",
        "| model | feature_set | validation_AP | test_AP (95% CI) | ROC-AUC (95% CI) | Recall | F1 | Brier |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for m in report["models"]:
        pr_ci = m["bootstrap_ci"]["pr_auc"]
        roc_ci = m["bootstrap_ci"]["roc_auc"]
        lines.append(
            f"| {m['model']} | {m['feature_set']} | {m['validation_ap']:.4f} | "
            f"{m['test_pr_auc']:.4f} ({pr_ci['ci_low']:.4f}–{pr_ci['ci_high']:.4f}) | "
            f"{m['test_roc_auc']:.4f} ({roc_ci['ci_low']:.4f}–{roc_ci['ci_high']:.4f}) | "
            f"{m['test_recall']:.4f} | {m['test_f1']:.4f} | {m['test_brier']:.4f} |"
        )

    lines.extend([
        "",
        "## 二、全域 SHAP 前五大特徵重要度（Holdout Test, n=706）",
        "",
        "| 排名 | 特徵欄位 | 中文名稱 | 平均絕對 SHAP 貢獻值 |",
        "| :---: | :--- | :--- | :---: |",
    ])
    for item in report["shap_feature_ranking"][:5]:
        lines.append(
            f"| {item['rank']} | `{item['feature']}` | {item['display_name']} | {item['mean_abs_shap']:.4f} |"
        )

    misc = report["misclassification_analysis"]
    cm = misc["confusion_matrix"]
    gp = misc["group_profiles"]
    lines.extend([
        "",
        f"## 三、誤分類案例分析摘要（選定模型閾值 = {misc['threshold']:.3f}）",
        "",
        f"- **混淆矩陣（n=706）**：TP = {cm['TP']}、FN = {cm['FN']}、FP = {cm['FP']}、TN = {cm['TN']}",
        "",
        "| 分群 | 人數 | 平均年齡 | 女性比例 | 平均 BMI | 平均股骨頸 BMD | 平均全髖部 BMD | 平均 p_history |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    for grp in ("TP", "FN", "FP", "TN"):
        g = gp[grp]
        lines.append(
            f"| {grp} | {g['count']} | {g['mean_age']} 歲 | {g['female_pct']}% | {g['mean_bmi']} | "
            f"{g['mean_femoral_neck_bmd']:.3f} | {g['mean_total_femur_bmd']:.3f} | {g['mean_p_history']:.3f} |"
        )

    lines.extend([
        "",
        "### 臨床與資料解讀重點",
        f"1. **偽陰性（FN, n={cm['FN']}）**：自述曾被醫師告知骨鬆，但平均股骨頸 BMD（{gp['FN']['mean_femoral_neck_bmd']:.3f} g/cm²）與全髖部 BMD（{gp['FN']['mean_total_femur_bmd']:.3f} g/cm²）高於真陽性組（TP：{gp['TP']['mean_femoral_neck_bmd']:.3f} / {gp['TP']['mean_total_femur_bmd']:.3f} g/cm²）。可能反映（a）僅腰椎低骨密但近端股骨尚未達標、（b）既往確診後接受骨鬆藥物治療使 BMD 回升，或（c）自述問卷回憶偏差。",
        f"2. **偽陽性（FP, n={cm['FP']}）**：模型給出較高告知史分數（平均 {gp['FP']['mean_p_history']:.3f}），特徵高度接近真陽性組（高齡、女性比例 {gp['FP']['female_pct']}%、低股骨頸 BMD {gp['FP']['mean_femoral_neck_bmd']:.3f} g/cm²），但受試者自述「未被醫師告知」。此族群正呼應臨床常見的**未診斷骨鬆照護缺口（Undiagnosed Care Gap）**，也再次說明模型 `p_history` 僅宜作為篩檢提醒，正式診斷仍須仰賴臨床 DXA。",
        "",
        "## 四、產出圖表清單",
        "- `output/shap_summary.png` — Holdout Test 全域 SHAP Beeswarm 摘要圖",
        "- `output/shap_feature_importance.png` — 全域平均 `|SHAP|` 特徵重要度排序圖",
        "- `output/pr_roc_curves.png` — Holdout Test PR-AUC 與 ROC-AUC 曲線（含 Bootstrap 95% CI）",
        "- `output/calibration_curve.png` — Holdout Test 機率校準圖（Reliability Diagram）",
    ])
    return "\n".join(lines) + "\n"


def run_module1_evaluation() -> Dict[str, Any]:
    _configure_matplotlib_fonts()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(COHORT_CSV_PATH, encoding="utf-8")
    X_all = df[ALL_MODEL_FEATURES].copy()
    y = df[TARGET_COLUMN].astype(int).to_numpy()

    idx_all = np.arange(len(df))
    train_idx, test_idx = train_test_split(
        idx_all, test_size=0.20, stratify=y, random_state=RANDOM_SEED
    )
    X_train, X_test = X_all.iloc[train_idx], X_all.iloc[test_idx]
    y_train, y_test = y[train_idx], y[test_idx]
    df_test = df.iloc[test_idx].reset_index(drop=True)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_SEED)
    model_results: List[Dict[str, Any]] = []

    # 1. Baseline: Demographics-only Logistic Regression
    demo_pipe = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(C=0.5, max_iter=1000, random_state=RANDOM_SEED)),
        ]
    )
    demo_oof = cross_val_predict(
        demo_pipe, X_train[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float), y_train, cv=cv, method="predict_proba"
    )[:, 1]
    demo_thresh = _find_optimal_f1_threshold(y_train, demo_oof)
    demo_pipe.fit(X_train[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float), y_train)
    demo_prob = demo_pipe.predict_proba(X_test[DEMOGRAPHIC_FEATURES].to_numpy(dtype=float))[:, 1]
    demo_pred = (demo_prob >= demo_thresh).astype(int)
    model_results.append(
        {
            "model": "Logistic_Regression",
            "feature_set": "Demographics-only (5)",
            "label": "LR (Demographics-only)",
            "validation_ap": round(float(average_precision_score(y_train, demo_oof)), 4),
            "test_pr_auc": round(float(average_precision_score(y_test, demo_prob)), 4),
            "test_roc_auc": round(float(roc_auc_score(y_test, demo_prob)), 4),
            "test_recall": round(float(recall_score(y_test, demo_pred, zero_division=0)), 4),
            "test_f1": round(float(f1_score(y_test, demo_pred, zero_division=0)), 4),
            "test_brier": round(float(brier_score_loss(y_test, demo_prob)), 4),
            "threshold": demo_thresh,
            "bootstrap_ci": stratified_bootstrap_ci(y_test, demo_prob, demo_thresh),
            "y_prob": demo_prob,
        }
    )

    # 2. Full-feature models (LR, RF, XGBoost)
    X_train_np = X_train.to_numpy(dtype=float)
    X_test_np = X_test.to_numpy(dtype=float)
    short_labels = {
        "Logistic_Regression": "LR (Full + DXA)",
        "Random_Forest": "RF (Full + DXA)",
        "XGBoost": "XGBoost (Full + DXA)",
    }

    for name, pipe in _build_candidate_pipelines().items():
        oof = cross_val_predict(pipe, X_train_np, y_train, cv=cv, method="predict_proba")[:, 1]
        thresh = _find_optimal_f1_threshold(y_train, oof)
        pipe.fit(X_train_np, y_train)
        prob = pipe.predict_proba(X_test_np)[:, 1]
        pred = (prob >= thresh).astype(int)
        model_results.append(
            {
                "model": name,
                "feature_set": f"Full + DXA + Ratios ({len(ALL_MODEL_FEATURES)})",
                "label": short_labels[name],
                "validation_ap": round(float(average_precision_score(y_train, oof)), 4),
                "test_pr_auc": round(float(average_precision_score(y_test, prob)), 4),
                "test_roc_auc": round(float(roc_auc_score(y_test, prob)), 4),
                "test_recall": round(float(recall_score(y_test, pred, zero_division=0)), 4),
                "test_f1": round(float(f1_score(y_test, pred, zero_division=0)), 4),
                "test_brier": round(float(brier_score_loss(y_test, prob)), 4),
                "threshold": thresh,
                "bootstrap_ci": stratified_bootstrap_ci(y_test, prob, thresh),
                "y_prob": prob,
            }
        )

    # 3. 繪製 PR / ROC 曲線與校準圖
    _plot_pr_roc_and_calibration(y_test, model_results)

    # 4. 載入已鎖定之最佳部署模型，產出全域 SHAP 摘要圖與誤分類分析
    artifact = joblib.load(BEST_MODEL_PATH)
    selected_name = artifact["model_name"]
    selected_thresh = float(artifact.get("optimal_threshold", 0.24))
    shap_vals, _, shap_scale = _compute_holdout_shap(artifact, X_test)
    shap_ranking = _plot_shap_figures(shap_vals, X_test, artifact["feature_columns"], selected_name)

    selected_prob = artifact["pipeline"].predict_proba(X_test_np)[:, 1]
    misclassification = _analyze_misclassifications(df_test, y_test, selected_prob, selected_thresh)

    # 移除無法序列化之 numpy array
    serializable_models = [{k: v for k, v in m.items() if k != "y_prob"} for m in model_results]
    report = {
        "split": {
            "total_samples": int(len(df)),
            "train_samples": int(len(X_train)),
            "test_samples": int(len(X_test)),
            "train_positives": int(y_train.sum()),
            "test_positives": int(y_test.sum()),
            "random_seed": RANDOM_SEED,
        },
        "n_bootstrap": N_BOOTSTRAP,
        "selected_model": selected_name,
        "shap_scale": shap_scale,
        "models": serializable_models,
        "shap_feature_ranking": shap_ranking,
        "misclassification_analysis": misclassification,
    }

    (OUTPUT_DIR / "module1_bootstrap_eval.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (OUTPUT_DIR / "module1_evaluation_summary.md").write_text(
        _render_markdown_summary(report), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    res = run_module1_evaluation()
    print("=== 模組一 Holdout Test 評估與 1,000 次分層 Bootstrap 95% CI 完成 ===")
    for m in res["models"]:
        ci = m["bootstrap_ci"]["pr_auc"]
        print(
            f"- {m['label']:24s} | CV AP={m['validation_ap']:.4f} | "
            f"Test AP={m['test_pr_auc']:.4f} (95% CI {ci['ci_low']:.4f}–{ci['ci_high']:.4f}) | "
            f"ROC={m['test_roc_auc']:.4f} | Brier={m['test_brier']:.4f}"
        )
    print("Top 3 SHAP features:", [f["feature"] for f in res["shap_feature_ranking"][:3]])
    print("Confusion matrix:", res["misclassification_analysis"]["confusion_matrix"])
