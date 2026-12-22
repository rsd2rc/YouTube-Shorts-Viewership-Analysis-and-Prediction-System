# G03｜YouTube Shorts 觀看分析與預測

這是 G03 課程成果交付包，包含 Python 網頁系統、六組整合模型、公開合成示例資料、提案書、報告、簡報及流程圖。

## 網站與文件

- `index.htm`：專題介紹、簡報、流程圖、系統操作、書面報告與成果影片分頁。
- `docs/Proposal.pdf`、`docs/Proposal.docx`：依目前專題內容修訂的提案書草案，尚待學生確認及教師核准。
- `docs/Team_Roles.md`：公開版分工說明，不含學號。
- `docs/Team_Roles_Submission.md`：含學生姓名與學號的教師提交版；已加入 `.gitignore`，不可公開上傳。
- `report/G03_Report.docx`、`report/G03_Report.pdf`：公開報告版本，已移除學號；原始教師提交版另存並排除於公開 repository。
- `media/`：成果影片、SRT/VTT 字幕、從講稿 PDF 擷取的 TXT 文字稿，以及原始講稿 PDF。MP4 以 Git LFS 儲存。
- `docs/License_List.md`：專案素材、相依套件及授權狀態。
- `G03_manifest.csv`：交付檔案與公開狀態清單。

本機 YouTube Data API 快取（`data/hashtag_quality_api_records.csv`、`data/hashtag_quality_snapshot.csv`）含實際 API 記錄，已排除於公開版本；公開示例請由 `repro/generate_demo_data.py` 重新產生。API 金鑰只供本機／部署 secrets 使用，絕不提交。

## 本機操作

專案首頁為 `index.htm`。啟動 Python 後端：

```powershell
python -m pip install -r requirements.txt
python web_app.py
```

瀏覽器開啟 `http://127.0.0.1:8000`。公開示範資料是合成資料，不代表真實頻道表現。上傳 CSV 僅供分析流程使用；公開模式不會保存使用者上傳資料。OpenAI 與 YouTube API 金鑰須由使用者自行設定，不能提交至 repository。

系統操作分頁會檢查後端狀態。課程靜態網站只能展示分析器介面預覽，不能執行 Python 分析；需要實際互動時，請啟動本機伺服器或部署 Python 服務。

成果影片及字幕可在成果影片分頁播放；課程若指定 MP4 另行上傳或教師網站空間，仍須依教師提供的平台／FileZilla 資訊完成該次提交。

## GitHub 版本狀態

公開 repository：[rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System)。本機 `origin` 已設定。

截至 2026-12-22，遠端預設分支 `main` 保留 README 初始提交 [`9d9304b`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/commit/9d9304b02e857cc58a2014f197b866f1dabc7a61)。G03 成果另固定於 [`g03-submission`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/tree/g03-submission) 分支及 [`g03-submission-v3`](https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System/tree/g03-submission-v3) tag；不覆蓋 `main`。

暖色系視覺與兩張流程圖由學生與 AI 協作設計。專案目前沒有 `LICENSE`，不宣稱採用開源授權。公開版本已排除 `.env`、原始頻道資料、教師提交版個人資料及 YouTube API 快取。不要以 force push 覆蓋遠端 `main`。

## 部署

`render.yaml` 是 Render Blueprint 設定。GitHub repository 已建立並更新至 `g03-submission`；若要公開互動式後端，請將現有 repository 連接至 Render 建立 Web Service。Render Free 服務可能在閒置後休眠，且免費檔案系統不保證持久保存；請參閱 `docs/Deployment.md`。

## 重現與資料

依 `repro/README.md` 重建固定種子的合成示例資料並執行模型。該資料不包含原頻道 27 筆影片，不能重現正式報告的真實資料評估數字；原始頻道資料不放在公開 repository。

首頁四張 Model 1–6 誤差圖使用正式報告彙總數值。圖表資料與 ggplot2 程式位於 `analysis/model_comparison_metrics.csv`、`analysis/ggplot_model_comparison.R`。預設執行 `Rscript analysis/ggplot_model_comparison.R` 只會產生預覽圖；確認後加上 `--publish` 才會輸出網站 PNG 與 PDF。
