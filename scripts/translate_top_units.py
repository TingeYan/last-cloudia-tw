#!/usr/bin/env python3
"""高速補齊排行榜前 120 名熱門角色（BWIKI 未涵蓋新角）之個性、特技與星盤技能繁中快取。"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from sync_data import DATA_DIR, USER_AGENT, ZH_CACHE_PATH, atomic_write_json, post_edit_zh
from zh_rules import translate_desc_rule, translate_skill_name_rule

TOP_N_UNITS = 120
MAX_SECONDS = 90


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def main() -> int:
    units = json.loads((DATA_DIR / "units.json").read_text("utf-8"))
    skills = {s["id"]: s for s in json.loads((DATA_DIR / "skills.json").read_text("utf-8"))}
    bwiki = json.loads((DATA_DIR / "bwiki_tw.json").read_text("utf-8"))
    cache: dict[str, str] = json.loads(ZH_CACHE_PATH.read_text("utf-8"))

    bw_units = bwiki.get("units", {})
    bw_skills = bwiki.get("skills", {})

    needed: list[str] = []
    seen: set[str] = set()

    def enqueue(raw: str, is_name: bool = False) -> None:
        t = (raw or "").strip()
        if not t or t in seen or has_cjk(t):
            return
        if t in cache and has_cjk(cache[t]):
            return
        if is_name and translate_skill_name_rule(t):
            return
        if not is_name and translate_desc_rule(t, strict_pure=True):
            return
        seen.add(t)
        needed.append(t)

    for u in units[:TOP_N_UNITS]:
        base_uid = u["id"].replace("_insight", "")
        if base_uid not in bw_units:
            for tr in u.get("traits", []):
                enqueue(tr.get("name", ""), is_name=True)
                enqueue(tr.get("desc", ""), is_name=False)
            for atk in u.get("attacks", []):
                enqueue(atk.get("name", ""), is_name=True)
                enqueue(atk.get("desc", ""), is_name=False)
        for sid in u.get("boardSkillIds", []):
            sk = skills.get(sid)
            if sk and sid not in bw_skills:
                if not (sk.get("nameZh") and has_cjk(sk["nameZh"])):
                    enqueue(sk.get("name", ""), is_name=True)
                enqueue(sk.get("desc", ""), is_name=False)

    print(f"前 {TOP_N_UNITS} 名熱門角色尚缺繁中項目：{len(needed)} 條", flush=True)
    if not needed:
        return 0

    batches: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for t in needed:
        safe = t[:700].replace("\n", " ")
        if cur and (cur_len + len(safe) > 2800 or len(cur) >= 22):
            batches.append(cur)
            cur = []
            cur_len = 0
        cur.append(t)
        cur_len += len(safe) + 12
    if cur:
        batches.append(cur)

    print(f"拆分為 {len(batches)} 批進行高速翻譯（限時 {MAX_SECONDS} 秒內安全完成）...", flush=True)
    start_ts = time.monotonic()
    done_items = 0

    for b_idx, items in enumerate(batches):
        if time.monotonic() - start_ts > MAX_SECONDS:
            print("已達安全時間上限，保存現有進度並結束。", flush=True)
            break

        joined = "\n".join(f"[[{idx}]] {txt[:700].replace(chr(10), ' ')}" for idx, txt in enumerate(items))
        body = urllib.parse.urlencode({"client": "gtx", "sl": "en", "tl": "zh-TW", "dt": "t", "q": joined}).encode("utf-8")
        try:
            req = urllib.request.Request(
                "https://translate.googleapis.com/translate_a/single",
                data=body,
                headers={"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"},
            )
            with urllib.request.urlopen(req, timeout=8) as resp:
                parsed = json.loads(resp.read().decode("utf-8", errors="ignore"))
            full = "".join(seg[0] for seg in parsed[0] if seg and seg[0])
            matches = list(re.finditer(r"\[\[\s*(\d+)\s*\]\]", full))
            if len(matches) == len(items):
                for i, m in enumerate(matches):
                    idx = int(m.group(1))
                    st = m.end()
                    ed = matches[i + 1].start() if i + 1 < len(matches) else len(full)
                    zh = post_edit_zh(full[st:ed].strip())
                    if 0 <= idx < len(items) and zh:
                        cache[items[idx]] = zh
                        done_items += 1
        except urllib.error.HTTPError as he:
            if he.code == 429:
                print(f"遭遇 429 限流，保存已翻譯之 {done_items} 條並停止。", flush=True)
                break
        except Exception:
            pass

        if (b_idx + 1) % 10 == 0:
            atomic_write_json(ZH_CACHE_PATH, cache)
        time.sleep(0.22)

    atomic_write_json(ZH_CACHE_PATH, cache)
    print(f"補譯結束：本次新增 {done_items} 條，zh_cache 共 {len(cache)} 條。", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
