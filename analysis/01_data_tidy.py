import argparse
from pathlib import Path
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = PROJECT_DIR / "data" / "cleaned_data_rebuilt.csv"

parser = argparse.ArgumentParser(description="整理 YouTube Studio 匯出的 Excel 資料")
parser.add_argument("--input", required=True, type=Path, help="YouTube Studio 原始 Excel 檔案路徑")
parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                    help=f"清理後另存路徑（預設：{DEFAULT_OUTPUT.name}，不覆蓋 cleaned_data.csv）")
args = parser.parse_args()

df = pd.read_excel(args.input)

print(df.head())
print(df.shape)
print(df.columns.tolist())
print(df.dtypes)
print(df.isnull().sum())

df = df.rename(columns={
    "影片標題": "title",
    "影片發布時間": "upload_date",
    "時間長度": "duration_sec",
    "平均觀看比例 (%)": "avg_view_percentage",
    "平均觀看時間": "avg_view_duration_sec",
    "續看觀眾比率 (%)": "stayed_to_watch_rate",
    "喜歡次數": "likes",
    "已新增留言": "comments",
    "觀看次數": "total_views",
    "觀看時間 (小時)": "watch_hours",
    "訂閱人數": "subscribers_gained",
    "縮圖曝光次數": "impressions",
    "縮圖點閱率 (%)": "impressions_ctr",
    "前七日觀看數": "views_7d",
    "前三十日觀看數": "views_30d",
    "前七日與前三十日觀看數之比值": "views_ratio_7d_30d"
})

df["upload_date"] = pd.to_datetime(
    df["upload_date"],
    format="mixed"
)

df["upload_month"] = df["upload_date"].dt.month

df["upload_weekday"] = df["upload_date"].dt.dayofweek

print(df.head())

print(df.dtypes)

print(df.shape)

print((df["views_7d"] <= df["views_30d"]).all())

df["ratio_check"] = df["views_7d"] / df["views_30d"]

df["ratio_difference"] = (
    df["views_ratio_7d_30d"] - df["ratio_check"]
)

print(df[[
    "views_7d",
    "views_30d",
    "views_ratio_7d_30d",
    "ratio_check",
    "ratio_difference"
]].head(10))

print(
    df[["views_7d", "views_30d"]].describe()
)

print(
    df["ratio_check"].describe()
)

print(
    df.sort_values(
        "ratio_check",
        ascending=False
    )[["title", "views_7d", "views_30d", "ratio_check"]]
)
import numpy as np

print("7日觀看數偏態：", df["views_7d"].skew())
print("30日觀看數偏態：", df["views_30d"].skew())

df["log_views_7d"] = np.log1p(df["views_7d"])
df["log_views_30d"] = np.log1p(df["views_30d"])

print("7日觀看數轉換後偏態：", df["log_views_7d"].skew())
print("30日觀看數轉換後偏態：", df["log_views_30d"].skew())


feature_cols = [
    "duration_sec",
    "upload_month",
    "upload_weekday"
]

X = df[feature_cols].copy()

y_7d = df["log_views_7d"].copy()
y_30d = df["log_views_30d"].copy()

print("X：")
print(X.head())

print("\nX shape：", X.shape)
print("y_7d shape：", y_7d.shape)
print("y_30d shape：", y_30d.shape)
print("影片長度統計：")
print(X["duration_sec"].describe())

print("\n發布月份分布：")
print(X["upload_month"].value_counts().sort_index())

print("\n發布星期分布：")
print(X["upload_weekday"].value_counts().sort_index())

args.output.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(args.output, index=False, encoding="utf-8-sig")
print(f"清理資料已另存：{args.output.resolve()}")
print("原始 Excel 與專案/data/cleaned_data.csv 均未覆寫。")
