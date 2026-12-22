# 資料字典

## 創作者上傳 CSV

| 欄位 | 必填 | 型別／格式 | 定義與驗證 |
| --- | --- | --- | --- |
| `title` | 是 | 文字 | Shorts 標題；系統會從標題抽取 Hashtag |
| `upload_date` | 是 | `YYYY-MM-DD` | 發布日期；用於推導星期特徵 |
| `duration_sec` | 是 | 數字 | 影片長度，需大於 0 且不超過 180 秒 |
| `views_7d` | 是 | 非負數 | 發布後第 7 日觀看數 |
| `views_30d` | 是 | 非負數 | 發布後第 30 日觀看數 |
| `topic_category` | 否 | 文字類別 | 創作者自己的歷史主題分類；空白視為其他 |
| `hashtags` | 否 | 文字 | Hashtag 清單，可用空格分隔；標題內 Hashtag 也會讀取 |

系統至少接受 10 筆，建議至少 30 筆。每列代表一部影片。7 日／30 日觀看數需使用相同統計口徑，並確保影片發布滿 30 日後才填入 30 日觀看數。

## 派生特徵

| 特徵 | 定義 |
| --- | --- |
| `is_weekend` | 發布星期為週六或週日則為 1，否則 0 |
| `hashtag_count` | 去重後標籤數；含數量的模型使用 |
| `topic_category` | 歷史／創作者指定分類；模型以 one-hot 編碼 |
| `hashtag_utility_score` | 依目前 API 標籤品質分數合併得到 U，範圍 0–1 |
| `log_views_7d` | `log1p(views_7d)` |
| `log_views_30d` | `log1p(views_30d)` |

## 公開 demo 資料

`repro/sample_data.csv` 是程式固定種子產生的合成資料。標籤、觀看數、搜尋品質數字皆非 YouTube 觀測值，不可引用為市場研究結果。
