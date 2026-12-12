// ==============================================================================
// OsteoGuard AI Agent — PM2 程序管理設定檔 (針對 2GB RAM Ubuntu VPS 最佳化)
// ==============================================================================

module.exports = {
  apps: [
    {
      name: "osteoguard-cdss",
      script: "./venv/bin/uvicorn",
      // 單一 worker 僅占約 250-400MB RAM，並僅綁定 127.0.0.1 由 Nginx 反向代理對外服務
      args: "app:app --host 127.0.0.1 --port 12000 --workers 1",
      cwd: __dirname,
      interpreter: "none",
      autorestart: true,
      watch: false,
      max_memory_restart: "750M",
      kill_timeout: 5000,
      env: {
        PORT: 12000,
        HOST: "127.0.0.1",
        // LLM_PROVIDER / GEMINI_API_KEY / OPENAI_API_KEY 請由 VPS 專案目錄下的 .env 控制（未設定時自動降級為 mock）
        PYTHONPATH: "."
      }
    }
  ]
};
