# 公開部署說明

目前選用 Render Blueprint（`render.yaml`）作為低成本展示部署方案。Render Web Service 要監聽 `0.0.0.0` 與平台注入的 `PORT`；Blueprint 已設定 host 與 `/healthz` 健康檢查。

Render Free Web Service 閒置 15 分鐘後會休眠，首次重新喚醒可能約需一分鐘；免費服務沒有持久磁碟，重啟／休眠時伺服器本機寫入資料會遺失。公開模式因此不保存使用者上傳 CSV、標題或分析 JSON。公開資料庫使用合成示例。

GitHub 公開 repository 已建立，G03 程式位於 `g03-submission` 分支。尚未建立 Render 服務。部署時請在 Render 連接現有 repository，選擇 `g03-submission` 分支並套用 Blueprint；取得服務網址後再做外部瀏覽器檢查。不要在 repository 或 `render.yaml` 放 API 金鑰。雲端 OpenAI／YouTube API 金鑰如需啟用，只能在 Render Dashboard 的環境變數／secret 設定，並先評估用量成本。

Render 官方文件：
- Web Service port binding：<https://render.com/docs/web-services>
- Free instance 限制：<https://render.com/docs/free>
- Blueprint 規格：<https://render.com/docs/blueprint-spec>
