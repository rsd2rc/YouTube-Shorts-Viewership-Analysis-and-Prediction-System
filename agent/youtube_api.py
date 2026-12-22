"""階段四：YouTube Data API v3 外部市場分析模組（僅使用 Python 內建標準庫）。

特色與限制聲明：
1. 不需額外安裝套件（使用內建 urllib / json / re / csv / pathlib）。
2. 自動從環境變數或 專案/.env 讀取 YOUTUBE_API_KEY，不在程式碼中寫死金鑰，也不會印出金鑰。
3. 使用 search.list 與 videos.list 抓取相關影片並去除重複 ID。
4. Shorts 篩選限制：YouTube Data API v3 沒有官方的 isShort 欄位，本模組採用保守候選規則：
   - duration_sec <= 60         -> shorts_candidate（保守 Shorts 候選）
   - 60 < duration_sec <= 180   -> unconfirmed_61_180s（可能是長版 Shorts 或一般短片，不直接混入）
   - duration_sec > 180         -> not_short_over_180s
5. totalResults 是 API 粗略估計值，不代表平台實際全部影片總數。
6. 時間一致性限制：現在抓到的市場資料只反映「蒐集當下」，不可直接當成 27 筆歷史影片發布當時的資料。
7. 若某項指標 API 未提供（例如創作者隱藏按讚數），一律標示 unavailable，絕不自行補值。

執行方式：
- 離線自我測試（不呼叫 API、不寫入真實市場 CSV）：
  python 專案/agent/youtube_api.py --self-test
- 單一或多個關鍵字搜尋（需先設定 專案/.env 的 YOUTUBE_API_KEY）：
  python 專案/agent/youtube_api.py --keywords "厄倫蒂兒 vtuber" "vtuber 精華 shorts" --max-results 25
"""

import argparse
from collections import Counter
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import statistics
import urllib.error
import urllib.parse
import urllib.request

PROJECT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_DIR / ".env"
MARKET_SUMMARY_PATH = PROJECT_DIR / "data" / "market_data.csv"
MARKET_CANDIDATES_PATH = PROJECT_DIR / "data" / "market_candidates_raw.csv"

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
FILTERING_RULE = "api_videoDuration=short & duration_sec<=60 (conservative Shorts candidate)"

# 若只傳單一簡單測試字詞時避免抓到無意義符號
STOP_TOKENS = {"shorts", "short", "vtuber", "youtube", "the", "and", "for", "with"}


def load_env_file(env_path: Path = ENV_PATH) -> dict[str, str]:
    """簡易讀取 .env 檔（不需安裝 python-dotenv）。"""
    values: dict[str, str] = {}
    if not env_path.exists():
        return values

    for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key:
            values[key] = val
    return values


def get_api_key(env_path: Path = ENV_PATH) -> str:
    """依序從系統環境變數與 專案/.env 取得 YOUTUBE_API_KEY。"""
    key = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not key:
        env_values = load_env_file(env_path)
        key = env_values.get("YOUTUBE_API_KEY", "").strip()

    if not key or key == "your_youtube_data_api_v3_key_here":
        raise RuntimeError(
            "找不到有效的 YOUTUBE_API_KEY。\n"
            f"請先將 {PROJECT_DIR / '.env.example'} 複製為 {env_path}，"
            "並填入你在 Google Cloud Console 取得的 YouTube Data API v3 金鑰。"
        )
    return key


def parse_iso8601_duration(duration_str: str) -> int | None:
    """將 YouTube ISO 8601 長度（如 PT45S、PT1M3S、PT1H2M）轉為秒數。"""
    if not duration_str:
        return None
    match = re.fullmatch(
        r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?",
        duration_str.strip(),
    )
    if not match:
        return None
    days, hours, minutes, seconds = (int(g) if g else 0 for g in match.groups())
    return days * 86400 + hours * 3600 + minutes * 60 + seconds


def classify_shorts_candidate(duration_sec: int | None) -> str:
    """依保守規則標記影片是否為 Shorts 候選（不宣稱等於官方分類）。"""
    if duration_sec is None or duration_sec <= 0:
        return "unconfirmed_no_duration"
    if duration_sec <= 60:
        return "shorts_candidate"
    if duration_sec <= 180:
        return "unconfirmed_61_180s"
    return "not_short_over_180s"


def _http_get_json(endpoint: str, params: dict) -> dict:
    """呼叫 YouTube Data API v3 並統一處理常見 HTTP / 額度錯誤。"""
    query = urllib.parse.urlencode(params)
    url = f"{YOUTUBE_API_BASE}/{endpoint}?{query}"
    req = urllib.request.Request(url, method="GET")

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        # 避免錯誤訊息意外帶出金鑰
        body = body.replace(params.get("key", ""), "[REDACTED]")
        if exc.code == 403 and "quotaExceeded" in body:
            raise RuntimeError("YouTube API 每日免費額度已用盡（quotaExceeded），請明日再試。") from exc
        if exc.code in (400, 403) and ("keyInvalid" in body or "API_KEY_INVALID" in body):
            raise RuntimeError("YOUTUBE_API_KEY 無效，請檢查 專案/.env 是否填寫正確。") from exc
        raise RuntimeError(f"YouTube API 請求失敗（HTTP {exc.code}）：{body[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"網路連線失敗，無法連線至 YouTube API：{exc.reason}") from exc


def search_video_ids(
    keyword: str,
    api_key: str,
    max_results: int = 25,
    region_code: str = "TW",
    relevance_language: str = "zh-Hant",
    published_after: str | None = None,
) -> tuple[list[str], int | str]:
    """呼叫 search.list 搜尋相關影片 ID 與 API 估計筆數。"""
    params = {
        "part": "snippet",
        "type": "video",
        "videoDuration": "short",
        "q": keyword,
        "maxResults": max(1, min(int(max_results), 50)),
        "regionCode": region_code,
        "relevanceLanguage": relevance_language,
        "key": api_key,
    }
    if published_after:
        params["publishedAfter"] = published_after

    data = _http_get_json("search", params)
    video_ids = []
    for item in data.get("items", []):
        vid = item.get("id", {}).get("videoId")
        if vid:
            video_ids.append(vid)

    total_est = data.get("pageInfo", {}).get("totalResults", "unavailable")
    return video_ids, total_est


def fetch_video_details(video_ids: list[str], api_key: str) -> list[dict]:
    """呼叫 videos.list（每批最多 50 筆）取得長度與公開統計。"""
    items: list[dict] = []
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i : i + 50]
        if not batch:
            continue
        params = {
            "part": "snippet,contentDetails,statistics",
            "id": ",".join(batch),
            "key": api_key,
        }
        data = _http_get_json("videos", params)
        items.extend(data.get("items", []))
    return items


def normalize_video_item(item: dict, search_keyword: str, search_date: str, region_code: str) -> dict:
    """將 videos.list 單筆 JSON 轉為乾淨結構化列，缺漏值標示 unavailable。"""
    snippet = item.get("snippet", {})
    content = item.get("contentDetails", {})
    stats = item.get("statistics", {})

    title = snippet.get("title", "")
    duration_iso = content.get("duration", "")
    duration_sec = parse_iso8601_duration(duration_iso)
    candidate_status = classify_shorts_candidate(duration_sec)

    raw_views = stats.get("viewCount")
    raw_likes = stats.get("likeCount")
    raw_comments = stats.get("commentCount")

    return {
        "search_date": search_date,
        "search_keyword": search_keyword,
        "region_code": region_code,
        "video_id": item.get("id", ""),
        "title": title,
        "channel_title": snippet.get("channelTitle", ""),
        "published_at": snippet.get("publishedAt", "unavailable"),
        "duration_iso": duration_iso or "unavailable",
        "duration_sec": duration_sec if duration_sec is not None else "unavailable",
        "shorts_status": candidate_status,
        "has_shorts_tag_in_title": int("#shorts" in title.lower()),
        "view_count": int(raw_views) if raw_views is not None else "unavailable",
        "like_count": int(raw_likes) if raw_likes is not None else "unavailable",
        "comment_count": int(raw_comments) if raw_comments is not None else "unavailable",
        "filtering_rule": FILTERING_RULE,
        "data_source": "YouTube Data API v3",
    }


def extract_top_keywords(titles: list[str], top_n: int = 8) -> str:
    """從候選 Shorts 標題中統計高頻 Hashtag 與常見詞彙。"""
    counter: Counter[str] = Counter()
    for title in titles:
        tags = re.findall(r"#([^\s#|｜]+)", title)
        for tag in tags:
            t = tag.strip().lower()
            if t and t not in STOP_TOKENS:
                counter[t] += 1
        # 若標題沒有足夠 Hashtag，也抓英文/數字詞與【...】標籤
        brackets = re.findall(r"【([^】]+)】", title)
        for b in brackets:
            b_clean = b.strip().lower()
            if b_clean and b_clean not in STOP_TOKENS:
                counter[b_clean] += 1

    if not counter:
        return "unavailable"
    return ", ".join(f"{k}({v})" for k, v in counter.most_common(top_n))


def compute_competition_level(shorts_count: int, api_total_est: int | str) -> str:
    """依探索性規則分級市場競爭/供給程度（非統計驗證指標）。"""
    if shorts_count < 5:
        return "low_confidence_insufficient_sample"
    if isinstance(api_total_est, int):
        if api_total_est >= 100000:
            return "high_supply_estimate"
        if api_total_est >= 10000:
            return "medium_supply_estimate"
        return "low_supply_estimate"
    return "unavailable"


def summarize_market_data(
    normalized_rows: list[dict],
    keywords: list[str],
    api_total_estimates: list[int | str],
    search_date: str,
    region_code: str,
    relevance_language: str,
) -> dict:
    """彙整符合保守 Shorts 條件之外部市場統計指標。"""
    shorts_rows = [r for r in normalized_rows if r["shorts_status"] == "shorts_candidate"]
    unconfirmed_rows = [r for r in normalized_rows if r["shorts_status"] == "unconfirmed_61_180s"]

    views = [r["view_count"] for r in shorts_rows if isinstance(r["view_count"], int)]
    likes = [r["like_count"] for r in shorts_rows if isinstance(r["like_count"], int)]
    durations = [r["duration_sec"] for r in shorts_rows if isinstance(r["duration_sec"], int)]

    valid_estimates = [e for e in api_total_estimates if isinstance(e, int)]
    total_est_display: int | str = max(valid_estimates) if valid_estimates else "unavailable"

    if len(shorts_rows) == 0:
        confidence_note = "未找到符合 duration<=60 秒的候選 Shorts，結果信心不足。"
    elif len(shorts_rows) < 5:
        confidence_note = "候選 Shorts 樣本少於 5 筆，統計極易受單一影片影響，僅供參考。"
    else:
        confidence_note = "僅代表蒐集當下搜尋樣本，不可當作歷史發布當時資料或平台全部總量。"

    return {
        "search_date": search_date,
        "search_keyword": " | ".join(keywords),
        "region_code": region_code,
        "relevance_language": relevance_language,
        "result_count": len(normalized_rows),
        "related_shorts_count": len(shorts_rows),
        "unconfirmed_61_180s_count": len(unconfirmed_rows),
        "api_total_results_estimate": total_est_display,
        "related_views_mean": round(statistics.mean(views), 2) if views else "unavailable",
        "related_views_median": round(statistics.median(views), 2) if views else "unavailable",
        "related_views_max": max(views) if views else "unavailable",
        "related_likes_mean": round(statistics.mean(likes), 2) if likes else "unavailable",
        "related_duration_mean": round(statistics.mean(durations), 2) if durations else "unavailable",
        "market_competition_level": compute_competition_level(len(shorts_rows), total_est_display),
        "keyword_frequency": extract_top_keywords([r["title"] for r in shorts_rows]),
        "filtering_rule": FILTERING_RULE,
        "data_source": "YouTube Data API v3",
        "confidence_note": confidence_note,
    }


def _append_csv_rows(csv_path: Path, rows: list[dict]) -> None:
    """以 utf-8-sig 安全附加寫入 CSV（保留歷史蒐集日期紀錄）。"""
    if not rows:
        return
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = csv_path.exists()
    fieldnames = list(rows[0].keys())
    with csv_path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if not file_exists:
            writer.writeheader()
        writer.writerows(rows)


def run_market_research(
    keywords: list[str],
    max_results: int = 25,
    region_code: str = "TW",
    relevance_language: str = "zh-Hant",
    published_after: str | None = None,
    save_csv: bool = True,
) -> tuple[dict, list[dict]]:
    """執行完整外部市場搜尋流程：search -> 去重 -> videos.list -> 篩選 -> 統計 -> 存檔。"""
    api_key = get_api_key()
    search_date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    seen_ids: set[str] = set()
    id_to_keyword: dict[str, str] = {}
    api_estimates: list[int | str] = []

    for kw in keywords:
        ids, total_est = search_video_ids(
            keyword=kw,
            api_key=api_key,
            max_results=max_results,
            region_code=region_code,
            relevance_language=relevance_language,
            published_after=published_after,
        )
        api_estimates.append(total_est)
        for vid in ids:
            if vid not in seen_ids:
                seen_ids.add(vid)
                id_to_keyword[vid] = kw

    unique_ids = list(seen_ids)
    raw_items = fetch_video_details(unique_ids, api_key) if unique_ids else []
    normalized_rows = [
        normalize_video_item(
            item=item,
            search_keyword=id_to_keyword.get(item.get("id", ""), keywords[0]),
            search_date=search_date,
            region_code=region_code,
        )
        for item in raw_items
    ]

    summary = summarize_market_data(
        normalized_rows=normalized_rows,
        keywords=keywords,
        api_total_estimates=api_estimates,
        search_date=search_date,
        region_code=region_code,
        relevance_language=relevance_language,
    )

    if save_csv:
        _append_csv_rows(MARKET_SUMMARY_PATH, [summary])
        _append_csv_rows(MARKET_CANDIDATES_PATH, normalized_rows)

    return summary, normalized_rows


def run_self_test() -> None:
    """離線單元測試：僅使用記憶體內的模擬資料驗證解析邏輯，絕不寫入真實市場 CSV。"""
    print("=== YouTube API 模組離線自我測試（不含真實 API 資料）===")
    assert parse_iso8601_duration("PT45S") == 45
    assert parse_iso8601_duration("PT1M3S") == 63
    assert parse_iso8601_duration("PT3M0S") == 180
    assert parse_iso8601_duration("PT1H2M3S") == 3723
    assert parse_iso8601_duration("INVALID") is None
    assert classify_shorts_candidate(45) == "shorts_candidate"
    assert classify_shorts_candidate(60) == "shorts_candidate"
    assert classify_shorts_candidate(61) == "unconfirmed_61_180s"
    assert classify_shorts_candidate(200) == "not_short_over_180s"
    assert classify_shorts_candidate(None) == "unconfirmed_no_duration"

    mock_items = [
        {
            "id": "mock_1",
            "snippet": {"title": "【測試精華】A #vtuber #厄倫蒂兒 #shorts", "channelTitle": "Ch1", "publishedAt": "2026-12-01T00:00:00Z"},
            "contentDetails": {"duration": "PT35S"},
            "statistics": {"viewCount": "10000", "likeCount": "500", "commentCount": "10"},
        },
        {
            "id": "mock_2",
            "snippet": {"title": "【測試精華】B #厄倫蒂兒 #遊戲 #shorts", "channelTitle": "Ch2", "publishedAt": "2026-12-02T00:00:00Z"},
            "contentDetails": {"duration": "PT55S"},
            "statistics": {"viewCount": "30000", "commentCount": "20"},  # 模擬隱藏按讚數
        },
        {
            "id": "mock_3",
            "snippet": {"title": "長版未確認短片", "channelTitle": "Ch3", "publishedAt": "2026-12-03T00:00:00Z"},
            "contentDetails": {"duration": "PT95S"},
            "statistics": {"viewCount": "99999", "likeCount": "999"},
        },
    ]
    rows = [normalize_video_item(it, "測試關鍵字", "2026-12-20 00:00:00", "TW") for it in mock_items]
    summary = summarize_market_data(rows, ["測試關鍵字"], [12345], "2026-12-20 00:00:00", "TW", "zh-Hant")

    assert summary["result_count"] == 3
    assert summary["related_shorts_count"] == 2
    assert summary["unconfirmed_61_180s_count"] == 1
    assert summary["related_views_mean"] == 20000.0
    assert summary["related_views_median"] == 20000.0
    assert summary["related_views_max"] == 30000
    assert summary["related_likes_mean"] == 500.0  # 僅計算有公開按讚數的候選 Shorts
    assert summary["related_duration_mean"] == 45.0
    assert summary["market_competition_level"] == "low_confidence_insufficient_sample"
    assert rows[1]["like_count"] == "unavailable"

    # 測試缺少 API Key 時的防呆提示（若環境已設定真實 Key 則跳過）
    if not os.environ.get("YOUTUBE_API_KEY") and not ENV_PATH.exists():
        try:
            get_api_key()
            raise AssertionError("應該拋出 RuntimeError")
        except RuntimeError as exc:
            print(f"防呆測試通過：{str(exc).splitlines()[0]}")

    print("所有離線單元測試通過！（未寫入 market_data.csv）")


def print_summary(summary: dict) -> None:
    """以好讀格式印出外部市場統計摘要。"""
    print("\n=== YouTube 外部市場分析結果（探索性市場參考）===")
    for key, val in summary.items():
        print(f"  {key}: {val}")
    print(f"\n已附加儲存至：\n- {MARKET_SUMMARY_PATH}\n- {MARKET_CANDIDATES_PATH}")


def main() -> None:
    parser = argparse.ArgumentParser(description="YouTube Data API v3 外部市場分析工具")
    parser.add_argument("--self-test", action="store_true", help="執行離線自我測試（不呼叫 API、不寫入 CSV）")
    parser.add_argument("--keywords", nargs="+", help="一個或多個搜尋關鍵字")
    parser.add_argument("--max-results", type=int, default=25, help="每個關鍵字最多抓取筆數（1～50）")
    parser.add_argument("--region", type=str, default="TW", help="地區代碼（預設 TW）")
    parser.add_argument("--lang", type=str, default="zh-Hant", help="語言代碼（預設 zh-Hant）")
    parser.add_argument(
        "--published-after",
        type=str,
        default=None,
        help="選填：限制發布時間起點（RFC 3339，例如 2026-11-20T00:00:00Z）",
    )
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return

    if not args.keywords:
        parser.error("請提供 --keywords \"關鍵字\"，或使用 --self-test 進行離線測試。")

    summary, _ = run_market_research(
        keywords=args.keywords,
        max_results=args.max_results,
        region_code=args.region,
        relevance_language=args.lang,
        published_after=args.published_after,
    )
    print_summary(summary)


if __name__ == "__main__":
    main()
