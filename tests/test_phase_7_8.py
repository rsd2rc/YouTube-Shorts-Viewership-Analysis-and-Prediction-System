import io
import json
import os
from argparse import Namespace
from datetime import datetime, timedelta, timezone
from inspect import signature
from pathlib import Path
import sys
import tempfile
from threading import Thread
import unittest
from urllib.request import Request, urlopen
from urllib.parse import quote
from unittest.mock import patch

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "agent"))
sys.path.insert(0, str(PROJECT_DIR / "model"))
sys.path.insert(0, str(PROJECT_DIR))

import shorts_assistant
import topic_market
import predict
import integrated_models
import pandas as pd
import web_app


class PhaseSevenEightTests(unittest.TestCase):
    def test_synthetic_hashtag_quality_demo_does_not_use_api_cache_path(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            demo_path = temp_path / "hashtag_quality_demo_records.csv"
            snapshot_path = temp_path / "hashtag_quality_snapshot.csv"
            with demo_path.open("w", encoding="utf-8", newline="") as file:
                file.write(
                    "hashtag,search_date,sample_view_median,sample_view_count,"
                    "exact_match_rate,quality_score,data_source\n"
                    "示範標籤,2026-12-21,3500,8,0.55,0.42,synthetic demo only\n"
                )
            with (
                patch.object(integrated_models, "TOPIC_MARKET_DATA_PATH", temp_path / "missing_market.csv"),
                patch.object(integrated_models, "HASHTAG_QUALITY_API_RECORD_PATH", temp_path / "missing_api.csv"),
                patch.object(integrated_models, "HASHTAG_QUALITY_DEMO_RECORD_PATH", demo_path),
                patch.object(integrated_models, "HASHTAG_QUALITY_PATH", snapshot_path),
            ):
                quality = integrated_models.load_hashtag_quality_snapshot()
            self.assertEqual(quality, {"示範標籤": 0.42})
            saved = pd.read_csv(snapshot_path, encoding="utf-8-sig")
            self.assertEqual(saved.iloc[0]["score_method"], "synthetic_demo_score_not_youtube_api")

    def test_video_route_supports_byte_ranges_and_subtitle_content_type(self):
        server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.ShortsWebHandler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            request = Request(
                f"http://127.0.0.1:{server.server_port}/media/project_video.mp4",
                headers={"Range": "bytes=0-31"},
            )
            with urlopen(request) as response:
                self.assertEqual(response.status, 206)
                self.assertEqual(response.headers["Content-Range"], "bytes 0-31/194135467")
                self.assertEqual(response.headers["Accept-Ranges"], "bytes")
                self.assertEqual(len(response.read()), 32)
            with urlopen(f"http://127.0.0.1:{server.server_port}/media/project_subtitles.vtt") as response:
                self.assertEqual(response.status, 200)
                self.assertIn("text/vtt", response.headers["Content-Type"])
                subtitles = response.read()
                self.assertTrue(subtitles.startswith(b"\xef\xbb\xbfWEBVTT"))
                self.assertEqual(subtitles.count(b" --> "), 272)
                self.assertNotIn(b",", b"\n".join(line for line in subtitles.splitlines() if b" --> " in line))
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_pdf_routes_support_browser_byte_ranges(self):
        server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.ShortsWebHandler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            for route in (
                "/slides/G03_Slides.pdf",
                "/report/G03_Report.pdf",
                "/docs/Proposal.pdf",
            ):
                request = Request(
                    f"http://127.0.0.1:{server.server_port}{route}",
                    headers={"Range": "bytes=0-7"},
                )
                with urlopen(request) as response:
                    self.assertEqual(response.status, 206)
                    self.assertEqual(response.headers["Content-Range"].split(" ")[0], "bytes")
                    self.assertTrue(response.read().startswith(b"%PDF-"))
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_document_preview_assets_are_served_with_browser_content_types(self):
        server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.ShortsWebHandler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            expected_types = {
                "/document-preview.html?doc=slides": "text/html",
                "/assets/document-preview.js": "text/javascript",
                "/assets/document-preview/slides/page-01.jpg": "image/jpeg",
                quote("/assets/diagrams/從資料整理到新影片預測的完整流程圖.png", safe="/"): "image/png",
            }
            for route, content_type in expected_types.items():
                with urlopen(f"http://127.0.0.1:{server.server_port}{route}") as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(content_type, response.headers["Content-Type"])
                    self.assertGreater(len(response.read()), 0)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_proposal_documents_are_served_with_expected_content_types(self):
        server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.ShortsWebHandler)
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            expected_types = {
                "/docs/Proposal.md": "text/markdown",
                "/docs/Proposal.pdf": "application/pdf",
                "/docs/Proposal.docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            }
            for route, content_type in expected_types.items():
                with urlopen(f"http://127.0.0.1:{server.server_port}{route}") as response:
                    self.assertEqual(response.status, 200)
                    self.assertIn(content_type, response.headers["Content-Type"])
                    self.assertGreater(len(response.read()), 0)
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_integrated_features_count_unique_hashtags_and_match_market(self):
        tags = integrated_models.extract_unique_hashtags("標題 #Vtuber #vtuber #DemoCreator！")
        self.assertEqual(len(tags), 2)
        market = {
            integrated_models.normalize_hashtag("Vtuber"): {
                "market_search_estimate": 1000,
                "market_median_views": 500,
            }
        }
        features = integrated_models.aggregate_market_features(tags, market)
        self.assertEqual(features["matched_market_hashtag_count"], 1)
        self.assertEqual(features["market_search_estimate"], 1000)
        self.assertEqual(features["market_median_views"], 500)

    def test_hashtag_quality_bonus_is_additive_and_capped(self):
        one = integrated_models.combine_hashtag_utility(["tag_a"], {"tag_a": 0.4})
        two = integrated_models.combine_hashtag_utility(["tag_a", "tag_b"], {"tag_a": 0.4, "tag_b": 0.4})
        many = integrated_models.combine_hashtag_utility(
            [f"tag_{i}" for i in range(12)], {f"tag_{i}": 1.0 for i in range(12)}
        )
        self.assertAlmostEqual(one["hashtag_utility_score"], 0.05)
        self.assertAlmostEqual(two["hashtag_utility_score"], 0.10)
        self.assertEqual(many["hashtag_utility_score"], 1.0)

    def test_model6_utility_bonus_is_positive_and_bounded(self):
        bonus = integrated_models.hashtag_utility_log_bonus
        self.assertEqual(bonus(0.0), 0.0)
        self.assertGreater(bonus(0.25), bonus(0.0))
        self.assertAlmostEqual(bonus(1.0), 0.10)
        self.assertEqual(bonus(2.0), 0.10)

    def test_unknown_topic_is_mapped_to_other(self):
        self.assertEqual(
            integrated_models.map_topic_category("陌生新分類", {"搞笑反應", "互動/合作/吐槽精華"}),
            "其他",
        )
        self.assertEqual(
            integrated_models.map_topic_category("搞笑反應", {"搞笑反應"}),
            "搞笑反應",
        )

    def test_other_topic_prediction_is_mean_of_known_category_predictions(self):
        class CategoryEstimator:
            values = {"搞笑反應": 100.0, "互動/合作/吐槽精華": 300.0}

            def predict(self, frame):
                return [self.values[frame.iloc[0]["topic_category"]]]

        result = integrated_models.predict_other_category_mean(
            CategoryEstimator(),
            pd.DataFrame([{"topic_category": "其他"}]),
            ["topic_category"],
            ["搞笑反應", "互動/合作/吐槽精華"],
            0.0,
            0.0,
        )
        expected = (integrated_models.log_to_views(100) + integrated_models.log_to_views(300)) / 2
        self.assertEqual(result["point_estimate_views"], round(expected))
        self.assertEqual(result["status"], "other_category_mean_estimate")

    def test_web_analysis_builds_manual_input_result_without_market_api(self):
        class FakePredictor:
            def predict(self, duration, weekday, hashtags, topic, hashtag_utility_by_tag=None):
                model4 = {
                    "log_views_7d": {"q40_views": 1000, "q60_views": 2000},
                    "log_views_30d": {"q40_views": 3000, "q60_views": 4000},
                }
                return {
                    "topic_category_used": topic,
                    "topic_was_unseen": False,
                    "predictions": {"Integrated Model 4": model4},
                }

        metrics = pd.DataFrame([
            {"model": "Integrated Model 4", "target": "log_views_7d", "mae": 10.0, "rmse": 20.0, "n_samples": 27},
            {"model": "Integrated Model 4", "target": "log_views_30d", "mae": 11.0, "rmse": 21.0, "n_samples": 27},
        ])
        payload = {
            "title": "CP互動精華 #DemoCreator",
            "description": "直播對話互動",
            "hashtags": "#DemoCreator",
            "duration_sec": 30,
            "upload_date": "2026-12-25",
            "with_market": True,
        }
        with tempfile.TemporaryDirectory() as temporary_dir:
            with patch.object(web_app, "OUTPUT_DIR", Path(temporary_dir)):
                with patch.object(web_app, "PUBLIC_MODE", True):
                    with patch.object(
                        web_app.shorts_assistant,
                        "ask_openai_for_analysis",
                        side_effect=web_app.shorts_assistant.OpenAIKeyMissing("test no key"),
                    ):
                        with patch.object(web_app, "_get_model_context", return_value=(pd.DataFrame(), metrics, FakePredictor())):
                            with patch.object(
                                web_app.shorts_assistant,
                                "_market_scenarios",
                                side_effect=RuntimeError("test missing API key at /private/path"),
                            ):
                                result = web_app.analyze_submission(payload)
        self.assertEqual(result["input"]["hashtags"], ["DemoCreator"])
        self.assertEqual(result["market_summaries"], [])
        self.assertEqual(
            result["analysis_error"],
            "此公開服務未設定 OpenAI API 金鑰，已改用本機規則草稿。",
        )
        self.assertEqual(
            result["market_error"],
            "公開服務的 YouTube 市場搜尋未完成；可關閉市場搜尋，繼續本機模型分析。",
        )
        self.assertGreaterEqual(len(result["suggestion_comparisons"]), 4)
        for row in result["suggestion_comparisons"]:
            if row["plan_type"] == "hashtag":
                self.assertIn("DemoCreator", row["hashtags"])
                self.assertTrue(row["added_hashtags"])
        self.assertIn("backend_recommendation", result["suggestion_comparisons"][0])

    def test_web_json_converts_missing_market_values_to_null(self):
        safe = web_app._json_safe({
            "market_median": float("nan"),
            "market_mean": float("inf"),
            "valid": 12.0,
        })
        self.assertIsNone(safe["market_median"])
        self.assertIsNone(safe["market_mean"])
        self.assertEqual(safe["valid"], 12.0)
        self.assertEqual(json.loads(json.dumps(safe, allow_nan=False))["market_median"], None)

    def test_creator_uploaded_database_requires_expected_history_columns(self):
        rows = pd.DataFrame({
            "title": [f"Short #{i}" for i in range(10)],
            "upload_date": [f"2026-01-{i + 1:02d}" for i in range(10)],
            "duration_sec": [30] * 10,
            "views_7d": [100 + i for i in range(10)],
            "views_30d": [200 + i for i in range(10)],
            "topic_category": ["其他"] * 10,
        })
        with patch.object(web_app.integrated_models, "load_hashtag_quality_snapshot", return_value={}):
            prepared = web_app._build_creator_dataset(rows)
        self.assertEqual(len(prepared), 10)
        self.assertEqual(prepared.iloc[0]["hashtag_count"], 1)
        self.assertEqual(prepared.iloc[0]["upload_weekday"], 3)
        with self.assertRaisesRegex(ValueError, "資料缺少必要欄位"):
            web_app._build_creator_dataset(rows.drop(columns=["views_30d"]))
    def test_market_default_sample_is_50_and_median_is_labelled_as_sample(self):
        self.assertEqual(signature(topic_market.search_topic_market).parameters["max_results"].default, 50)

    def test_input_extracts_hashtags_from_title_and_field(self):
        args = Namespace(
            title="我擾亂你的人生！#DemoCreator #DemoStudio",
            description="CP甜蜜互動",
            hashtags="#DemoCreator #DemoStudio",
            duration=30,
            date="2026-12-25",
        )
        title, description, tags, duration, date, weekday = shorts_assistant._read_inputs(args)
        self.assertEqual(tags, ["DemoCreator", "DemoStudio"])
        self.assertEqual(duration, 30)
        self.assertEqual(weekday, 4)
        fallback = shorts_assistant.build_local_fallback_analysis(title, description, tags)
        self.assertEqual(fallback["main_category"], integrated_models.TOPIC_CATEGORY_OTHER)
        self.assertEqual(
            [item["style"] for item in fallback["title_suggestions"]],
            ["更清楚：主題明確", "更有力：語氣加強", "保留懸念：留白下標"],
        )
        self.assertIn("DemoCreator", fallback["hashtag_options"][0]["hashtags"])

    def test_openai_response_json_is_parsed_without_network(self):
        response_body = {
            "output": [{
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": '{"main_topic": "搞笑反應"}',
                }],
            }]
        }
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-only-key"}):
            with patch.object(
                shorts_assistant.urllib.request,
                "urlopen",
                return_value=io.BytesIO(json.dumps(response_body).encode("utf-8")),
            ) as mock_urlopen:
                result = shorts_assistant.ask_openai_for_analysis(
                    "測試標題", "測試簡述", ["vtuber"], "gpt-4o-mini"
                )
        self.assertEqual(result["main_topic"], "搞笑反應")
        mock_urlopen.assert_called_once()

    def test_market_metrics_use_only_short_candidates_and_recent_sample(self):
        now = datetime.now(timezone.utc)
        recent_date = now.isoformat()
        old_date = (now - timedelta(days=50)).isoformat()
        rows = [
            {"shorts_status": "shorts_candidate", "view_count": 100, "published_at": recent_date},
            {"shorts_status": "unconfirmed_61_180s", "view_count": 500, "published_at": recent_date},
            {"shorts_status": "shorts_candidate", "view_count": 300, "published_at": old_date},
        ]
        with patch.object(
            topic_market.youtube_api,
            "run_market_research",
            return_value=({"api_total_results_estimate": 1234}, rows),
        ):
            summary, returned_rows = topic_market.search_topic_market(
                "搞笑反應", ["VTuber 精華"], max_results=3
            )
        self.assertEqual(summary["topic_shorts_count_sample"], 2)
        self.assertEqual(summary["sample_view_median"], 200)
        self.assertEqual(summary["published_in_last_30d_sample_count"], 1)
        self.assertEqual(summary["last_30d_sample_views_sum"], 100)
        self.assertEqual(summary["sample_view_median_status"], "very_small_sample_under_5")
        self.assertIn("不是全部搜尋結果母體中位數", summary["sample_view_median_scope"])
        self.assertEqual(len(returned_rows), 3)

    def test_hashtag_search_uses_new_tag_as_direct_query(self):
        with patch.object(
            topic_market.youtube_api,
            "run_market_research",
            return_value=({"api_total_results_estimate": 5}, []),
        ) as mock_search:
            topic_market.search_topic_market(
                "Hashtag #DemoCreator", [], search_query_override="#DemoCreator"
            )
        self.assertEqual(mock_search.call_args.kwargs["keywords"], ["#DemoCreator"])

    def test_market_workflow_includes_original_and_suggested_tags(self):
        fake_summary = {
            "topic_category": "test",
            "topic_shorts_count_sample": 0,
            "topic_shorts_search_estimate": 0,
            "sample_view_median": "unavailable",
        }
        with tempfile.TemporaryDirectory() as temporary_dir:
            with patch.object(shorts_assistant, "PROJECT_DIR", Path(temporary_dir)):
                with patch.object(shorts_assistant, "search_topic_market", return_value=(fake_summary, [])) as search:
                    with patch.object(shorts_assistant, "append_topic_market_record", return_value=Path("market.csv")):
                        results = shorts_assistant._market_scenarios(
                            [("A", "互動")],
                            ["CP"],
                            ["DemoCreator"],
                            [{"hashtags": ["DemoCreator", "DemoStudio"]}],
                            5,
                            10,
                        )
        direct_queries = {
            call.kwargs.get("search_query_override")
            for call in search.call_args_list
            if call.kwargs.get("search_query_override")
        }
        self.assertEqual(direct_queries, {"#DemoCreator", "#DemoStudio"})
        self.assertEqual(len(results), 3)

    def test_suggestion_comparison_carries_same_base_prediction(self):
        prediction = {"Model 2": {"predicted_views": 12345}, "Model 4": {"predicted_views": 23456}}
        analysis = {
            "main_topic": "搞笑反應",
            "title_suggestions": [{
                "style": "輕微修改",
                "title": "修改標題",
                "reason": "更清楚",
                "preserved_meaning": "原意",
                "changed_expression": "調整語序",
            }],
            "hashtag_options": [{"name": "方案 A", "hashtags": ["vtuber"], "reason": "主題相關"}],
        }
        rows = shorts_assistant._build_suggestion_comparisons(
            "原標題", ["shorts"], analysis, prediction
        )
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(row["predictions"] == prediction for row in rows))
        self.assertEqual([row["plan_type"] for row in rows], ["original", "title", "hashtag"])
        self.assertEqual(rows[1]["hashtags"], ["shorts"])

    def test_prediction_uses_q40_q60_as_requested(self):
        result = predict.predict_new_video(30, 4)
        self.assertIn("Q40–Q60", result["interval_method"])
        for model_result in result["predictions"].values():
            self.assertEqual(model_result["lower_quantile"], 0.40)
            self.assertEqual(model_result["upper_quantile"], 0.60)
            self.assertLessEqual(model_result["conservative_views"], model_result["optimistic_views"])
            self.assertIn("log_resid_q40", model_result)
            self.assertIn("log_resid_q60", model_result)

    def test_topic_scenarios_show_market_difference_and_model_limitation(self):
        predictions = {
            "Model 2": {"conservative_views": 100, "optimistic_views": 200},
            "Model 4": {"conservative_views": 150, "optimistic_views": 250},
        }
        rows = shorts_assistant._build_topic_scenario_comparisons(
            [("A", "互動"), ("B", "搞笑")],
            [
                {"scenario": "A", "topic_shorts_search_estimate": 100, "sample_view_median": 10, "sample_view_count": 3},
                {"scenario": "B", "topic_shorts_search_estimate": 200, "sample_view_median": 20, "sample_view_count": 4},
            ],
            predictions,
        )
        self.assertEqual(rows[0]["market_search_estimate"], 100)
        self.assertEqual(rows[1]["market_search_estimate"], 200)
        self.assertEqual(rows[0]["prediction_7d_model2"], rows[1]["prediction_7d_model2"])
        self.assertFalse(rows[0]["prediction_difference_available"])


if __name__ == "__main__":
    unittest.main()
