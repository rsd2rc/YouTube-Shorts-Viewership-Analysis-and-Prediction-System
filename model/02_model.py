"""階段二：基礎迴歸模型訓練、LOOCV 評估與結果匯出。

保留原本的 Model 1～4 編號與架構：
- Model 1: 7 日 log 觀看 ~ duration_sec
- Model 2: 7 日 log 觀看 ~ duration_sec + is_weekend
- Model 3: 30 日 log 觀看 ~ duration_sec
- Model 4: 30 日 log 觀看 ~ duration_sec + is_weekend

並同時列出兩種 Baseline 方便對照：
- Baseline (Median): 訓練集 log 觀看的中位數（與原版程式一致）
- Baseline (Mean):   訓練集 log 觀看的平均數（對照企劃規格書文字）

所有輸出存至 專案/output/，不會修改 cleaned_data.csv。
"""

import numpy as np
import pandas as pd
import sys
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import LeaveOneOut

from features import (
    MODEL_SPECS,
    OUTPUT_DIR,
    load_cleaned_data,
    log_to_views,
    summarize_historical_data,
)


def evaluate_baseline_loocv(
    df: pd.DataFrame,
    period: str,
    target_col: str,
    raw_target_col: str,
    method: str,
) -> tuple[dict, pd.DataFrame]:
    """用 LOOCV 評估常數 Baseline（median 或 mean，於 log1p 尺度計算）。"""
    loo = LeaveOneOut()
    y_log = df[target_col]
    model_label = f"Baseline {period} ({method.capitalize()})"
    records = []

    for train_idx, test_idx in loo.split(df):
        y_train = y_log.iloc[train_idx]
        i_test = test_idx[0]

        pred_log = float(np.median(y_train)) if method == "median" else float(np.mean(y_train))
        true_log = float(y_log.iloc[i_test])
        true_raw = float(df[raw_target_col].iloc[i_test])
        pred_raw = log_to_views(pred_log)

        records.append(
            {
                "model": model_label,
                "period": period,
                "row_index": int(i_test),
                "upload_date": df["upload_date"].iloc[i_test],
                "title": df["title"].iloc[i_test],
                "actual_views": round(true_raw, 2),
                "predicted_views": round(pred_raw, 2),
                "error_raw": round(true_raw - pred_raw, 2),
                "abs_error_raw": round(abs(true_raw - pred_raw), 2),
                "actual_log": true_log,
                "predicted_log": pred_log,
                "residual_log": true_log - pred_log,
            }
        )

    pred_df = pd.DataFrame(records)
    metrics = _build_metric_row(
        model_label=model_label,
        period=period,
        features_text=f"log1p {method}",
        pred_df=pred_df,
        r2_insample_log1p=np.nan,
    )
    return metrics, pred_df


def evaluate_linear_loocv(
    df: pd.DataFrame,
    model_name: str,
    spec: dict,
) -> tuple[dict, pd.DataFrame, dict]:
    """訓練全資料線性迴歸取得係數，並以相同 LOOCV 切分評估樣本外誤差。"""
    period = spec["period"]
    target_col = spec["target"]
    raw_target_col = spec["raw_target"]
    feature_cols = spec["features"]

    X = df[feature_cols]
    y_log = df[target_col]

    # 1. 全資料擬合（供檢視係數、樣本內 R² 與共線性）
    full_model = LinearRegression()
    full_model.fit(X, y_log)
    r2_insample = float(full_model.score(X, y_log))

    coef_row = {
        "model": model_name,
        "period": period,
        "intercept": round(float(full_model.intercept_), 6),
    }
    for col, coef in zip(feature_cols, full_model.coef_):
        coef_row[f"coef_{col}"] = round(float(coef), 6)

    # 簡單共線性指標（特徵數 >= 2 時計算相關係數）
    if len(feature_cols) == 2:
        corr = float(X[feature_cols[0]].corr(X[feature_cols[1]]))
        coef_row["feature_corr"] = round(corr, 6)
    else:
        coef_row["feature_corr"] = np.nan

    # 2. LOOCV 交叉驗證
    loo = LeaveOneOut()
    records = []
    for train_idx, test_idx in loo.split(X):
        i_test = test_idx[0]
        model = LinearRegression()
        model.fit(X.iloc[train_idx], y_log.iloc[train_idx])

        pred_log = float(model.predict(X.iloc[test_idx])[0])
        true_log = float(y_log.iloc[i_test])
        true_raw = float(df[raw_target_col].iloc[i_test])
        pred_raw = log_to_views(pred_log)

        records.append(
            {
                "model": model_name,
                "period": period,
                "row_index": int(i_test),
                "upload_date": df["upload_date"].iloc[i_test],
                "title": df["title"].iloc[i_test],
                "actual_views": round(true_raw, 2),
                "predicted_views": round(pred_raw, 2),
                "error_raw": round(true_raw - pred_raw, 2),
                "abs_error_raw": round(abs(true_raw - pred_raw), 2),
                "actual_log": true_log,
                "predicted_log": pred_log,
                "residual_log": true_log - pred_log,
            }
        )

    pred_df = pd.DataFrame(records)
    metrics = _build_metric_row(
        model_label=model_name,
        period=period,
        features_text=", ".join(feature_cols),
        pred_df=pred_df,
        r2_insample_log1p=r2_insample,
    )
    return metrics, pred_df, coef_row


def _build_metric_row(
    model_label: str,
    period: str,
    features_text: str,
    pred_df: pd.DataFrame,
    r2_insample_log1p: float,
) -> dict:
    """統一計算所有評估指標，明確區分樣本內與 LOOCV 樣本外尺度。"""
    y_true_raw = pred_df["actual_views"]
    y_pred_raw = pred_df["predicted_views"]
    y_true_log = pred_df["actual_log"]
    y_pred_log = pred_df["predicted_log"]

    mae = float(mean_absolute_error(y_true_raw, y_pred_raw))
    rmse = float(np.sqrt(mean_squared_error(y_true_raw, y_pred_raw)))
    mean_actual = float(np.mean(y_true_raw))
    mae_ratio_pct = (mae / mean_actual) * 100 if mean_actual > 0 else np.nan

    residuals_log = pred_df["residual_log"]

    return {
        "model": model_label,
        "period": period,
        "features": features_text,
        "n_samples": len(pred_df),
        "r2_insample_log1p": round(r2_insample_log1p, 6) if pd.notna(r2_insample_log1p) else np.nan,
        "r2_loocv_log1p": round(float(r2_score(y_true_log, y_pred_log)), 6),
        "r2_loocv_raw": round(float(r2_score(y_true_raw, y_pred_raw)), 6),
        "mae_raw": round(mae, 2),
        "rmse_raw": round(rmse, 2),
        "mae_ratio_pct": round(mae_ratio_pct, 2),
        "log_resid_std": round(float(residuals_log.std(ddof=1)), 6),
        "log_resid_q10": round(float(residuals_log.quantile(0.10)), 6),
        "log_resid_q90": round(float(residuals_log.quantile(0.90)), 6),
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    df = load_cleaned_data()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=== 1. 歷史資料基本檢查 ===")
    print(f"樣本數：{len(df)} 筆，欄位數：{len(df.columns)} 欄")
    print(f"平日 / 週末筆數：\n{df['is_weekend'].value_counts().sort_index().rename({0: '平日(0-4)', 1: '週末(5-6)'}).to_string()}")
    summary_df = summarize_historical_data(df)
    print("\n描述性統計：")
    print(summary_df.to_string(index=False))

    metrics_rows = []
    coef_rows = []
    pred_frames = []

    # 7 日 Baseline（Median & Mean）與 Model 1～2
    for method in ["median", "mean"]:
        m, p = evaluate_baseline_loocv(df, "7d", "log_views_7d", "views_7d", method)
        metrics_rows.append(m)
        pred_frames.append(p)

    for name in ["Model 1", "Model 2"]:
        m, p, c = evaluate_linear_loocv(df, name, MODEL_SPECS[name])
        metrics_rows.append(m)
        pred_frames.append(p)
        coef_rows.append(c)

    # 30 日 Baseline（Median & Mean）與 Model 3～4
    for method in ["median", "mean"]:
        m, p = evaluate_baseline_loocv(df, "30d", "log_views_30d", "views_30d", method)
        metrics_rows.append(m)
        pred_frames.append(p)

    for name in ["Model 3", "Model 4"]:
        m, p, c = evaluate_linear_loocv(df, name, MODEL_SPECS[name])
        metrics_rows.append(m)
        pred_frames.append(p)
        coef_rows.append(c)

    metrics_df = pd.DataFrame(metrics_rows)
    coef_df = pd.DataFrame(coef_rows)
    all_preds_df = pd.concat(pred_frames, ignore_index=True)

    # 匯出結果
    summary_path = OUTPUT_DIR / "data_summary.csv"
    metrics_path = OUTPUT_DIR / "model_metrics.csv"
    coef_path = OUTPUT_DIR / "model_coefficients.csv"
    preds_path = OUTPUT_DIR / "loocv_predictions.csv"

    summary_df.to_csv(summary_path, index=False, encoding="utf-8-sig")
    metrics_df.to_csv(metrics_path, index=False, encoding="utf-8-sig")
    coef_df.to_csv(coef_path, index=False, encoding="utf-8-sig")
    all_preds_df.to_csv(preds_path, index=False, encoding="utf-8-sig")

    print("\n=== 2. 模型係數與共線性（log1p 尺度）===")
    print(coef_df.to_string(index=False))

    print("\n=== 3. LOOCV 模型評估總表 ===")
    display_cols = [
        "model",
        "features",
        "r2_insample_log1p",
        "r2_loocv_log1p",
        "mae_raw",
        "rmse_raw",
        "mae_ratio_pct",
    ]
    print(metrics_df[display_cols].to_string(index=False))

    print("\n=== 4. 單一極端樣本檢查（誤差最大的前 3 筆）===")
    for model_name in ["Model 1", "Model 3"]:
        top_err = (
            all_preds_df[all_preds_df["model"] == model_name]
            .sort_values("abs_error_raw", ascending=False)
            .head(3)[["upload_date", "actual_views", "predicted_views", "error_raw", "title"]]
        )
        print(f"\n[{model_name}]")
        print(top_err.to_string(index=False))

    print("\n=== 5. 已匯出檔案 ===")
    print(f"- {summary_path}")
    print(f"- {metrics_path}")
    print(f"- {coef_path}")
    print(f"- {preds_path}")


if __name__ == "__main__":
    main()
