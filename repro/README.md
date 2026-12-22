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

`sample_data.csv`、`data/cleaned_data.csv`、`data/title_features.csv` 與 Hashtag 品質 API records 由 `generate_demo_data.py` 的固定亂數種子產生。它們不是原始頻道資料，不能重現正式專題的 27 部真實影片指標。

## 執行網站

```powershell
python web_app.py
```

開啟 `http://127.0.0.1:8000`。公開部署使用 `PUBLIC_MODE=true`，上傳 CSV 只在單次請求記憶體中使用，網站不保存使用者標題、結果或 CSV。公開站預設不配置 OpenAI／YouTube API 金鑰。

## 固定版本與來源

- 公開示例資料固定 seed：`20261221`。
- 程式版本：以 Git commit SHA 為準；首次發布前填入本頁與 `G03_manifest.csv`。
- GitHub repository URL：建立並推送後填入本頁與 `G03_manifest.csv`。
- 原始頻道資料：不公開；正式報告中的原始資料評估值不由此合成資料重現。
