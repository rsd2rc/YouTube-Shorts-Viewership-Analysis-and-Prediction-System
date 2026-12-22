"""第七、八階段原型：AI 主題分析、市場情境與創作者建議。

執行：python 專案/agent/shorts_assistant.py
加上 --with-market 才會呼叫 YouTube Data API（會使用 YouTube API 額度）。
"""

import argparse
import csv
from datetime import datetime
import json
import math
import os
from pathlib import Path
import sys
import urllib.error
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "model"))
sys.path.insert(0, str(PROJECT_DIR / "agent"))

from predict import predict_new_video
from integrated_models import (
    IntegratedPredictor,
    build_integrated_dataset,
    evaluate_integrated_models,
    extract_unique_hashtags,
    normalize_hashtag,
)
from title_analysis import analyze_single_title, extract_hashtags
from topic_market import append_topic_market_record, search_topic_market
from youtube_api import load_env_file

ENV_PATH = PROJECT_DIR / ".env"
KEY_ENV_PATH = PROJECT_DIR / "key.env"
OUTPUT_DIR = PROJECT_DIR / "output"


class OpenAIKeyMissing(RuntimeError):
    """缺少 OpenAI 金鑰；此情況可使用本地規則分析繼續。"""


class OpenAIRequestFailed(RuntimeError):
    """OpenAI 請求不可用；此情況可降級為本地規則分析。"""

ANALYSIS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "main_topic": {"type": "string"},
        "main_category": {"type": "string"},
        "rationale": {"type": "string"},
        "topic_evidence": {"type": "array", "items": {"type": "string"}},
        "secondary_categories": {"type": "array", "items": {"type": "string"}},
        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "search_keywords": {"type": "array", "items": {"type": "string"}},
        "alternative_topic": {"type": "string"},
        "alternative_rationale": {"type": "string"},
        "title_suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "style": {"type": "string"},
                    "title": {"type": "string"},
                    "reason": {"type": "string"},
                    "preserved_meaning": {"type": "string"},
                    "changed_expression": {"type": "string"},
                },
                "required": ["style", "title", "reason", "preserved_meaning", "changed_expression"],
            },
        },
        "hashtag_options": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string"},
                    "hashtags": {"type": "array", "items": {"type": "string"}},
                    "reason": {"type": "string"},
                },
                "required": ["name", "hashtags", "reason"],
            },
        },
    },
    "required": [
        "main_topic", "main_category", "rationale", "secondary_categories",
        "topic_evidence",
        "confidence", "search_keywords", "alternative_topic", "alternative_rationale",
        "title_suggestions", "hashtag_options",
    ],
}


def get_openai_key() -> str:
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key or key == "your_openai_api_key_here":
        for env_path in (ENV_PATH, KEY_ENV_PATH):
            key = load_env_file(env_path).get("OPENAI_API_KEY", "").strip()
            if key and key != "your_openai_api_key_here":
                break
    if not key:
        raise OpenAIKeyMissing(
            f"找不到有效的 OPENAI_API_KEY。請在 {ENV_PATH} 或 {KEY_ENV_PATH} 加入 OPENAI_API_KEY=你的金鑰，"
            "或設定同名環境變數；目前的 .env.example 範例值不能使用。"
        )
    return key


def build_local_fallback_analysis(title: str, description: str, hashtags: list[str]) -> dict:
    """沒有 OpenAI 金鑰時用可解釋規則給出可試用的草稿建議。"""
    local = analyze_single_title(title)
    text = f"{description} {title}".lower()
    interaction_terms = ["cp", "互動", "甜蜜", "聯動", "合作", "對話"]
    appearance_terms = ["造型", "新衣", "彩蛋", "外觀"]
    game_terms = ["minecraft", "apex", "valorant", "特戰英豪", "英雄聯盟", "原神"]

    if any(term in text for term in interaction_terms):
        main_topic = "VTuber 互動／甜蜜互動"
        category = "互動/合作/吐槽精華"
        rationale = "標題或創作者簡述含有 CP、互動、甜蜜、合作或對話等明示線索。"
        alternative = "直播談話精華"
    elif any(term in text for term in appearance_terms):
        main_topic = "造型／彩蛋"
        category = "造型/彩蛋"
        rationale = "標題或創作者簡述明確提到造型、外觀或彩蛋。"
        alternative = "VTuber互動"
    elif any(term in text for term in game_terms):
        main_topic = "遊戲內容"
        category = "恐怖遊戲/遊戲反應" if "恐怖" in text else "其他"
        rationale = "標題或創作者簡述明確出現已知遊戲名稱。"
        alternative = "搞笑反應"
    else:
        main_topic = local["main_topic"]
        category = local["main_topic"]
        rationale = local["classification_reason"]
        alternative = "直播談話精華" if local["main_topic"] == "搞笑反應" else "搞笑反應"

    # 只取簡述裡明確提供的短語；不把直播主姓名當成主題關鍵字。
    description_terms = [term for term in ["CP", "甜蜜互動", "互動", "遊戲", "搞笑", "直播"] if term.lower() in text]
    keywords = list(dict.fromkeys([main_topic, *description_terms, *[tag for tag in hashtags if tag]]))[:4]
    clean_title = local["core_title"] or title
    stronger_title = clean_title.rstrip("？！!?。.") + "？！"
    tag_options = [
        {"name": "原始 Hashtag", "hashtags": hashtags, "reason": "完整保留創作者輸入的 Hashtag。"},
        {
            "name": "主題補充",
            "hashtags": list(dict.fromkeys([*hashtags, *description_terms]))[:8],
            "reason": "只加入創作者簡述中已明確出現的主題詞，供創作者確認。",
        },
        {
            "name": "精簡組合",
            "hashtags": hashtags[:4],
            "reason": "保留前四個原始 Hashtag，作為精簡比較方案。",
        },
    ]
    title_suggestions = [
        {
            "style": "更清楚：主題明確",
            "title": f"{main_topic}｜{clean_title}",
            "reason": "把 AI／本機判斷的主題放前面，讓讀者較快知道影片方向；請先確認分類符合內容。",
            "preserved_meaning": "保留原始標題主體。",
            "changed_expression": "增加主題提示，原標題主體不變。",
        },
        {
            "style": "更有力：語氣加強",
            "title": stronger_title,
            "reason": "只加強標點語氣，不補造影片裡沒有的事件或結果。",
            "preserved_meaning": "保留原始標題主體。",
            "changed_expression": "調整語氣標點。",
        },
        {
            "style": "保留懸念：留白下標",
            "title": f"{clean_title}……",
            "reason": "保留原句並留下停頓，不替觀眾說出結論。",
            "preserved_meaning": "保留原始標題主體。",
            "changed_expression": "用省略號保留未說完的感覺。",
        },
    ]
    return {
        "main_topic": main_topic,
        "main_category": category if category in set(load_channel_categories()) else "其他",
        "rationale": rationale,
        "topic_evidence": [term for term in ["CP", "互動", "甜蜜", "聯動", "合作", "對話"] if term.lower() in text],
        "secondary_categories": [alternative],
        "confidence": 0.45,
        "search_keywords": keywords or [main_topic],
        "alternative_topic": alternative,
        "alternative_rationale": "本機規則提供的比較情境，需由創作者確認。",
        "title_suggestions": title_suggestions,
        "hashtag_options": tag_options,
        "analysis_method": "local_rule_fallback",
    }


def load_channel_title_examples(limit: int = 30) -> list[str]:
    """只讀歷史標題作為頻道語境，不讀取觀看數或其他發布後欄位。"""
    path = PROJECT_DIR / "data" / "title_features.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        titles = [row.get("title", "").strip() for row in csv.DictReader(file)]
    return list(dict.fromkeys(title for title in titles if title))[:limit]


def load_channel_categories() -> list[str]:
    """讀取目前歷史標題規則分類；供 AI 選擇已知類別或其他。"""
    path = PROJECT_DIR / "data" / "title_features.csv"
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        values = [row.get("main_topic", "").strip() for row in csv.DictReader(file)]
    return [*list(dict.fromkeys(value for value in values if value)), "其他"]


def ask_openai_for_analysis(
    title: str,
    description: str,
    hashtags: list[str],
    model_name: str,
    channel_title_examples: list[str] | None = None,
    known_categories: list[str] | None = None,
) -> dict:
    api_key = get_openai_key()
    input_text = json.dumps({
        "title": title,
        "creator_description": description,
        "hashtags": hashtags,
        "channel_title_examples": channel_title_examples or [],
        "known_training_categories": known_categories or [],
    }, ensure_ascii=False)
    payload = {
        "model": model_name,
        "instructions": (
            "你是 YouTube Shorts 內容研究助理。只根據提供的標題、創作者簡述和 Hashtag 判讀，"
            "不可以假裝看過影片。main_category 使用較廣的內容大類，main_topic 使用自由文字描述具體主題，"
            "main_category 必須選 known_training_categories 中最接近的一類；若沒有合理對應，必須填『其他』，"
            "不得為了湊分類而硬套。main_topic 仍可用自由文字描述更細的主題。"
            "channel_title_examples 是本頻道歷史標題，只用來理解頻道用語與標題模式，不是正確分類標籤；"
            "若標題或簡述證據不足，請降低信心並指出不確定處。topic_evidence 只列輸入中直接出現的線索。"
            "若標題沒有明確遊戲名稱，不要只因 Hashtag 推斷遊戲對戰。"
            "請提供簡短可向創作者說明的理由與 0 到 1 的信心值，不輸出隱藏推理。"
            "關鍵字最多 4 個。替代主題應合理但要和主題有區別。"
            "請提供三個可直接比較的標題改寫，style 分別為『更清楚：主題明確』、『更有力：語氣加強』、"
            "『保留懸念：留白下標』。三種都要保留原意；更清楚的版本可依你判斷的主題補上簡短提示，"
            "更有力只能調整呈現語氣，不可添加未提供的事實；留白版本保留疑問或停頓，不替觀眾編出結局。"
            "所有標題版本都搭配原始 Hashtag；標題文字本身沒有經驗證的預測特徵，不要聲稱其會提高觀看。"
            "請產生三組 Hashtag 建議，內容必須符合影片簡述；不宣稱能保證流量。"
        ) + "\n\n標題建議必須直接重寫原標題句子，不能只把主題名稱加在前面，也不能只換標點。先辨認並保留原句中的人名、角色名、遊戲名與事件核心，再重組語序、動詞和語氣；可加入符合情境的表情符號，但不能捏造影片中沒有的事實。三種寫法必須明顯不同：更清楚、更有力、保留懸念。每種都要以原標題為素材，不可輸出換任何影片都通用的模板。",
        "input": input_text,
        "text": {
            "format": {
                "type": "json_schema",
                "name": "shorts_topic_analysis",
                "strict": True,
                "schema": ANALYSIS_SCHEMA,
            }
        },
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            response_data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise OpenAIRequestFailed(
            f"OpenAI API 請求失敗（HTTP {exc.code}）。請檢查金鑰、模型名稱與 API 帳務設定。"
        ) from exc
    except urllib.error.URLError as exc:
        raise OpenAIRequestFailed(f"無法連線至 OpenAI API：{exc.reason}") from exc

    output_text = "".join(
        item.get("text", "")
        for output_item in response_data.get("output", [])
        if output_item.get("type") == "message"
        for item in output_item.get("content", [])
        if item.get("type") == "output_text"
    )
    if not output_text:
        raise OpenAIRequestFailed("AI 沒有回傳可讀取的分析內容。")
    try:
        return json.loads(output_text)
    except json.JSONDecodeError as exc:
        raise OpenAIRequestFailed("AI 回傳格式無法解析為 JSON。") from exc


def _parse_hashtags(raw: str) -> list[str]:
    values = []
    for item in raw.replace("#", " #").split():
        tag = item.strip("#,，、")
        if tag:
            values.append(tag)
    return list(dict.fromkeys(values))


def _read_inputs(args) -> tuple[str, str, list[str], float, str, int]:
    title = args.title or input("請輸入影片標題：").strip()
    description = args.description or input("請簡述影片內容／你想表達的重點：").strip()
    raw_hashtags = args.hashtags or input("請輸入目前 Hashtag（可用空格分隔）：").strip()
    hashtags = list(dict.fromkeys([*extract_hashtags(title), *_parse_hashtags(raw_hashtags)]))

    duration = args.duration
    if duration is None:
        duration = float(input("影片長度（秒）：").strip())
    upload_date = args.date or input("預計發布日期（YYYY-MM-DD）：").strip()
    weekday = datetime.strptime(upload_date, "%Y-%m-%d").weekday()
    return title, description, hashtags, float(duration), upload_date, weekday


def _print_analysis(analysis: dict) -> None:
    method = "本機規則草稿" if analysis.get("analysis_method") == "local_rule_fallback" else "AI 主題判讀"
    print(f"\n=== {method}（請先檢查是否符合你的影片）===")
    print(f"主要主題：{analysis['main_topic']}")
    print(f"主要分類：{analysis['main_category']}")
    print(f"次要分類：{'、'.join(analysis['secondary_categories']) or '無'}")
    print(f"判斷理由：{analysis['rationale']}")
    print(f"可見線索：{'、'.join(analysis.get('topic_evidence', [])) or '沒有足夠明確的文字線索'}")
    confidence_note = "本機規則提示值，未校準" if analysis.get("analysis_method") == "local_rule_fallback" else "模型自評，未校準"
    print(f"信心程度：{analysis['confidence']:.0%}（{confidence_note}）")
    print(f"搜尋關鍵字：{'、'.join(analysis['search_keywords'])}")
    print(f"替代主題：{analysis['alternative_topic']}；{analysis['alternative_rationale']}")


def _market_scenarios(
    topics: list[tuple[str, str]],
    keywords: list[str],
    hashtags: list[str],
    hashtag_options: list[dict],
    max_results: int,
    hashtag_limit: int,
    persist_results: bool = True,
) -> list[dict]:
    results = []
    cache = {}
    for label, topic in topics:
        if topic not in cache:
            cache[topic], _ = search_topic_market(topic, keywords, max_results=max_results)
        summary = dict(cache[topic])
        summary["scenario"] = label
        if persist_results:
            record_path = append_topic_market_record(summary)
            summary["archive_path"] = str(record_path)
        results.append(summary)

    all_tags = list(hashtags)
    for option in hashtag_options:
        all_tags.extend(option.get("hashtags", []))
    unique_tags = list(dict.fromkeys(tag.strip().lstrip("#") for tag in all_tags if tag.strip()))
    tag_samples = []
    for tag in unique_tags[:hashtag_limit]:
        summary, rows = search_topic_market(
            f"Hashtag #{tag}",
            [],
            max_results=max_results,
            search_query_override=f"#{tag}",
        )
        summary["scenario"] = f"Hashtag #{tag}"
        summary["market_subject_type"] = "hashtag"
        candidate_rows = [row for row in rows if row.get("shorts_status") == "shorts_candidate"]
        exact_count = sum(
            normalize_hashtag(tag) in {
                normalize_hashtag(value) for value in extract_unique_hashtags(row.get("title", ""))
            }
            for row in candidate_rows
        )
        summary["hashtag_exact_match_rate"] = exact_count / len(candidate_rows) if candidate_rows else None
        tag_samples.append((summary, len(candidate_rows)))
        results.append(summary)

    for summary, candidate_count in tag_samples:
        try:
            median = float(summary.get("sample_view_median"))
            view_strength = min(1.0, math.log1p(max(0.0, median)) / math.log1p(1_000_000))
            has_view = True
        except (TypeError, ValueError):
            view_strength = 0.0
            has_view = False
        exact_rate = summary.get("hashtag_exact_match_rate")
        components = []
        weights = []
        if has_view:
            components.append((0.55, min(1.0, view_strength)))
            weights.append(0.55)
        if exact_rate is not None:
            components.append((0.25, float(exact_rate)))
            weights.append(0.25)
        support_count = int(summary.get("sample_view_count", 0) or 0)
        if support_count > 0:
            components.append((0.20, min(support_count / 10.0, 1.0)))
            weights.append(0.20)
        summary["hashtag_utility_score"] = (
            sum(weight * score for weight, score in components) / sum(weights)
            if weights else None
        )
        summary["hashtag_utility_score_method"] = (
            "log median views versus 1,000,000 reference (55%), exact hashtag match rate (25%), "
            "public-view sample support (20%); "
            "available components renormalized; experimental current API proxy"
        )
        if not persist_results:
            continue
        quality_path = PROJECT_DIR / "data" / "hashtag_quality_api_records.csv"
        quality_fields = [
            "hashtag", "search_date", "sample_view_median", "sample_view_count",
            "exact_match_rate", "quality_score", "score_method", "data_source",
        ]
        quality_path.parent.mkdir(parents=True, exist_ok=True)
        with quality_path.open("a", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=quality_fields)
            if quality_path.stat().st_size == 0:
                writer.writeheader()
            writer.writerow({
                "hashtag": summary["scenario"][len("Hashtag #"):],
                "search_date": summary.get("search_date", datetime.now().isoformat(timespec="seconds")),
                "sample_view_median": summary.get("sample_view_median"),
                "sample_view_count": summary.get("sample_view_count", 0),
                "exact_match_rate": summary.get("hashtag_exact_match_rate"),
                "quality_score": summary.get("hashtag_utility_score"),
                "score_method": summary.get("hashtag_utility_score_method"),
                "data_source": "YouTube Data API v3",
            })
        archive_summary = {
            key: value for key, value in summary.items()
            if key not in {"hashtag_exact_match_rate", "hashtag_utility_score", "hashtag_utility_score_method"}
        }
        record_path = append_topic_market_record(archive_summary)
        summary["archive_path"] = str(record_path)
    return results


def _add_backend_guidance(comparisons: list[dict], market_results: list[dict]) -> None:
    """整理每個方案的模型差異、市場證據與可執行建議，不宣稱因果效果。"""
    market_by_tag = {
        item["scenario"][len("Hashtag #"):].lower(): item
        for item in market_results
        if item.get("market_subject_type") == "hashtag"
    }
    baseline = comparisons[0] if comparisons else None
    for row in comparisons:
        evidence = [
            market_by_tag[tag.strip().lstrip("#").lower()]
            for tag in row["hashtags"]
            if tag.strip().lstrip("#").lower() in market_by_tag
        ]
        row["hashtag_market_context"] = evidence
        original_tags = set(baseline["hashtags"]) if baseline else set()
        candidate_tags = set(row["hashtags"])
        row["added_hashtags"] = sorted(candidate_tags - original_tags)
        row["removed_hashtags"] = sorted(original_tags - candidate_tags)
        row["title_text_changed"] = bool(baseline and row["title"] != baseline["title"])
        row["market_evidence_status"] = (
            "not_searched" if not market_results else ("matched" if evidence else "no_matching_tag_result")
        )
        row["market_sample_summary"] = [
            {
                "hashtag": item["scenario"][len("Hashtag #"):],
                "shorts_sample_count": item.get("topic_shorts_count_sample", 0),
                "sample_view_count": item.get("sample_view_count", 0),
                "sample_median_views": item.get("sample_view_median"),
                "median_status": item.get("sample_view_median_status", "unknown"),
            }
            for item in evidence
        ]
        forecast_delta = None
        quality_delta = None
        if baseline and row.get("integrated_predictions") and baseline.get("integrated_predictions"):
            current = row["integrated_predictions"]["predictions"]["Integrated Model 4"]
            original = baseline["integrated_predictions"]["predictions"]["Integrated Model 4"]
            forecast_delta = {}
            for target in ("log_views_7d", "log_views_30d"):
                current_target = current[target]
                original_target = original[target]
                forecast_delta[target] = {
                    "q40_views": current_target.get("q40_views", 0) - original_target.get("q40_views", 0),
                    "q60_views": current_target.get("q60_views", 0) - original_target.get("q60_views", 0),
                }
            current_quality = row["integrated_predictions"]["predictions"].get("Integrated Model 6", {})
            original_quality = baseline["integrated_predictions"]["predictions"].get("Integrated Model 6", {})
            quality_delta = {}
            for target in ("log_views_7d", "log_views_30d"):
                current_target = current_quality.get(target, {})
                original_target = original_quality.get(target, {})
                if "q40_views" in current_target and "q40_views" in original_target:
                    quality_delta[target] = {
                        "q40_views": current_target["q40_views"] - original_target["q40_views"],
                        "q60_views": current_target["q60_views"] - original_target["q60_views"],
                    }
        row["model4_change_vs_original"] = forecast_delta
        row["model6_quality_change_vs_original"] = quality_delta
        row["hashtag_utility_note"] = None
        if row.get("plan_type") == "hashtag" and baseline:
            model6 = row.get("integrated_predictions", {}).get("predictions", {}).get("Integrated Model 6", {})
            original_model6 = baseline.get("integrated_predictions", {}).get("predictions", {}).get("Integrated Model 6", {})
            current_point = model6.get("log_views_7d", {}).get("point_estimate_views")
            original_point = original_model6.get("log_views_7d", {}).get("point_estimate_views")
            if current_point is None or original_point is None:
                row["hashtag_utility_note"] = "目前沒有足夠的 API 標籤品質資料，模型無法提供新增 Hashtag 的具體效用預測；以下標籤仍可作為創作者發想參考。"
            elif current_point <= original_point:
                row["hashtag_utility_note"] = "在目前模型與資料下，新增 Hashtag 的預測沒有高於原始方案；因此模型無法提供正向效用估計。這不代表標籤本身一定無效，以下仍提供符合內容的創作者發想。"
            else:
                row["hashtag_utility_note"] = "此方案的 Model 6 預測高於原始方案；差異是模型情境估計，不代表實際加上標籤一定會增加觀看。"

        if not evidence:
            market_note = "目前沒有這些 Hashtag 的市場搜尋樣本可供比較。"
        elif all(item["topic_shorts_count_sample"] < 5 for item in evidence):
            market_note = "符合條件的 Shorts 樣本偏少，這些市場數字只適合當待測線索。"
        else:
            market_note = "有市場樣本可供檢視；樣本觀看數不代表使用 Hashtag 會帶來同等流量。"

        if not row["added_hashtags"] and not row["removed_hashtags"] and row["title_text_changed"]:
            change_note = "標題文字目前不是模型特徵；若主題與 Hashtag 數量不變，單改標題不會改變模型預測。"
        elif not row["added_hashtags"] and not row["removed_hashtags"]:
            change_note = "標題與 Hashtag 組合沒有改變，模型預測也不會改變。"
        elif forecast_delta:
            change_note = "Model 4 區間相對原始方案已列出差值；它反映小樣本模型關聯，不是修改的因果效果。"
        else:
            change_note = "請先檢查新增標籤是否準確描述影片，再決定是否採用。"
        row["backend_recommendation"] = f"{change_note} {market_note} 保留原本表達意圖，並避免加入影片內容未涵蓋的標籤。"

        if row.get("hashtag_utility_note"):
            original_text = " ".join(f"#{tag}" for tag in baseline.get("hashtags", [])) or "未輸入"
            added_text = " ".join(f"#{tag}" for tag in row.get("added_hashtags", [])) or "沒有新增"
            row["backend_recommendation"] += f" 原始 Hashtag：{original_text}。AI 建議新增：{added_text}。{row['hashtag_utility_note']}"


def _build_suggestion_comparisons(
    title: str,
    hashtags: list[str],
    analysis: dict,
    predictions: dict,
) -> list[dict]:
    rows = [{
        "plan_type": "original",
        "option": "原始方案",
        "topic": analysis["main_topic"],
        "title": title,
        "hashtags": hashtags,
        "reason": "創作者原始輸入，作為比較基準。",
        "preserved_meaning": "完整保留原始標題與 Hashtag。",
        "changed_expression": "無",
        "predictions": predictions,
    }]
    hashtag_groups = analysis["hashtag_options"]
    for suggestion in analysis["title_suggestions"]:
        rows.append({
            "plan_type": "title",
            "option": suggestion["style"],
            "topic": analysis["main_topic"],
            "title": suggestion["title"],
            "hashtags": hashtags,
            "reason": suggestion["reason"],
            "preserved_meaning": suggestion["preserved_meaning"],
            "changed_expression": suggestion["changed_expression"],
            "predictions": predictions,
        })
    original_keys = {normalize_hashtag(tag) for tag in hashtags}
    for option in hashtag_groups:
        additions = []
        addition_keys = set()
        for tag in option.get("hashtags", []):
            key = normalize_hashtag(tag)
            if key and key not in original_keys and key not in addition_keys:
                additions.append(tag.lstrip("#").strip())
                addition_keys.add(key)
        if not additions:
            continue
        rows.append({
            "plan_type": "hashtag",
            "option": option["name"],
            "topic": analysis["main_topic"],
            "title": title,
            "hashtags": [*hashtags, *additions],
            "added_hashtags": additions,
            "reason": option["reason"],
            "preserved_meaning": "標題完全保留。",
            "changed_expression": "僅調整 Hashtag。",
            "predictions": predictions,
        })
    return rows


def _build_topic_scenario_comparisons(
    topics: list[tuple[str, str]], market_results: list[dict], predictions: dict
) -> list[dict]:
    market_by_scenario = {
        item.get("scenario"): item
        for item in market_results
        if item.get("market_subject_type") != "hashtag"
    }
    rows = []
    for label, topic in topics:
        market = market_by_scenario.get(label)
        rows.append({
            "scenario": label,
            "topic": topic,
            "market_search_estimate": market.get("topic_shorts_search_estimate") if market else "not_searched",
            "market_sample_median_views": market.get("sample_view_median") if market else "not_searched",
            "market_view_sample_n": market.get("sample_view_count", 0) if market else 0,
            "prediction_7d_model2": predictions["Model 2"],
            "prediction_30d_model4": predictions["Model 4"],
            "prediction_difference_available": False,
            "prediction_note": "各情境使用相同基礎模型輸入；目前基礎模型沒有主題特徵。",
        })
    return rows


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="YouTube Shorts 第七、八階段互動原型")
    parser.add_argument("--title", help="影片標題；省略時互動詢問")
    parser.add_argument("--description", help="影片內容簡述")
    parser.add_argument("--hashtags", help="目前 Hashtag，以空格分隔")
    parser.add_argument("--duration", type=float, help="影片長度秒數")
    parser.add_argument("--date", help="預計發布日期 YYYY-MM-DD")
    parser.add_argument("--with-market", action="store_true", help="另外呼叫 YouTube API 搜尋三個主題情境")
    parser.add_argument("--market-results", type=int, default=50, help="每個情境抓取候選影片數，最多 50")
    parser.add_argument("--market-tag-limit", type=int, default=10, help="市場搜尋最多查幾個原始／建議 Hashtag")
    parser.add_argument("--model", default=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"), help="OpenAI 模型名稱")
    args = parser.parse_args()

    if not 1 <= args.market_results <= 50:
        parser.error("--market-results 必須介於 1～50。")
    if not 1 <= args.market_tag_limit <= 50:
        parser.error("--market-tag-limit 必須介於 1～50。")
    title, description, hashtags, duration, upload_date, weekday = _read_inputs(args)
    if not title:
        parser.error("標題不可空白。")
    openai_error = None
    try:
        analysis = ask_openai_for_analysis(
            title,
            description,
            hashtags,
            args.model,
            channel_title_examples=load_channel_title_examples(),
            known_categories=load_channel_categories(),
        )
    except (OpenAIKeyMissing, OpenAIRequestFailed) as exc:
        openai_error = str(exc)
        print(f"\n[本機規則模式] {exc}")
        print("已繼續執行；若要 LLM 生成品質，請修正 OpenAI 設定後重跑。")
        analysis = build_local_fallback_analysis(title, description, hashtags)
    analysis.setdefault("analysis_method", "openai_responses_api")
    _print_analysis(analysis)

    agrees = input("你認同目前判定的主要主題嗎？(Y/n)：").strip().lower()
    creator_topic = analysis["main_topic"]
    if agrees in {"n", "no"}:
        creator_topic = input("請輸入你認為更合適的主題：").strip() or analysis["main_topic"]

    predictions = predict_new_video(duration, weekday)["predictions"]
    topics = [
        ("A_AI原始判斷", analysis["main_topic"]),
        ("B_創作者確認", creator_topic),
        ("C_AI替代主題", analysis["alternative_topic"]),
    ]
    market_results = []
    market_error = None
    if args.with_market:
        unique_topic_count = len(set(topic for _, topic in topics))
        candidate_tags = list(hashtags)
        for option in analysis["hashtag_options"]:
            candidate_tags.extend(option.get("hashtags", []))
        unique_tag_count = len(set(tag.strip().lstrip("#") for tag in candidate_tags if tag.strip()))
        print(
            f"\n開始 YouTube 市場搜尋：最多 {unique_topic_count} 個主題查詢，"
            f"最多 {min(unique_tag_count, args.market_tag_limit)} 個 Hashtag 查詢。"
        )
        try:
            market_results = _market_scenarios(
                topics,
                analysis["search_keywords"],
                hashtags,
                analysis["hashtag_options"],
                args.market_results,
                args.market_tag_limit,
            )
        except RuntimeError as exc:
            market_error = str(exc)
            print(f"\n[市場搜尋未完成] {market_error}")
            print("AI／本機建議和基礎預測仍會繼續顯示。")
        if market_results:
            print("\n=== 市場樣本摘要 ===")
            for item in market_results:
                if item.get("market_subject_type") == "hashtag":
                    print(
                        f"{item['scenario']}：搜尋估計 {item['topic_shorts_search_estimate']}；"
                        f"候選 Shorts 樣本 {item['topic_shorts_count_sample']} 筆；"
                        f"樣本觀看中位數 {item['sample_view_median']} "
                        f"（有效觀看樣本 n={item['sample_view_count']}；{item['sample_view_median_status']}）。"
                    )
                else:
                    print(
                        f"{item['scenario']} / {item['topic_category']}："
                        f"候選 Shorts 樣本 {item['topic_shorts_count_sample']} 筆；"
                        f"搜尋估計 {item['topic_shorts_search_estimate']}；"
                        f"樣本觀看中位數 {item['sample_view_median']} "
                        f"（有效觀看樣本 n={item['sample_view_count']}；{item['sample_view_median_status']}）；"
                        f"近 30 日樣本數 {item['published_in_last_30d_sample_count']}。"
                    )
    else:
        print("\n未執行市場搜尋。需要市場結果時，請加上 --with-market。")

    integrated_data, integrated_market = build_integrated_dataset()
    integrated_metrics, integrated_cv, integrated_fitted = evaluate_integrated_models(integrated_data)
    integrated_predictor = IntegratedPredictor(integrated_data, integrated_fitted)
    live_tag_quality = {
        item["scenario"][len("Hashtag #"):]: float(item["hashtag_utility_score"])
        for item in market_results
        if item.get("market_subject_type") == "hashtag" and item.get("hashtag_utility_score") is not None
    }

    comparisons = _build_suggestion_comparisons(title, hashtags, analysis, predictions)
    for row in comparisons:
        row["integrated_predictions"] = integrated_predictor.predict(
            duration, weekday, row["hashtags"], analysis.get("main_category", row["topic"]),
            hashtag_utility_by_tag=live_tag_quality,
        )
    _add_backend_guidance(comparisons, market_results)
    topic_comparisons = _build_topic_scenario_comparisons(topics, market_results, predictions)
    for row in topic_comparisons:
        category_input = (
            analysis.get("main_category", "其他")
            if row["topic"] == analysis.get("main_topic")
            else row["topic"]
        )
        row["integrated_predictions"] = integrated_predictor.predict(
            duration, weekday, hashtags, category_input, hashtag_utility_by_tag=live_tag_quality
        )
    print("\n=== 主題情境比較 ===")
    for row in topic_comparisons:
        p7 = row["prediction_7d_model2"]
        print(
            f"{row['scenario']}：{row['topic']}；市場估計 {row['market_search_estimate']}；"
            f"市場樣本觀看中位數 {row['market_sample_median_views']}（n={row['market_view_sample_n']}）；"
            f"7日 Q40–Q60 {p7['conservative_views']:,}～{p7['optimistic_views']:,}。"
        )
        print(f"  預測說明：{row['prediction_note']}")
        p7 = row["integrated_predictions"]["predictions"]["Integrated Model 4"]["log_views_7d"]
        p30 = row["integrated_predictions"]["predictions"]["Integrated Model 4"]["log_views_30d"]
        print(f"  加入 Hashtag 數量與主題後：7日 Q40–Q60 {p7['q40_views']:,}～{p7['q60_views']:,}；30日 {p30['q40_views']:,}～{p30['q60_views']:,}。")
        if row["integrated_predictions"]["topic_was_unseen"]:
            print("  此主題不在歷史類別中，模型以『其他』處理；含主題模型以已知主題類別的預測平均作簡易估計。")
    print("\n=== 標題／Hashtag 多方案比較 ===")
    for row in comparisons:
        print(f"\n[{row['option']}] 主題：{row['topic']}")
        print(f"標題：{row['title']}")
        print(f"Hashtag：{' '.join('#' + t.lstrip('#') for t in row['hashtags'])}")
        print(f"理由：{row['reason']}")
        print(f"保留原意：{row['preserved_meaning']}")
        print(f"表達變更：{row['changed_expression']}")
        print(f"後端建議：{row['backend_recommendation']}")
        if row["hashtag_market_context"]:
            print("Hashtag 市場樣本：")
            for item in row["hashtag_market_context"]:
                tag_name = item["scenario"][len("Hashtag #"):]
                print(
                    f"  #{tag_name}：搜尋估計 {item['topic_shorts_search_estimate']}，"
                    f"樣本中位觀看 {item['sample_view_median']}。"
                )
        print(
            f"基礎預測區間：7日 Model 2 Q40–Q60 "
            f"{predictions['Model 2']['conservative_views']:,}～{predictions['Model 2']['optimistic_views']:,}；"
            f"30日 Model 4 Q40–Q60 "
            f"{predictions['Model 4']['conservative_views']:,}～{predictions['Model 4']['optimistic_views']:,}。"
        )
        p7 = row["integrated_predictions"]["predictions"]["Integrated Model 4"]["log_views_7d"]
        p30 = row["integrated_predictions"]["predictions"]["Integrated Model 4"]["log_views_30d"]
        print(f"含 Hashtag 數量／主題模型：7日 {p7['q40_views']:,}～{p7['q60_views']:,}；30日 {p30['q40_views']:,}～{p30['q60_views']:,}。")

    print(
        "\n說明：原 Model 1～4 仍只使用片長與發布星期；整合模型另外使用 Hashtag 數量與歷史主題。"
        "新增模型的方案預測會隨輸入特徵改變，但這是觀察資料關聯，不代表修改標題或 Hashtag 會造成同幅度的觀看變化。"
    )
    print("市場觀看數只來自本次搜尋樣本；搜尋總數為近似值，不是全站總量。")

    result = {
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "input": {
            "title": title,
            "description": description,
            "hashtags": hashtags,
            "duration_sec": duration,
            "upload_date": upload_date,
            "upload_weekday": weekday,
        },
        "ai_analysis": analysis,
        "openai_error": openai_error,
        "market_error": market_error,
        "creator_confirmed_topic": creator_topic,
        "topic_scenarios": [
            {"scenario": label, "topic": topic}
            for label, topic in topics
        ],
        "topic_scenario_comparisons": topic_comparisons,
        "market_summaries": market_results,
        "integrated_model_metrics": integrated_metrics.to_dict(orient="records"),
        "integrated_model_cv_rows": len(integrated_cv),
        "integrated_market_snapshot_rows": len(integrated_market),
        "suggestion_comparisons": comparisons,
        "model_limit": "原 Model 1～4 保持不變；另附 Integrated Model 1～5。Integrated Model 5 使用回填市場資料，僅探索用途。",
    }
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"shorts_assistant_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.json"
    output_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n完整結果已另存：{output_path}")


if __name__ == "__main__":
    main()
