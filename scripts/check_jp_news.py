#!/usr/bin/env python3
"""日版官方與 Altema Wiki 最新情報輕量檢查（v2.4.0）。

由外部排程（如 Muse）透過 workflow_dispatch 觸發，負責官方／日文 wiki 的
「新聞與攻略異動發現」，不跑完整資料同步（scripts/sync_data.py 由
sync-and-pages.yml 另行執行）。

來源（免瀏覽器、純標準函式庫）：
  1. altema_rss   Altema RSS：https://altema.jp/lastcloudia/feed
     （網頁 HTML 對後端爬蟲回 HTTP 403，但官方 RSS 端點實測穩定回 HTTP 200，
     含最新更新標題、分類、摘要、連結與更新日期）
  2. official_en  官方英文 news：https://www.lastcloudia.com/en/news/
     （列表頁為 JS 渲染，純 HTML 抓取通常為 empty；保留備援）
  3. official_jp  官方日文 news：https://www.lastcloudia.com/news/
     （HTML 內含 /news/<數字 id>/ 文章連結）
  4. gamerch      Gamerch 首頁：https://gamerch.com/lastcloudia/
     （僅取帶日期連結，通常為 empty；保留備援）

容錯原則：每個來源獨立 try/except，任一來源失敗／空白都不會讓整個執行失敗。
只要至少有一個來源正常回應（ok / empty），即更新 data/meta.json 的
newsCheckedAt（台灣時間）讓網頁頂部顯示最新巡檢時間；若全部來源皆為 error
或完全無任何歷史文章，則保留舊檔不寫入。

輸出：
  - data/jp_news.json：依日期新到舊排序（最多 30 篇）
  - data/guides.json：就地更新 jpPosts、jpSources、updatedAt
  - data/meta.json：就地更新 newsCheckedAt、newsSources（保留 syncedAt 與 counts）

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
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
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
MAX_TOTAL = 30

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


def parse_rss_date(pub_raw: str) -> str:
    if not pub_raw:
        return ""
    try:
        dt = parsedate_to_datetime(pub_raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(TW_TZ).strftime("%Y-%m-%d")
    except Exception:
        return find_date(pub_raw)


def extract_rss_posts(rss_xml: str, source: str,
                      limit: int = MAX_PER_SOURCE) -> list[dict]:
    """Parse WordPress/standard RSS XML items into normalized post dicts."""
    root = ET.fromstring(rss_xml)
    seen: set[str] = set()
    posts: list[dict] = []
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title") or "")
        raw_link = (item.findtext("link") or "").strip()
        if not title or not raw_link:
            continue
        abs_url = urllib.parse.urldefrag(raw_link).url
        if abs_url in seen:
            continue
        seen.add(abs_url)
        date = parse_rss_date((item.findtext("pubDate") or "").strip())
        category = clean_text(item.findtext("category") or "")
        desc = clean_text(item.findtext("description") or "")
        entry: dict[str, str] = {
            "title": title,
            "url": abs_url,
            "date": date,
            "source": source,
        }
        if category:
            entry["category"] = category
        if desc:
            entry["summary"] = desc[:120] + ("…" if len(desc) > 120 else "")
        posts.append(entry)
        if len(posts) >= limit:
            break
    return posts


SOURCES: list[dict] = [
    {
        "name": "altema_rss",
        "label": "Altema",
        "url": "https://altema.jp/lastcloudia/feed",
        "kind": "rss",
    },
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
    meta_path = data_dir / "meta.json"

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
        if src.get("kind") == "rss":
            posts = extract_rss_posts(page_html, name)
        else:
            posts = extract_posts(src["url"], page_html, src["include"], name,
                                  require_date=src.get("require_date", False))
        sources_status[name] = "ok" if posts else "empty"
        print(f"[{name}] {sources_status[name]}: {len(posts)} posts")
        new_posts.extend(posts)

    # Merge: new posts first (in source-priority order), then old posts
    # not already seen, dedup by URL, sort newest date first, cap total.
    merged: list[dict] = []
    seen_urls: set[str] = set()
    for post in new_posts + old_posts:
        url = post.get("url", "")
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        merged.append(post)
    merged.sort(key=lambda p: p.get("date") or "", reverse=True)
    merged = merged[:MAX_TOTAL]

    if not merged:
        print("[WARN] 所有來源都沒有文章，保留舊資料，不寫入任何檔案。")
        return 0

    has_any_non_error = any(v in ("ok", "empty") for v in sources_status.values())
    now_tw = tw_now_iso()
    jp_data = {
        "updatedAt": now_tw,
        "sources": sources_status,
        "posts": merged,
    }

    if args.dry_run:
        print(json.dumps(jp_data, ensure_ascii=False, indent=2))
        return 0

    def bump_meta_check_time() -> None:
        if not has_any_non_error:
            return
        existing_meta = load_json(meta_path, {}) if meta_path.exists() else {}
        if not isinstance(existing_meta, dict):
            existing_meta = {}
        existing_meta["newsCheckedAt"] = now_tw
        existing_meta["newsSources"] = sources_status
        write_json(meta_path, existing_meta)
        print(f"[OK] 已更新 {meta_path} 巡檢時間 {now_tw}")

    guides_existing = load_json(guides_path, None) if guides_path.exists() else None
    guides_current = (
        isinstance(guides_existing, dict)
        and guides_existing.get("jpPosts") == merged
    )
    if merged == old_posts and guides_current:
        bump_meta_check_time()
        print("[OK] 情報無變動，已僅更新巡檢時間。")
        return 0

    if merged != old_posts:
        write_json(jp_path, jp_data)
        print(f"[OK] 已寫入 {jp_path}（{len(merged)} 篇）")

    # Update guides.json in place, preserving everything else.
    if not guides_path.exists():
        bump_meta_check_time()
        print(f"[WARN] {guides_path} 不存在，只寫 jp_news.json，不建立 guides.json。")
        return 0
    guides = guides_existing
    if not isinstance(guides, dict):
        bump_meta_check_time()
        print(f"[WARN] {guides_path} 無法解析，只寫 jp_news.json，不覆寫 guides.json。")
        return 0
    guides["jpPosts"] = merged
    guides["jpSources"] = sources_status
    guides["updatedAt"] = jp_data["updatedAt"]
    write_json(guides_path, guides)
    print(f"[OK] 已更新 {guides_path} 的 jpPosts（{len(merged)} 篇）")
    bump_meta_check_time()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
