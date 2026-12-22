# YouTube Shorts 整合特徵模型分析報告

資料樣本：27 部 Shorts。
主題分類來源：現有 title_features.csv 的純 Python 規則標籤；不是本次 OpenAI LLM 審核。

## 主題類別樣本數

- 聊天互動：7 部
- 搞笑反應：7 部
- 遊戲精華：7 部
- 造型彩蛋：6 部

## Hashtag 市場匹配

歷史 Hashtag 總數（每部去重後）：54
匹配至使用者提供市場表的 Hashtag 次數：54
匹配比例：100.0%
未匹配標籤總次數：0（逐部標籤清單見 integrated_features.csv）
市場表來源：synthetic demo data; not YouTube API results
市場表原始搜尋日期、地區與條件未提供；recorded_date 只是本專案收到資料的日期，不是實際搜尋日期。

## Hashtag 品質效用 Model 6

每個標籤的 API 品質分數 q_h 介於 0 到 1：有觀看中位數時，以 0.55 × min(1, log(1+中位觀看)/log(1+1,000,000))；公開標題精確含該 Hashtag 的比例乘 0.25；候選樣本支撐度 min(觀看樣本數/10, 1) 乘 0.20。缺少某元件時，剩餘權重重新正規化。
一組標籤的效用 U = min(1, Σq_h / 8)。每個有品質資料的標籤只增加效用或在上限處不再增加，不會因加入新標籤而稀釋舊標籤分數。Model 6 以不含 Hashtag 數量的 Model 3 預測為基礎，再加上 0.10 × U 的 log1p 觀看加成；U=1 時預測約增加 10.5%。此係數是暫定規則，並非由 27 筆資料估計。
品質資料來自目前 YouTube API 搜尋樣本，回填至歷史列會有時間資訊洩漏；Model 6 只屬探索性模型，不能證明 Hashtag 造成觀看提升。若無標籤 API 品質紀錄，Model 6 對該新方案會標為無法估計。

## LOOCV 模型指標

| model | model_status | target | n_samples | mae | rmse | mae_change_vs_integrated_model1 | rmse_change_vs_integrated_model1 | r2_loocv_raw |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline (median) | formal_historical_features | log_views_7d | 27 | 4462.40 | 5097.63 | -483.20 | -696.40 | -0.12 |
| Baseline (mean) | formal_historical_features | log_views_7d | 27 | 4505.17 | 5315.18 | -440.43 | -478.85 | -0.22 |
| Integrated Model 1 | formal_historical_features | log_views_7d | 27 | 4945.59 | 5794.03 | +0.00 | +0.00 | -0.45 |
| Integrated Model 2 | formal_historical_features | log_views_7d | 27 | 4945.59 | 5794.03 | +0.00 | +0.00 | -0.45 |
| Integrated Model 3 | formal_historical_features | log_views_7d | 27 | 5718.14 | 6673.53 | +772.54 | +879.50 | -0.92 |
| Integrated Model 4 | formal_historical_features | log_views_7d | 27 | 5718.14 | 6673.53 | +772.54 | +879.50 | -0.92 |
| Integrated Model 5 | experimental_market_data_time_leakage | log_views_7d | 27 | 5718.14 | 6673.53 | +772.54 | +879.50 | -0.92 |
| Integrated Model 6 | experimental_additive_api_quality_bonus_time_leakage | log_views_7d | 27 | 5732.18 | 6681.36 | +786.58 | +887.33 | -0.93 |
| Baseline (median) | formal_historical_features | log_views_30d | 27 | 7068.75 | 7996.59 | -604.40 | -924.22 | -0.14 |
| Baseline (mean) | formal_historical_features | log_views_30d | 27 | 6990.45 | 8196.27 | -682.70 | -724.54 | -0.20 |
| Integrated Model 1 | formal_historical_features | log_views_30d | 27 | 7673.15 | 8920.81 | +0.00 | +0.00 | -0.42 |
| Integrated Model 2 | formal_historical_features | log_views_30d | 27 | 7673.15 | 8920.81 | +0.00 | +0.00 | -0.42 |
| Integrated Model 3 | formal_historical_features | log_views_30d | 27 | 8805.97 | 10237.00 | +1132.83 | +1316.19 | -0.87 |
| Integrated Model 4 | formal_historical_features | log_views_30d | 27 | 8805.97 | 10237.00 | +1132.83 | +1316.19 | -0.87 |
| Integrated Model 5 | experimental_market_data_time_leakage | log_views_30d | 27 | 8805.97 | 10237.00 | +1132.83 | +1316.19 | -0.87 |
| Integrated Model 6 | experimental_additive_api_quality_bonus_time_leakage | log_views_30d | 27 | 8824.55 | 10244.51 | +1151.40 | +1323.70 | -0.87 |

## 解讀限制

- 樣本只有 27 部，類別稀少時係數及折外預測容易不穩。
- Hashtag 數量是標題中去重後的標籤數；不代表標籤品質或因果效果。
- 主題欄位來自舊規則分類；分類可能有主觀誤差，且歷史資料沒有影片內容描述。
- 搜尋估計不是精確搜尋量；市場樣本中位觀看不代表使用標籤會帶來相同觀看。
- Model 5 使用目前提供的市場表回填歷史影片，存在時間資訊洩漏，只能作探索性比較。
- Model 5 的 MAE/RMSE 即使較低，也不能證明市場特徵能改善未來預測。
- 新主題映射至其他；由於沒有其他類別訓練樣本，Integrated Model 3～5 對其他使用已知主題類別預測的算術平均，屬簡易替代估計，不是學得的其他類別係數。
