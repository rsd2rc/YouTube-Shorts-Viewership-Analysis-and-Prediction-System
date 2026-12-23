"""Local web UI for the Shorts analysis prototype. Run with: python 專案/web_app.py"""

from datetime import datetime
import io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import sys
from threading import Lock
import traceback
from urllib.parse import unquote

import numpy as np
import pandas as pd
PROJECT_DIR = Path(__file__).resolve().parent
WEB_DIR = PROJECT_DIR
ASSET_DIR = PROJECT_DIR / "assets"
OUTPUT_DIR = PROJECT_DIR / "output"
CREATOR_DATABASE_DIR = PROJECT_DIR / "data" / "creator_databases"
PUBLIC_MODE = os.environ.get("PUBLIC_MODE", "").strip().lower() in {"1", "true", "yes"}
sys.path.insert(0, str(PROJECT_DIR / "agent"))
sys.path.insert(0, str(PROJECT_DIR / "model"))

import integrated_models
import shorts_assistant
from predict import predict_new_video

_model_cache = None
_model_lock = Lock()


def _json_safe(value):
    """轉換 Python／NumPy 非有限數值，避免輸出非標準 JSON 的 NaN/Infinity。"""
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if hasattr(value, "item"):
        try:
            return _json_safe(value.item())
        except (ValueError, TypeError):
            pass
    return value


def _get_model_context(refresh: bool = False):
    global _model_cache
    with _model_lock:
        if refresh:
            _model_cache = None
        if _model_cache is None:
            data, _ = integrated_models.build_integrated_dataset()
            metrics, _, fitted = integrated_models.evaluate_integrated_models(data)
            _model_cache = (data, metrics, integrated_models.IntegratedPredictor(data, fitted))
    return _model_cache


def _build_creator_dataset(source: pd.DataFrame) -> pd.DataFrame:
    """Convert a creator's CSV history to the common model feature table in memory."""
    source = source.copy()
    source.columns = [str(column).strip().lower() for column in source.columns]
    required = {"title", "upload_date", "duration_sec", "views_7d", "views_30d"}
    missing = sorted(required - set(source.columns))
    if missing:
        raise ValueError("資料缺少必要欄位：" + ", ".join(missing))
    if len(source) < 10:
        raise ValueError("資料至少需要 10 部影片；建議累積 30 部以上再比較模型。")
    source["title"] = source["title"].fillna("").astype(str).str.strip()
    if (source["title"] == "").any():
        raise ValueError("title 欄位不可空白。")
    source["duration_sec"] = pd.to_numeric(source["duration_sec"], errors="coerce")
    source["views_7d"] = pd.to_numeric(source["views_7d"], errors="coerce")
    source["views_30d"] = pd.to_numeric(source["views_30d"], errors="coerce")
    if source[["duration_sec", "views_7d", "views_30d"]].isna().any().any():
        raise ValueError("片長、7 日觀看、30 日觀看必須是有效數字。")
    if (source["duration_sec"] <= 0).any() or (source[["views_7d", "views_30d"]] < 0).any().any():
        raise ValueError("片長需大於 0 秒，觀看數不可為負數。")
    if (source["duration_sec"] > 180).any():
        raise ValueError("本專案資料以 180 秒內的 Shorts 候選影片為範圍。")
    try:
        dates = pd.to_datetime(source["upload_date"], format="%Y-%m-%d", errors="raise")
    except (TypeError, ValueError) as exc:
        raise ValueError("upload_date 必須使用 YYYY-MM-DD 格式。")
    source["upload_date"] = dates.dt.strftime("%Y-%m-%d")
    source["upload_weekday"] = dates.dt.day_of_week
    categories = source["topic_category"].fillna("").astype(str).str.strip() if "topic_category" in source else pd.Series([""] * len(source))
    categories = categories.replace("", integrated_models.TOPIC_CATEGORY_OTHER)

    quality_map = integrated_models.load_hashtag_quality_snapshot()
    market = pd.DataFrame(integrated_models.MARKET_SNAPSHOT)
    market["hashtag_key"] = market["hashtag"].map(integrated_models.normalize_hashtag)
    market_by_tag = market.set_index("hashtag_key").to_dict(orient="index")
    rows = []
    for index, row in source.reset_index(drop=True).iterrows():
        tags = integrated_models.extract_unique_hashtags(row["title"])
        if "hashtags" in source.columns and pd.notna(row.get("hashtags")):
            tags.extend(shorts_assistant._parse_hashtags(str(row["hashtags"])))
            tags = list(dict.fromkeys(integrated_models.normalize_hashtag(tag) for tag in tags if tag))
        market_features = integrated_models.aggregate_market_features(tags, market_by_tag)
        utility_features = integrated_models.combine_hashtag_utility(tags, quality_map)
        rows.append({
            "title": row["title"],
            "upload_date": row["upload_date"],
            "duration_sec": float(row["duration_sec"]),
            "upload_weekday": int(row["upload_weekday"]),
            "is_weekend": int(row["upload_weekday"] >= 5),
            "hashtags": " | ".join(tags),
            "hashtag_count": len(tags),
            "topic_category": str(categories.iloc[index]),
            "topic_category_method": "creator_uploaded_csv",
            **market_features,
            **utility_features,
            "views_7d": float(row["views_7d"]),
            "views_30d": float(row["views_30d"]),
            "log_views_7d": float(np.log1p(row["views_7d"])),
            "log_views_30d": float(np.log1p(row["views_30d"])),
        })
    return pd.DataFrame(rows)


def _creator_database_list() -> list[dict]:
    if PUBLIC_MODE:
        return []
    CREATOR_DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    return [
        {"id": path.name, "name": path.stem, "updated_at": datetime.fromtimestamp(path.stat().st_mtime).isoformat(timespec="minutes")}
        for path in sorted(CREATOR_DATABASE_DIR.glob("*.csv"), key=lambda item: item.stat().st_mtime, reverse=True)
    ]


def _save_creator_database(name: str, csv_text: str) -> tuple[str, pd.DataFrame]:
    CREATOR_DATABASE_DIR.mkdir(parents=True, exist_ok=True)
    source = pd.read_csv(io.StringIO(csv_text))
    model_data = _build_creator_dataset(source)
    safe_name = re.sub(r"[^A-Za-z0-9_\u4e00-\u9fff-]+", "_", name.strip()).strip("_-")[:48]
    if not safe_name:
        safe_name = "creator_database"
    path = CREATOR_DATABASE_DIR / f"{safe_name}.csv"
    if path.exists():
        path = CREATOR_DATABASE_DIR / f"{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    path.write_text(csv_text, encoding="utf-8-sig")
    return path.name, model_data


def _select_creator_database(payload: dict):
    if payload.get("database_mode", "default") != "creator":
        return None, {"kind": "default", "label": "公開合成示範資料", "n_samples": 27}
    database_id = str(payload.get("creator_database_id", "")).strip()
    if database_id:
        if Path(database_id).name != database_id or not database_id.lower().endswith(".csv"):
            raise ValueError("資料庫檔案名稱無效。")
        path = (CREATOR_DATABASE_DIR / database_id).resolve()
        if path.parent != CREATOR_DATABASE_DIR.resolve() or not path.is_file():
            raise ValueError("找不到所選的創作者資料庫。")
        model_data = _build_creator_dataset(pd.read_csv(path))
        return model_data, {"kind": "creator", "label": path.stem, "n_samples": len(model_data), "file": path.name}
    csv_text = str(payload.get("creator_database_csv", ""))
    if not csv_text.strip():
        raise ValueError("請上傳 CSV 資料檔，或選擇已加入的資料庫。")
    if PUBLIC_MODE:
        model_data = _build_creator_dataset(pd.read_csv(io.StringIO(csv_text)))
        return model_data, {
            "kind": "creator",
            "label": str(payload.get("creator_database_name", "Creator upload"))[:48],
            "n_samples": len(model_data),
            "temporary": True,
        }
    filename, model_data = _save_creator_database(
        str(payload.get("creator_database_name", "創作者資料庫")),
        csv_text,
    )
    return model_data, {
        "kind": "creator",
        "label": Path(filename).stem,
        "n_samples": len(model_data),
        "file": filename,
    }


def analyze_submission(payload: dict) -> dict:
    title = str(payload.get("title", "")).strip()
    description = str(payload.get("description", "")).strip()
    raw_hashtags = str(payload.get("hashtags", "")).strip()
    if not title:
        raise ValueError("請輸入影片標題。")
    try:
        duration = float(payload.get("duration_sec"))
    except (TypeError, ValueError) as exc:
        raise ValueError("影片長度請輸入秒數。") from exc
    if not 1 <= duration <= 180:
        raise ValueError("影片長度需介於 1 到 180 秒。")
    upload_date = str(payload.get("upload_date", "")).strip()
    try:
        weekday = datetime.strptime(upload_date, "%Y-%m-%d").weekday()
    except ValueError as exc:
        raise ValueError("發布日期格式請使用 YYYY-MM-DD。") from exc
    creator_data, database_info = _select_creator_database(payload)

    hashtags = list(dict.fromkeys([
        *shorts_assistant.extract_hashtags(title),
        *shorts_assistant._parse_hashtags(raw_hashtags),
    ]))
    analysis_error = None
    try:
        custom_categories = (
            sorted(set(creator_data["topic_category"].astype(str))) + [integrated_models.TOPIC_CATEGORY_OTHER]
            if creator_data is not None else shorts_assistant.load_channel_categories()
        )
        title_examples = (
            creator_data["title"].dropna().astype(str).head(30).tolist()
            if creator_data is not None else shorts_assistant.load_channel_title_examples()
        )
        analysis = shorts_assistant.ask_openai_for_analysis(
            title,
            description,
            hashtags,
            str(payload.get("model", "gpt-4o-mini")),
            channel_title_examples=title_examples,
            known_categories=list(dict.fromkeys(custom_categories)),
        )
    except (shorts_assistant.OpenAIKeyMissing, shorts_assistant.OpenAIRequestFailed) as exc:
        if PUBLIC_MODE and isinstance(exc, shorts_assistant.OpenAIKeyMissing):
            analysis_error = "此公開服務未設定 OpenAI API 金鑰，已改用本機規則草稿。"
        elif PUBLIC_MODE:
            analysis_error = "OpenAI 分析目前不可用，已改用本機規則草稿。"
        else:
            analysis_error = str(exc)
        analysis = shorts_assistant.build_local_fallback_analysis(title, description, hashtags)
    analysis.setdefault("analysis_method", "openai_responses_api")

    selected_topic = str(payload.get("confirmed_topic", "")).strip() or analysis["main_topic"]
    topics = [
        ("AI 原始主題", analysis["main_topic"]),
        ("創作者選擇主題", selected_topic),
        ("AI 替代主題", analysis["alternative_topic"]),
    ]
    market_results = []
    market_error = None
    if payload.get("with_market"):
        try:
            market_results = shorts_assistant._market_scenarios(
                topics,
                analysis["search_keywords"],
                hashtags,
                analysis["hashtag_options"],
                max_results=min(50, max(1, int(payload.get("market_results", 50)))),
                hashtag_limit=min(50, max(1, int(payload.get("market_tag_limit", 10)))),
                persist_results=not PUBLIC_MODE,
            )
        except RuntimeError as exc:
            if PUBLIC_MODE:
                market_error = "公開服務的 YouTube 市場搜尋未完成；可關閉市場搜尋，繼續本機模型分析。"
            else:
                market_error = str(exc)

    base_predictions = predict_new_video(duration, weekday)["predictions"]
    if creator_data is None:
        model_data, metrics, predictor = _get_model_context(refresh=bool(market_results))
    else:
        metrics, _, fitted = integrated_models.evaluate_integrated_models(creator_data)
        model_data = creator_data
        predictor = integrated_models.IntegratedPredictor(creator_data, fitted)
    live_tag_quality = {
        item["scenario"][len("Hashtag #"):]: float(item["hashtag_utility_score"])
        for item in market_results
        if item.get("market_subject_type") == "hashtag" and item.get("hashtag_utility_score") is not None
    }
    comparisons = shorts_assistant._build_suggestion_comparisons(title, hashtags, analysis, base_predictions)
    for row in comparisons:
        topic_category = analysis.get("main_category", "其他")
        if selected_topic != analysis["main_topic"]:
            topic_category = selected_topic
        row["integrated_predictions"] = predictor.predict(
            duration, weekday, row["hashtags"], topic_category,
            hashtag_utility_by_tag=live_tag_quality,
        )
    shorts_assistant._add_backend_guidance(comparisons, market_results)

    topic_comparisons = shorts_assistant._build_topic_scenario_comparisons(topics, market_results, base_predictions)
    for row in topic_comparisons:
        category = analysis.get("main_category", "其他") if row["topic"] == analysis["main_topic"] else row["topic"]
        row["integrated_predictions"] = predictor.predict(
            duration, weekday, hashtags, category,
            hashtag_utility_by_tag=live_tag_quality,
        )

    model4_metrics = metrics[metrics["model"] == "Integrated Model 4"]
    summary = {
        target: {
            "mae": float(row["mae"]),
            "rmse": float(row["rmse"]),
            "n_samples": int(row["n_samples"]),
        }
        for _, row in model4_metrics.iterrows()
        for target in ["7 日" if row["target"] == "log_views_7d" else "30 日"]
    }
    result = {
        "input": {
            "title": title,
            "description": description,
            "hashtags": hashtags,
            "duration_sec": duration,
            "upload_date": upload_date,
            "upload_weekday": weekday,
        },
        "database": database_info,
        "analysis": analysis,
        "analysis_error": analysis_error,
        "confirmed_topic": selected_topic,
        "base_predictions": base_predictions,
        "topic_scenarios": topic_comparisons,
        "suggestion_comparisons": comparisons,
        "market_summaries": market_results,
        "market_error": market_error,
        "integrated_model4_cv": summary,
        "model_note": "Integrated Model 4 的小樣本 LOOCV 誤差目前高於簡單基準；方案差異是關聯估計，不是標題或 Hashtag 修改的因果效果。",
    }
    result = _json_safe(result)
    if PUBLIC_MODE:
        result["saved_result"] = "Public demo mode: analysis inputs and uploaded CSV are not saved on the server."
    else:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        output_path = OUTPUT_DIR / f"web_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json"
        output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
        result["saved_result"] = str(output_path)
    return result


class ShortsWebHandler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, content_type: str):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_media_file(self, file_path: Path, content_type: str):
        size = file_path.stat().st_size
        start = 0
        end = size - 1
        status = 200
        range_header = self.headers.get("Range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match or size == 0 or not any(match.groups()):
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            first, last = match.groups()
            if first:
                start = int(first)
                end = int(last) if last else end
            else:
                suffix_length = int(last)
                if suffix_length == 0:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                start = max(size - suffix_length, 0)
            end = min(end, size - 1)
            if start >= size or start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with file_path.open("rb") as media_file:
            media_file.seek(start)
            remaining = length
            while remaining:
                chunk = media_file.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self):
        if self.path == "/analyzer":
            self._send(200, (PROJECT_DIR / "web" / "index.html").read_bytes(), "text/html; charset=utf-8")
            return
        if self.path.partition("?")[0] == "/document-preview.html":
            self._send(200, (WEB_DIR / "document-preview.html").read_bytes(), "text/html; charset=utf-8")
            return
        media_routes = {
            "/media/project_video.mp4": ("project_video.mp4", "video/mp4"),
            "/media/project_subtitles.srt": ("project_subtitles.srt", "application/x-subrip; charset=utf-8"),
            "/media/project_subtitles.vtt": ("project_subtitles.vtt", "text/vtt; charset=utf-8"),
            "/media/project_transcript.txt": ("project_transcript.txt", "text/plain; charset=utf-8"),
            "/media/project_script.pdf": ("project_script.pdf", "application/pdf"),
        }
        if self.path in media_routes:
            filename, content_type = media_routes[self.path]
            media_path = PROJECT_DIR / "media" / filename
            if media_path.is_file():
                self._send_media_file(media_path, content_type)
            else:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if self.path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return
        report_routes = {
            "/report/G03_Report.md": ("G03_Report.md", "text/markdown; charset=utf-8"),
            "/report/G03_Report.pdf": ("G03_Report.pdf", "application/pdf"),
            "/report/G03_Report.docx": (
                "G03_Report.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        }
        slide_routes = {
            "/slides/G03_Slides.pdf": ("G03_Slides.pdf", "application/pdf"),
            "/slides/G03_Slides.pptx": (
                "G03_Slides.pptx",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ),
        }
        proposal_routes = {
            "/docs/Proposal.md": ("Proposal.md", "text/markdown; charset=utf-8"),
            "/docs/Proposal.pdf": ("Proposal.pdf", "application/pdf"),
            "/docs/Proposal.docx": (
                "Proposal.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
        }
        if self.path in proposal_routes:
            filename, content_type = proposal_routes[self.path]
            proposal_path = PROJECT_DIR / "docs" / filename
            if proposal_path.is_file():
                if proposal_path.suffix.lower() == ".pdf":
                    self._send_media_file(proposal_path, content_type)
                else:
                    self._send(200, proposal_path.read_bytes(), content_type)
            else:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if self.path in slide_routes:
            filename, content_type = slide_routes[self.path]
            slide_path = PROJECT_DIR / "slides" / filename
            if slide_path.is_file():
                if slide_path.suffix.lower() == ".pdf":
                    self._send_media_file(slide_path, content_type)
                else:
                    self._send(200, slide_path.read_bytes(), content_type)
            else:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if self.path in report_routes:
            filename, content_type = report_routes[self.path]
            report_path = PROJECT_DIR / "report" / filename
            if report_path.is_file():
                if report_path.suffix.lower() == ".pdf":
                    self._send_media_file(report_path, content_type)
                else:
                    self._send(200, report_path.read_bytes(), content_type)
            else:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if self.path == "/repro/sample_data.csv":
            sample_path = PROJECT_DIR / "repro" / "sample_data.csv"
            if sample_path.is_file():
                self._send(200, sample_path.read_bytes(), "text/csv; charset=utf-8; header=present")
            else:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        if self.path.startswith("/assets/"):
            asset_root = ASSET_DIR.resolve()
            asset_path = (asset_root / unquote(self.path.partition("?")[0].removeprefix("/assets/"))).resolve()
            try:
                asset_path.relative_to(asset_root)
            except ValueError:
                self._send(404, b"Not found", "text/plain; charset=utf-8")
                return
            if not asset_path.is_file():
                self._send(404, b"Not found", "text/plain; charset=utf-8")
                return
            content_type = {
                ".css": "text/css; charset=utf-8",
                ".js": "text/javascript; charset=utf-8",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".svg": "image/svg+xml",
            }.get(asset_path.suffix.lower(), "application/octet-stream")
            self._send(200, asset_path.read_bytes(), content_type)
            return
        if self.path == "/api/databases":
            body = json.dumps(_creator_database_list(), ensure_ascii=False).encode("utf-8")
            self._send(200, body, "application/json; charset=utf-8")
            return
        if self.path == "/api/template.csv":
            template = "title,upload_date,duration_sec,views_7d,views_30d,topic_category,hashtags\n"
            self._send(200, template.encode("utf-8-sig"), "text/csv; charset=utf-8; header=present")
            return
        if self.path not in ("/", "/index.htm", "/index.html"):
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        self._send(200, (WEB_DIR / "index.htm").read_bytes(), "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/analyze":
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length > 5_000_000:
                raise ValueError("送出的資料太大，請縮短輸入內容。")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            result = analyze_submission(payload)
            self._send(200, json.dumps(_json_safe(result), ensure_ascii=False, allow_nan=False).encode("utf-8"), "application/json; charset=utf-8")
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        except Exception as exc:
            print(traceback.format_exc())
            self._send(500, json.dumps({"error": f"分析未完成：{exc}"}, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, format, *args):
        print("[web] " + format % args)


def main():
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), ShortsWebHandler)
    print(f"Shorts 分析網頁已啟動：http://{host}:{port}")
    print("只在本機提供服務；按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n網頁伺服器已停止。")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
