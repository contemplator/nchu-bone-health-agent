# 生成期中專案提案 README

| 項目 | 內容 |
| :--- | :--- |
| **Conversation ID** | `5adcfc5e-ea39-4dab-a267-e879a1b99938` |
| **來源環境** | Antigravity |
| **時間區間** | `2026-10-28T15:21:43Z` ~ `2026-10-28T15:27:35Z` |
| **總步驟數** | 13 步 |
| **使用者提問次數** | 1 次 |

## 修改／產出檔案

- `DESIGN.md`
- `PROPOSAL.md`
- `README.md`

## 完整對話紀錄

### 👤 User #1 (2026-10-28T15:21:43Z)

請你根據 @[readme1.md] 依照 @[作業要求.md] 幫我產生期中 A. Proposal 階段 要繳交的東西，如 PROPOSAL.md 和 DESIGN.md，PPT 先不用。
但想要你幫我產生 Git Repo 要的 README.md。

我希望可以不要偏離 @[readme1.md] 的核心和設計，先產生初版，後續跟其他組員討論後再調整內容。也可以參考 七、Proposal 評分 的章節

如果有不足的部分，幫我在 README.md 獨立章節提出。

<details><summary>期間執行工具操作（4 項）</summary>

- `run_command` (List workspace files)
- `write_file` → `PROPOSAL.md`
- `write_file` → `DESIGN.md`
- `write_file` → `README.md`

</details>

### 🤖 Assistant (2026-10-28T15:27:35Z)

已根據您的 [readme1.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/readme1.md) 核心設計與 [作業要求.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/%E4%BD%9C%E6%A5%AD%E8%A6%81%E6%B1%82.md) 的評分規範，在不偏離原定主題（**OsteoGuard AI Agent**、NHANES 2017–2020 DXA 資料集、LR/RF/XGBoost 模型、SHAP、WHO/運動/營養知識庫與六層架構）的前提下，為您產生了期中 Proposal 階段所需的完整檔案初版：

---

### 📂 已產生的檔案清單與重點對應

1. **[PROPOSAL.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md)**（期中提案主文件，完全對齊評分標準 95% 技術與研究內容）
   - **[1. Abstract 摘要](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md#L7-L37)**：嚴格遵循 **A–F 六段式結構**（Attention Getter $\rightarrow$ But $\rightarrow$ Cure $\rightarrow$ Development $\rightarrow$ Experiments $\rightarrow$ Expected Outcomes），並明確標註為預期成果（不虛構實驗數據）。
   - **[2. Introduction 緒論](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md#L41-L78)**：以 **A–F 結構** 回答 *Why is this project worth doing?*，結合高齡化髖部骨折統計、NHANES 數據背景，並對比「單純 ML 模型」與「單純 LLM Chatbot」的不足，突顯本系統 **Neuro-Symbolic / Hybrid AI Agent** 的創新性。
   - **[3. Related Work 相關研究](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md#L82-L120)**：依規範配置 **1/2 AI Technology（Tabular ML + SHAP + Medical Agent）+ 1/2 Domain Know-how（DXA 解剖生物力學 + WHO 標準 + 運動營養處方）**，包含完整的 **Article Summary Table** 與 `Existing Research → Limitations → Research Gap → Our Project` 推導。
   - **[4. Deep Research：三大核心問題](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md#L124-L246)**（佔分 20%）：
     - **Q1 五個核心思維模式**：涵蓋「密度 × 幾何結構（BMD/BMC/Area）」、「木桶短板效應（股骨頸特異性）」、「鈣 + 維生素 D + 負重協同作用」、「運動處方風險分級安全邊界」與「XAI 驅動醫囑順從性」，每項皆說明意義、證據與如何影響系統設計。
     - **Q2 三個最激烈的專業爭論**：依 `觀點 A ↔ 觀點 B → Evidence → Consensus → Unresolved Problems` 結構，探討「單一 BMD vs. 多維度複合模型」、「白盒統計 vs. 複雜樹模型 + SHAP」、「Rule-based 專家系統 vs. 自主 LLM Agent」。
     - **Q3 十個深度理解問題**：涵蓋 *Why, What-if, Trade-off, Failure Case, Comparison, Evidence, Design Decision, Real-world Scenario* 八個推理層次，並附上深度理解解析供組員準備老師口頭提問。
   - **[5. Proposed Scheme / System Design](file:///Users/leolin/NCHU/nchu-bone-health-agent/PROPOSAL.md#L250-L398)**（佔分 35%）：
     - **System Architecture**：完整保留 [readme1.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/readme1.md) 的六大 Subgraph，加上作業要求的 **①–⑧ 編號**與正文逐項說明。
     - **Flowchart**：在原有的九步驟流程上，加入作業要求的 **資料驗證異常迴圈（Exception）**、**低/中/高風險條件分支（Decision）** 與 **使用者追問迴圈（Human Interaction Loop）**。
     - **Pseudocode**：提供 **31 行附行號** 之演算法 `Algorithm 1: OsteoGuard Domain AI Agent`。

2. **[DESIGN.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/DESIGN.md)**（系統設計規格書，對齊 Final Handover 標準）
   - 依照規範要求的脈絡：`Problem → Requirements → Architecture → Components → Data → AI/Analytics → Domain Knowledge → Algorithm → Implementation Mapping → How to Run → Evaluation & Limitations` 完整撰寫。
   - 定義了 NHANES `P_DXXFEM` 各解剖部位特徵欄位對照表、未來程式碼目錄結構（`src/data_processor.py`, `src/ml_models.py`, `src/explainability.py`, `src/agent.py`, `app.py`）以及環境執行指令。

3. **[README.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/README.md)**（GitHub Repository 首頁）
   - 完整保留 [readme1.md](file:///Users/leolin/NCHU/nchu-bone-health-agent/readme1.md) 的專案介紹、架構圖、流程圖與技術清單，並加上導覽連結與安裝指令。
   - 特別在文末獨立章節 **[🔍 初版檢視：目前設計不足之處與待組員討論事項](file:///Users/leolin/NCHU/nchu-bone-health-agent/README.md#L211-L266)** 提出 **7 點關鍵建議**（例如：機器學習目標變數 $Y$ 的定義與避免 Data Leakage、知識庫實作形式、3 個標準 Case Study 人物設定等），方便您直接拿去跟組員開會討論調整。
