# 模組一：NHANES 2017–2020 OSQ060 模型評估、Bootstrap 95% CI 與誤分類分析摘要

- **目標變數**：`OSQ060`（自述曾被醫師告知骨鬆，與臨床 DXA 診斷嚴格分離）
- **樣本切分**：總樣本 3530 筆（訓練集 2824／保留測試集 706，陽性 76 筆，seed=42）
- **信賴區間方法**：保留測試集分層 Bootstrap **1000 次**（seed=42）
- **選定部署模型**：`Logistic_Regression`（依 5-Fold CV PR-AUC 選定；SHAP 尺度：`log-odds / margin (LinearExplainer)`）

## 一、Demographics-only 與 Full 特徵模型比較表（含 95% CI）

| model | feature_set | validation_AP | test_AP (95% CI) | ROC-AUC (95% CI) | Recall | F1 | Brier |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| Logistic_Regression | Demographics-only (5) | 0.3034 | 0.3164 (0.2443–0.4121) | 0.7803 (0.7180–0.8323) | 0.4211 | 0.3951 | 0.0845 |
| Logistic_Regression | Full + DXA + Ratios (17) | 0.3915 | 0.3310 (0.2577–0.4428) | 0.8020 (0.7494–0.8456) | 0.3553 | 0.3649 | 0.0838 |
| Random_Forest | Full + DXA + Ratios (17) | 0.3508 | 0.3134 (0.2411–0.4225) | 0.7723 (0.7100–0.8277) | 0.4342 | 0.3708 | 0.0853 |
| XGBoost | Full + DXA + Ratios (17) | 0.3438 | 0.3617 (0.2772–0.4714) | 0.7908 (0.7293–0.8431) | 0.4605 | 0.4242 | 0.0825 |

## 二、全域 SHAP 前五大特徵重要度（Holdout Test, n=706）

| 排名 | 特徵欄位 | 中文名稱 | 平均絕對 SHAP 貢獻值 |
| :---: | :--- | :--- | :---: |
| 1 | `gender_female` | 女性性別 (Female) | 0.4818 |
| 2 | `age` | 年齡 (Age) | 0.2715 |
| 3 | `intertrochanter_bmd` | 轉子間 BMD | 0.2681 |
| 4 | `bmi` | 身體質量指數 (BMI) | 0.2103 |
| 5 | `neck_bmc_area_ratio` | 股骨頸單位面積骨礦量 | 0.1937 |

## 三、誤分類案例分析摘要（選定模型閾值 = 0.240）

- **混淆矩陣（n=706）**：TP = 27、FN = 49、FP = 45、TN = 585

| 分群 | 人數 | 平均年齡 | 女性比例 | 平均 BMI | 平均股骨頸 BMD | 平均全髖部 BMD | 平均 p_history |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| TP | 27 | 73.3 歲 | 100.0% | 29.5 | 0.596 | 0.721 | 0.373 |
| FN | 49 | 65.5 歲 | 75.5% | 29.9 | 0.735 | 0.883 | 0.121 |
| FP | 45 | 72.1 歲 | 100.0% | 26.6 | 0.607 | 0.708 | 0.343 |
| TN | 585 | 62.8 歲 | 39.7% | 29.1 | 0.793 | 0.961 | 0.065 |

### 臨床與資料解讀重點
1. **偽陰性（FN, n=49）**：自述曾被醫師告知骨鬆，但平均股骨頸 BMD（0.735 g/cm²）與全髖部 BMD（0.883 g/cm²）高於真陽性組（TP：0.596 / 0.721 g/cm²）。可能反映（a）僅腰椎低骨密但近端股骨尚未達標、（b）既往確診後接受骨鬆藥物治療使 BMD 回升，或（c）自述問卷回憶偏差。
2. **偽陽性（FP, n=45）**：模型給出較高告知史分數（平均 0.343），特徵高度接近真陽性組（高齡、女性比例 100.0%、低股骨頸 BMD 0.607 g/cm²），但受試者自述「未被醫師告知」。此族群正呼應臨床常見的**未診斷骨鬆照護缺口（Undiagnosed Care Gap）**，也再次說明模型 `p_history` 僅宜作為篩檢提醒，正式診斷仍須仰賴臨床 DXA。

## 四、產出圖表清單
- `output/shap_summary.png` — Holdout Test 全域 SHAP Beeswarm 摘要圖
- `output/shap_feature_importance.png` — 全域平均 `|SHAP|` 特徵重要度排序圖
- `output/pr_roc_curves.png` — Holdout Test PR-AUC 與 ROC-AUC 曲線（含 Bootstrap 95% CI）
- `output/calibration_curve.png` — Holdout Test 機率校準圖（Reliability Diagram）
