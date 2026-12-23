"""整合模型系列：Hashtag、主題與市場特徵。

本檔不更動既有 Model 1～4。這裡的 Integrated Model 1～5 是另一個
可比較模型系列，所有 One-Hot、缺值補值與標準化都在每個 LOOCV 訓練折內擬合。
"""

from datetime import date
from pathlib import Path
import re
import unicodedata
import csv
import math

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import LeaveOneOut
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from features import DATA_PATH, OUTPUT_DIR, log_to_views, load_cleaned_data

PROJECT_DIR = Path(__file__).resolve().parent.parent
TITLE_FEATURES_PATH = PROJECT_DIR / "data" / "title_features.csv"
INTEGRATED_DATA_PATH = PROJECT_DIR / "data" / "integrated_features.csv"
MARKET_SNAPSHOT_PATH = PROJECT_DIR / "data" / "hashtag_market_snapshot.csv"
HASHTAG_QUALITY_PATH = PROJECT_DIR / "data" / "hashtag_quality_snapshot.csv"
TOPIC_MARKET_DATA_PATH = PROJECT_DIR / "data" / "topic_market_data.csv"
HASHTAG_QUALITY_API_RECORD_PATH = PROJECT_DIR / "data" / "hashtag_quality_api_records.csv"
HASHTAG_QUALITY_DEMO_RECORD_PATH = PROJECT_DIR / "data" / "hashtag_quality_demo_records.csv"
HASHTAG_UTILITY_MAX_LOG_BONUS = 0.10

# 依現有 27 部歷史標題的分類結果設定大類；新類別不硬塞進已知類別。
TOPIC_CATEGORY_OTHER = "其他"
MARKET_SNAPSHOT = [
    {"hashtag": "示範互動", "market_search_estimate": 6000, "market_median_views": 3500},
    {"hashtag": "示範反應", "market_search_estimate": 7000, "market_median_views": 5300},
    {"hashtag": "示範遊戲", "market_search_estimate": 8000, "market_median_views": 7100},
    {"hashtag": "示範造型", "market_search_estimate": 9000, "market_median_views": 8900},
    {"hashtag": "示範頻道", "market_search_estimate": 10000, "market_median_views": 10700},
]
MARKET_DATA_SOURCE = "synthetic demo data; not YouTube API results"
MARKET_DATA_RECORDED_DATE = date.today().isoformat()

INTEGRATED_MODEL_FEATURES = {
    "Integrated Model 1": ["duration_sec", "is_weekend"],
    "Integrated Model 2": ["duration_sec", "is_weekend", "hashtag_count"],
    "Integrated Model 3": ["duration_sec", "is_weekend", "topic_category"],
    "Integrated Model 4": ["duration_sec", "is_weekend", "hashtag_count", "topic_category"],
    "Integrated Model 5": [
        "duration_sec", "is_weekend", "hashtag_count", "topic_category",
        "market_search_estimate", "market_median_views",
    ],
    "Integrated Model 6": [
        "duration_sec", "is_weekend", "topic_category", "hashtag_utility_score",
    ],
}


def normalize_hashtag(value: str) -> str:
    """統一 Unicode、大小寫及井字號，方便精確對應市場表。"""
    text = unicodedata.normalize("NFKC", str(value)).strip().lstrip("#").strip()
    text = text.rstrip("，,。.!！?？;；:：、|｜")
    return text.casefold()


def map_topic_category(topic: str, known_categories: set[str]) -> str:
    """保留歷史訓練類別；未見過的類別一律歸到「其他」。"""
    value = str(topic or "").strip()
    usable = known_categories - {TOPIC_CATEGORY_OTHER}
    return value if value in usable else TOPIC_CATEGORY_OTHER


def predict_other_category_mean(
    estimator,
    row: pd.DataFrame,
    feature_names: list[str],
    categories: list[str],
    q40: float,
    q60: float,
    log_bonus: float = 0.0,
) -> dict | None:
    """對未見主題取已知類別預測的算術平均（觀看數尺度）。"""
    category_rows = []
    for known_category in categories:
        category_row = row.copy()
        category_row.loc[:, "topic_category"] = known_category
        category_log = float(estimator.predict(category_row[feature_names])[0]) + log_bonus
        category_rows.append((
            log_to_views(category_log),
            log_to_views(category_log + q40),
            log_to_views(category_log + q60),
        ))
    if not category_rows:
        return None
    return {
        "point_estimate_views": round(float(np.mean([item[0] for item in category_rows]))),
        "q40_views": round(float(np.mean([item[1] for item in category_rows]))),
        "q60_views": round(float(np.mean([item[2] for item in category_rows]))),
        "status": "other_category_mean_estimate",
        "topic_estimation_method": "arithmetic_mean_of_known_category_predictions",
    }


def extract_unique_hashtags(title: str) -> list[str]:
    """依標題中的 # 標籤取得去重後清單，保留原始大小寫供輸出檢查。"""
    raw_tags = re.findall(r"#([^\s#|｜]+)", str(title or ""))
    result = []
    seen = set()
    for raw in raw_tags:
        cleaned = unicodedata.normalize("NFKC", raw).strip().rstrip("，,。.!！?？;；:：、")
        key = normalize_hashtag(cleaned)
        if key and key not in seen:
            seen.add(key)
            result.append(cleaned)
    return result


def _save_market_snapshot() -> pd.DataFrame:
    """另存使用者提供的市場表；不覆蓋 cleaned_data.csv 或其他原始資料。"""
    frame = pd.DataFrame(MARKET_SNAPSHOT)
    frame["hashtag_key"] = frame["hashtag"].map(normalize_hashtag)
    frame["market_data_source"] = MARKET_DATA_SOURCE
    frame["search_date"] = "unknown_not_provided"
    frame["recorded_date"] = MARKET_DATA_RECORDED_DATE
    frame["region_code"] = "unknown_not_provided"
    frame["search_conditions"] = "unknown_not_provided"
    frame.to_csv(MARKET_SNAPSHOT_PATH, index=False, encoding="utf-8-sig")
    return frame


def aggregate_market_features(tags: list[str], market_by_tag: dict[str, dict]) -> dict:
    """以已匹配標籤的市場數值中位數彙整；未匹配值維持 NaN，不填 0。"""
    matches = [market_by_tag[normalize_hashtag(tag)] for tag in tags if normalize_hashtag(tag) in market_by_tag]
    unmatched = [tag for tag in tags if normalize_hashtag(tag) not in market_by_tag]
    search_values = [float(row["market_search_estimate"]) for row in matches]
    view_values = [float(row["market_median_views"]) for row in matches]
    tag_count = len(tags)
    matched_count = len(matches)
    return {
        "market_search_estimate": float(np.median(search_values)) if search_values else np.nan,
        "market_median_views": float(np.median(view_values)) if view_values else np.nan,
        "matched_market_hashtag_count": matched_count,
        "market_match_ratio": matched_count / tag_count if tag_count else 0.0,
        "unmatched_market_hashtags": " | ".join(unmatched),
    }


def combine_hashtag_utility(tags: list[str], utility_by_tag: dict[str, float]) -> dict:
    """以品質分數相加並封頂：新增有效標籤只增加或維持總分，不會稀釋既有分數。"""
    scores = [float(utility_by_tag[normalize_hashtag(tag)]) for tag in tags
              if normalize_hashtag(tag) in utility_by_tag]
    if not scores:
        return {"hashtag_utility_score": np.nan, "hashtag_quality_match_count": 0}
    bounded = [min(1.0, max(0.0, score)) for score in scores]
    combined = min(1.0, sum(bounded) / 8.0)
    return {
        "hashtag_utility_score": combined,
        "hashtag_quality_match_count": len(scores),
    }


def hashtag_utility_log_bonus(utility_score: float) -> float:
    """Convert 0–1 utility to a provisional positive log-view bonus, capped at 0.10."""
    return HASHTAG_UTILITY_MAX_LOG_BONUS * min(1.0, max(0.0, float(utility_score)))


def load_hashtag_quality_snapshot() -> dict[str, float]:
    """讀取 API 樣本或明確標記的合成示例，換算 0–1 品質代理分數。"""
    records = {}
    if TOPIC_MARKET_DATA_PATH.exists():
        with TOPIC_MARKET_DATA_PATH.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                scenario = (row.get("scenario") or "").strip()
                tag = scenario[len("Hashtag #"):].strip() if scenario.startswith("Hashtag #") else ""
                if not tag:
                    query = (row.get("search_query_used") or "").strip()
                    tag = query[1:].strip() if query.startswith("#") else ""
                if not tag:
                    continue
                try:
                    median = float(row.get("sample_view_median", ""))
                    sample_n = int(float(row.get("sample_view_count", "0")))
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(median) or median < 0:
                    continue
                key = normalize_hashtag(tag)
                date_value = row.get("search_date", "")
                previous = records.get(key)
                if previous is None or date_value >= previous["search_date"]:
                    records[key] = {
                        "hashtag": tag,
                        "search_date": date_value,
                        "sample_view_median": median,
                        "sample_view_count": sample_n,
                        "exact_match_rate": row.get("hashtag_exact_match_rate", ""),
                    }
    if HASHTAG_QUALITY_API_RECORD_PATH.exists():
        with HASHTAG_QUALITY_API_RECORD_PATH.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                tag = (row.get("hashtag") or "").strip()
                if not tag:
                    continue
                try:
                    median = float(row.get("sample_view_median", ""))
                    sample_n = int(float(row.get("sample_view_count", "0")))
                    direct_score = float(row.get("quality_score", ""))
                except (TypeError, ValueError):
                    continue
                if not math.isfinite(median) or not math.isfinite(direct_score):
                    continue
                key = normalize_hashtag(tag)
                date_value = row.get("search_date", "")
                previous = records.get(key)
                if previous is None or date_value >= previous["search_date"]:
                    records[key] = {
                        "hashtag": tag,
                        "search_date": date_value,
                        "sample_view_median": median,
                        "sample_view_count": sample_n,
                        "exact_match_rate": row.get("exact_match_rate", ""),
                        "saved_quality_score": min(1.0, max(0.0, direct_score)),
                    }
    if not records and HASHTAG_QUALITY_DEMO_RECORD_PATH.exists():
        with HASHTAG_QUALITY_DEMO_RECORD_PATH.open("r", encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                if row.get("data_source") != "synthetic demo only":
                    continue
                tag = (row.get("hashtag") or "").strip()
                try:
                    median = float(row.get("sample_view_median", ""))
                    sample_n = int(float(row.get("sample_view_count", "0")))
                    direct_score = float(row.get("quality_score", ""))
                except (TypeError, ValueError):
                    continue
                if not tag or not math.isfinite(median) or median < 0 or not math.isfinite(direct_score):
                    continue
                key = normalize_hashtag(tag)
                records[key] = {
                    "hashtag": tag,
                    "search_date": row.get("search_date", ""),
                    "sample_view_median": median,
                    "sample_view_count": sample_n,
                    "exact_match_rate": row.get("exact_match_rate", ""),
                    "saved_quality_score": min(1.0, max(0.0, direct_score)),
                    "synthetic_demo": True,
                }
    if not records:
        pd.DataFrame(columns=[
            "hashtag", "hashtag_key", "search_date", "sample_view_median",
            "sample_view_count", "exact_match_rate", "quality_score", "score_method",
        ]).to_csv(HASHTAG_QUALITY_PATH, index=False, encoding="utf-8-sig")
        return {}
    log_view_reference = math.log1p(1_000_000)
    output = []
    result = {}
    for key, row in records.items():
        view_strength = min(1.0, math.log1p(row["sample_view_median"]) / log_view_reference)
        support_strength = min(row["sample_view_count"] / 10.0, 1.0)
        if row.get("synthetic_demo"):
            quality = row["saved_quality_score"]
            score_method = "synthetic_demo_score_not_youtube_api"
        elif "saved_quality_score" in row:
            quality = row["saved_quality_score"]
            score_method = "saved_current_api_hashtag_utility_score"
        else:
            try:
                exact_rate = float(row["exact_match_rate"])
                if not math.isfinite(exact_rate):
                    raise ValueError
                quality = 0.55 * view_strength + 0.25 * min(1.0, max(0.0, exact_rate)) + 0.20 * support_strength
                score_method = "0.55*log_median_views_vs_1m_reference+0.25*exact_hashtag_match_rate+0.20*sample_support"
            except (TypeError, ValueError):
                quality = 0.75 * view_strength + 0.25 * support_strength
                score_method = "0.75*log_median_views_vs_1m_reference+0.25*sample_support; exact_match_unavailable"
        row["quality_score"] = min(1.0, max(0.0, quality))
        row["score_method"] = score_method
        result[key] = row["quality_score"]
        output.append({"hashtag": row["hashtag"], "hashtag_key": key, **row})
    pd.DataFrame(output).to_csv(HASHTAG_QUALITY_PATH, index=False, encoding="utf-8-sig")
    return result


def build_integrated_dataset() -> tuple[pd.DataFrame, pd.DataFrame]:
    """從既有清理資料和標題特徵建立獨立的整合特徵表。"""
    history = load_cleaned_data()
    if not TITLE_FEATURES_PATH.exists():
        raise FileNotFoundError(
            f"找不到 {TITLE_FEATURES_PATH}；請先執行 python 專案/agent/title_analysis.py。"
        )
    title_features = pd.read_csv(TITLE_FEATURES_PATH, encoding="utf-8-sig")
    if len(title_features) != len(history) or not title_features["title"].equals(history["title"]):
        raise ValueError("title_features.csv 與 cleaned_data.csv 的標題或順序不同；請先重建標題特徵。")

    market = _save_market_snapshot()
    market_by_tag = market.set_index("hashtag_key").to_dict(orient="index")
    hashtag_utility_by_tag = load_hashtag_quality_snapshot()
    rows = []
    known_categories = set(title_features["main_topic"].dropna().astype(str))

    for index, historical_row in history.iterrows():
        title_row = title_features.iloc[index]
        tags = extract_unique_hashtags(historical_row["title"])
        market_fields = aggregate_market_features(tags, market_by_tag)
        utility_fields = combine_hashtag_utility(tags, hashtag_utility_by_tag)
        original_topic = str(title_row.get("main_topic", "")).strip()
        topic_category = original_topic if original_topic in known_categories else TOPIC_CATEGORY_OTHER
        rows.append({
            "title": historical_row["title"],
            "upload_date": historical_row["upload_date"],
            "duration_sec": float(historical_row["duration_sec"]),
            "upload_weekday": int(historical_row["upload_weekday"]),
            "is_weekend": int(historical_row["upload_weekday"] >= 5),
            "hashtags": " | ".join(tags),
            "hashtag_count": len(tags),
            "topic_category": topic_category,
            "topic_category_method": "existing_rule_based_title_features; not LLM-reviewed",
            "topic_category_reason": title_row.get("classification_reason", ""),
            "topic_category_confidence": title_row.get("topic_confidence", "unknown"),
            **market_fields,
            **utility_fields,
            "views_7d": float(historical_row["views_7d"]),
            "views_30d": float(historical_row["views_30d"]),
            "log_views_7d": float(historical_row["log_views_7d"]),
            "log_views_30d": float(historical_row["log_views_30d"]),
        })

    result = pd.DataFrame(rows)
    result.to_csv(INTEGRATED_DATA_PATH, index=False, encoding="utf-8-sig")
    return result, market


def make_model_pipeline(feature_names: list[str], topic_categories: list[str] | None = None) -> Pipeline:
    """建立含折內補值、標準化及 One-Hot Encoding 的迴歸流程。"""
    numeric_features = [name for name in feature_names if name != "topic_category"]
    transformers = []
    if numeric_features:
        numeric_pipeline = Pipeline([
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
        ])
        transformers.append(("numeric", numeric_pipeline, numeric_features))
    if "topic_category" in feature_names:
        category_pipeline = Pipeline([
            ("one_hot", OneHotEncoder(
                categories=[topic_categories] if topic_categories else "auto",
                drop="first",
                handle_unknown="ignore",
            )),
        ])
        transformers.append(("topic", category_pipeline, ["topic_category"]))

    preprocess = ColumnTransformer(transformers=transformers, remainder="drop")
    return Pipeline([
        ("preprocess", preprocess),
        ("regression", LinearRegression()),
    ])


def _evaluate_baseline(data: pd.DataFrame, target_name: str, method: str) -> tuple[dict, pd.DataFrame]:
    records = []
    y_log = data[target_name]
    raw_target = "views_7d" if target_name.endswith("7d") else "views_30d"
    for train_index, test_index in LeaveOneOut().split(data):
        test_row = int(test_index[0])
        y_train = y_log.iloc[train_index]
        predicted_log = float(y_train.median() if method == "median" else y_train.mean())
        actual_raw = float(data[raw_target].iloc[test_row])
        predicted_raw = log_to_views(predicted_log)
        records.append({
            "model": f"Baseline ({method})",
            "target": target_name,
            "row_index": test_row,
            "title": data["title"].iloc[test_row],
            "actual_views": actual_raw,
            "predicted_views": predicted_raw,
            "residual_views": actual_raw - predicted_raw,
            "actual_log": float(y_log.iloc[test_row]),
            "predicted_log": predicted_log,
        })
    frame = pd.DataFrame(records)
    return _metric_row(frame, f"Baseline ({method})", target_name, "training-fold log target constant"), frame


def _metric_row(predictions: pd.DataFrame, model_name: str, target_name: str, features: str) -> dict:
    actual = predictions["actual_views"]
    predicted = predictions["predicted_views"]
    residual = predictions["residual_views"]
    return {
        "model": model_name,
        "model_status": (
            "experimental_market_data_time_leakage" if model_name == "Integrated Model 5"
            else "experimental_additive_api_quality_bonus_time_leakage" if model_name == "Integrated Model 6"
            else "formal_historical_features"
        ),
        "target": target_name,
        "features": features,
        "n_samples": len(predictions),
        "mae": float(np.mean(np.abs(actual - predicted))),
        "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
        "r2_loocv_raw": float(r2_score(actual, predicted)),
        "mean_residual_views": float(residual.mean()),
        "median_absolute_error_views": float(np.median(np.abs(residual))),
    }


def evaluate_integrated_models(data: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """用完全相同 LOOCV folds 評估兩個目標下的五個整合模型與 Baseline。"""
    metrics = []
    prediction_frames = []
    residual_quantiles = {}
    fitted_models = {}
    model_status = {}

    for target_name in ["log_views_7d", "log_views_30d"]:
        topic_categories = sorted(set(data["topic_category"].dropna().astype(str)) | {TOPIC_CATEGORY_OTHER})
        raw_target = "views_7d" if target_name.endswith("7d") else "views_30d"
        for method in ["median", "mean"]:
            metric, frame = _evaluate_baseline(data, target_name, method)
            metrics.append(metric)
            prediction_frames.append(frame)

        for model_name, feature_names in INTEGRATED_MODEL_FEATURES.items():
            if model_name == "Integrated Model 6":
                base_frame = next(
                    frame for frame in prediction_frames
                    if not frame.empty
                    and frame.iloc[0]["model"] == "Integrated Model 3"
                    and frame.iloc[0]["target"] == target_name
                ).copy()
                quality = data["hashtag_utility_score"].fillna(0.0)
                for index, prediction in base_frame.iterrows():
                    score = float(quality.iloc[int(prediction["row_index"])])
                    bonus = hashtag_utility_log_bonus(score)
                    predicted_log = float(prediction["predicted_log"]) + bonus
                    predicted_views = log_to_views(predicted_log)
                    actual_views = float(prediction["actual_views"])
                    actual_log = float(prediction["actual_log"])
                    base_frame.loc[index, "model"] = model_name
                    base_frame.loc[index, "predicted_log"] = predicted_log
                    base_frame.loc[index, "residual_log"] = actual_log - predicted_log
                    base_frame.loc[index, "predicted_views"] = predicted_views
                    base_frame.loc[index, "residual_views"] = actual_views - predicted_views
                frame = base_frame
                metric = _metric_row(frame, model_name, target_name, ", ".join(feature_names))
                quality_count = int(data["hashtag_utility_score"].notna().sum())
                quality_variety = int(data["hashtag_utility_score"].dropna().nunique())
                if quality_count < 5 or quality_variety < 2:
                    metric["model_status"] = "experimental_additive_bonus_insufficient_api_quality_coverage"
                metrics.append(metric)
                prediction_frames.append(frame)
                residual_quantiles[(model_name, target_name)] = (
                    float(frame["residual_log"].quantile(0.40)),
                    float(frame["residual_log"].quantile(0.60)),
                )
                fitted_models[(model_name, target_name)] = fitted_models[("Integrated Model 3", target_name)]
                model_status[(model_name, target_name)] = metric["model_status"]
                continue
            records = []
            x = data[feature_names]
            y_log = data[target_name]
            for train_index, test_index in LeaveOneOut().split(data):
                test_row = int(test_index[0])
                estimator = make_model_pipeline(feature_names, topic_categories)
                estimator.fit(x.iloc[train_index], y_log.iloc[train_index])
                predicted_log = float(estimator.predict(x.iloc[[test_row]])[0])
                actual_log = float(y_log.iloc[test_row])
                predicted_views = log_to_views(predicted_log)
                actual_views = float(data[raw_target].iloc[test_row])
                records.append({
                    "model": model_name,
                    "target": target_name,
                    "row_index": test_row,
                    "title": data["title"].iloc[test_row],
                    "actual_views": actual_views,
                    "predicted_views": predicted_views,
                    "residual_views": actual_views - predicted_views,
                    "actual_log": actual_log,
                    "predicted_log": predicted_log,
                    "residual_log": actual_log - predicted_log,
                })
            frame = pd.DataFrame(records)
            metric = _metric_row(frame, model_name, target_name, ", ".join(feature_names))
            metrics.append(metric)
            prediction_frames.append(frame)
            residual_quantiles[(model_name, target_name)] = (
                float(frame["residual_log"].quantile(0.40)),
                float(frame["residual_log"].quantile(0.60)),
            )
            fitted = make_model_pipeline(feature_names, topic_categories)
            fitted.fit(x, y_log)
            fitted_models[(model_name, target_name)] = fitted
            model_status[(model_name, target_name)] = metric["model_status"]

    metrics_frame = pd.DataFrame(metrics)
    for target_name in metrics_frame["target"].unique():
        target_mask = metrics_frame["target"] == target_name
        model1 = metrics_frame.loc[
            target_mask & (metrics_frame["model"] == "Integrated Model 1"), "mae"
        ].iloc[0]
        model1_rmse = metrics_frame.loc[
            target_mask & (metrics_frame["model"] == "Integrated Model 1"), "rmse"
        ].iloc[0]
        metrics_frame.loc[target_mask, "mae_change_vs_integrated_model1"] = metrics_frame.loc[target_mask, "mae"] - model1
        metrics_frame.loc[target_mask, "rmse_change_vs_integrated_model1"] = metrics_frame.loc[target_mask, "rmse"] - model1_rmse

    return metrics_frame, pd.concat(prediction_frames, ignore_index=True), {
        "fitted_models": fitted_models,
        "residual_quantiles": residual_quantiles,
        "model_status": model_status,
    }


class IntegratedPredictor:
    """可重複用於原型情境比較的整合模型；建構時只訓練一次。"""

    def __init__(self, data: pd.DataFrame, fitted: dict):
        self.data = data
        self.fitted_models = fitted["fitted_models"]
        self.residual_quantiles = fitted["residual_quantiles"]
        self.known_categories = set(data["topic_category"].dropna().astype(str))
        quality_values = data["hashtag_utility_score"].dropna() if "hashtag_utility_score" in data else pd.Series(dtype=float)
        self.quality_training_usable = len(quality_values) >= 5 and quality_values.nunique() >= 2

        market = pd.read_csv(MARKET_SNAPSHOT_PATH, encoding="utf-8-sig")
        self.market_by_tag = market.set_index("hashtag_key").to_dict(orient="index")
        try:
            quality = pd.read_csv(HASHTAG_QUALITY_PATH, encoding="utf-8-sig")
            self.hashtag_utility_by_tag = dict(zip(quality["hashtag_key"], quality["quality_score"]))
        except (FileNotFoundError, KeyError):
            self.hashtag_utility_by_tag = {}

    def predict(
        self,
        duration_sec: float,
        upload_weekday: int,
        hashtags: list[str],
        topic_category: str,
        hashtag_utility_by_tag: dict[str, float] | None = None,
    ) -> dict:
        tags = []
        seen = set()
        for tag in hashtags:
            key = normalize_hashtag(tag)
            if key and key not in seen:
                seen.add(key)
                tags.append(str(tag).lstrip("#").strip())
        category = map_topic_category(topic_category, self.known_categories)
        topic_is_unseen = category == TOPIC_CATEGORY_OTHER
        market_features = aggregate_market_features(tags, self.market_by_tag)
        utility_map = dict(self.hashtag_utility_by_tag)
        if hashtag_utility_by_tag:
            utility_map.update({
                normalize_hashtag(tag): float(score)
                for tag, score in hashtag_utility_by_tag.items()
            })
        utility_features = combine_hashtag_utility(tags, utility_map)
        row = pd.DataFrame([{
            "duration_sec": float(duration_sec),
            "is_weekend": int(upload_weekday >= 5),
            "hashtag_count": len(tags),
            "topic_category": category,
            "market_search_estimate": market_features["market_search_estimate"],
            "market_median_views": market_features["market_median_views"],
            **utility_features,
        }])
        result = {}
        for model_name in INTEGRATED_MODEL_FEATURES:
            model_row = {}
            for target_name in ["log_views_7d", "log_views_30d"]:
                if model_name == "Integrated Model 5" and market_features["matched_market_hashtag_count"] == 0:
                    model_row[target_name] = {"status": "unavailable_no_market_match"}
                    continue
                if model_name == "Integrated Model 6" and not self.quality_training_usable:
                    model_row[target_name] = {"status": "unavailable_insufficient_training_api_quality"}
                    continue
                if model_name == "Integrated Model 6" and utility_features["hashtag_quality_match_count"] == 0:
                    model_row[target_name] = {"status": "unavailable_no_matching_api_tag_quality"}
                    continue
                estimator = self.fitted_models[(model_name, target_name)]
                features = INTEGRATED_MODEL_FEATURES[model_name]
                log_bonus = 0.0
                if model_name == "Integrated Model 6":
                    estimator = self.fitted_models[("Integrated Model 3", target_name)]
                    features = INTEGRATED_MODEL_FEATURES["Integrated Model 3"]
                    log_bonus = hashtag_utility_log_bonus(utility_features["hashtag_utility_score"])
                q40, q60 = self.residual_quantiles[(model_name, target_name)]
                if topic_is_unseen and "topic_category" in features and self.known_categories:
                    # 「其他」沒有訓練列：逐一代入已知主題，對各類別的觀看估計取算術平均。
                    # 區間端點也分別平均，保持這個簡易估計的定義一致。
                    estimate = predict_other_category_mean(
                        estimator,
                        row[features],
                        features,
                        sorted(self.known_categories - {TOPIC_CATEGORY_OTHER}),
                        q40,
                        q60,
                        log_bonus=log_bonus,
                    )
                    if estimate:
                        if model_name == "Integrated Model 5":
                            estimate["status"] = "experimental_market_data_time_leakage_other_category_mean_estimate"
                        elif model_name == "Integrated Model 6":
                            estimate["status"] = "experimental_additive_api_quality_bonus_other_category_mean_estimate"
                        model_row[target_name] = estimate
                        continue
                predicted_log = float(estimator.predict(row[features])[0]) + log_bonus
                model_row[target_name] = {
                    "point_estimate_views": round(log_to_views(predicted_log)),
                    "q40_views": round(log_to_views(predicted_log + q40)),
                    "q60_views": round(log_to_views(predicted_log + q60)),
                    "status": (
                        "experimental_market_data_time_leakage" if model_name == "Integrated Model 5"
                        else "experimental_additive_api_quality_bonus_time_leakage" if model_name == "Integrated Model 6"
                        else "formal_historical_features"
                    ),
                }
            result[model_name] = model_row
        return {
            "topic_category_used": category,
            "topic_was_unseen": topic_is_unseen,
            "unknown_topic_estimation": (
                "known_category_prediction_mean" if topic_is_unseen else "historical_category_coefficient"
            ),
            "hashtag_count": len(tags),
            "hashtags": tags,
            **market_features,
            **utility_features,
            "predictions": result,
        }


def build_feature_summary(data: pd.DataFrame) -> pd.DataFrame:
    """輸出可讀的特徵樣本數與描述性摘要。"""
    rows = []
    for feature in ["duration_sec", "upload_weekday", "hashtag_count", "hashtag_utility_score", "hashtag_quality_match_count", "market_search_estimate", "market_median_views"]:
        values = data[feature]
        rows.append({
            "feature": feature,
            "n": int(values.notna().sum()),
            "missing": int(values.isna().sum()),
            "mean": float(values.mean()) if values.notna().any() else np.nan,
            "median": float(values.median()) if values.notna().any() else np.nan,
            "min": float(values.min()) if values.notna().any() else np.nan,
            "max": float(values.max()) if values.notna().any() else np.nan,
        })
    return pd.DataFrame(rows)


def build_report(data: pd.DataFrame, metrics: pd.DataFrame) -> str:
    """產生可交付的模型與資料限制摘要。"""
    counts = data["topic_category"].value_counts(dropna=False)
    market_match = int(data["matched_market_hashtag_count"].sum())
    total_tag_count = int(data["hashtag_count"].sum())
    match_ratio = market_match / total_tag_count if total_tag_count else 0.0
    lines = [
        "# YouTube Shorts 整合特徵模型分析報告",
        "",
        f"資料樣本：{len(data)} 部 Shorts。",
        "主題分類來源：現有 title_features.csv 的純 Python 規則標籤；不是本次 OpenAI LLM 審核。",
        "",
        "## 主題類別樣本數",
        "",
    ]
    lines.extend(f"- {category}：{count} 部" for category, count in counts.items())
    lines.extend([
        "",
        "## Hashtag 市場匹配",
        "",
        f"歷史 Hashtag 總數（每部去重後）：{total_tag_count}",
        f"匹配至使用者提供市場表的 Hashtag 次數：{market_match}",
        f"匹配比例：{match_ratio:.1%}",
        f"未匹配標籤總次數：{total_tag_count - market_match}（逐部標籤清單見 integrated_features.csv）",
        f"市場表來源：{MARKET_DATA_SOURCE}",
        "市場表原始搜尋日期、地區與條件未提供；recorded_date 只是本專案收到資料的日期，不是實際搜尋日期。",
        "",
        "## Hashtag 品質效用 Model 6",
        "",
        "每個標籤的 API 品質分數 q_h 介於 0 到 1：有觀看中位數時，以 0.55 × min(1, log(1+中位觀看)/log(1+1,000,000))；公開標題精確含該 Hashtag 的比例乘 0.25；候選樣本支撐度 min(觀看樣本數/10, 1) 乘 0.20。缺少某元件時，剩餘權重重新正規化。",
        "一組標籤的效用 U = min(1, Σq_h / 8)。每個有品質資料的標籤只增加效用或在上限處不再增加，不會因加入新標籤而稀釋舊標籤分數。Model 6 以不含 Hashtag 數量的 Model 3 預測為基礎，再加上 0.10 × U 的 log1p 觀看加成；U=1 時預測約增加 10.5%。此係數是暫定規則，並非由 27 筆資料估計。",
        "品質資料來自目前 YouTube API 搜尋樣本，回填至歷史列會有時間資訊洩漏；Model 6 只屬探索性模型，不能證明 Hashtag 造成觀看提升。若無標籤 API 品質紀錄，Model 6 對該新方案會標為無法估計。",
        "",
        "## LOOCV 模型指標",
        "",
    ])
    columns = [
        "model", "model_status", "target", "n_samples", "mae", "rmse",
        "mae_change_vs_integrated_model1", "rmse_change_vs_integrated_model1", "r2_loocv_raw",
    ]
    lines.append("| " + " | ".join(columns) + " |")
    lines.append("| " + " | ".join(["---"] * len(columns)) + " |")
    for _, row in metrics[columns].iterrows():
        values = []
        for column in columns:
            value = row[column]
            values.append(f"{value:+.2f}" if column.endswith("vs_integrated_model1") else (
                f"{value:.2f}" if isinstance(value, (float, np.floating)) else str(value)
            ))
        lines.append("| " + " | ".join(values) + " |")
    lines.extend([
        "",
        "## 解讀限制",
        "",
        "- 樣本只有 27 部，類別稀少時係數及折外預測容易不穩。",
        "- Hashtag 數量是標題中去重後的標籤數；不代表標籤品質或因果效果。",
        "- 主題欄位來自舊規則分類；分類可能有主觀誤差，且歷史資料沒有影片內容描述。",
        "- 搜尋估計不是精確搜尋量；市場樣本中位觀看不代表使用標籤會帶來相同觀看。",
        "- Model 5 使用目前提供的市場表回填歷史影片，存在時間資訊洩漏，只能作探索性比較。",
        "- Model 5 的 MAE/RMSE 即使較低，也不能證明市場特徵能改善未來預測。",
        "- 新主題映射至其他；由於沒有其他類別訓練樣本，Integrated Model 3～5 對其他使用已知主題類別預測的算術平均，屬簡易替代估計，不是學得的其他類別係數。",
    ])
    return "\n".join(lines) + "\n"


def main() -> None:
    data, market = build_integrated_dataset()
    metrics, predictions, fitted = evaluate_integrated_models(data)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    metrics.to_csv(OUTPUT_DIR / "integrated_model_metrics.csv", index=False, encoding="utf-8-sig")
    predictions.to_csv(OUTPUT_DIR / "integrated_loocv_predictions.csv", index=False, encoding="utf-8-sig")
    build_feature_summary(data).to_csv(OUTPUT_DIR / "integrated_feature_summary.csv", index=False, encoding="utf-8-sig")
    report = build_report(data, metrics)
    (OUTPUT_DIR / "integrated_model_report.md").write_text(report, encoding="utf-8")

    print("=== 整合特徵資料 ===")
    print(f"樣本數：{len(data)}；主題類別：\n{data['topic_category'].value_counts().to_string()}")
    print(f"Hashtag 市場匹配比例：{data['matched_market_hashtag_count'].sum()}/{data['hashtag_count'].sum()} = {data['matched_market_hashtag_count'].sum() / max(1, data['hashtag_count'].sum()):.1%}")
    print("\n=== LOOCV 比較（7 日／30 日分開）===")
    print(metrics[[
        "model", "model_status", "target", "n_samples", "mae", "rmse",
        "mae_change_vs_integrated_model1", "rmse_change_vs_integrated_model1", "r2_loocv_raw",
    ]].to_string(index=False))
    print("\nModel 5 使用目前市場表回填歷史影片，僅供探索；不可視為無時間洩漏的正式模型。")
    print(f"\n輸出：{INTEGRATED_DATA_PATH}")
    print(f"市場快照：{MARKET_SNAPSHOT_PATH}（來源日期未知，另列記錄日期）")
    print(f"報告：{OUTPUT_DIR / 'integrated_model_report.md'}")


if __name__ == "__main__":
    main()
