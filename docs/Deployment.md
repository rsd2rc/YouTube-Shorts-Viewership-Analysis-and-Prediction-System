# 公開部署說明

目前選用 Render Blueprint（`render.yaml`）作為低成本展示部署方案。Render Web Service 要監聽 `0.0.0.0` 與平台注入的 `PORT`；Blueprint 已設定 host 與 `/healthz` 健康檢查。

Render Free Web Service 閒置 15 分鐘後會休眠，首次重新喚醒可能約需一分鐘；免費服務沒有持久磁碟，重啟／休眠時伺服器本機寫入資料會遺失。公開模式因此不保存使用者上傳 CSV、標題或分析 JSON。公開資料庫使用合成示例。

GitHub 公開 repository 的 `g03-submission` 分支包含 G03 原始程式。Render Blueprint 服務名稱為 `g03-shorts-analysis`，分支固定為 `g03-submission`；預期服務網址為 `https://g03-shorts-analysis.onrender.com`，分析器路徑為 `/analyzer`。課程靜態網站的系統操作分頁嵌入此分析器；本機預覽則由 `web_app.py` 自行提供頁面和 API。部署時登入 Render Dashboard，選擇 **New + → Blueprint**（不是 Static Site），連接 repository 並選擇 `g03-submission` 分支，檢視 `render.yaml` 後按 **Apply**。Render 依 Blueprint 安裝 `requirements.txt`、執行 `python web_app.py`，並以 `/healthz` 驗證服務。部署後確認網址與分析器可用，再更新本文件及課程網站驗收紀錄。不要在 repository 或 `render.yaml` 放 API 金鑰。雲端 OpenAI／YouTube API 金鑰如需啟用，只能在 Render Dashboard 的環境變數／secret 設定，並先評估用量成本；目前 Blueprint 不設定任何 API 金鑰。

Render 官方文件：
- Web Service port binding：<https://render.com/docs/web-services>
- Free instance 限制：<https://render.com/docs/free>
- Blueprint 規格：<https://render.com/docs/blueprint-spec>
