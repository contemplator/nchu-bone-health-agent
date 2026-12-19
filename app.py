"""
OsteoGuard AI Agent — 臨床決策支援系統 (CDSS) FastAPI 主應用程式
專為骨科與神經外科醫師設計之端到端骨鬆智慧代理人
"""
import hashlib
import os
from fastapi import FastAPI, Request, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from src.schemas import PatientCaseRequest, CDSSResponse, CopilotChatRequest, CopilotChatResponse
from src.cdss_service import run_cdss_analysis, chat_with_copilot, get_engine_status
from src.agent import get_llm_status
from src.guide_router import guide_router, is_guide_page_enabled
from src.mcp_server import mcp_router

# 載入專案根目錄 .env 環境變數（override=True 確保 VPS .env 優先於 PM2 舊環境變數）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"), override=True)

app = FastAPI(
    title="OsteoGuard AI Agent CDSS",
    description="骨科與神經外科骨鬆個案管理智慧代理人 (Clinical Decision Support System)",
    version="1.0.0"
)

# 允許跨域請求（便於本地開發與多端口通訊）
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 掛載靜態檔案與模板
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# 獨立 /guide 系統導覽與方法學頁面路由（可透過 ENABLE_GUIDE_PAGE=false 停用，或直接註解此處）
if is_guide_page_enabled():
    app.include_router(guide_router)

# 掛載 Tool Calling / MCP JSON-RPC 2.0 與 HITL 確認 API 路由
app.include_router(mcp_router)


def _static_asset_version(rel_path: str) -> str:
    """回傳靜態資源內容的短雜湊值，避免 CDN / 瀏覽器快取舊版前端腳本。"""
    full_path = os.path.join(STATIC_DIR, rel_path)
    try:
        with open(full_path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:10]
    except OSError:
        return "dev"


# ==============================================================================
# 頁面與 API 路由 (Routes)
# ==============================================================================

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """提供瀏覽器預設請求之 favicon.ico"""
    ico_path = os.path.join(STATIC_DIR, "favicon.ico")
    if os.path.exists(ico_path):
        return FileResponse(ico_path, media_type="image/x-icon")
    png_path = os.path.join(STATIC_DIR, "img", "favicon-32x32.png")
    if os.path.exists(png_path):
        return FileResponse(png_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Favicon not found")


@app.get("/", response_class=HTMLResponse)
async def serve_dashboard(request: Request):
    """渲染 OsteoGuard 現代醫療 CDSS 儀表板首頁"""
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": "OsteoGuard AI Agent",
            "presets_version": _static_asset_version("js/presets.js"),
            "guide_page_enabled": is_guide_page_enabled(),
        },
    )


@app.get("/api/health")
async def health_check():
    """服務健康檢查"""
    engine_status = get_engine_status()
    llm_status = get_llm_status()
    return {
        "status": "healthy",
        "service": "OsteoGuard CDSS Engine",
        "llm_provider": llm_status["provider"],
        "llm_model": llm_status["model"],
        "llm_configured": llm_status["configured"],
        "ml_model_ready": engine_status["ml_model_ready"],
        "clinical_rules_engine": engine_status["clinical_rules_engine"],
        "rag_registry": engine_status["rag_registry"],
        "mcp_tools_count": engine_status["mcp_tools_count"],
        "version": "1.0.0"
    }


@app.post("/api/analyze", response_model=CDSSResponse)
async def analyze_patient_case(case: PatientCaseRequest):
    """
    接收個案臨床與 DXA 數據，執行端到端 CDSS 推理：
    1. WHO 骨密判讀與最低部位原則
    2. ML 骨鬆告知史機率與 SHAP 特徵歸因
    3. 骨科/神外圍術期螺釘鬆脫高危預警 (骨水泥與螺釘強化對策)
    4. 台灣健保第 5.6 節合規審核 (防核扣缺件檢核)
    5. 接續換藥時程推算與甘特排程 (Prolia 逾期反彈警訊)
    6. 牙科拔牙 MRONJ 護欄、分級運動與 SOAP 病歷草稿
    """
    try:
        # 串接模組一真實 ML/SHAP 推論與模組二確定性臨床規則/Copilot 引擎
        result = run_cdss_analysis(case)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"CDSS 分析處理失敗：{str(e)}")


@app.post("/api/copilot/chat", response_model=CopilotChatResponse)
async def copilot_chat(req: CopilotChatRequest):
    """
    支援臨床醫師針對個案進行多輪追問與互動式法規/手術對策諮詢
    """
    try:
        response = chat_with_copilot(req)
        return response
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Copilot 追問處理失敗：{str(e)}")


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 12000))
    host = os.getenv("HOST", "0.0.0.0")
    print(f"🚀 啟動 OsteoGuard CDSS 醫療儀表板：http://localhost:{port}")
    uvicorn.run("app:app", host=host, port=port, reload=True)
