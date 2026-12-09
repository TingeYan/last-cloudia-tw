#!/usr/bin/env python3
"""高速補齊排行榜前 120 名熱門角色（BWIKI 未涵蓋新角）之個性、特技與星盤技能繁中快取。"""

from __future__ import annotations

import json
import os
import re

from sync_data import DATA_DIR, ZH_CACHE_PATH, BatchTranslator
from zh_rules import translate_desc_rule, translate_skill_name_rule

TOP_N_UNITS = 120


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def main() -> int:
    os.environ.setdefault("ZH_TRANSLATE_BUDGET_SEC", "90")
    units = json.loads((DATA_DIR / "units.json").read_text("utf-8"))
    skills = {s["id"]: s for s in json.loads((DATA_DIR / "skills.json").read_text("utf-8"))}
    bwiki = json.loads((DATA_DIR / "bwiki_tw.json").read_text("utf-8"))
    translator = BatchTranslator(ZH_CACHE_PATH)

    bw_units = bwiki.get("units", {})
    bw_skills = bwiki.get("skills", {})

    needed: list[str] = []
    seen: set[str] = set()

    def enqueue(raw: str, is_name: bool = False) -> None:
        t = (raw or "").strip()
        if not t or t in seen or has_cjk(t):
            return
        if t in translator.cache and has_cjk(translator.cache[t]):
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
    if needed:
        translator.translate_missing(needed, f"前 {TOP_N_UNITS} 熱門角色缺口")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
