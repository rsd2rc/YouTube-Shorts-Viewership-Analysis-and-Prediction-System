"""第五階段：逐一評估標題與 Hashtag 特徵的 LOOCV 增量效果。

每次只在既有 Model 2 / Model 4 特徵上增加一個候選特徵，避免 27 筆資料
同時塞入大量變數。結果寫入獨立檔案，不更動基礎模型輸出或 cleaned_data.csv。
"""

from pathlib import Path
import sys
import importlib.util
import sys

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "model"))
sys.path.insert(0, str(PROJECT_DIR / "agent"))

from features import MODEL_SPECS, OUTPUT_DIR, load_cleaned_data
_model_path = PROJECT_DIR / "model" / "02_model.py"
_spec = importlib.util.spec_from_file_location("baseline_model", _model_path)
_model_module = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_model_module)
evaluate_linear_loocv = _model_module.evaluate_linear_loocv

TITLE_FEATURES_PATH = PROJECT_DIR / "data" / "title_features.csv"


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    df = load_cleaned_data()
    title_df = pd.read_csv(TITLE_FEATURES_PATH, encoding="utf-8-sig")

    if len(title_df) != len(df) or not title_df["title"].equals(df["title"]):
        raise ValueError(
            "title_features.csv 與 cleaned_data.csv 的標題或順序不一致。"
            "請先執行 python 專案/agent/title_analysis.py 重建標題特徵。"
        )

    candidates = {
        "title_length": title_df["title_length"],
        "hashtag_count": title_df["hashtag_count"],
        "non_generic_hashtag_count": title_df["non_generic_hashtag_count"],
        "collab_count": title_df["collab_count"],
        "question_count": title_df["question_count"],
        "exclamation_count": title_df["exclamation_count"],
        "has_ellipsis": title_df["has_ellipsis"],
        "topic_comedy_reaction": (title_df["main_topic"] == "搞笑反應").astype(int),
        "topic_appearance_easter_egg": (title_df["main_topic"] == "造型/彩蛋").astype(int),
        "topic_named_game": (title_df["main_topic"] == "遊戲對戰/賽事挑戰").astype(int),
        "topic_collab": (title_df["main_topic"] == "互動/合作/吐槽精華").astype(int),
    }

    metric_rows = []
    prediction_frames = []
    base_names = {"7d": "Model 2", "30d": "Model 4"}
    for period, base_name in base_names.items():
        base_spec = MODEL_SPECS[base_name]
        for feature_name, values in candidates.items():
            if values.nunique(dropna=False) < 2:
                print(f"略過 {period} {feature_name}：特徵沒有變化。")
                continue

            work_df = df.copy()
            work_df[feature_name] = pd.to_numeric(values, errors="raise").astype(float)
            spec = dict(base_spec)
            spec["features"] = [*base_spec["features"], feature_name]
            model_name = f"{base_name} + {feature_name}"
            metrics, predictions, _ = evaluate_linear_loocv(work_df, model_name, spec)
            metrics["base_model"] = base_name
            metrics["added_feature"] = feature_name
            metric_rows.append(metrics)
            prediction_frames.append(predictions)

    results = pd.DataFrame(metric_rows)
    if results.empty:
        raise ValueError("沒有可評估的變異特徵。")

    base_metrics = pd.read_csv(OUTPUT_DIR / "model_metrics.csv", encoding="utf-8-sig")
    baseline_lookup = base_metrics.set_index("model")["mae_raw"].to_dict()
    results["base_mae_raw"] = results["base_model"].map(
        lambda name: baseline_lookup[name]
    )
    results["delta_mae_vs_base"] = (results["mae_raw"] - results["base_mae_raw"]).round(2)
    results["base_rmse_raw"] = results["base_model"].map(
        lambda name: base_metrics.loc[base_metrics["model"] == name, "rmse_raw"].iloc[0]
    )
    results["delta_rmse_vs_base"] = (results["rmse_raw"] - results["base_rmse_raw"]).round(2)

    metrics_path = OUTPUT_DIR / "feature_comparison.csv"
    predictions_path = OUTPUT_DIR / "feature_loocv_predictions.csv"
    results.to_csv(metrics_path, index=False, encoding="utf-8-sig")
    pd.concat(prediction_frames, ignore_index=True).to_csv(
        predictions_path, index=False, encoding="utf-8-sig"
    )

    print("=== 候選特徵相對基礎模型的 LOOCV 比較 ===")
    print("MAE/RMSE 差值小於 0 代表誤差下降；正值代表誤差上升。")
    print(results[[
        "base_model", "added_feature", "n_samples", "mae_raw", "base_mae_raw",
        "delta_mae_vs_base", "rmse_raw", "base_rmse_raw", "delta_rmse_vs_base",
    ]].sort_values(["base_model", "delta_mae_vs_base"]).to_string(index=False))
    print(f"\n輸出：{metrics_path}\n輸出：{predictions_path}")


if __name__ == "__main__":
    main()
