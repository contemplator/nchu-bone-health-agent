# 【系統整合與測試驗收計畫】跨模組聯調與臨床示範

- **負責組員**：全體組員（組員 A、組員 B、組員 C）共同執行
- **核心目標**：確保三大獨立模組無縫對接，完成端到端（End-to-End）資料流串通，執行 4 組臨床典型合成案例的全面功能驗證，落實《作業要求.md》規範之科學驗證標準，並完成 VPS 部署與期末展示準備。
- **產出檔案**：
  - `tests/test_api.py`（FastAPI 端點與四大臨床情境整合測試）
  - `tests/test_module1_ml.py`（NHANES 3,530 筆樣本、模型產物、筆記本與 Bootstrap 95% CI 驗證）
  - `tests/test_module2_clinical.py`（WHO、圍術期、健保 5.6、曆月截斷、MRONJ、Gemini 串接與降級測試）
  - `tests/test_retrieval_governance.py`（版本化 RAG、來源 `sha256` 校驗與文件注入隔離測試）
  - `tests/test_benchmark_24.py` 與 `tests/benchmarks/synthetic_cases_24.json`（A01–D06 共 24 案例 × 三條件 × 3 次重複對照實驗）
  - `docs/DEMO_SCRIPT.md`（臨床展示操作演練手冊與口試 Q&A 對照）

---

## 一、整合開發時程里程碑 (Milestones)

```mermaid
gantt
    title OsteoGuard AI Agent 實作與整合里程碑
    dateFormat  YYYY-MM-DD
    section 里程碑一：契約與 Mock
    資料契約與 Pydantic 定義       :done,    m1_1, 2026-11-08, 1d
    前端 FastAPI 骨架與 Mock 聯調 :done,    m1_2, 2026-11-09, 2d
    section 里程碑二：模組獨立開發
    組員 A：數據清洗與 ML/SHAP 訓練 :done,    m2_1, 2026-11-10, 4d
    組員 B：臨床規則引擎與 LLM Agent :done,    m2_2, 2026-11-10, 4d
    組員 C：Tailwind UI 與儀表板刻劃 :done,    m2_3, 2026-11-10, 4d
    section 里程碑三：端到端聯調
    真實模型與規則引擎串聯接入     :done,    m3_1, 2026-11-14, 2d
    4 組典型案例與 24 合成案例驗收 :done,    m3_2, 2026-11-15, 2d
    section 里程碑四：部署與展示
    VPS 部署與 Gemini API 線上啟用 :done,    m4_1, 2026-12-07, 7d
    Demo 演練手冊與合併 main 收斂  :done,    m4_2, 2026-12-15, 1d
```

---

## 二、四大臨床案例整合驗證矩陣 (Verification Matrix)

在系統整合聯調階段，針對 4 組內建案例逐一驗收各面板的輸出正確性：

| 驗證項目 | 案例一：嚴重骨鬆脊椎融合 | 案例二：促骨生成屆期換藥 | 案例三：拔牙恐慌停藥逾期 | 案例四：未骨折高危初級預防 |
| :--- | :--- | :--- | :--- | :--- |
| **病患背景** | 72 歲女、脊椎融合術、L2 骨折 | 68 歲男、Evenity 滿 11 個月 | 65 歲女、Prolia 逾期 35 天、欲拔牙 | 58 歲女、RA、長期類固醇 |
| **最低 T-Score** | $T = -3.4$（股骨頸） | $T = -3.1$（全髖部） | $T = -2.8$（股骨頸） | $T = -2.6$（股骨頸） |
| **ML/SHAP 預測** | 高風險機率（推升主因：BMD 與年齡） | 高風險機率 | 中高風險機率 | 中度風險機率 |
| **手術螺釘預警** | **🔴 觸發高危鬆脫警報**（提示骨水泥螺釘） | ⚪ 不觸發（無脊椎手術） | ⚪ 不觸發 | ⚪ 不觸發 |
| **健保 5.6 節審核** | 符合 5.6.2 二線促骨生成劑 | 審查通過第二線（提醒已屆期滿） | 符合第一線給付 | **符合 5.6.1 條款 C 初級預防** |
| **換藥甘特圖** | 建議術前 1–3 月先打促骨生成劑 | **甘特圖標記 Evenity 僅剩 1 個月**（強制接續 Prolia） | **🔴 觸發 Prolia 逾期斷藥反彈性骨折警報** | 標記第一線常規時程 |
| **安全護欄** | 脊椎高衝擊運動嚴格禁止 | 常規運動與營養補給 | **啟動牙科 MRONJ 拔牙安全指引** | 避免高衝擊活動 |
| **SOAP 病歷草稿** | 自動草擬加簽骨水泥與促骨理由 | 自動草擬 Evenity 屆期換藥病歷 | 自動草擬牙科照會單與用藥處方 | 自動草擬共病初級預防申報理由 |

---

## 三、整合與驗收檢查清單 (Checklist)

> **最終驗收狀態（2026-12-15）**：全套自動化測試 `./venv/bin/python -m pytest -v` **50 passed**；線上服務 `https://osteoguard.hung.services/` 已啟用真實 Gemini (`gemini-3.5-flash-lite`) 並通過端到端驗證。

### 階段 1：介面與資料契約確認 (Milestone 1)
- [x] 1.1 全體確認 `src/schemas.py` 中的 `PatientCaseRequest`、`CDSSResponse`、`TraceInfo` 與 `CopilotChatResponse` 規格
- [x] 1.2 組員 C 於 `app.py` 建立 FastAPI 骨架與 `static/js/presets.js`，確保前端可呈現完整互動儀表板
- [x] 1.3 建立共用 Git 分支與 CI/CD 規範（`feat/web-dashboard` → `main` 自動測試與 VPS 部署）

### 階段 2：跨模組對接與治理驗收 (Milestone 2 & 3)
- [x] 2.1 模組一交付 `src/data_processor.py`、`src/ml_models.py`、`src/explainability.py`，並補齊 EDA／訓練筆記本、全域 SHAP、校準圖與 1,000 次分層 Bootstrap 95% CI（#7）
- [x] 2.2 模組二交付 `src/who_rules.py`、`src/nhi_engine.py`、`src/surgical_advisor.py`、`src/sequential_therapy.py`、`src/patient_safety.py`、`src/retrieval.py`（版本化 RAG 與 `sha256` 校驗，#9）與 `src/agent.py`
- [x] 2.3 執行全自動端到端與基準測試：`./venv/bin/python -m pytest -v` — **50 passed**（含 24 個合成案例 A01–D06 × 3 次重複共 72 次執行 100% 通過，#8）

### 階段 3：四大情境臨床驗收測試
- [x] 3.1 驗收案例一：驗證脊椎融合術高危螺釘鬆脫警報、骨水泥建議與健保 5.6.2 審查正確顯示
- [x] 3.2 驗收案例二：驗證 Evenity 滿 11 個月之換藥甘特圖與強制切換抗吸收劑提示正確顯示
- [x] 3.3 驗收案例三：驗證 Prolia 逾期反彈性脊椎骨折紅色警報與牙科 MRONJ 溝通卡正確顯示
- [x] 3.4 驗收案例四：驗證未骨折合併類風濕關節炎（RA）與長期類固醇通過健保 5.6.1 條款 C 初級預防審核

### 階段 4：VPS 雲端部署、真實 LLM 串接與展示演練
- [x] 4.1 於 2GB Ubuntu VPS 完成輕量相依部署（`requirements-prod.txt`）與 GitHub Actions 自動化 CI/CD
- [x] 4.2 啟動 Uvicorn + PM2（`ecosystem.config.js`，Port `12000`）與 Nginx HTTPS 反向代理（`https://osteoguard.hung.services/`）
- [x] 4.3 串接真實 Gemini API（`gemini-3.5-flash-lite` 原生 JSON 模式與異常自動降級，#6），並補齊左側可收合進階股骨 DXA 數值輸入（#4）與桌面版三欄非阻塞 Copilot Dock（#12）
- [x] 4.4 建立期末展示操作手冊與口試 Q&A 對照（`docs/DEMO_SCRIPT.md`，#11），並透過 PR 將 `feat/web-dashboard` 合併回 `main`

