"""共用資料讀取、檢查與特徵轉換工具（不修改原始資料）。

所有模型訓練、交叉驗證與新影片預測都共用這裡的欄位定義與轉換函式，
避免訓練與預測時的欄位順序或計算方式不一致。
"""

from pathlib import Path
import numpy as np
import pandas as pd

# 專案路徑設定（相對於本檔案所在的 專案/model/ 目錄）
PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_DIR / "data" / "cleaned_data.csv"
OUTPUT_DIR = PROJECT_DIR / "output"

# 維持既有的 Model 1～4 編號，方便對照原本的 R 圖表
MODEL_SPECS = {
    "Model 1": {
        "period": "7d",
        "target": "log_views_7d",
        "raw_target": "views_7d",
        "features": ["duration_sec"],
    },
    "Model 2": {
        "period": "7d",
        "target": "log_views_7d",
        "raw_target": "views_7d",
        "features": ["duration_sec", "is_weekend"],
    },
    "Model 3": {
        "period": "30d",
        "target": "log_views_30d",
        "raw_target": "views_30d",
        "features": ["duration_sec"],
    },
    "Model 4": {
        "period": "30d",
        "target": "log_views_30d",
        "raw_target": "views_30d",
        "features": ["duration_sec", "is_weekend"],
    },
}

REQUIRED_COLUMNS = [
    "title",
    "upload_date",
    "duration_sec",
    "views_7d",
    "views_30d",
    "views_ratio_7d_30d",
    "upload_month",
    "upload_weekday",
    "log_views_7d",
    "log_views_30d",
]

WEEKDAY_NAMES = {
    0: "星期一 (Monday)",
    1: "星期二 (Tuesday)",
    2: "星期三 (Wednesday)",
    3: "星期四 (Thursday)",
    4: "星期五 (Friday)",
    5: "星期六 (Saturday)",
    6: "星期日 (Sunday)",
}


def load_cleaned_data(data_path: Path = DATA_PATH) -> pd.DataFrame:
    """唯讀載入 cleaned_data.csv，檢查必要欄位並建立衍生欄位 is_weekend。"""
    if not data_path.exists():
        raise FileNotFoundError(
            f"找不到資料檔案：{data_path}\n"
            "請確認 專案/data/cleaned_data.csv 是否存在。"
        )

    df = pd.read_csv(data_path, encoding="utf-8-sig")

    missing_cols = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_cols:
        raise ValueError(f"cleaned_data.csv 缺少必要欄位：{missing_cols}")

    if not (df["views_7d"] <= df["views_30d"]).all():
        raise ValueError("資料檢查失敗：存在 views_7d > views_30d 的紀錄。")

    # 只在記憶體中新增 is_weekend，不回寫覆蓋 cleaned_data.csv
    df["is_weekend"] = (df["upload_weekday"] >= 5).astype(int)
    return df


def build_feature_row(
    duration_sec: float,
    upload_weekday: int,
    feature_cols: list[str],
) -> pd.DataFrame:
    """將單筆新影片輸入轉換成與訓練時完全一致的 DataFrame（含欄位順序）。"""
    if duration_sec <= 0:
        raise ValueError("影片長度 duration_sec 必須大於 0 秒。")

    if upload_weekday not in range(7):
        raise ValueError(
            "upload_weekday 必須是 0～6 的整數（0=星期一, ..., 5=星期六, 6=星期日）。"
        )

    row_values = {
        "duration_sec": float(duration_sec),
        "upload_weekday": int(upload_weekday),
        "is_weekend": int(upload_weekday >= 5),
    }

    missing = [col for col in feature_cols if col not in row_values]
    if missing:
        raise ValueError(f"不支援的特徵欄位：{missing}")

    return pd.DataFrame([[row_values[col] for col in feature_cols]], columns=feature_cols)


def log_to_views(log_value: float) -> float:
    """將 log1p 尺度的預測值還原回原始觀看次數，並確保結果不小於 0。"""
    return float(max(0.0, np.expm1(log_value)))


def summarize_historical_data(df: pd.DataFrame) -> pd.DataFrame:
    """整理歷史資料的描述性統計（供檢查與後續報告使用）。"""
    cols = ["duration_sec", "views_7d", "views_30d", "views_ratio_7d_30d", "log_views_7d", "log_views_30d"]
    rows = []
    for col in cols:
        s = df[col]
        rows.append(
            {
                "column": col,
                "count": int(s.count()),
                "missing": int(s.isnull().sum()),
                "mean": round(float(s.mean()), 4),
                "median": round(float(s.median()), 4),
                "std": round(float(s.std()), 4),
                "min": round(float(s.min()), 4),
                "max": round(float(s.max()), 4),
                "skew": round(float(s.skew()), 4),
            }
        )
    return pd.DataFrame(rows)
