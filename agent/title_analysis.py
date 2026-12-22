"""階段三：純 Python 標題與 Hashtag 客觀特徵分析（無 LLM、無外部 API）。

設計重點（研究正確性與防資料洩漏）：
1. 批次讀取 cleaned_data.csv 時只讀取 title 欄位（usecols=["title"]），
   完全不接觸觀看數、按讚數、留言數等發布後欄位，從程式結構上杜絕資料洩漏。
2. 只擷取客觀可驗證的文字特徵（長度、Hashtag、ft. 合作人數、標點與系列標籤），
   並提供透明的關鍵字規則初分類，明確標示為「規則粗分類」而非 AI 語意理解。
3. 輸出的 title_features.csv 另存於 專案/data/，絕不覆蓋 cleaned_data.csv。

執行方式：
- 批次分析歷史標題：  python 專案/agent/title_analysis.py
- 測試單一新影片標題：python 專案/agent/title_analysis.py --title "【蒂兒精華】測試標題?! #厄倫蒂兒 #vtuber #shorts"
"""

import argparse
from collections import Counter
from pathlib import Path
import re
import sys
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parent.parent
DATA_PATH = PROJECT_DIR / "data" / "cleaned_data.csv"
TITLE_FEATURES_PATH = PROJECT_DIR / "data" / "title_features.csv"
HASHTAG_SUMMARY_PATH = PROJECT_DIR / "output" / "hashtag_summary.csv"

# 通用標籤（幾乎每支 Shorts 都會放，不代表特定內容主題）
GENERIC_HASHTAGS = {"vtuber", "shorts", "short", "youtubeshorts"}

# 直播主 / 合作對象人名 Hashtag 清單（統一小寫比對；此類標籤與合作名單分開，絕不納入主題類型分析）
# 可隨未來新合作的直播主持續擴充；另會自動比對同一筆標題中 ft. 解析出的合作對象
STREAMER_HASHTAGS = set()

# 明確的遊戲名稱清單（若未來標題清楚出現遊戲名稱，才由核心標題判斷為遊戲對戰/賽事挑戰）
GAME_NAME_KEYWORDS = [
    "apex", "valorant", "特戰英豪", "lol", "英雄聯盟", "minecraft", "麥塊",
    "cs2", "csgo", "overwatch", "鬥陣特攻", "pubg", "絕地求生", "fortnite",
    "原神", "崩鐵", "星穹鐵道", "魔物獵人", "艾爾登法環", "瑪利歐",
]

# 透明、通用、可套用到新影片的關鍵字粗分類規則（依創作者回饋調整，不依觀看數調整）
TOPIC_RULES = [
    ("恐怖遊戲/遊戲反應", ["恐遊", "恐怖遊戲", "恐怖", "san值"]),
    ("造型/彩蛋", ["3d", "彩蛋", "新衣", "新造型", "造型", "外觀"]),
    ("互動/合作/吐槽精華", ["ft.", "大哥", "最好的朋友", "斥責", "互動", "聯動"]),
    ("搞笑反應", ["反差", "搞笑", "好笑", "可愛", "卡哇", "迷因"]),
]

DEFAULT_TOPIC = "搞笑反應"

CURIOSITY_PATTERNS = {
    "疑問懸念": r"[?？]",
    "驚嘆情緒": r"[!！]",
    "省略留白": r"\.{2,}|…",
    "括號補充/彩蛋": r"[()（）]",
    "引號台詞": r"[「」『』]",
}


def load_titles_only(data_path: Path = DATA_PATH) -> list[str]:
    """僅讀取 title 欄位，確保特徵擷取階段無法看到任何觀看或互動數據。"""
    if not data_path.exists():
        raise FileNotFoundError(
            f"找不到資料檔案：{data_path}\n"
            "請確認 專案/data/cleaned_data.csv 是否存在。"
        )
    df_titles = pd.read_csv(data_path, usecols=["title"], encoding="utf-8-sig")
    return df_titles["title"].fillna("").astype(str).tolist()


def extract_hashtags(title: str) -> list[str]:
    """擷取所有 #Hashtag（可正確拆分無空白黏連的標籤，例如 #傲魔魔#熙格諾絲）。"""
    return re.findall(r"#([^\s#|｜]+)", title)


def extract_series_prefix(title: str) -> str:
    """擷取開頭【...】中的系列/頻道標籤。"""
    match = re.search(r"【([^】]+)】", title)
    return match.group(1).strip() if match else ""


def extract_collaborators(title: str) -> list[str]:
    """擷取 ft. 後方的合作對象名單（支援頓號、逗號與空白分隔）。"""
    match = re.search(r"ft\.\s*([^|｜#]+)", title, flags=re.IGNORECASE)
    if not match:
        return []
    raw_text = match.group(1).strip()
    parts = [p.strip() for p in re.split(r"[、,，\s]+", raw_text) if p.strip()]
    return parts


def extract_core_title(title: str) -> str:
    """移除【前綴】、ft. 合作區塊、#Hashtag 與分隔符號，保留純標題主體。"""
    text = re.sub(r"【[^】]*】", "", title)
    text = re.sub(r"#[^\s#|｜]+", "", text)
    text = re.sub(r"ft\.\s*[^|｜#]+", "", text, flags=re.IGNORECASE)
    text = re.sub(r"[|｜]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def split_hashtags_by_role(
    hashtags: list[str],
    collaborators: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """將 Hashtag 拆分為：通用標籤、直播主/合作人名標籤、非人名主題/活動標籤。

    只有「非人名主題/活動標籤（topic_hashtags）」允許進入標題主題分析。
    """
    collab_keys = [c.strip().lower() for c in collaborators if len(c.strip()) >= 2]
    generic_tags: list[str] = []
    streamer_tags: list[str] = []
    topic_tags: list[str] = []

    for tag in hashtags:
        key = tag.strip().lower()
        if key in GENERIC_HASHTAGS:
            generic_tags.append(tag)
        elif key in STREAMER_HASHTAGS or any(ck in key or key in ck for ck in collab_keys):
            streamer_tags.append(tag)
        else:
            topic_tags.append(tag)

    return generic_tags, streamer_tags, topic_tags


def classify_topic_by_rules(
    core_title: str,
    topic_hashtags: list[str],
    has_collab: int,
) -> tuple[str, str, str, str]:
    """只針對 core_title 與非人名/非通用 topic_hashtags 進行規則粗分類。

    規則原則（依創作者修正）：
    - 遊戲分類只依核心標題中明確出現的遊戲名稱，不依 Hashtag 推斷。
    - 「反差」納入「搞笑反應」；「造型/彩蛋」自成一類。
    - 一般直播對話或遊戲反應預設為「搞笑反應」。
    """
    core_lower = core_title.lower()
    topic_tags_lower = " ".join(topic_hashtags).lower()
    text_for_match = f"{core_lower} {topic_tags_lower}".strip()

    matched_topics = []
    matched_terms = []

    # 遊戲主題只依核心標題中清楚出現的遊戲名稱判斷；不以 Hashtag 推斷。
    game_name_hits = [name for name in GAME_NAME_KEYWORDS if name.lower() in core_lower]
    if game_name_hits:
        matched_topics.append("遊戲對戰/賽事挑戰")
        matched_terms.append(f"遊戲對戰/賽事挑戰({', '.join(game_name_hits)})")

    # 2. 其餘主題規則
    for topic_name, keywords in TOPIC_RULES:
        hits = [kw for kw in keywords if kw.lower() in text_for_match]
        # 若標題本身有 ft. 且目前在互動/合作規則，額外標記
        if topic_name == "互動/合作/吐槽精華" and has_collab and "ft." not in hits:
            hits.append("ft.")
        if hits:
            matched_topics.append(topic_name)
            matched_terms.append(f"{topic_name}({', '.join(hits)})")

    if not matched_topics:
        return (
            DEFAULT_TOPIC,
            "",
            "default_creator_rule",
            f"未命中其他特定規則，依創作者定義預設歸類為「{DEFAULT_TOPIC}」（直播對話反應或遊戲反應）",
        )

    main_topic = matched_topics[0]
    secondary_topic = matched_topics[1] if len(matched_topics) > 1 else ""
    confidence = "rule_based_matched" if len(matched_terms) == 1 else "rule_based_multi_match"
    reason = "規則關鍵字命中：" + "；".join(matched_terms)
    return main_topic, secondary_topic, confidence, reason


def analyze_single_title(title: str) -> dict:
    """分析單一標題，將合作對象／人名 Hashtag 與主題分析明確分離。"""
    series_prefix = extract_series_prefix(title)
    hashtags = extract_hashtags(title)
    collaborators = extract_collaborators(title)
    core_title = extract_core_title(title)

    has_collab = int(len(collaborators) > 0)
    generic_tags, streamer_tags, topic_tags = split_hashtags_by_role(hashtags, collaborators)
    non_generic_tags = streamer_tags + topic_tags

    exclamation_count = core_title.count("!") + core_title.count("！")
    question_count = core_title.count("?") + core_title.count("？")
    has_ellipsis = int(bool(re.search(r"\.{2,}|…", core_title)))
    has_brackets_note = int(bool(re.search(r"[()（）]", core_title)))
    has_quotes = int(bool(re.search(r"[「」『』]", core_title)))

    # 情緒 / 懸念標記（客觀標點存在與否）
    emotional_flags = []
    if exclamation_count > 0:
        emotional_flags.append("驚嘆號")
    if question_count > 0:
        emotional_flags.append("問號")
    emotional_type = "、".join(emotional_flags) if emotional_flags else "無明顯標點情緒"

    curiosity_flags = [label for label, pat in CURIOSITY_PATTERNS.items() if re.search(pat, core_title)]
    curiosity_type = "、".join(curiosity_flags) if curiosity_flags else "無"

    main_topic, secondary_topic, confidence, reason = classify_topic_by_rules(
        core_title=core_title,
        topic_hashtags=topic_tags,
        has_collab=has_collab,
    )

    # keywords 僅保留非人名、非通用的主題/活動 Hashtag，避免混入直播主名字
    return {
        "title": title,
        "core_title": core_title,
        "series_prefix": series_prefix,
        "title_length": len(title),
        "core_title_length": len(core_title),
        "hashtag_count": len(hashtags),
        "non_generic_hashtag_count": len(non_generic_tags),
        "generic_hashtag_count": len(generic_tags),
        "streamer_hashtag_count": len(streamer_tags),
        "topic_hashtag_count": len(topic_tags),
        "has_vtuber_tag": int(any(t.lower() == "vtuber" for t in hashtags)),
        "has_shorts_tag": int(any(t.lower() == "shorts" for t in hashtags)),
        "hashtags": ", ".join(hashtags),
        "generic_hashtags": ", ".join(generic_tags),
        "streamer_hashtags": ", ".join(streamer_tags),
        "topic_hashtags": ", ".join(topic_tags),
        "has_collab": has_collab,
        "collab_count": len(collaborators),
        "collaborators": ", ".join(collaborators),
        "exclamation_count": exclamation_count,
        "question_count": question_count,
        "has_ellipsis": has_ellipsis,
        "has_brackets_note": has_brackets_note,
        "has_quotes": has_quotes,
        "main_topic": main_topic,
        "secondary_topic": secondary_topic,
        "keywords": ", ".join(topic_tags),
        "emotional_type": emotional_type,
        "curiosity_type": curiosity_type,
        "topic_confidence": confidence,
        "classification_reason": reason,
        "analysis_method": "pure_python_rule_based",
    }


def build_hashtag_summary(features_df: pd.DataFrame) -> pd.DataFrame:
    """統計所有歷史標題中各 Hashtag 的出現次數與角色分類（通用／人名／主題活動）。"""
    counter = Counter()
    display_name = {}
    role_map = {}

    role_columns = [
        ("generic_hashtags", "generic"),
        ("streamer_hashtags", "streamer_name"),
        ("topic_hashtags", "topic_or_event"),
    ]
    for col, role_label in role_columns:
        for tags_str in features_df[col]:
            if not tags_str:
                continue
            for tag in [t.strip() for t in tags_str.split(",") if t.strip()]:
                key = tag.lower()
                counter[key] += 1
                display_name.setdefault(key, tag)
                role_map[key] = role_label

    rows = [
        {
            "hashtag": display_name[key],
            "count": count,
            "pct_of_videos": round(count / len(features_df) * 100, 1),
            "hashtag_type": role_map[key],
            "is_generic": int(role_map[key] == "generic"),
            "used_for_topic_analysis": int(role_map[key] == "topic_or_event"),
        }
        for key, count in counter.most_common()
    ]
    return pd.DataFrame(rows)


def run_batch_analysis() -> tuple[pd.DataFrame, pd.DataFrame]:
    """對歷史 cleaned_data.csv 的標題執行純客觀特徵分析並輸出 CSV。"""
    titles = load_titles_only()
    records = [analyze_single_title(t) for t in titles]
    features_df = pd.DataFrame(records)
    hashtag_df = build_hashtag_summary(features_df)

    TITLE_FEATURES_PATH.parent.mkdir(parents=True, exist_ok=True)
    HASHTAG_SUMMARY_PATH.parent.mkdir(parents=True, exist_ok=True)

    features_df.to_csv(TITLE_FEATURES_PATH, index=False, encoding="utf-8-sig")
    hashtag_df.to_csv(HASHTAG_SUMMARY_PATH, index=False, encoding="utf-8-sig")
    return features_df, hashtag_df


def print_summary(features_df: pd.DataFrame, hashtag_df: pd.DataFrame) -> None:
    """印出易讀的統計摘要。"""
    print("=== 1. 標題特徵分析總覽（純 Python、未讀取任何觀看數據）===")
    print(f"分析筆數：{len(features_df)} 筆")
    print("\n數值特徵摘要：")
    num_cols = [
        "title_length",
        "core_title_length",
        "hashtag_count",
        "streamer_hashtag_count",
        "topic_hashtag_count",
        "collab_count",
        "exclamation_count",
        "question_count",
    ]
    print(features_df[num_cols].describe().loc[["mean", "std", "min", "50%", "max"]].round(2).to_string())

    print("\n=== 2. 系列前綴分布 ===")
    print(features_df["series_prefix"].value_counts().to_string())

    print("\n=== 3. 規則粗分類分布（僅供初探，非 LLM 語意理解）===")
    print(features_df["main_topic"].value_counts().to_string())

    print("\n=== 4. 合作（ft.）與標點特徵筆數 ===")
    print(f"包含 ft. 合作影片：{int(features_df['has_collab'].sum())} / {len(features_df)} 筆")
    print(f"含驚嘆號：         {int((features_df['exclamation_count'] > 0).sum())} / {len(features_df)} 筆")
    print(f"含問號：           {int((features_df['question_count'] > 0).sum())} / {len(features_df)} 筆")
    print(f"含省略號：         {int(features_df['has_ellipsis'].sum())} / {len(features_df)} 筆")
    print(f"皆含 #vtuber：     {int(features_df['has_vtuber_tag'].sum())} / {len(features_df)} 筆")
    print(f"皆含 #shorts：     {int(features_df['has_shorts_tag'].sum())} / {len(features_df)} 筆")

    print("\n=== 5. 最常出現的 Hashtag（前 10 名）===")
    print(hashtag_df.head(10).to_string(index=False))

    print("\n=== 6. 已輸出檔案 ===")
    print(f"- {TITLE_FEATURES_PATH}")
    print(f"- {HASHTAG_SUMMARY_PATH}")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="純 Python 標題與 Hashtag 客觀特徵分析工具")
    parser.add_argument("--title", type=str, help="測試分析單一新影片標題（不會寫入歷史 CSV）")
    args = parser.parse_args()

    if args.title:
        result = analyze_single_title(args.title)
        print("=== 單一標題客觀特徵分析 ===")
        for k, v in result.items():
            print(f"{k}: {v}")
        return

    features_df, hashtag_df = run_batch_analysis()
    print_summary(features_df, hashtag_df)


if __name__ == "__main__":
    main()
