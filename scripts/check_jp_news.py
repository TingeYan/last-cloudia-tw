#!/usr/bin/env python3
"""日版官方與日文 wiki 最新情報輕量檢查（v2.3.3）。

每 2 小時由 GitHub Actions 執行，負責官方／日文 wiki 的「新聞發現」，
不跑完整資料同步（完整同步仍由 scripts/sync_data.py 每天 04:00 TW 執行，
翻譯預算 900 秒、Gemini 429 風險高，不適合每 2 小時跑一次）。

來源（只抓新聞／公告，不抓 DPS 數值）：
  1. official_en  官方英文 news：https://www.lastcloudia.com/en/news/
     （列表頁為 JS 渲染，純 HTML 抓取拿不到文章連結，2026-12-10 實測
     為 empty；保留為來源是為了將來 HTML 結構改變時能自動抓到）
  2. official_jp  官方日文 news：https://www.lastcloudia.com/news/
     （HTML 內含 /news/<數字 id>/ 文章連結，是目前最可靠的官方來源）
  3. altema       Altema 速報：https://altema.jp/lastcloudia/sokuhou
     （2026-12-10 實測回 HTTP 403，疑似機器人防護；且頁面本身偏舊，
     metadata 上次更新為 2024-01-05，僅供補評價／確認）
  4. gamerch      Gamerch 首頁：https://gamerch.com/lastcloudia/
     （首頁沒有帶日期的新聞列表，只有 wiki 攻略頁，2026-12-10 實測
     為 empty；僅供補充）

不抓的來源：
  - ラスクラデータ保管庫（cf163808.cloudfree.jp）：DPS 數據站，不是新聞站。
  - GameWith 搜尋結果：沒有穩定的新聞列表 URL，不爬。
  - 官方 WP REST API（/wp-json/wp/v2/posts）：2026-12-10 實測回 HTTP 403。

容錯原則：每個來源獨立 try/except，任一來源失敗／空白都不會讓整
個執行失敗；來源狀態寫入 data/jp_news.json 的 sources（ok / error / empty）。
若所有來源都抓不到文章，保留舊的 jpPosts，不清空、不改 guides.json，
exit 0。合併後的文章與舊資料完全相同時也不寫入（避免失敗／無變動
的執行因 updatedAt 改變而每 2 小時推一次空 commit）；只有 guides.json
被完整同步清掉 jpPosts 時，才會從 jp_news.json 恢復。

輸出：
  - data/jp_news.json：
    {"updatedAt": "<TW ISO>", "sources": {name: "ok"|"error"|"empty"},
     "posts": [{"title": "<原文標題，不翻譯>", "url": ..., "date": ""|..., "source": name}]}
    每來源最多 10 篇，總數最多 20 篇，依來源優先順序排列。
  - data/guides.json（就地更新，保留既有 rerollGuide / bahaPosts / curated）：
    新增／刷新 jpPosts、jpSources，並更新 updatedAt。
    若 guides.json 不存在或無法解析，只寫 jp_news.json 並警告，不覆寫它。

注意：scripts/sync_data.py 每天 04:00 會整份重寫 guides.json（只含
updatedAt / rerollGuide / bahaPosts / curated），會清掉 jpPosts。
jp_news.json 不受該同步影響，是 jpPosts 的真相來源；本腳本每次執行
都會把 jp_news.json 的內容重新寫回 guides.json，所以最多 2 小時內
就會自動恢復。長期修正應改 sync_data.py 保留 jpPosts（本次未改）。

用法：
    python scripts/check_jp_news.py [--dry-run] [--data-dir data/]
標準函式庫限定，無外部依賴。
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DATA_DIR = ROOT_DIR / "data"

TW_TZ = timezone(timedelta(hours=8))
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)
TIMEOUT_SEC = 20
MAX_PER_SOURCE = 10
MAX_TOTAL = 20

# date patterns: 2026/12/10, 2026-12-10, 2026.11.17, 2026年12月10日
DATE_RE = re.compile(
    r"(20\d{2})[./\-年](\d{1,2})[./\-月](\d{1,2})日?"
)
ANCHOR_RE = re.compile(
    r'<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")

NAV_TITLES = {
    "home", "ホーム", "トップ", "top", "news", "お知らせ", "最新情報",
    "攻略", "wiki", "一覧", "more", "もっと見る", "詳細", "続きを読む",
    "last cloudia", "ラストクラウディア", "ラスクラ",
}

# URL fragments that are never news articles (wiki edit/admin/auth pages).
NEVER_NEWS_URL = (
    "/edit", "/history", "/member", "/join", "/admin", "/auth",
    "/comment", "/bbs", "/author", "/ranking", "/wikimenu",
)
# Title fragments that are never news articles.
NEVER_NEWS_TITLE = ("編集", "履歴", "ログイン", "新規登録", "メンバー",
                     "掲示板", "コメント", "ページトップ")


def tw_now_iso() -> str:
    return datetime.now(TW_TZ).isoformat(timespec="seconds")


def clean_text(raw: str) -> str:
    text = TAG_RE.sub(" ", raw)
    text = html.unescape(text)
    return WS_RE.sub(" ", text).strip()


def find_date(snippet: str) -> str:
    m = DATE_RE.search(snippet)
    if not m:
        return ""
    if m.group(1):
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
        raw = resp.read()
    # gzip is handled by urlopen only when requested; decode leniently.
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace")


def extract_posts(page_url: str, page_html: str, include_re: re.Pattern,
                  source: str, limit: int = MAX_PER_SOURCE,
                  require_date: bool = False) -> list[dict]:
    """Extract <a> links matching include_re, dedup by absolute URL."""
    seen: set[str] = set()
    posts: list[dict] = []
    for m in ANCHOR_RE.finditer(page_html):
        href, inner = m.group(1).strip(), m.group(2)
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        abs_url = urllib.parse.urljoin(page_url, href)
        # strip fragment and common tracking params for dedup
        abs_url = urllib.parse.urldefrag(abs_url).url
        if abs_url in seen:
            continue
        if not include_re.search(abs_url):
            continue
        if any(frag in abs_url for frag in NEVER_NEWS_URL):
            continue
        title = clean_text(inner)
        if len(title) < 6 or title.lower() in NAV_TITLES:
            continue
        if any(frag in title for frag in NEVER_NEWS_TITLE):
            continue
        # skip bare section / pagination links
        if title in {"1", "2", "3", "次へ", "前へ", "»", "«"}:
            continue
        # date: prefer the date in the title itself (JP titles start with
        # "2026.11.17 ..."); fall back to ~300 chars around the anchor.
        # (Searching the window first picks up the *previous* post's date.)
        date = find_date(title)
        if not date:
            start = max(0, m.start() - 300)
            end = min(len(page_html), m.end() + 300)
            date = find_date(clean_text(page_html[start:end]))
        if require_date and not date:
            # Gamerch top page has no dated news list: guide pages without
            # a date are not news, so skip them rather than polluting jpPosts.
            continue
        seen.add(abs_url)
        posts.append(
            {"title": title, "url": abs_url, "date": date, "source": source}
        )
        if len(posts) >= limit:
            break
    return posts


SOURCES: list[dict] = [
    {
        "name": "official_en",
        "label": "官方英文 news",
        "url": "https://www.lastcloudia.com/en/news/",
        # Exclude category / pagination pages (important/notice/others/event).
        # NOTE: the EN list page is JS-rendered; raw HTML contains no article
        # links at all (verified 2026-12-10), so this source is usually empty.
        "include": re.compile(
            r"/en/news/(?!important|notice|others|event|page/)[^/]+/?$",
            re.IGNORECASE),
    },
    {
        "name": "official_jp",
        "label": "官方日文 news",
        "url": "https://www.lastcloudia.com/news/",
        # JP articles are /news/<numeric id>/ ; category pages are excluded.
        "include": re.compile(r"/news/\d+/?$", re.IGNORECASE),
    },
    {
        "name": "altema",
        "label": "Altema 速報",
        "url": "https://altema.jp/lastcloudia/sokuhou",
        "include": re.compile(r"altema\.jp/lastcloudia/[^?]+", re.IGNORECASE),
    },
    {
        "name": "gamerch",
        "label": "Gamerch",
        "url": "https://gamerch.com/lastcloudia/",
        "include": re.compile(r"gamerch\.com/lastcloudia/[^?]+", re.IGNORECASE),
        # Gamerch top page has no dated news list (only wiki guide pages),
        # so only links with a nearby date count as news; usually empty.
        "require_date": True,
    },
]


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    tmp.replace(path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="只印出結果，不寫入任何檔案")
    parser.add_argument("--data-dir", default=None,
                        help="data 目錄（預設為 repo 根目錄下的 data/）")
    args = parser.parse_args(argv)

    data_dir = Path(args.data_dir) if args.data_dir else DEFAULT_DATA_DIR
    jp_path = data_dir / "jp_news.json"
    guides_path = data_dir / "guides.json"

    old_jp = load_json(jp_path, {}) if jp_path.exists() else {}
    old_posts: list[dict] = old_jp.get("posts", []) if isinstance(old_jp, dict) else []

    sources_status: dict[str, str] = {}
    new_posts: list[dict] = []

    for src in SOURCES:
        name = src["name"]
        try:
            page_html = fetch_html(src["url"])
        except Exception as exc:  # noqa: BLE001 - per-source tolerance
            sources_status[name] = "error"
            print(f"[{name}] error: {exc}", file=sys.stderr)
            continue
        posts = extract_posts(src["url"], page_html, src["include"], name,
                              require_date=src.get("require_date", False))
        sources_status[name] = "ok" if posts else "empty"
        print(f"[{name}] {sources_status[name]}: {len(posts)} posts")
        new_posts.extend(posts)

    # Merge: new posts first (in source-priority order), then old posts
    # not already seen, dedup by URL, cap total.
    merged: list[dict] = []
    seen_urls: set[str] = set()
    for post in new_posts + old_posts:
        url = post.get("url", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        merged.append(post)
        if len(merged) >= MAX_TOTAL:
            break

    if not merged:
        print("[WARN] 所有來源都沒有文章，保留舊資料，不寫入任何檔案。")
        return 0

    jp_data = {
        "updatedAt": tw_now_iso(),
        "sources": sources_status,
        "posts": merged,
    }

    if args.dry_run:
        print(json.dumps(jp_data, ensure_ascii=False, indent=2))
        return 0

    # No-change guard: if the merged posts are identical to the old ones
    # AND guides.json already carries them, write nothing. Without this,
    # a failed run (all sources error) would still bump updatedAt and
    # produce a meaningless commit every 2 hours.
    guides_existing = load_json(guides_path, None) if guides_path.exists() else None
    # Only jpPosts decides "no change": a transient source flip (ok -> error)
    # with identical posts must not produce a commit either.
    guides_current = (
        isinstance(guides_existing, dict)
        and guides_existing.get("jpPosts") == merged
    )
    if merged == old_posts and guides_current:
        print("[OK] 情報無變動，略過寫入。")
        return 0

    if merged != old_posts:
        write_json(jp_path, jp_data)
        print(f"[OK] 已寫入 {jp_path}（{len(merged)} 篇）")

    # Update guides.json in place, preserving everything else.
    if not guides_path.exists():
        print(f"[WARN] {guides_path} 不存在，只寫 jp_news.json，不建立 guides.json。")
        return 0
    guides = guides_existing
    if not isinstance(guides, dict):
        print(f"[WARN] {guides_path} 無法解析，只寫 jp_news.json，不覆寫 guides.json。")
        return 0
    guides["jpPosts"] = merged
    guides["jpSources"] = sources_status
    guides["updatedAt"] = jp_data["updatedAt"]
    write_json(guides_path, guides)
    print(f"[OK] 已更新 {guides_path} 的 jpPosts（{len(merged)} 篇）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
