# OsteoGuard AI Agent — Demo 影片資產、Google Flow 來源與重製紀錄

本文件記錄 OsteoGuard 專題展示影片（目前專案僅保留 V3 10 分鐘實操版建置腳本）所使用的 **Google Flow (Veo 3.1 Lite)** 原始鏡頭專案連結、ID、對應檔名與本機重製方式。

> **版控原則**：大型影片（`.mp4`）、音訊（`.wav` / `.mp3`）與 FFmpeg 中繼檔不納入 Git（已於 `.gitignore` 排除）；僅保留 10 分鐘版建置腳本（`scripts/build_demo_video_v3.py`）、文字腳本（`DEMO_VIDEO_SCRIPT_V3.md`）、字幕檔（`.srt`）與時間軸清單（`timeline_manifest.json`）。

---

## 1. 保留版本與 YouTube 成品對照

| 版本 | 總長 | 旁白聲線 | 建置腳本 | 文字腳本 & 字幕 | YouTube 連結 |
|---|---|---|---|---|---|
| **V3（Keynote 10 分鐘實操版）** | ~10 分 55 秒 | `zh-TW-HsiaoChenNeural` (`+5%`, `+8Hz`) | `scripts/build_demo_video_v3.py` | `output/demo_video_v3_10min/DEMO_VIDEO_SCRIPT_V3.md`<br>`output/demo_video_v3_10min/osteoguard_demo_keynote_10min.srt` | https://youtu.be/cRGJwZH00fE |

---

## 2. Google Flow 專案連結與 ID（登入個人 Google 帳號即可重新下載）

### V3 使用之 Keynote 光影鏡頭（8 段）
- **專案名稱**：`v2 Keynote Medical Tech Demo`
- **Project ID**：`88fcf0cd-7344-432e-bcac-d3019c05f4e1`
- **直達網址**：https://flow.google.com/project/88fcf0cd-7344-432e-bcac-d3019c05f4e1
- **生成設定**：Text to Video（影片 · 素材）、16:9 Landscape、`Veo 3.1 - Lite`、720p 原始大小、8 秒
- **下載後放置路徑**：`output/demo_video_v3_10min/assets/flow/`

| 檔名 | 對應段落 | 畫面主題 |
|---|---|---|
| `v2_flow_01.mp4` | `01_disaster_screw` | 痛點 1：脊椎融合手術椎弓根螺釘鬆脫危機 |
| `v2_flow_02.mp4` | `02_disaster_nhi` | 痛點 2：門診比對健保第 5.6 節繁複核對與核扣壓力 |
| `v2_flow_03.mp4` | `03_disaster_rebound` | 痛點 3：保骼麗針劑逾期反彈性脊椎骨折風險 |
| `v2_flow_04.mp4` | `04_disaster_dental` | 痛點 4：看牙恐懼自行停藥（重拍版：`Elderly woman reading smartphone`） |
| `v2_flow_05.mp4` | `06_fls_burnout` | 現況瓶頸：人工 FLS 個管過載與人力成本 |
| `v2_flow_06.mp4` | `08_tech_vision` | OsteoGuard AI Agent 精準守護願景 |
| `v2_flow_07.mp4` | `31_outro_clinic` | 臨床願景：把時間還給臨床，把安全留給病患 |
| `v2_flow_08.mp4` | `32_outro_park` | 溫暖收尾：守護長輩穩健前行的步伐 |

### （歷史參考）V1 初版 5 分鐘鏡頭（7 段，本機已刪除）
- **專案名稱**：`Google Flow - 12月 14 - 20:06`
- **Project ID**：`7f1c5ebc-7d3b-46bc-af28-175fc622b86a`
- **直達網址**：https://flow.google.com/project/7f1c5ebc-7d3b-46bc-af28-175fc622b86a

---

## 3. 本機重製 10 分鐘影片指令

若日後需要重新編譯（例如微調某段旁白或換聲音），確認 `output/demo_video_v3_10min/assets/flow/` 與 `assets/ui/` 就緒後執行：

```bash
venv/bin/python scripts/build_demo_video_v3.py --step all
# 或僅局部重編指定段落：
venv/bin/python scripts/build_demo_video_v3.py --step tts --only 14_ui_case1_screw_alert
venv/bin/python scripts/build_demo_video_v3.py --step render --only 14_ui_case1_screw_alert
```
