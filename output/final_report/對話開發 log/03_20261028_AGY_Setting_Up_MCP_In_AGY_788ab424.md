# Setting Up MCP In AGY

| 項目 | 內容 |
| :--- | :--- |
| **Conversation ID** | `788ab424-3aec-42e1-a5fb-651fbd758be2` |
| **來源環境** | Antigravity |
| **時間區間** | `2026-10-28T13:27:36Z` ~ `2026-10-28T13:45:18Z` |
| **總步驟數** | 62 步 |
| **使用者提問次數** | 6 次 |

## 完整對話紀錄

### 👤 User #1 (2026-10-28T13:27:36Z)

現在怎麼在 AGY 設定或取得 MCP (Plugin)

<details><summary>期間執行工具操作（1 項）</summary>

- `search_web`

</details>

### 🤖 Assistant (2026-10-28T13:31:33Z)

在 **Google Antigravity (AGY)** 中，**MCP (Model Context Protocol)** 可以單獨設定，也可以打包在 **Plugin（外掛套件）** 中一起安裝與管理（一個 Plugin 可同時包含 MCP servers、Skills、Subagents、Rules 與 Hooks）。

以下是目前在 AGY 取得與設定 MCP / Plugin 的四種主要方式：

---

### 1. 從內建市集 (Agent Marketplace) 取得官方或現成 Plugin
這是最快取得整合工具（例如 Google Workspace、Firebase、Chrome DevTools、資料庫連線等）的方式：
- **透過介面 (UI)**：
  1. 在左側邊欄點擊 **Skills & Customizations**（或從 Settings 進入）。
  2. 切換到 **Marketplace / Discover** 分頁。
  3. 搜尋並點擊需要的 Plugin 即可安裝、登入授權（OAuth），並隨時動態切換啟用/停用（無需重啟即可開關）。
- **直接請 Agent 幫你找**：
  - 你可以在對話中直接跟我說你想串接什麼服務（例如：「幫我找 Google Sheets 或 GitHub 的外掛」），或是輸入 `/plugin` 指令，我可以直接幫你搜尋 Agent Marketplace 並提供安裝卡片給你一鍵新增。

---

### 2. 設定獨立的 MCP Server (`mcp_config.json`)
如果你有自己開發的 MCP Server，或是開源社群的標準 `stdio` / `SSE` / `HTTP` MCP Server（如你目前環境中已載入的 `notion` 與 `postgres`）：
- **透過 UI 新增**：
  - 前往 **Skills & Customizations** ➔ **MCP Servers**，點擊 **Add MCP** 填入指令或連線資訊。
- **透過設定檔 (`mcp_config.json`)**：
  - 全域設定位於 `~/.gemini/antigravity/mcp_config.json`（或 `~/.gemini/config/mcp_config.json`），格式與標準 MCP 設定相同：
    ```json
    {
      "mcpServers": {
        "my-server": {
          "command": "npx",
          "args": ["-y", "@modelcontextprotocol/server-postgres", "postgresql://localhost/mydb"],
          "env": {}
        }
      }
    }
    ```
  - 設定完成後，你可以在對話框輸入 `@` 來直接選取並呼叫特定的 MCP Server 或 Tool。

---

### 3. 自訂並打包成個人或專案 Plugin
如果你想把 MCP Server 連同專屬的提示詞規則 (`rules`) 與技能 (`skills`) 打包成一個可一鍵開關的模組，可以建立自訂 Plugin：
- **存放路徑**：
  - **全域 Plugin**：`~/.gemini/config/plugins/<plugin-name>/`
  - **專案專屬 (Workspace-Scoped)**：`<project-root>/.agents/plugins/<plugin-name>/`
- **目錄結構**：
  ```text
  ~/.gemini/config/plugins/my-plugin/
  ├── plugin.json         # 必要：定義 name, description, displayName 等
  ├── mcp_config.json     # 選用：隨此 Plugin 一起啟用/停用的 MCP Server
  ├── skills/<skill>/SKILL.md
  ├── agents/<agent>.md
  └── rules/AGENTS.md
  ```
  > **小提示**：你可以直接在對話中使用 `/plugin` 指令，並告訴我「幫我把某個 MCP 和 Skill 打包成一個 Plugin」，我可以自動幫你建立結構並註冊。新建 Plugin 資料夾後需**重啟 AGY** 才會載入。

---

### 4. 在 Antigravity CLI (`agy`) 中管理
如果你在終端機使用 `agy` CLI：
- 啟動 `agy` 後輸入 `/plugin`，即可開啟互動式選單來檢視已安裝的項目（Installed）或探索新套件（Discover）。

---

**你想找特定服務的現成 Plugin，還是要新增某個自訂的 MCP Server 呢？** 告訴我名稱或需求，我可以直接幫你搜尋市集或設定好！

### 👤 User #2 (2026-10-28T13:33:55Z)

我找不到內建市集
Settings 內也沒有

<details><summary>期間執行工具操作（2 項）</summary>

- `search_web`
- `run_command` (Check antigravity config directory)

</details>

### 🤖 Assistant (2026-10-28T13:34:50Z)

從你的截圖來看，你目前開的是 **Antigravity IDE**，而第二張圖左半邊停留在 **Antigravity Settings** 畫面。在這個介面下，MCP 與 Plugin 的入口不在 Settings 裡，而是在以下三個地方：

---

### 1. 聊天面板右上角的「`⋮`（三個直點）」選單（最快找 MCP）
看你截圖右半邊 **Antigravity 聊天面板的最上方標題列**：
- 標題列最右邊有三個圖示：**`+`**、**`⋮`（三個直點）**、**`◨`**。
- 點擊中間的 **`⋮`（三個直點）**，下拉選單中就會有 **MCP Servers**（以及 Customizations / Plugins）。
- 點進去後可以查看目前已連線的 MCP Server，或點擊 **Manage MCP Servers ➔ View raw config** 直接打開 `mcp_config.json` 編輯。

---

### 2. 從 Settings「返回 `←`」或展開 Agent 左側欄 `◧`
- **方法 A（在你的第二張截圖中）**：看左半邊 `Antigravity Settings` 分頁標籤的右方，有一排小圖示 **`◧  ←  →  ⋯`**，點擊 **`←`（返回箭頭）** 離開 Settings 畫面，或點擊聊天室左上角 `Antigravity` 字樣旁邊的 **`◧`（側邊欄按鈕，放大鏡 `🔍` 左邊那顆）**，就能切回包含對話列表與自訂項目的側邊欄。
- **方法 B（Command Palette）**：按下 <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>P</kbd> 開啟命令面板，輸入 `Antigravity: MCP` 或 `Customizations` 也能直接跳轉。

---

### 3. 直接在聊天室裡用「互動卡片」安裝（免找選單！）
其實在 AGY 裡，你完全不需要自己去翻選單找市集——只要直接在對話框告訴我你想用什麼服務（或是輸入 `/plugin`），我就會直接把 **Plugin 安裝卡片** 顯示在對話中讓你一鍵點擊新增！

舉例來說，以下是幾個官方熱門的 Plugin 卡片，你可以直接點擊卡片上的按鈕新增或查看詳情：

- **Google Docs**：讓 Agent 直接讀取、草擬與編輯你的 Google 文件。
<plugin-card catalog-id="antigravity-plugins-official/plugin/gdocs"></plugin-card>

- **Google Drive**：搜尋、上傳、下載與管理雲端硬碟檔案。
<plugin-card catalog-id="antigravity-plugins-official/plugin/gdrive"></plugin-card>

- **Google Calendar**：查詢行程空檔、建立會議與管理日曆活動。
<plugin-card catalog-id="antigravity-plugins-official/plugin/gcalendar"></plugin-card>

---

你想找哪一個工具或服務的 MCP / Plugin（例如 GitHub、Figma、Slack、Firebase、Sheets 或自訂資料庫）？直接告訴我名字，我馬上幫你把安裝卡片叫出來！

### 👤 User #3 (2026-10-28T13:35:12Z)

/antigravity-guide

### 🤖 Assistant (2026-10-28T13:35:21Z)

這裡為你整理 **Google Antigravity (AGY)** 的完整操作指南與架構導覽：

---

### 1. 四大核心介面 (Surfaces)
看你剛才截圖下方的 macOS Dock，其實你電腦上同時安裝了 **Antigravity IDE** 與 **Antigravity 2.0** 兩個環境（它們底層共用同一套設定與 Agent 能力）：

| 介面 | 說明與特色 | 核心操作 |
| :--- | :--- | :--- |
| **Antigravity IDE** | 基於 VS Code 的 AI-First 整合開發環境（你剛才截圖的視窗） | • **Tab 自動補全**：按 <kbd>Tab</kbd> 接受建議或跳轉下一個修改點（Tab to Jump / Import）<br>• **Inline Edit**：選取程式碼按 <kbd>⌘</kbd>+<kbd>I</kbd> 局部重構或生成註解<br>• **Sidebar Chat & Agent**：右側面板進行多步驟協作 |
| **Antigravity 2.0** | 獨立的桌面應用程式（適合同時監控多個專案與背景 Agent） | • **左側欄**：切換 Projects、Scheduled Tasks（排程任務）、Skills & Customizations、Settings<br>• **Auxiliary Pane（輔助側邊欄）**：查看 Subagents、背景任務、Artifacts、檔案變更與終端機 |
| **Antigravity CLI (`agy`)** | 輕量級終端機互動介面 | • 終端機輸入 `agy` 啟動，輸入 `/help` 查看指令<br>• 設定檔位於 `~/.gemini/antigravity-cli/settings.json` |
| **Python SDK** | 在 Python 腳本或自動化流程中以程式碼呼叫與編排 Agent | • 安裝：`pip install google-antigravity`<br>• 支援 `async with Agent(config) as agent:` 串流回應、思考過程 (`thoughts`) 與工具呼叫 (`tool_calls`) |

---

### 2. 聊天面板常用快捷功能
在對話輸入框中，你可以隨時使用：
- **`@` 提及 (Mentions)**：輸入 `@` 可附加檔案、資料夾、歷史對話、終端機輸出、Rules，或直接指定某個 **MCP Server / Tool**。
- **`/` 斜線指令 (Slash Commands)**：
  - `/plan`：在寫扣前先請 Agent 產生逐步實作計畫供你審核。
  - `/grill-me`：透過互動式問答釐清架構與設計細節。
  - `/boost` / `/teamwork`：針對複雜任務啟動深度思考或多子代理（Subagents）協作。
  - `/goal`：適合長時間執行（例如過夜）的任務，直到達成目標才停止。
  - `/schedule` / `/automation`：設定定時或週期性（Cron）背景任務。
  - `/browser`：啟動內建瀏覽器 Subagent 進行網頁操作與測試。
  - `/plugin`：管理、搜尋、安裝或建立外掛套件。
  - `/learn`：將你在對話中教導 Agent 的偏好或流程永久記錄成經驗。
  - `/compact`：壓縮長對話以釋放 Context 空間。

---

### 3. 自訂與擴充系統 (Customizations)
AGY 支援「**全域 (`~/.gemini/config/`)**」與「**專案層級 (`<project-root>/.agents/`)**」的客製化擴充：
1. **Plugins（外掛套件）**：將多個功能打包成單一模組（可一鍵啟用/停用），路徑為 `~/.gemini/config/plugins/<name>/`。
2. **MCP Servers**：串接外部工具、API 或資料庫（設定檔為 `~/.gemini/antigravity/mcp_config.json`）。
3. **Skills (`SKILL.md`)**：特定領域的工作流程、腳本與參考指南，Agent 會在需要時自動讀取，也可用 `/<skill-name>` 直接觸發。
4. **Rules (`AGENTS.md`)**：常駐的專案開發規範與提示詞準則。
5. **Hooks (`hooks.json`)**：在特定生命週期事件自動觸發的腳本。
6. **Sidecars**：在右側輔助面板渲染互動式 Web UI 的擴充面板。

---

### 4. 官方文件快速連結 (Sitemap)
- **文件首頁**：https://antigravity.google/docs
- **MCP 設定指南**：https://antigravity.google/docs/mcp
- **Plugins 開發與管理**：https://antigravity.google/docs/plugins
- **Skills 指南**：https://antigravity.google/docs/skills
- **Rules & Workflows**：https://antigravity.google/docs/rules-workflows
- **CLI 完整參考**：https://antigravity.google/docs/cli/reference

你想深入了解哪一個部分（例如設定某個 MCP、寫自己的 Skill，或是試用 Antigravity 2.0 介面）？隨時告訴我！

### 👤 User #4 (2026-10-28T13:38:15Z)

/plugin notion 有什麼工具

### 🤖 Assistant (2026-10-28T13:38:41Z)

你目前的環境中**已經成功載入並啟用了 `notion` MCP Server**，總共提供 **24 個工具（Tools）**，涵蓋頁面讀寫、Markdown 轉換、區塊操作、資料庫（Data Source / Database）查詢、搜尋與留言功能。

以下是依功能分類的完整工具清單：

---

### 1. 頁面操作與 Markdown 直接讀寫 (Pages & Markdown)
這是最常用的功能，支援直接以 Markdown 格式讀取或更新整份 Notion 頁面，不必逐一拆解 Block：
- `API-retrieve-page-markdown`：將整個 Notion 頁面（含會議紀錄逐字稿選項）直接轉成 **Markdown** 讀取。
- `API-update-page-markdown`：直接用 **Markdown** 內容更新 Notion 頁面。
- `API-retrieve-a-page`：取得頁面的中繼資料與屬性（Properties）。
- `API-retrieve-a-page-property`：取得頁面特定屬性的詳細值（如 Relation、Rollup 等）。
- `API-post-page`：在指定頁面或資料庫下建立新頁面。
- `API-patch-page`：更新頁面屬性（Properties）、圖示（Icon）、封面（Cover）或封存狀態。
- `API-move-page`：將頁面搬移到另一個父頁面、資料庫或工作區（Workspace）。

---

### 2. 資料庫與資料來源 (Databases & Data Sources)
用於查詢、篩選、排序與管理 Notion Database：
- `API-query-data-source`：查詢資料庫內容（支援 `filter` 條件篩選、`sorts` 排序與分頁）。
- `API-retrieve-a-database` / `API-retrieve-a-data-source`：取得資料庫結構（Schema / 欄位定義）。
- `API-create-a-data-source`：建立新的資料來源 / 資料庫。
- `API-update-a-data-source`：修改資料庫標題、描述或欄位結構（Properties）。
- `API-list-data-source-templates`：列出資料庫可用的範本（Templates）。

---

### 3. 區塊精細操作 (Blocks)
當需要針對頁面內的特定段落、清單或子區塊做精細修改時使用：
- `API-get-block-children`：取得某個頁面或區塊底下的所有子區塊（Children Blocks）。
- `API-patch-block-children`：在頁面或區塊底下新增（Append）子區塊內容。
- `API-retrieve-a-block`：讀取單一區塊的資訊。
- `API-update-a-block`：更新單一區塊的內容或狀態（例如勾選 To-do）。
- `API-delete-a-block`：刪除（封存）指定區塊。

---

### 4. 全域搜尋、留言與使用者資訊 (Search, Comments & Users)
- `API-post-search`：依關鍵字搜尋已授權給此 Integration 的所有 Notion 頁面與資料庫。
- `API-retrieve-a-comment` / `API-create-a-comment`：讀取或新增頁面／區塊的留言（Comments）。
- `API-get-self`：查看目前連線的 Notion Bot / Integration 本身的帳號資訊。
- `API-get-users` / `API-get-user`：列出工作區成員或查詢特定使用者資訊。

---

### 💡 如何直接使用？
你不需要手動記住這些 API 名稱，只要直接在對話框告訴我：
- *「幫我搜尋 Notion 裡關於『骨質疏鬆』或『NCHU』的筆記」*
- *「幫我把專案進度整理成 Markdown 寫進 Notion 的某個頁面」*
- *「查一下我 Notion 某個 Database 裡未完成的任務」*

或是輸入 `@notion` 來直接指定工具。要不要現在讓我幫你執行 `API-post-search` 看看目前連線的 Notion 工作區有哪些頁面？

### 👤 User #5 (2026-10-28T13:39:46Z)

1. 聊天面板右上角的「⋮（三個直點）」選單（最快找 MCP） 如截圖，並沒有 MCP Servers ，以前是有的，但更新後就沒有了。

<details><summary>期間執行工具操作（5 項）</summary>

- `search_web`
- `run_command` (List builtin skills and directories)
- `run_command` (List agy-customizations directory)
- `run_command` (List agy-customizations docs directory)
- `run_command` (Check language server healthz endpoint)

</details>

### 🤖 Assistant (2026-10-28T13:40:51Z)

你說得沒錯！看到你的截圖就完全清楚了——**改版後，Antigravity IDE 右上角的 `⋮` 選單被改成了「單一對話分頁管理」**（只剩 `Rename`、`Pin`、`Archive`、`Split`、`Copy`、`Settings`），原本放在裡面的 `MCP Servers -> View raw config` 捷徑在新版介面中被移除了。

現在在新版 **Antigravity IDE** 中，取得與設定 MCP / Plugin 改由以下幾種方式操作：

---

### 1. 直接在 IDE 打開 `mcp_config.json`（替代以前的 `View raw config`）
以前點 `⋮ -> MCP Servers -> View raw config` 其實就是去打開底層的設定檔。現在你可以**直接點擊下方連結**，就會在你的 Antigravity IDE 左側編輯器分頁中直接打開它：
- 👉 **[~/.gemini/antigravity/mcp_config.json](file:///Users/leolin/.gemini/antigravity/mcp_config.json)**
- 👉 **[~/.gemini/config/mcp_config.json](file:///Users/leolin/.gemini/config/mcp_config.json)**（新版共用設定路徑）

*(或是按 <kbd>⌘</kbd> + <kbd>P</kbd> / 終端機執行 `code ~/.gemini/antigravity/mcp_config.json` 也能直接開啟編輯)*

---

### 2. 在聊天室確認已載入的 MCP 工具：輸入 `@`
想看目前有哪些 MCP Server 正在運作（例如你的 `notion`、`postgres`），現在不用進選單：
- 直接在右下角對話框（`Ask anything, @ to mention, / for actions`）輸入 **`@`**。
- 彈出的選單中就會列出目前所有已連線的 **MCP Servers 與 Tools**。

---

### 3. 設定 MCP 工具的執行權限（在你截圖正中間）
看你截圖中間的 **Antigravity Settings ➔ General**：
- 在 **Global Permissions** 區塊下的第二項 **Tool Permissions**（說明寫著 *"Modify permissions for file, terminal, and MCP tools."*），點擊右邊的 **[Open]** 按鈕，即可針對各個 MCP 工具設定允許或詢問權限。

---

### 4. 展開聊天室自己的左側欄（`◧` 圖示）或使用獨立版 App
1. **展開 Agent 左側欄**：看你截圖右半邊最上方標題列，在 **`Antigravity`** 字樣的右邊、放大鏡 **`🔍`** 的左邊，有一顆 **`◧`（側邊欄開關）** 按鈕，點開它可以切換不同的對話與專案面板。
2. **完整的圖形化市集 (Customizations / Marketplace)**：目前完整的圖形化 **Skills & Customizations** 側邊欄主要放在 **Antigravity 2.0 獨立桌面版 App**（我看你畫面下方 Dock 裡有兩個 Antigravity 圖示：一個是 IDE，另一個在藍色檯燈右邊的就是獨立版 App）。
3. **在 IDE 內直接安裝 Plugin**：如果在 IDE 裡不想切換視窗，只要在對話框輸入 `/plugin` 或直接跟我說你想安裝什麼外掛，我就能像上一則訊息那樣，直接把**互動式安裝卡片**顯示在對話視窗裡讓你一鍵點擊安裝！

### 👤 User #6 (2026-10-28T13:44:12Z)

請你幫我閱讀這個 change log。
https://antigravity.google/docs/changelog?tab=ide

我想要知道 agy ide 最近更新了什麼，UI 更新了之後，有許多功能從 UI 找不到了
現在 MCP 管理真的只有放到 agy 2.0 嗎？

<details><summary>期間執行工具操作（6 項）</summary>

- `search_web`
- `search_web`
- `search_web`
- `search_web`
- `search_web`
- `search_web`

</details>

### 🤖 Assistant (2026-10-28T13:45:18Z)

我幫你完整檢索並整理了官方 `antigravity.google/docs/changelog`（包含 IDE 與 2.0 架構改版紀錄）。

先直接回答你的核心問題：
> **「現在圖形化的 MCP / Plugin 管理真的移到 Antigravity 2.0 了嗎？」**
> **是的！** 這是 Antigravity 升級到 **2.0 架構時最重要的「產品拆分（Unbundling）」設計**，不是你的安裝壞掉，也不是你漏看。

以下為你整理這次大改版到底改了什麼、為什麼原本熟悉的按鈕都不見了，以及現在各功能搬去哪裡：

---

### 一、為什麼很多功能從 Antigravity IDE 消失了？（1.x ➔ 2.0 架構拆分）

在 1.x 時期，所有的功能（寫 Code + Agent Manager 面板 + MCP 市集 + 外掛管理）全部塞在 **Antigravity IDE** 一個軟體裡。
到了 **2.0 版本**，官方將它拆成兩個獨立但**底層完全共用設定**的桌面軟體（這也是為什麼你下方 macOS Dock 裡會有兩個 Antigravity 圖示）：

1. **Antigravity App（即 Antigravity 2.0，前身為 Agent Manager）**
   - 定位為「**高階指揮中心 (Command Center)**」。
   - 原本在 IDE 裡的 **Customizations（包含 MCP Store、Installed MCP Servers、Plugins 市集、Skills）** 以及 **Automations（排程任務）**，全部集中搬到這個獨立 App 的左側邊欄。
2. **Antigravity IDE（你目前截圖開著的編輯器）**
   - 定位回歸「**純粹的 AI 程式編輯器**」，把佔空間的全域管理面板拿掉，只保留寫程式最需要的 **Inline Edit、Tab 補全、右側 Agent 對話窗、以及階層式權限設定 (Antigravity Settings)**。
   - **好消息是：兩邊底層讀取同一份 `~/.gemini/` 設定！** 你在 Antigravity 2.0 App 裡點選安裝或開關任何 MCP / Plugin，Antigravity IDE 裡會**自動同步生效**。

---

### 二、Changelog 重點整理：改版後 UI 搬去哪了？

對照你熟悉的舊版介面，以下是近期更新（v2.0 ～ v2.6.x）的主要變動與新位置：

| 以前的功能 / 位置 | 改版後去哪了？（新位置與操作方式） |
| :--- | :--- |
| **右上角 `⋮` ➔ `MCP Servers`**<br>（管理 MCP 與 `View raw config`） | • **圖形化管理 / 新增**：移至 **Antigravity 2.0 App** 左側欄的 **Customizations ➔ Installed MCP Servers / Add MCP**。<br>• **在 IDE 改設定檔**：直接打開 `~/.gemini/antigravity/mcp_config.json`。<br>• **在 IDE 設定 MCP 權限**：改放到 `Antigravity Settings` ➔ `General` ➔ **`Tool Permissions [Open]`**。 |
| **右上角 `⋮` 選單** | 精簡為**單一對話分頁選單**：只負責當前對話的 `Rename`、`Pin`、`Archive`、`Split`（左右/上下分割對話）、`Copy` 與跳轉 `Settings`。 |
| **Artifacts / 變更檔案 / 子代理狀態** | 全部整合進聊天室最右上角那顆 **`◨`（輔助側邊欄 / Overview Panel）**：<br>• 集中顯示 **Subagents**（即時追蹤子代理 `running`/`done`/`error` 狀態）、**Background Tasks**、**Documents**（外部文件連結與上傳檔，放在 Artifacts 上方）與 **Modified Files**。<br>• 新增快捷鍵 <kbd>⌘</kbd> + <kbd>⇧</kbd> + <kbd>M</kbd> 可一鍵將該側邊欄最大化（平滑滑出、不壓縮聊天文字）。 |
| **Browser 自動開網頁** | 以前 Agent 會自己隨意開瀏覽器；改版後改為**必須在對話框明確輸入 `/browser` 斜線指令**才會啟動 Browser Subagent（相關設定在你截圖 `General` 最下方的 *Browser Subagent*）。 |
| **Settings 設定面板** | 改為**「Global（全域）＋ Projects（單一專案覆寫）」雙層架構**（即你截圖中間看到的畫面），專案內設定統一改存於 `<project>/.gemini/config.json`（取代舊的 `.agents/settings.json`）。 |
| **語音輸入與效能** | • 輸入框新增即時語音轉文字（Live Voice Transcription）。<br>• 大幅優化長對話歷史載入速度，並在視窗變窄時自動收折工具列與側邊欄。 |

---

### 三、現在在 Antigravity IDE 裡最順手的工作流建議

既然官方把 GUI 市集搬到了 **Antigravity 2.0 App**，你在 **Antigravity IDE** 寫程式時有 3 個最省事的做法：

1. **直接叫我幫你管 MCP / Plugin（最推薦，免切視窗）**
   - 我擁有完整的 Marketplace 搜尋與 Plugin 管理工具。你想找什麼外掛、或是想新增一組 MCP 到 `mcp_config.json`，直接在對話框跟我說（或輸入 `/plugin`），我可以**直接在對話框彈出安裝卡片**，或直接幫你把設定寫進 `mcp_config.json`！
2. **用 `@` 檢查與呼叫現有 MCP**
   - 在對話框打 `@`，就能看到目前所有運作中的 MCP（如你的 `notion`、`postgres`）。
3. **需要逛完整市集時，點一下 Dock 裡的 Antigravity 2.0 App**
   - 點開你 Dock 下方另一個 Antigravity 圖示，左邊側邊欄就能看到完整的 **Customizations / Marketplace** 圖形介面，設定完直接切回 IDE 即可無縫使用。
