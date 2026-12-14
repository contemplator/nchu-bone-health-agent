# NHANES 2017–March 2020 Pre-pandemic 官方資料字典（骨密度與骨鬆問卷）

> 版本：`NHANES-2017-2020-P`｜生效日期：`2021-05-01`｜頁碼：`CDC/NCHS Codebook P_DXXFEM & P_OSQ`

## P_DXXFEM 股骨 DXA 掃描品質碼定義 [P_DXXFEM]

- `SEQN`：受試者唯一識別碼，用於一對一串聯人口學（P_DEMO）、體測（P_BMX）、股骨 DXA（P_DXXFEM）與骨鬆問卷（P_OSQ）。
- `DXAFMRST`：股骨掃描狀態碼；僅 `DXAFMRST = 1`（有效完整掃描）可納入研究模型訓練與分析。
- `DXXFMBCC`：股骨掃描品質備註碼；僅 `DXXFMBCC = 0`（無品質異常）視為有效掃描。若存在掃描偽影、假體或無效狀態碼，系統應標記資料品質不足，不得直接輸出研究分數。
- 股骨特徵欄位含全髖部（`DXXOFBMD` / `DXXOFBMC` / `DXXOFA`）、股骨頸（`DXXNKBMD` / `DXXNKBMC` / `DXXNKA`）、大轉子（`DXXTRBMD`）與轉子間（`DXXINBMD`）。

## P_OSQ 標籤定義與任務分離邊界 [P_OSQ]

- `OSQ060`：「醫師是否曾告知受試者患有骨質疏鬆症或脆骨症（Ever told had osteoporosis/brittle bones）」，有效回覆為 `1`（是）或 `2`（否）；`7`（拒絕）、`9`（不知道）與缺失值應排除。
- 嚴格任務分離邊界：以 NHANES `OSQ060` 訓練之機器學習模型輸出為「自述骨鬆告知史機率（p_history）」，僅供風險篩檢與 SHAP 特徵歸因參考；絕不可等同於臨床 WHO/ISCD DXA 骨密度診斷、未來骨折機率或脊椎螺釘鬆脫機率。
