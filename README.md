# G03｜YouTube Shorts 觀看分析與預測

這是 G03 課程成果交付包，包含 Python 網頁系統、六組整合模型、公開合成示例資料、提案書、報告、簡報及流程圖。

## 網站與文件

- `index.htm`：專題介紹、簡報、流程圖、系統操作、書面報告與成果影片分頁。
- `document-preview.html`：提案、報告與簡報的逐頁網頁預覽；預覽不依賴瀏覽器 PDF 外掛，並保留原始 PDF 下載。
- `docs/Proposal.pdf`、`docs/Proposal.docx`：學生確認內容的提案定稿。
- `docs/Team_Roles.md`：公開版分工說明，不含學號。
- `docs/Team_Roles_Submission.md`：含學生姓名與學號的教師提交版；已加入 `.gitignore`，不可公開上傳。
- `report/G03_Report.docx`、`report/G03_Report.pdf`：公開報告版本，已移除學號；原始教師提交版另存並排除於公開 repository。
- `assets/document-preview/`：由提案、報告及簡報 PDF 產生的逐頁 JPEG 預覽；公開簡報封面已遮除學號。
- `media/`：成果影片、SRT/VTT 字幕、從講稿 PDF 擷取的 TXT 文字稿，以及原始講稿 PDF。MP4 以 Git LFS 儲存；網站提供可操作的自訂音量控制及 MP4 下載備援。
- `docs/License_List.md`：專案素材、相依套件及授權狀態。
- `G03_manifest.csv`：交付檔案與公開狀態清單。

本機 YouTube Data API 快取（`data/hashtag_quality_api_records.csv`、`data/hashtag_quality_snapshot.csv`）含實際 API 記錄，已排除於公開版本；公開示例由 `repro/generate_demo_data.py` 寫入獨立的 `data/hashtag_quality_demo_records.csv`，不讀取或覆寫 API 快取。API 金鑰只供本機／部署 secrets 使用，絕不提交。

## 本機操作

專案首頁為 `index.htm`。啟動 Python 後端：

```powershell
python -m pip install -r requirements.txt
python web_app.py
```

瀏覽器開啟 `http://127.0.0.1:8000`。公開示範資料是合成資料，不代表真實頻道表現。上傳 CSV 僅供分析流程使用；公開模式不會保存使用者上傳資料。OpenAI 與 YouTube API 金鑰須由使用者自行設定，不能提交至 repository。

公開互動分析器已部署於 Render：<https://g03-shorts-analysis.onrender.com/analyzer>。也可開啟服務首頁 <https://g03-shorts-analysis.onrender.com>，再進入「系統操作」。Render Free 服務閒置後可能休眠，首次喚醒需稍候；公開服務使用合成示例資料，不保存上傳 CSV 或分析內容，且目前未設定 OpenAI／YouTube API 金鑰，因此 AI 分析採本機規則草稿、YouTube 市場搜尋不可用。若要讓課程靜態網站的分頁嵌入此服務，需將本版 `index.htm` 與 `assets/site.js` 上傳覆蓋原檔；更新前可直接分享上方 Render 分析器網址。

成果影片及字幕可在成果影片分頁播放；課程若指定 MP4 另行上傳或教師網站空間，仍須依教師提供的平台／FileZilla 資訊完成該次提交。

## GitHub 版本狀態

公開 repository：[rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System)。本機 `origin` 已設定。

截至 2026-12-23，遠端預設分支 `main` 保留 README 初始提交 [`9d9304b`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/commit/9d9304b02e857cc58a2014f197b866f1dabc7a61)。G03 成果固定於 [`g03-submission`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/tree/g03-submission) 分支與 [`g03-submission-v4`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/tree/g03-submission-v4) tag；Render 執行版本為 `ad9bf83`。不覆蓋 `main`，既有公開 tag 歷史維持不變。

暖色系視覺與兩張流程圖由學生與 AI 協作設計。專案目前沒有 `LICENSE`，不宣稱採用開源授權。本機上傳包排除 `.env`、原始頻道資料、教師提交版個人資料、YouTube API 快取及大型 MP4；影片仍須依課程規定另行上傳。舊公開版本仍須先處理個人資料歷史記錄，再發布更新。不要以 force push 覆蓋遠端 `main`。

## 部署

`render.yaml` 是 Render Blueprint 設定。互動式後端已部署並驗收，網址、限制及課程靜態頁更新方式請參閱 `docs/Deployment.md`。Render Free 服務可能在閒置後休眠，且免費檔案系統不保證持久保存。

## 重現與資料

依 `repro/README.md` 重建固定種子的合成示例資料並執行模型。該資料不包含原頻道 27 筆影片，不能重現正式報告的真實資料評估數字；原始頻道資料不放在公開 repository。

首頁四張 Model 1–6 誤差圖使用正式報告彙總數值。圖表資料與 ggplot2 程式位於 `analysis/model_comparison_metrics.csv`、`analysis/ggplot_model_comparison.R`。預設執行 `Rscript analysis/ggplot_model_comparison.R` 只會產生預覽圖；確認後加上 `--publish` 才會輸出網站 PNG 與 PDF。
