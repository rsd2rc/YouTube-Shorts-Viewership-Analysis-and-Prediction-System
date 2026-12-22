"""階段二：新影片觀看次數預測工具（使用與訓練完全一致的特徵轉換）。

功能：
1. 提供函式 predict_new_video(duration_sec, upload_weekday)，供後續 03_ai_agent.py 呼叫。
2. 提供簡單的命令列測試方式：
   - 直接執行互動輸入：python 專案/model/predict.py
   - 帶參數直接預測：  python 專案/model/predict.py --duration 30 --weekday 6

情境區間說明：
採用各模型在 LOOCV 中實際計算出的 log1p 殘差 40% 與 60% 分位數，
加到新預測值後再還原回觀看次數尺度。
這是「探索性 LOOCV 殘差 Q40–Q60 情境區間」，並非正式統計信賴區間，也不保證實際流量。
"""

import argparse
import numpy as np
import pandas as pd
import sys
from sklearn.linear_model import LinearRegression
from sklearn.model_selection import LeaveOneOut

from features import (
    MODEL_SPECS,
    WEEKDAY_NAMES,
    build_feature_row,
    load_cleaned_data,
    log_to_views,
)


def _fit_and_get_residuals(df: pd.DataFrame, spec: dict) -> tuple[LinearRegression, float, float]:
    """擬合模型，並計算該模型在 LOOCV 的 log1p 殘差 q40 與 q60。"""
    X = df[spec["features"]]
    y_log = df[spec["target"]]

    full_model = LinearRegression()
    full_model.fit(X, y_log)

    loo = LeaveOneOut()
    residuals = []
    for train_idx, test_idx in loo.split(X):
        model = LinearRegression()
        model.fit(X.iloc[train_idx], y_log.iloc[train_idx])
        pred_log = float(model.predict(X.iloc[test_idx])[0])
        true_log = float(y_log.iloc[test_idx[0]])
        residuals.append(true_log - pred_log)

    res_series = pd.Series(residuals)
    return full_model, float(res_series.quantile(0.40)), float(res_series.quantile(0.60))


def predict_new_video(duration_sec: float, upload_weekday: int) -> dict:
    """使用現有歷史資料與 Model 1～4 預測新影片 7 日及 30 日觀看數。"""
    df = load_cleaned_data()

    dur_min = float(df["duration_sec"].min())
    dur_max = float(df["duration_sec"].max())
    warnings = []
    if duration_sec < dur_min or duration_sec > dur_max:
        warnings.append(
            f"輸入影片長度 {duration_sec} 秒超出歷史樣本範圍（{dur_min:.0f}～{dur_max:.0f} 秒），"
            "屬外插預測，結果較不穩定。"
        )

    predictions = {}
    for model_name, spec in MODEL_SPECS.items():
        X_new = build_feature_row(duration_sec, upload_weekday, spec["features"])
        model, q40, q60 = _fit_and_get_residuals(df, spec)
        pred_log = float(model.predict(X_new)[0])

        predictions[model_name] = {
            "period": spec["period"],
            "features": spec["features"],
            "predicted_views": round(log_to_views(pred_log)),
            "conservative_views": round(log_to_views(pred_log + q40)),
            "optimistic_views": round(log_to_views(pred_log + q60)),
            "lower_quantile": 0.40,
            "upper_quantile": 0.60,
            "log_resid_q40": round(q40, 4),
            "log_resid_q60": round(q60, 4),
        }

    return {
        "input": {
            "duration_sec": float(duration_sec),
            "upload_weekday": int(upload_weekday),
            "weekday_name": WEEKDAY_NAMES[int(upload_weekday)],
            "is_weekend": int(upload_weekday >= 5),
        },
        "n_training_samples": len(df),
        "interval_method": "探索性 LOOCV log1p 殘差 Q40–Q60 情境區間（非正式統計信賴區間）",
        "warnings": warnings,
        "predictions": predictions,
    }


def print_prediction_report(result: dict) -> None:
    """以好讀格式印出預測結果。"""
    inp = result["input"]
    print("\n=== 新影片觀看數預測結果（僅使用發布前基礎特徵）===")
    print(f"輸入影片長度：{inp['duration_sec']:.0f} 秒")
    print(f"預計發布星期：{inp['weekday_name']}（{'週末' if inp['is_weekend'] else '平日'}）")
    print(f"訓練樣本數：  {result['n_training_samples']} 筆")
    print(f"區間方法：    {result['interval_method']}")

    for w in result["warnings"]:
        print(f"[注意] {w}")

    print("\n模型預測：")
    for name, p in result["predictions"].items():
        feat_str = ", ".join(p["features"])
        print(
            f"  {name} ({p['period']:>3s} | {feat_str:<24s})："
            f"悲觀 Q40～樂觀 Q60：{p['conservative_views']:>6,} ～ {p['optimistic_views']:>6,} 次 | "
            f"點估計 {p['predicted_views']:>6,} 次"
        )

    print(
        "\n提醒：目前模型僅包含影片長度與是否週末，尚未優於單純 Baseline；"
        "預測值僅供研究參考，不代表實際流量保證。"
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="YouTube Shorts 基礎觀看數預測工具")
    parser.add_argument("--duration", type=float, help="影片長度（秒）")
    parser.add_argument(
        "--weekday",
        type=int,
        help="預計發布星期（0=星期一, 1=星期二, ..., 5=星期六, 6=星期日）",
    )
    args = parser.parse_args()

    if args.duration is None:
        duration_sec = float(input("請輸入影片長度（秒，例如 30）：").strip())
    else:
        duration_sec = args.duration

    if args.weekday is None:
        print("星期代號：0=一, 1=二, 2=三, 3=四, 4=五, 5=六, 6=日")
        upload_weekday = int(input("請輸入預計發布星期代號（0～6）：").strip())
    else:
        upload_weekday = args.weekday

    result = predict_new_video(duration_sec, upload_weekday)
    print_prediction_report(result)


if __name__ == "__main__":
    main()
