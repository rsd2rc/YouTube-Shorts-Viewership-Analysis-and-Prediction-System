"""依主題關鍵字蒐集 YouTube 市場樣本並整理可解讀的代理指標。

API 搜尋估計、影片樣本數、樣本觀看分布與近 30 日樣本觀看分開呈現；
這些數字都不代表 YouTube 全站的精確總量。
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR / "agent"))
import youtube_api


def _parse_published_at(value: str):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def search_topic_market(
    topic: str,
    keywords: list[str],
    max_results: int = 50,
    region_code: str = "TW",
    relevance_language: str = "zh-Hant",
    search_query_override: str | None = None,
) -> tuple[dict, list[dict]]:
    """每個情境最多發出一組搜尋請求，避免用大量關鍵字消耗 API 額度。"""
    cleaned_keywords = [str(k).strip() for k in keywords if str(k).strip()]
    primary_keyword = cleaned_keywords[0] if cleaned_keywords else topic
    query = search_query_override.strip() if search_query_override else " ".join(
        dict.fromkeys([topic.strip(), primary_keyword])
    )
    summary, rows = youtube_api.run_market_research(
        keywords=[query],
        max_results=max_results,
        region_code=region_code,
        relevance_language=relevance_language,
        save_csv=False,
    )

    now = datetime.now(timezone.utc)
    recent_cutoff = now - timedelta(days=30)
    candidates = [r for r in rows if r.get("shorts_status") == "shorts_candidate"]
    view_rows = [r for r in candidates if isinstance(r.get("view_count"), int)]
    recent = []
    for row in view_rows:
        published = _parse_published_at(row.get("published_at", ""))
        if published and recent_cutoff <= published <= now:
            recent.append(row)

    views = sorted(r["view_count"] for r in view_rows)
    recent_views = [r["view_count"] for r in recent]
    if not views:
        median_status = "unavailable_no_public_view_counts"
    elif len(views) < 5:
        median_status = "very_small_sample_under_5"
    elif len(views) < 20:
        median_status = "exploratory_sample_under_20"
    else:
        median_status = "sample_median_available"
    summary.update({
        "topic_category": topic,
        "topic_keyword_count": len(cleaned_keywords),
        "search_query_used": query,
        "topic_shorts_count_sample": len(candidates),
        "topic_shorts_search_estimate": summary.get("api_total_results_estimate", "unavailable"),
        "sample_view_count": len(views),
        "sample_view_median_status": median_status,
        "sample_view_median_scope": "本次最多抓取 50 筆結果中，可確認候選 Shorts 且有公開觀看數的樣本中位數；不是全部搜尋結果母體中位數。",
        "sample_view_min": min(views) if views else "unavailable",
        "sample_view_q25": round(float(pd.Series(views).quantile(0.25)), 2) if views else "unavailable",
        "sample_view_median": round(float(pd.Series(views).median()), 2) if views else "unavailable",
        "sample_view_mean": round(float(pd.Series(views).mean()), 2) if views else "unavailable",
        "sample_view_q75": round(float(pd.Series(views).quantile(0.75)), 2) if views else "unavailable",
        "sample_view_max": max(views) if views else "unavailable",
        "sample_views_sum": sum(views) if views else "unavailable",
        "published_in_last_30d_sample_count": len(recent),
        "last_30d_sample_views_sum": sum(recent_views) if recent_views else 0,
        "last_30d_sample_views_median": round(float(pd.Series(recent_views).median()), 2) if recent_views else "unavailable",
        "topic_market_index": "not_defined",
        "market_index_note": "尚未有可驗證的市場指數定義；不計算或納入模型。",
        "interpretation_note": (
            "topic_shorts_search_estimate 是搜尋結果近似值，並非全站 Shorts 總量；"
            "觀看分布及近 30 日觀看合計只涵蓋本次最多抓取的候選影片樣本。"
        ),
    })
    return summary, rows


def append_topic_market_record(record: dict) -> Path:
    path = PROJECT_DIR / "data" / "topic_market_data.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([record]).to_csv(
        path,
        mode="a",
        header=not path.exists(),
        index=False,
        encoding="utf-8-sig",
    )
    return path
