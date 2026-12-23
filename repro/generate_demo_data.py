"""Create clearly synthetic public demo data; never reads the private project data."""

from __future__ import annotations

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPRO = ROOT / "repro"
RNG = random.Random(20261221)

CATEGORIES = ["聊天互動", "搞笑反應", "遊戲精華", "造型彩蛋"]
TAGS = {
    "聊天互動": "示範互動",
    "搞笑反應": "示範反應",
    "遊戲精華": "示範遊戲",
    "造型彩蛋": "示範造型",
}


def main() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    REPRO.mkdir(parents=True, exist_ok=True)
    cleaned_rows = []
    sample_rows = []
    title_rows = []
    for index in range(27):
        category = CATEGORIES[index % len(CATEGORIES)]
        title = f"Synthetic Short {index + 1:02d} #{TAGS[category]} #示範頻道"
        upload_date = date(2025, 1, 1) + timedelta(days=index * 5)
        duration = 18 + (index * 7 % 43)
        views_7d = 800 + (index * 613 % 18000) + RNG.randint(0, 900)
        views_30d = views_7d + 500 + (index * 347 % 12000) + RNG.randint(0, 700)
        weekday = upload_date.weekday()
        cleaned_rows.append({
            "title": title,
            "upload_date": upload_date.isoformat(),
            "duration_sec": duration,
            "views_7d": views_7d,
            "views_30d": views_30d,
            "views_ratio_7d_30d": views_7d / views_30d,
            "upload_month": upload_date.month,
            "upload_weekday": weekday,
            "log_views_7d": math.log1p(views_7d),
            "log_views_30d": math.log1p(views_30d),
        })
        sample_rows.append({
            "title": title,
            "upload_date": upload_date.isoformat(),
            "duration_sec": duration,
            "views_7d": views_7d,
            "views_30d": views_30d,
            "topic_category": category,
            "hashtags": f"#{TAGS[category]} #示範頻道",
        })
        title_rows.append({"title": title, "main_topic": category})

    for filename, rows in [
        ("cleaned_data.csv", cleaned_rows),
        ("title_features.csv", title_rows),
        ("sample_data.csv", sample_rows),
    ]:
        target = DATA / filename if filename != "sample_data.csv" else REPRO / filename
        with target.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    quality_rows = []
    market_rows = []
    for index, tag in enumerate([*TAGS.values(), "示範頻道"]):
        median = 3500 + index * 1800
        sample_count = 8 + index
        match_rate = 0.55 + index * 0.05
        view_strength = min(1.0, math.log1p(median) / math.log1p(1_000_000))
        support = min(1.0, sample_count / 10)
        quality_rows.append({
            "hashtag": tag,
            "search_date": "2026-12-21",
            "sample_view_median": median,
            "sample_view_count": sample_count,
            "exact_match_rate": match_rate,
            "quality_score": 0.55 * view_strength + 0.25 * match_rate + 0.20 * support,
            "score_method": "synthetic teaching sample; not YouTube API data",
            "data_source": "synthetic demo only",
        })
        market_rows.append({
            "hashtag": tag,
            "hashtag_key": tag.casefold(),
            "market_search_estimate": 5000 + index * 1000,
            "market_median_views": median,
        })
    for filename, rows in [
        ("hashtag_quality_demo_records.csv", quality_rows),
        ("hashtag_market_snapshot.csv", market_rows),
    ]:
        with (DATA / filename).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
