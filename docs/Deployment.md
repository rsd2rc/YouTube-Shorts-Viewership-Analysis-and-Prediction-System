# 公開部署說明

目前使用 Render Blueprint（`render.yaml`）部署互動分析器。公開服務已上線並驗收：

- 首頁：<https://g03-shorts-analysis.onrender.com>
- 分析器：<https://g03-shorts-analysis.onrender.com/analyzer>
- 健康檢查：<https://g03-shorts-analysis.onrender.com/healthz>
- Render 部署版本：`ad9bf83`（`g03-submission` 分支）

公開模式使用合成示例資料；使用者上傳 CSV 僅在單次請求期間處理，不保存 CSV、標題或分析結果。Render Free 閒置後會休眠，喚醒時可能延遲約 50 秒或更久，且沒有持久磁碟。此服務目前沒有設定 OpenAI 或 YouTube API 金鑰：主題／文案使用本機規則草稿，YouTube 市場搜尋不可用；關閉市場搜尋仍可完成模型分析。不要把 API 金鑰加入 repository 或 `render.yaml`；若日後需要 API，只能在 Render Dashboard 的環境變數／secret 設定，並先評估用量成本。

課程靜態網站的系統操作分頁已設計為嵌入分析器。若目前教師網站仍是先前上傳版本，需由組長以課程指定方式覆蓋 `index.htm` 與 `assets/site.js`；在完成前可直接分享 Render 分析器網址。Render Blueprint 設定 Web Service 綁定 `0.0.0.0` 和平台注入的 `PORT`，並以 `/healthz` 健康檢查。此 repository 使用公開來源，若 Render 沒有自動部署，需在 Dashboard 手動選擇 **Manual Deploy → Deploy latest commit**。

Render 官方文件：<https://render.com/docs/web-services>、<https://render.com/docs/free>、<https://render.com/docs/blueprint-spec>。
