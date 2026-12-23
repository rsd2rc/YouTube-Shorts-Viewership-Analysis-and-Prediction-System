# 重現說明

## 環境

Python 3.13；套件版本記錄於 `requirements.txt`。建立虛擬環境後安裝依賴：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 重建公開示例

```powershell
python repro/generate_demo_data.py
python model/integrated_models.py
python -m unittest discover -s tests -v
```

`sample_data.csv`、`data/cleaned_data.csv`、`data/title_features.csv`、`data/hashtag_market_snapshot.csv` 與 `data/hashtag_quality_demo_records.csv` 由 `generate_demo_data.py` 的固定亂數種子產生。品質示例會標記為合成資料，不會讀取或覆寫 `data/hashtag_quality_api_records.csv` 等本機 API 快取。它們不是原始頻道資料，不能重現正式專題的 27 部真實影片指標。

## 執行網站

```powershell
python web_app.py
```

開啟 `http://127.0.0.1:8000`。公開部署使用 `PUBLIC_MODE=true`，上傳 CSV 只在單次請求記憶體中使用，網站不保存使用者標題、結果或 CSV。公開站預設不配置 OpenAI／YouTube API 金鑰。

## 固定版本與來源

- 公開示例資料固定 seed：`20261221`。
- GitHub repository：<https://github.com/rsd2rc/YouTube-Shorts-Viewership-Analysis-and-Prediction-System>
- 最近公開固定版本：tag `g03-submission-v3`，commit `690536a1dec17d91176c75a21408c7a4ebcd01e6`。此版本不包含本上傳包的本機修正；本上傳包須以 ZIP 檔及其 SHA-256 作為待發布候選版識別。
- GitHub repository 尚未發布本上傳包內容；推送新版前須先確認公開檔案不含受限資料。
- 原始頻道資料：不公開；正式報告中的原始資料評估值不由此合成資料重現。
