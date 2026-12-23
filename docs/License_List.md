# 授權與素材清單

本表依 G03 工作區檔案、`requirements.txt`、本機安裝套件所附授權檔，以及 `.Rlib/ggplot2/DESCRIPTION` 核對。這是來源與授權狀態紀錄，不代表本專題已採用任何開源授權。

## 專題內容與視覺素材

| 資產 | 來源／版本 | 授權狀態 | 公開處理 |
| --- | --- | --- | --- |
| G03 Python、R、HTML、CSS 與 JavaScript 程式 | G03 專題工作區 | 專案內沒有 `LICENSE`；未授予一般開源重用權。著作權及課程規範仍依作者與學校規定 | 不宣稱為開源；如要授予重用權，先由作者選定授權並新增正式授權檔 |
| 網站暖色系視覺與版型 | G03 首頁與樣式 | 學生確認為本人與 AI 討論設計；未引入外部樣版素材，也未另行授予第三方開源授權 | 作為專題成果展示；不宣稱採用開源授權 |
| 兩張流程圖 | 學生提供的 PNG：`從資料整理到新影片預測的完整流程圖.png`、`模型滾動修正與持續學習流程圖.png` | 學生確認為本人與 AI 協作製作；未另行授予第三方開源授權 | 作為專題成果展示；不宣稱採用開源授權 |
| 成果影片、字幕及講稿 | 學生提供的 MP4、SRT、PDF；VTT/TXT 由本專題轉換／擷取產生 | 學生確認影片使用無版權 BGM；其餘素材依提交影片內容與課程規範處理 | MP4 以 Git LFS 儲存；提供網頁播放及字幕／講稿下載 |
| 四張模型比較圖 | `analysis/ggplot_model_comparison.R` 依專題指標產生 | 圖表由本專題程式及資料產生，沒有另行引入第三方圖片；程式本身沒有開源授權宣告 | 可作為本專題成果展示；資料與程式授權仍依本表其他列處理 |
| 文件逐頁預覽圖片 | 由提案、報告與簡報 PDF 轉出 JPEG 頁面 | 專題文件的衍生預覽畫面，不另含第三方素材；公開簡報封面遮除學號 | 僅供網站逐頁檢視，原始 PDF 另行提供下載 |
| 網頁字型 | 系統字型 fallback：Noto Sans TC、Microsoft JhengHei、Segoe UI；未找到隨專案發佈的字型檔或遠端字型匯入 | 專案不附字型檔；各作業系統字型依其各自授權 | 不另行散布字型檔 |
| 公開示例資料 | `repro/generate_demo_data.py` 及固定種子產生的 CSV | 專題產生的合成資料，不是 API 實測或真實頻道資料 | 標示為合成示例；程式與資料未另行授予開源授權 |
| YouTube API 快取資料 | `data/hashtag_quality_api_records.csv`、`data/hashtag_quality_snapshot.csv` | 本機快取含真實 YouTube Data API v3 記錄，且品質輸入檔混有合成示例；受 API 條款及資料保存政策約束，尚未核對可否公開再散布 | 加入 `.gitignore`，不提交公開 repo；公開示例由固定種子產生器建立，不含這些 API 記錄 |
| 原始頻道逐筆資料 | 私有來源資料，27 筆 Shorts | 不屬公開素材；本清單不替原始資料授予再利用權 | 不放入公開 repository 或網站 |

## Python 套件

版本以 `requirements.txt` 固定值為主，授權類型依本機安裝套件所附授權檔與套件 metadata 核對。發布時仍須保留套件要求的授權與聲明。

| 套件 | 固定版本 | 授權 |
| --- | --- | --- |
| NumPy | 2.5.5 | BSD 3-Clause |
| pandas | 3.1.2 | BSD 3-Clause |
| scikit-learn | 1.10.0 | BSD 3-Clause |
| openpyxl | 3.1.5 | MIT |
| SciPy（scikit-learn 相依套件） | 1.18.1（本機環境） | BSD 3-Clause |
| joblib（scikit-learn 相依套件） | 1.6.0（本機環境） | BSD 3-Clause |
| narwhals（scikit-learn 相依套件） | 2.31.0（本機環境） | MIT |
| threadpoolctl（scikit-learn 相依套件） | 3.8.0（本機環境） | BSD 3-Clause |
| python-dateutil（pandas 相依套件） | 4.0.0（本機環境） | Apache License 2.0 |
| tzdata（pandas 相依套件） | 2026.6（本機環境） | Apache License 2.0 |
| et-xmlfile（openpyxl 相依套件） | 2.0.0（本機環境） | MIT |

## R 套件與外部服務

| 資產／服務 | 來源／版本 | 授權或使用條件 | 公開處理 |
| --- | --- | --- | --- |
| ggplot2 | 本機 `.Rlib`，4.0.5 | MIT；套件內含 LICENSE | 圖表產生所需 R 套件；發布程式時依 MIT 條款保留聲明 |
| scales | 本機 `.Rlib`，1.4.0 | MIT；套件內含 LICENSE | 圖表標籤與刻度格式化所需套件 |
| OpenAI API | OpenAI 服務 | 依 OpenAI API 條款及用量計費規則；不是開源套件授權 | 不提交 API 金鑰；公開服務預設不配置金鑰 |
| YouTube Data API | Google API 服務 | 依 YouTube API 服務條款及資料政策；不是開源套件授權 | 不提交 API 金鑰；市場資料僅作查詢樣本，不代表全站完整流量 |

## 發布前待確認

1. 學生已確認暖色系視覺、版型及兩張流程圖為本人與 AI 協作設計。
2. 由作者及教師確認專題原始程式與合成示例資料是否需採用特定課程授權；確認前不新增 `LICENSE`，也不宣稱開源。
3. 依 YouTube API 條款檢查快取資料的保存期限及公開散布條件；目前本機 API 記錄已排除於公開版之外。
4. 若發佈 Python/R 套件或服務，保留各套件及 API 要求的授權、歸屬與服務條款。
