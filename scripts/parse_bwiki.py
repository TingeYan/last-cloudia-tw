#!/usr/bin/env python3
"""將 data/bwiki_raw.json 解析並透過三層精準對齊產出繁中對照檔 data/bwiki_tw.json。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import zhconv

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
RAW_PATH = DATA_DIR / "bwiki_raw.json"
OUT_PATH = DATA_DIR / "bwiki_tw.json"

TW_TERM_FIXES: list[tuple[str, str]] = [
    ("眩暈", "暈眩"),
    ("暗屬性", "闇屬性"),
    ("地屬性", "樹屬性"),
    ("超必殺", "超必殺技"),
    ("超必殺技技", "超必殺技"),
    ("物理攻擊力", "物攻"),
    ("魔法攻擊力", "魔攻"),
    ("聖物技能", "聖物主動技"),
    ("能力板", "星盤"),
    ("技能費用", "SC"),
    ("震蕩", "震盪"),
]


def to_tw(text: str) -> str:
    if not text:
        return ""
    s = text.strip()
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    s = re.sub(r"<br\s*/?>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"\[\[[^|\]]+\|([^\]]+)\]\]", r"\1", s)
    s = re.sub(r"\[\[([^\]]+)\]\]", r"\1", s)
    s = s.replace("'''", "").replace("''", "")
    s = re.sub(r"\n{3,}", "\n\n", s)
    guarded = s.replace("里", "\ue000").replace("台", "\ue001")
    s = zhconv.convert(guarded, "zh-tw").replace("\ue000", "里").replace("\ue001", "台")
    for src, dst in TW_TERM_FIXES:
        s = s.replace(src, dst)
    return s.strip()


def parse_template_fields(wikitext: str) -> dict[str, str]:
    fields: dict[str, str] = {}
    cleaned = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    parts = re.split(r"\n\s*\|", "\n" + cleaned)
    for part in parts:
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip().lstrip("|")
        v = re.sub(r"\n\s*\}\}\s*$", "", v.strip()).strip()
        if k and v and not v.startswith("{{{"):
            fields[k] = v
    return fields


def extract_icon_id(icon_url: str) -> str:
    m = re.search(r"_(\d+)\.png", icon_url or "")
    return m.group(1) if m else ""


def main() -> None:
    raw: dict[str, str] = json.loads(RAW_PATH.read_text(encoding="utf-8"))

    cur_units = json.loads((DATA_DIR / "units.json").read_text("utf-8"))
    cur_arks = json.loads((DATA_DIR / "arks.json").read_text("utf-8"))
    cur_skills = json.loads((DATA_DIR / "skills.json").read_text("utf-8"))
    cur_equips = json.loads((DATA_DIR / "equips.json").read_text("utf-8"))

    gm_unit_by_id = {u["id"]: u for u in cur_units if not u.get("isInsight")}
    gm_ark_by_id = {a["id"]: a for a in cur_arks}
    gm_skill_by_id = {s["id"]: s for s in cur_skills}
    gm_equip_by_name = {e["name"].strip().lower(): e["id"] for e in cur_equips if e.get("name")}

    units: dict[str, Any] = {}
    arks: dict[str, Any] = {}
    bw_skills_raw: dict[str, dict[str, Any]] = {}
    bw_arks_meta: dict[str, dict[str, Any]] = {}
    bw_units_skills: dict[str, list[str]] = {}
    equips_by_gm_id: dict[str, Any] = {}

    for title, content in raw.items():
        fields = parse_template_fields(content)
        if title.startswith("Unit "):
            uid = fields.get("角色id") or title.split(" ", 1)[1].strip()
            name_tw = to_tw(fields.get("名称", ""))
            if not uid or not name_tw:
                continue

            traits = []
            for idx in ("1", "2"):
                t_name = to_tw(fields.get(f"个性{idx}名", ""))
                t_desc = to_tw(fields.get(f"个性{idx}", ""))
                if t_name or t_desc:
                    traits.append({"name": t_name, "desc": t_desc})

            attacks = {}
            for slot_key, field_prefix in (("skill1", "特技1"), ("skill2", "特技2"), ("skill3", "特技3"), ("special", "超必杀")):
                a_name = to_tw(fields.get(f"{field_prefix}名", ""))
                a_desc = to_tw(fields.get(field_prefix, ""))
                if a_name or a_desc:
                    attacks[slot_key] = {"name": a_name, "desc": a_desc}

            units[str(uid)] = {
                "nameZh": name_tw,
                "traits": traits,
                "attacks": attacks,
            }

            sk_ids = [x.strip() for x in fields.get("技能", "").split(",") if x.strip()]
            mg_ids = [x.strip() for x in fields.get("魔法", "").split(",") if x.strip()]
            bw_units_skills[str(uid)] = sk_ids + mg_ids

        elif title.startswith("Ark "):
            aid = fields.get("圣物id") or title.split(" ", 1)[1].strip()
            name_tw = to_tw(fields.get("圣物名称", ""))
            if not aid or not name_tw:
                continue

            eff_raw = fields.get("圣物效果", "")
            eff_levels = [seg.strip() for seg in eff_raw.split("#") if seg.strip()]
            max_eff = to_tw(eff_levels[-1]) if eff_levels else ""
            if max_eff in ("无", "無"):
                max_eff = ""

            ark_skill_raw = to_tw(fields.get("圣物技能", ""))
            if ark_skill_raw in ("无", "無"):
                ark_skill_raw = ""

            arks[str(aid)] = {
                "nameZh": name_tw,
                "traitDescZh": max_eff,
                "arkSkillDescZh": ark_skill_raw,
            }

            learn_ids = [x.strip() for x in fields.get("圣物学习技能", "").split(",") if x.strip()]
            aer_bw_id = fields.get("以太奖励", "").strip()
            bw_arks_meta[str(aid)] = {
                "learnIds": learn_ids,
                "aerBwId": aer_bw_id,
            }

        elif title.startswith("Skill "):
            sid = fields.get("技能id") or title.split(" ", 1)[1].strip()
            name_tw = to_tw(fields.get("技能名称", ""))
            desc_tw = to_tw(fields.get("技能描述", ""))
            ico = fields.get("技能图标id", "").strip()
            sc_raw = fields.get("技能sc", "").strip()
            sc_val = int(sc_raw) if sc_raw.lstrip("-").isdigit() else None
            if sid and (name_tw or desc_tw):
                bw_skills_raw[str(sid)] = {
                    "nameZh": name_tw,
                    "descZh": desc_tw,
                    "ico": ico,
                    "sc": sc_val,
                }

        elif title.startswith("Equip "):
            eid = fields.get("装备id") or title.split(" ", 1)[1].strip()
            name_tw = to_tw(fields.get("装备名称", ""))
            en_alias = fields.get("装备别称", "").strip().lower()
            eff_max = to_tw(fields.get("装备效果炼金MAX", "")) or to_tw(fields.get("装备效果", ""))
            src_tw = to_tw(fields.get("来源", ""))
            if eid and name_tw:
                eq_obj = {
                    "bwId": str(eid),
                    "nameZh": name_tw,
                    "descZh": eff_max,
                    "sourceZh": src_tw,
                }
                target_gm_id = gm_equip_by_name.get(en_alias) or str(eid)
                equips_by_gm_id[target_gm_id] = eq_obj
                equips_by_gm_id[f"bw_{eid}"] = eq_obj

    skills_by_gm_id: dict[str, Any] = {}

    # 層級 1：聖物學習技能按槽位順序 1-to-1 對齊（已驗證 220/220 長度一致）
    for aid, meta in bw_arks_meta.items():
        gm_ark = gm_ark_by_id.get(aid)
        if not gm_ark:
            continue
        gm_learns = gm_ark.get("learnableSkills") or []
        bw_learns = meta["learnIds"]
        if len(gm_learns) == len(bw_learns) and len(gm_learns) > 0:
            for gm_ls, bw_sid in zip(gm_learns, bw_learns):
                bw_sk = bw_skills_raw.get(bw_sid)
                if bw_sk:
                    skills_by_gm_id[gm_ls["id"]] = {
                        "nameZh": bw_sk["nameZh"],
                        "descZh": bw_sk["descZh"],
                    }

        # 聖物乙太裝備 1-to-1 對齊
        aer = gm_ark.get("aer")
        if aer and aer.get("type") == "Equip" and meta["aerBwId"]:
            bw_eq = equips_by_gm_id.get(f"bw_{meta['aerBwId']}")
            if bw_eq:
                equips_by_gm_id[str(aer["id"])] = {
                    "nameZh": bw_eq["nameZh"],
                    "descZh": bw_eq["descZh"],
                    "sourceZh": bw_eq["sourceZh"],
                }

    # 層級 2：角色星盤內依技能圖示數字 ID 唯一對齊（若同一角色內某圖示僅對應單一技能則直接鎖定）
    for uid, bw_sids in bw_units_skills.items():
        gm_u = gm_unit_by_id.get(uid)
        if not gm_u:
            continue
        bw_by_ico: dict[str, list[str]] = {}
        for bsid in bw_sids:
            bsk = bw_skills_raw.get(bsid)
            if bsk and bsk["ico"]:
                bw_by_ico.setdefault(bsk["ico"], []).append(bsid)

        gm_by_ico: dict[str, list[str]] = {}
        for gsid in gm_u.get("boardSkillIds") or []:
            gsk = gm_skill_by_id.get(gsid)
            if gsk:
                ico = extract_icon_id(gsk.get("icon", ""))
                if ico:
                    gm_by_ico.setdefault(ico, []).append(gsid)

        for ico, gm_list in gm_by_ico.items():
            bw_list = bw_by_ico.get(ico, [])
            if len(gm_list) == 1 and len(bw_list) == 1:
                gsid = gm_list[0]
                if gsid not in skills_by_gm_id:
                    bsk = bw_skills_raw[bw_list[0]]
                    skills_by_gm_id[gsid] = {
                        "nameZh": bsk["nameZh"],
                        "descZh": bsk["descZh"],
                    }

    # 層級 3：全局唯一圖示 ID 保底配對（全庫該圖示只出現 1 次的專屬/高階技能）
    gm_global_ico: dict[str, list[str]] = {}
    for gsid, gsk in gm_skill_by_id.items():
        ico = extract_icon_id(gsk.get("icon", ""))
        if ico:
            gm_global_ico.setdefault(ico, []).append(gsid)

    bw_global_ico: dict[str, list[str]] = {}
    for bsid, bsk in bw_skills_raw.items():
        if bsk["ico"]:
            bw_global_ico.setdefault(bsk["ico"], []).append(bsid)

    for ico, gm_list in gm_global_ico.items():
        bw_list = bw_global_ico.get(ico, [])
        if len(gm_list) == 1 and len(bw_list) == 1:
            gsid = gm_list[0]
            if gsid not in skills_by_gm_id:
                bsk = bw_skills_raw[bw_list[0]]
                skills_by_gm_id[gsid] = {
                    "nameZh": bsk["nameZh"],
                    "descZh": bsk["descZh"],
                }

    # 層級 4：直接同數字 ID（魔法技能等）
    for sid, bsk in bw_skills_raw.items():
        if sid in gm_skill_by_id and sid not in skills_by_gm_id:
            skills_by_gm_id[sid] = {
                "nameZh": bsk["nameZh"],
                "descZh": bsk["descZh"],
            }

    clean_equips = {k: v for k, v in equips_by_gm_id.items() if not k.startswith("bw_")}

    out = {
        "units": units,
        "arks": arks,
        "skills": skills_by_gm_id,
        "equips": clean_equips,
    }
    OUT_PATH.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    u_hit = sum(1 for u in cur_units if u["id"].replace("_insight", "") in units)
    a_hit = sum(1 for a in cur_arks if a["id"] in arks)
    s_hit = sum(1 for s in cur_skills if s["id"] in skills_by_gm_id)
    e_hit = sum(1 for e in cur_equips if e["id"] in clean_equips)
    print(f"Mapped OK -> units={u_hit}/{len(cur_units)}, arks={a_hit}/{len(cur_arks)}, skills={s_hit}/{len(cur_skills)}, equips={e_hit}/{len(cur_equips)}")


if __name__ == "__main__":
    main()
