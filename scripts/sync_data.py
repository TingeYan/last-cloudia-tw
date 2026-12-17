#!/usr/bin/env python3
"""《最後的克勞迪亞》攻略 APP 自動化資料建置管線 v2.0。

資料來源：
1. Google Sheets 權威強度榜試算表（Unit Tier List / Ark Tier List / Reroll Guide）
2. Last Cloudia Goldmine 公開 API（完整角色數值、星盤、聖物可學技、裝備與素材）
3. 巴哈姆特《最後的克勞迪亞》哈啦區（最新繁中攻略心得與情報索引）
4. 日服 Wiki（lastcloudiawiki.xyz.ci）主數據快照：僅補 Goldmine 尚未收錄的新角色／聖物

核心處理：
- 智慧角色／聖物映射（支援 [Insight] 啟示形態獨立評分條目與別稱匹配）
- 三層繁中翻譯管線（專業詞庫 + 規則直譯 + Google Translate 批次翻譯並快取於 data/zh_cache.json + 遊戲術語精校正）
- 自動分析產出角色「實戰推薦配裝指南」（排除星盤自帶免費技，列出優先聖物技能與出處）
"""

from __future__ import annotations

import csv
import html
import io
import json
import os
import re
import sys
import tempfile
import time
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import zhconv

from zh_rules import translate_desc_rule, translate_skill_name_rule

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
GLOSSARY_PATH = DATA_DIR / "zh_tw_glossary.json"
ZH_CACHE_PATH = DATA_DIR / "zh_cache.json"
BWIKI_TW_PATH = DATA_DIR / "bwiki_tw.json"

GOLDMINE_API = "https://api.lastcloudia-goldmine.com/api/lake-goldmine/"
IMAGEKIT_CDN = "https://ik.imagekit.io/lake/last-cloudia-goldmine/original"

SHEET_ID = "1DlfCFx3-SzIzY1eYUgYuONWCrWLRoaEiJoePVCN2TgQ"
SHEET_UNIT_TIER_GID = "396161227"
SHEET_ARK_TIER_GID = "108611762"
SHEET_REROLL_GID = "806500346"

BAHA_FORUM_URL = "https://forum.gamer.com.tw/B.php?bsn=35735"
BAHA_GUIDE_URL = "https://forum.gamer.com.tw/B.php?bsn=35735&subbsn=6"
BAHA_INFO_URL = "https://forum.gamer.com.tw/B.php?bsn=35735&subbsn=7"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def fetch_text(url: str, timeout: int = 18) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def fetch_json(url: str, timeout: int = 25) -> Any:
    return json.loads(fetch_text(url, timeout=timeout))


def fetch_sheet_csv(gid: str) -> list[list[str]]:
    url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={gid}"
    raw = fetch_text(url, timeout=20)
    return list(csv.reader(io.StringIO(raw)))


def load_json_file(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.stem}_", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        with tmp_path.open("r", encoding="utf-8") as f:
            json.load(f)
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def cdn_url(path: str | None) -> str:
    if not path or not isinstance(path, str):
        return ""
    if path.startswith("http://") or path.startswith("https://"):
        return path
    return f"{IMAGEKIT_CDN}{path if path.startswith('/') else '/' + path}"


def to_int(val: Any, default: int = 0) -> int:
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        s = val.strip().replace(",", "")
        if s.lstrip("-").isdigit():
            return int(s)
    return default


def to_score(val: Any) -> float | None:
    if isinstance(val, (int, float)):
        v = float(val)
        return round(v, 1) if v > 0 else 0.0
    if isinstance(val, str):
        s = val.strip()
        if not s or s.upper() in ("TBD", "N/A", "-", "—"):
            return None
        try:
            return round(float(s), 1)
        except ValueError:
            return None
    return None


def clean_desc(text: Any) -> str:
    if not isinstance(text, str):
        return ""
    cleaned = (
        text.replace("{:}", "\n")
        .replace("{#}", " ")
        .replace("{##}", " ")
        .replace("{::}", "\n")
    )
    cleaned = re.sub(r"\{[^}]*\}", "", cleaned)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def pick_effect_desc(effect_obj: Any) -> str:
    if not isinstance(effect_obj, dict):
        return ""
    orig = effect_obj.get("origEffect")
    if isinstance(orig, dict) and orig.get("description"):
        return clean_desc(orig["description"])
    lake = effect_obj.get("lakeEffect")
    if isinstance(lake, dict) and lake.get("description"):
        return clean_desc(lake["description"])
    return ""


def normalize_rarity_label(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    if s.isdigit():
        return f"★{s}"
    return s.upper()


def rarity_rank(val: Any) -> int:
    s = str(val or "").strip().upper()
    order = {"UR": 100, "LR": 90, "SSR": 80, "SR": 70, "R": 60}
    if s in order:
        return order[s]
    if s.isdigit():
        return int(s)
    return 0


# ================= 繁體中文翻譯與術語校正管線 =================

TERM_CORRECTIONS: list[tuple[str, str]] = [
    ("雙持武器", "二刀流"),
    ("雙持", "二刀流"),
    ("雙刀流", "二刀流"),
    ("方舟技能", "聖物主動技"),
    ("方舟特性", "聖物特性"),
    ("方舟乙太獎勵", "乙太獎勵 (AER)"),
    ("方舟", "聖物"),
    ("治療師", "補師"),
    ("能力板", "星盤"),
    ("技能板", "星盤"),
    ("傷害上限提升", "傷害上限"),
    ("破壞值", "破防值"),
    ("破壞者", "破防手"),
    ("破裂", "破防"),
    ("物理DPS", "物理輸出"),
    ("魔法DPS", "魔法輸出"),
    ("PDPS", "物理輸出"),
    ("MDPS", "魔法輸出"),
    ("SCT 電池", "全隊 SCT 充能機"),
    ("SCT電池", "全隊 SCT 充能機"),
    ("單手劍", "單劍"),
    ("神聖屬性", "光屬性"),
    ("土屬性", "樹屬性"),
    ("地球屬性", "樹屬性"),
    ("雷電屬性", "雷屬性"),
    ("黑暗屬性", "闇屬性"),
    ("無屬性武器", "無屬性"),
    ("非屬性", "無屬性"),
    ("降臨祭", "英雄降臨祭"),
    ("乙太獎勵", "乙太獎勵(AER)"),
    ("實用程式", "輔助機能"),
    ("令人驚嘆的、充實的套件", "極為完整強大的技能組"),
    ("遊戲中最好的單位", "當前版本最強角色之一"),
    ("最好的單位", "頂尖角色"),
    ("單位", "角色"),
    # 試算表評語常見機翻誤譯（perm support / power creep / bulk / super armor）
    ("燙髮支持", "常駐輔助"),
    ("燙髮", "常駐"),
    ("動力爬行者", "被新角超越"),
    ("超級裝甲", "霸體"),
    ("體積", "耐久"),
    ("著名的衛生部角色", "推薦英雄降臨祭限定角色"),
    ("衛生部角色", "英雄降臨祭限定角色"),
    ("快速重新滾動指南", "快速刷首抽指南"),
    ("如何快速重新捲動", "如何快速刷首抽"),
    ("重新滾動", "重刷首抽"),
    ("重新捲動", "重刷首抽"),
    ("費率提升角色", "機率 UP 當期角色"),
    ("本地食空間癖：Tombland", "冥墓空間"),
    ("障礙", "護盾"),
    # 修正機翻誤譯與名詞統一
    ("汽車大梅蒂斯", "自動高階睿智 (Auto Grand Metis)"),
    ("汽車超高級圈", "自動高階魔法陣"),
    ("汽車前勇敢", "自動高階勇氣 (Auto Ex Brave)"),
    ("汽車前堡", "自動高階堡壘 (Auto Ex Fort)"),
    ("汽車前梅蒂斯", "自動高階睿智"),
    ("汽車", "自動"),
    ("前勇敢", "高階勇氣 (Ex Brave)"),
    ("前堡", "高階堡壘 (Ex Fort)"),
    ("防爆排水管", "高階汲取 (Ex Drain)"),
    ("前排水管", "高階汲取 (Ex Drain)"),
    ("輕微傷害", "光屬性傷害"),
    ("使所採取的批評無效", "無效化受到的爆擊"),
    ("採取的批評", "受到的爆擊"),
    ("治療千兆增強", "治癒極階增幅"),
    ("千兆增強", "極階增幅"),
    ("千兆", "極階"),
    ("大梅蒂斯", "大睿智"),
    ("超高級魔法陣", "高階魔法陣"),
    ("連續的", "常駐"),
    ("連續 ", "常駐 "),
    ("持續加速", "常駐加速"),
    ("持續急速", "常駐加速"),
    ("黑暗技能傷害", "闇屬性特技傷害"),
    ("黑暗物理攻擊", "闇屬性物理攻擊"),
    ("黑暗魔法攻擊", "闇屬性魔法攻擊"),
    ("暗屬性", "闇屬性"),
    ("土屬性", "樹屬性"),
    ("地球屬性", "樹屬性"),
    ("閃電屬性", "雷屬性"),
    ("光屬性", "光屬性"),
    ("無屬性", "無屬性"),
    ("暴擊", "爆擊"),
    ("概率", "機率"),
    ("物理攻擊力", "物攻"),
    ("魔法攻擊力", "魔攻"),
    ("魔法力", "魔攻"),
    ("智力+", "INT +"),
    ("智力-", "INT -"),
    ("力量+", "STR +"),
    ("力量-", "STR -"),
    ("防禦+", "DEF +"),
    ("防禦-", "DEF -"),
    ("精神+", "MND +"),
    ("精神-", "MND -"),
    ("火力連擊", "火屬性連擊"),
    ("盟友", "我方隊友"),
    ("生命值", "HP"),
    ("特殊傷害", "超必殺傷害"),
    ("特殊量表", "超必殺計量條"),
    ("喪失行動能力的", "陣亡的"),
    ("最愛之劍", "愛劍"),
    ("衣服 ", "服裝 "),
    ("Quantavirus 部署", "量子病毒展開"),
    ("夏季炒作", "夏日狂熱"),
    ("裡維", "里維"),
    ("瓦爾基裡", "瓦爾基里"),
    ("塞裡歐斯", "塞里歐斯"),
    ("隆瓦裡歐", "隆瓦里歐"),
    ("馬裡烏斯", "馬里烏斯"),
    ("託裡修拉", "托里修拉"),
    ("裡格洛諾", "里格洛諾"),
    ("韋諾克裡夫", "韋諾克里夫"),
    ("裡格爾", "里格爾"),
    ("萊加裡昂", "萊加里昂"),
    ("迪裡昂", "迪里昂"),
    ("露囚裡安", "露囚里安"),
    ("舞臺", "舞台"),
    ("遺蹟", "遺跡"),
]


def post_edit_zh(text: str) -> str:
    if not text:
        return ""
    # 保護「里」「台」：zhconv zh-tw 會誤轉成「裡」「臺」，破壞音譯名（特里翁、斷頭台）
    guarded = text.replace("里", "\ue000").replace("台", "\ue001")
    out = zhconv.convert(guarded, "zh-tw").replace("\ue000", "里").replace("\ue001", "台")
    for src, dst in TERM_CORRECTIONS:
        out = out.replace(src, dst)
    # 僅在混入中文語境或明確界定詞元時替換殘留英文遊戲術語，避免破壞純英文原文
    if has_cjk(out):
        out = re.sub(r"(?<![A-Za-z])Boss\s*Wave(?![A-Za-z])", "頭目波次", out, flags=re.I)
        out = re.sub(r"(?<![A-Za-z])Wave(?![A-Za-z])", "波次", out, flags=re.I)
        out = re.sub(r"(?<![A-Za-z])buffs?(?![A-Za-z])", "增益", out, flags=re.I)
        out = re.sub(r"(?<![A-Za-z])debuffs?(?![A-Za-z])", "減益", out, flags=re.I)
        out = re.sub(r"(?<![A-Za-z])AoE(?![A-Za-z])", "範圍攻擊", out, flags=re.I)
        out = re.sub(r"([\u4e00-\u9fff])\s*Break(?![A-Za-z])", r"\1破防", out)
    out = out.replace("乙太獎勵(AER) (AER)", "乙太獎勵 (AER)")
    out = out.replace("乙太獎勵(AER)(AER)", "乙太獎勵 (AER)")
    return out.strip()


def pick_clean_zh(text: str | None) -> str:
    """僅採信含漢字且無日文假名之繁中文案，並套用術語與字形校正。"""
    s = post_edit_zh((text or "").strip())
    return s if s and has_cjk(s) and not has_kana(s) else ""


SKILL_RULE_PATTERNS: list[tuple[str, str]] = [
    (r"\bPhysical attack damage\b", "物理攻擊傷害"),
    (r"\bPhysical damage\b", "物理傷害"),
    (r"\bMagic attack damage\b", "魔法攻擊傷害"),
    (r"\bMagic damage\b", "魔法傷害"),
    (r"\bRegular attack damage\b", "普攻傷害"),
    (r"\bSkill attack damage\b", "特技攻擊傷害"),
    (r"\bSkill damage\b", "特技傷害"),
    (r"\bSpecial damage\b", "超必殺技傷害"),
    (r"\bdamage cap\b", "傷害上限"),
    (r"\bCrit(?:ical)? rate\b", "爆擊率"),
    (r"\bCrit(?:ical)? damage\b", "爆擊傷害"),
    (r"\bPhysical damage taken\b", "受到物理傷害"),
    (r"\bMagic damage taken\b", "受到魔法傷害"),
    (r"\bDamage taken\b", "受到傷害"),
    (r"\bDamage dealt\b", "造成傷害"),
    (r"\bSword Equipped:", "裝備劍時："),
    (r"\bAxe Equipped:", "裝備斧時："),
    (r"\bSpear Equipped:", "裝備槍時："),
    (r"\bHammer Equipped:", "裝備槌時："),
    (r"\bBow Equipped:", "裝備弓時："),
    (r"\bClaw Equipped:", "裝備爪時："),
    (r"\bMachine Equipped:", "裝備機械時："),
    (r"\bStaff Equipped:", "裝備杖時："),
    (r"\bArmor Equipped:", "裝備鎧甲時："),
    (r"\bClothes Equipped:", "裝備服裝時："),
    (r"\bTwo Weapons Equipped:", "二刀流時："),
    (r"\bWhen equipped with a (Sword|Axe|Spear|Hammer|Bow|Claw|Machine|Staff)\b", r"裝備\1時"),
    (r"\bWhen only weapon equipped is one [^:]+:", "僅裝備單一把武器時："),
    (r"\bWhen HP is full\b", "HP 全滿時"),
    (r"\bWhen HP is max\b", "HP 全滿時"),
    (r"\bWhen near death\b", "瀕死時"),
    (r"\bFire attack damage\b", "火屬性攻擊傷害"),
    (r"\bIce attack damage\b", "冰屬性攻擊傷害"),
    (r"\bEarth attack damage\b", "樹屬性攻擊傷害"),
    (r"\bThunder attack damage\b", "雷屬性攻擊傷害"),
    (r"\bLight attack damage\b", "光屬性攻擊傷害"),
    (r"\bDark attack damage\b", "闇屬性攻擊傷害"),
    (r"\bNo-Attribute attack damage\b", "無屬性攻擊傷害"),
    (r"\bAll attribute resistances\b", "全屬性抗性"),
    (r"\bFire resistance\b", "火抗"),
    (r"\bIce resistance\b", "冰抗"),
    (r"\bEarth resistance\b", "樹抗"),
    (r"\bThunder resistance\b", "雷抗"),
    (r"\bLight resistance\b", "光抗"),
    (r"\bDark resistance\b", "闇抗"),
    (r"\bSCT recovery speed\b", "SCT 回復速度"),
    (r"\bCast speed\b", "詠唱速度"),
    (r"\bMove speed\b", "移動速度"),
    (r"\bSkill stock\b", "特技庫存"),
    (r"\bMax HP\b", "最大 HP"),
    (r"\bMax MP\b", "最大 MP"),
    (r"\bBreak\b", "破防值"),
    (r"\bFaint\b", "暈眩值"),
    (r"\bBoss\b", "頭目"),
    (r"\bEnemies\b", "敵人"),
    (r"\bEnemy\b", "敵人"),
    (r"\bAllies\b", "全體我方"),
    (r"\bAlly\b", "我方"),
    (r"\bSelf\b", "自身"),
    (r"\bAt start of battle,?\b", "戰鬥開始時，"),
    (r"\bAt start of wave,?\b", "每波開始時，"),
    (r"\bWhen defeating an enemy,?\b", "擊敗敵人時，"),
    (r"\bChance to\b", "有機率"),
    (r"\bHigh chance to\b", "高機率"),
    (r"\bRecover\b", "回復"),
    (r"\bRestore\b", "回復"),
    (r"\bActivate to self:?", "對自身賦予"),
    (r"\binstead\b", "（改為套用）"),
    (r"\bPoison\b", "中毒"),
    (r"\bBlind\b", "失明"),
    (r"\bSilence\b", "沉默"),
    (r"\bCurse\b", "詛咒"),
    (r"\bStun\b", "麻痺"),
    (r"\bIllness\b", "疾病"),
    (r"\bResistance\b", "抗性"),
    (r"\bCounter\b", "反擊"),
    (r"\bRevive\b", "復活"),
    (r"\bGuard\b", "防禦"),
    (r"\bEvade\b", "迴避"),
    (r"\bSteal\b", "偷竊"),
    (r"\bPhysical\b", "物理"),
    (r"\bMagic\b", "魔法"),
    (r"\bHealing\b", "治療"),
    (r"\bAttack\b", "攻擊"),
    (r"\bDefense\b", "防禦"),
    (r"\bDamage\b", "傷害"),
    (r"\bEquipped\b", "裝備時"),
    (r"\bEffect\b", "效果"),
    (r"\bSpeed\b", "速度"),
    (r"\bBoost\b", "強化"),
]


def has_cjk(text: str) -> bool:
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def has_kana(text: str) -> bool:
    # 排除 U+30FB「・」：中文譯名常用作間隔號，並非日文假名
    return bool(re.search(r"[\u3040-\u30fa\u30fc-\u30ff]", text or ""))


def rule_translate_skill(text: str, allow_partial: bool = False) -> str | None:
    """針對常見標準數值/屬性增傷技能進行 0ms 本地直譯。"""
    t = (text or "").strip()
    if not t:
        return ""
    out = translate_desc_rule(t)
    if not out:
        return None
    if allow_partial:
        return out
    stripped = re.sub(r"\b(HP|MP|STR|DEF|INT|MND|SCT|SC|AP|Lv|AER|LB)\b", "", out)
    ascii_words = re.findall(r"[A-Za-z]{2,}", stripped)
    if not ascii_words:
        return out
    return None


class BatchTranslator:
    """帶本地快取、Gemini AI 翻譯引擎（自動降級免費端點）、429 熔斷與規則直譯的繁體中文翻譯器。"""

    def __init__(self, cache_path: Path) -> None:
        self.cache_path = cache_path
        self.cache: dict[str, str] = load_json_file(cache_path, {})
        self.lock = threading.Lock()
        self.dirty = False
        self.rate_limited = False
        self.gemini_api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        self.gemini_model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        self.use_gemini = bool(self.gemini_api_key)
        engine_label = f"Gemini AI ({self.gemini_model})" if self.use_gemini else "Google 免費端點（未設定 GEMINI_API_KEY，使用備援）"
        print(f"  [翻譯引擎] {engine_label}", flush=True)
        # 全程翻譯時間預算（可由環境變數覆寫）；超時即存檔收工，下次排程接續，不再以固定批次數硬截斷
        budget = int(os.environ.get("ZH_TRANSLATE_BUDGET_SEC", "900"))
        self.deadline = time.monotonic() + budget

    def get(self, text: str) -> str:
        t = (text or "").strip()
        if not t:
            return ""
        cached = self.cache.get(t, "")
        if cached and has_cjk(cached):
            return post_edit_zh(cached)
        ruled = translate_desc_rule(t, strict_pure=True)
        if ruled:
            return post_edit_zh(ruled)
        if cached:
            return post_edit_zh(cached)
        return ""

    def translate_missing(self, texts: list[str], label: str = "") -> None:
        if self.rate_limited:
            print(f"  [熔斷降級] {label}：改用本地規則直譯", flush=True)
            return

        unique_needed: list[str] = []
        seen: set[str] = set()
        for raw in texts:
            t = (raw or "").strip()
            if not t or t in seen or (t in self.cache and self.cache[t]):
                continue
            ruled = rule_translate_skill(t, allow_partial=False)
            if ruled:
                self.cache[t] = ruled
                self.dirty = True
                continue
            if re.fullmatch(r"[A-Za-z0-9\s+\-/%.,:()]+", t) and len(t) <= 14:
                self.cache[t] = t
                continue
            seen.add(t)
            unique_needed.append(t)

        if not unique_needed:
            self.save()
            print(f"  [翻譯快取命中] {label}：0 筆待翻", flush=True)
            return

        max_items = 20 if self.use_gemini else 15
        max_chars = 2800 if self.use_gemini else 2200
        max_len = 1400 if self.use_gemini else 700
        batches: list[list[tuple[str, str]]] = []
        cur: list[tuple[str, str]] = []
        cur_chars = 0
        for t in unique_needed:
            safe_t = t[:max_len]
            if cur and (cur_chars + len(safe_t) > max_chars or len(cur) >= max_items):
                batches.append(cur)
                cur = []
                cur_chars = 0
            cur.append((t, safe_t))
            cur_chars += len(safe_t) + 12
        if cur:
            batches.append(cur)

        print(f"  [翻譯中] {label}：共 {len(unique_needed)} 筆，分 {len(batches)} 批（有時間預算，可續跑）...", flush=True)

        for b_idx, items in enumerate(batches):
            if self.rate_limited:
                break
            if time.monotonic() > self.deadline:
                print("    [時間預算用盡] 已存檔，剩餘項目留待下次同步接續翻譯", flush=True)
                break
            translated_map = self._translate_batch(items)
            if translated_map is None:
                break
            for orig_txt, seg_zh in translated_map.items():
                if seg_zh:
                    self.cache[orig_txt] = seg_zh
                    self.dirty = True
            if (b_idx + 1) % 8 == 0:
                self.save()
            time.sleep(4.2 if self.use_gemini else 0.5)

        self.save()
        print(f"  [翻譯結束] {label}：目前快取共 {len(self.cache)} 筆", flush=True)

    def _translate_batch(self, items: list[tuple[str, str]]) -> dict[str, str] | None:
        if self.use_gemini:
            res = self._translate_batch_gemini(items)
            if res is not None:
                return res
            if self.rate_limited:
                return None
        return self._translate_batch_google(items)

    def _translate_batch_gemini(self, items: list[tuple[str, str]]) -> dict[str, str] | None:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.gemini_model}:generateContent"
        system_prompt = (
            "你是手遊《最後的克勞迪亞（Last Cloudia）》繁體中文（台灣）本地化譯者。"
            "請將輸入的 JSON 字串陣列逐項精準翻譯為自然流暢的台灣繁體中文，回傳完全等長的 JSON 字串陣列。"
            "術語規則：Ark=聖物、AER=乙太獎勵 (AER)、Dual Wield/DW=二刀流、Single Wield/SW=單持、"
            "DoH=英雄降臨祭、Ability Board=星盤、Earth=樹屬性、Dark=闇屬性、Break=破防、Super Armor=霸體、"
            "Special=超必殺技、Flinch=退縮；保留 HP/MP/STR/DEF/INT/MND/SCT/SC/PDPS/MDPS/PvE/PvP/GVG；"
            "保護「里／台」字形（里維、瓦爾基里、舞台、斷頭台）絕不寫為「裡／臺」。"
        )
        payload = json.dumps(
            {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": json.dumps([s for _, s in items], ensure_ascii=False)}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/json", "x-goog-api-key": self.gemini_api_key}
        parsed = self._request_with_backoff(endpoint, payload, headers, timeout=25)
        if parsed is None:
            return None
        if isinstance(parsed, dict) and parsed.get("_auth_error"):
            print("    [降級] Gemini API 金鑰無效或無權限，自動改用免費備援端點", flush=True)
            self.use_gemini = False
            return {}
        try:
            text_out = parsed["candidates"][0]["content"]["parts"][0]["text"]
            arr = json.loads(text_out)
            if isinstance(arr, list) and len(arr) == len(items):
                return {items[i][0]: post_edit_zh(str(arr[i]).strip()) for i in range(len(items)) if str(arr[i]).strip()}
        except Exception:
            pass
        return {}

    def _translate_batch_google(self, items: list[tuple[str, str]]) -> dict[str, str] | None:
        payload_lines = [f"[[{idx}]] {safe_txt.replace(chr(10), ' ')}" for idx, (_, safe_txt) in enumerate(items)]
        joined = "\n".join(payload_lines)
        body = urllib.parse.urlencode({"client": "gtx", "sl": "en", "tl": "zh-TW", "dt": "t", "q": joined}).encode("utf-8")
        headers = {"User-Agent": USER_AGENT, "Content-Type": "application/x-www-form-urlencoded"}
        parsed = self._request_with_backoff("https://translate.googleapis.com/translate_a/single", body, headers, timeout=10)
        if parsed is None:
            return None
        out: dict[str, str] = {}
        try:
            translated_full = "".join(seg[0] for seg in parsed[0] if seg and seg[0])
            matches = list(re.finditer(r"\[\[\s*(\d+)\s*\]\]", translated_full))
            if len(matches) == len(items):
                for i, m in enumerate(matches):
                    idx = int(m.group(1))
                    start = m.end()
                    end = matches[i + 1].start() if i + 1 < len(matches) else len(translated_full)
                    seg_zh = post_edit_zh(translated_full[start:end].strip())
                    if 0 <= idx < len(items) and seg_zh:
                        out[items[idx][0]] = seg_zh
        except Exception:
            pass
        return out

    def _request_with_backoff(self, url: str, body: bytes, headers: dict[str, str], timeout: int = 15) -> Any | None:
        """呼叫翻譯端點；遇 429 以遞增等待重試，仍被限流則熔斷（回傳 None），絕不硬闖。"""
        for wait_sec in (0, 20, 60):
            if wait_sec:
                time.sleep(wait_sec)
            try:
                req = urllib.request.Request(url, data=body, headers=headers)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    return json.loads(resp.read().decode("utf-8", errors="ignore"))
            except urllib.error.HTTPError as he:
                if he.code in (401, 403) and "generativelanguage" in url:
                    return {"_auth_error": True}
                if he.code != 429:
                    if "generativelanguage" in url:
                        print(f"    [Gemini HTTP {he.code}] 請求失敗，本批改用備援端點", flush=True)
                    return {}
            except Exception:
                return {}
        self.rate_limited = True
        print(f"    [熔斷] 持續 429 限流，已保存快取 {len(self.cache)} 筆，剩餘項目留待下次同步", flush=True)
        return None

    def save(self) -> None:
        with self.lock:
            if self.dirty:
                atomic_write_json(self.cache_path, self.cache)
                self.dirty = False


# ================= 名稱對齊與資料標準化 =================

def clean_name_key(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"\[Insight\]", "", s, flags=re.I)
    s = s.replace("\n", " ")
    s = re.sub(r"[^a-zA-Z0-9\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip().lower()
    return s


def match_goldmine_unit(sheet_name: str, gm_units: list[dict[str, Any]]) -> dict[str, Any] | None:
    is_insight = "[insight]" in sheet_name.lower()
    base = re.sub(r"\[Insight\]", "", sheet_name, flags=re.I).replace("\n", " ").strip()
    base_low = re.sub(r"\s+", " ", base).lower()
    key_clean = clean_name_key(base)
    key_nospace = key_clean.replace(" ", "")
    before_comma = clean_name_key(base.split(",")[0])

    # 1. 精確英文比對
    for u in gm_units:
        if u["name"].lower() == base_low:
            return u
    # 2. 清理標點與重音比對 / 無空白完全比對
    for u in gm_units:
        uk = clean_name_key(u["name"])
        if uk == key_clean or uk.replace(" ", "") == key_nospace:
            return u
    # 3. 逗號前主稱（如 Telestio, God of Ruin -> Telestio）
    if before_comma and len(before_comma) >= 3:
        for u in gm_units:
            if clean_name_key(u["name"]) == before_comma:
                return u
    # 4. 詞彙交集最高匹配（處理如 Genius Archer Phal / Phal、Prince Gorm / Gorm 等）
    tokens = [w for w in key_clean.split() if len(w) >= 3 and w not in ("the", "god", "lord", "prefect", "insight")]
    if tokens:
        best_u = None
        best_score = 0
        for u in gm_units:
            u_tokens = set(clean_name_key(u["name"]).split())
            overlap = sum(1 for tk in tokens if tk in u_tokens)
            # 檢查 charName 匹配 + shiftName 加分
            if overlap > best_score and overlap >= max(1, len(tokens) - 1):
                best_score = overlap
                best_u = u
            elif not is_insight and u.get("characterName") and clean_name_key(u["characterName"]) == key_clean:
                return u
        if best_u:
            return best_u
    return None


def match_goldmine_ark(sheet_name: str, gm_arks: list[dict[str, Any]]) -> dict[str, Any] | None:
    s_low = re.sub(r"\s+", " ", sheet_name.replace("\n", " ")).strip().lower()
    s_clean = clean_name_key(sheet_name)
    for a in gm_arks:
        if a["name"].lower() == s_low or clean_name_key(a["name"]) == s_clean:
            return a
    for a in gm_arks:
        ac = clean_name_key(a["name"])
        if len(s_clean) >= 5 and (s_clean in ac or ac in s_clean):
            return a
    return None


def infer_unit_zh(name: str, char_name: str, shift_name: str, unit_map: dict[str, str], is_insight: bool = False) -> str:
    clean = re.sub(r"\[Insight\]", "", name, flags=re.I).replace("\n", " ").strip()
    prefix = "【啟示】" if is_insight else ""
    if clean in unit_map:
        return prefix + unit_map[clean]
    base_zh = unit_map.get(char_name, "")
    if base_zh and shift_name:
        return f"{prefix}{base_zh}（{shift_name}）"
    if base_zh:
        return prefix + base_zh
    # 若沒有字典命中，查試算表逗號前主稱
    short_key = clean.split(",")[0].strip()
    if short_key in unit_map:
        return f"{prefix}{unit_map[short_key]}（{clean}）"
    return f"{prefix}{clean}"


def exact_glossary_match(entry: dict[str, Any], glossary_map: dict[str, str]) -> str:
    """若角色或聖物於主詞庫具備精確條目，回傳該官方譯名（避免被 BWIKI 或快取覆寫）。"""
    name = (entry.get("name") or "").strip()
    if name in glossary_map:
        return glossary_map[name]
    sheet_clean = re.sub(r"\[Insight\]", "", entry.get("sheetName", ""), flags=re.I).replace("\n", " ").strip()
    return glossary_map.get(sheet_clean, "")


def translate_roles(raw_role_str: str, role_map: dict[str, str]) -> list[str]:
    if not raw_role_str:
        return []
    tokens = [re.sub(r"\s+", " ", t).strip() for t in re.split(r"[\n,/]+", raw_role_str) if t.strip()]
    out: list[str] = []
    for tk in tokens:
        if re.fullmatch(r"[~\-_=*.\s]+", tk):
            continue
        if tk in role_map:
            out.append(role_map[tk])
        else:
            # 比對關鍵片段
            matched = False
            for k, v in role_map.items():
                if k.lower() == tk.lower():
                    out.append(v)
                    matched = True
                    break
            if not matched:
                out.append(tk)
    return list(dict.fromkeys(out))


def infer_primary_attribute(unit: dict[str, Any]) -> str:
    attacks = unit.get("attacks")
    if not isinstance(attacks, dict):
        return "neutral"
    counts: dict[str, int] = {}
    for slot in ("skill1", "skill2", "skill3", "special"):
        atk = attacks.get(slot)
        if isinstance(atk, dict):
            attr = str(atk.get("attribute") or "neutral").lower()
            if attr and attr != "weapon":
                counts[attr] = counts.get(attr, 0) + 1
    if not counts:
        return "neutral"
    non_neutral = {k: v for k, v in counts.items() if k != "neutral"}
    target = non_neutral or counts
    return max(target.items(), key=lambda kv: kv[1])[0]


def normalize_skills(raw_skills: list[dict[str, Any]], glossary: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    skill_map_zh = glossary.get("skills", {})
    out: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    for sk in raw_skills:
        sid = str(sk.get("_id") or "").strip()
        if not sid:
            continue
        name = str(sk.get("name") or "").strip()
        sk_types = sk.get("type") if isinstance(sk.get("type"), list) else []
        desc = pick_effect_desc(sk.get("effect"))
        entry = {
            "id": sid,
            "name": name,
            "nameZh": skill_map_zh.get(name, ""),
            "icon": cdn_url(sk.get("icon")),
            "types": [str(t) for t in sk_types],
            "sc": to_int(sk.get("sc")),
            "ap": to_int(sk.get("ap")),
            "desc": desc,
            "descZh": "",
        }
        out.append(entry)
        by_id[sid] = entry
    return out, by_id


def normalize_goldmine_units(raw_units: list[dict[str, Any]], glossary: dict[str, Any]) -> list[dict[str, Any]]:
    unit_map_zh = glossary.get("units", {})
    attr_zh_map = glossary.get("attributes", {})
    type_zh_map = glossary.get("unit_types", {})
    rel_zh_map = glossary.get("release_types", {})
    equip_zh_map = glossary.get("equip_types", {})

    out: list[dict[str, Any]] = []
    for u in raw_units:
        uid = str(u.get("_id") or "").strip()
        if not uid:
            continue
        name = str(u.get("name") or "").strip()
        char_name = str(u.get("characterName") or name).strip()
        shift_name = str(u.get("shiftName") or "").strip()
        utype = str(u.get("type") or "").lower()
        rel_type = str(u.get("releaseType") or "")
        primary_attr = infer_primary_attribute(u)

        stats_obj = u.get("stats") if isinstance(u.get("stats"), dict) else {}
        max_stats = stats_obj.get("max") if isinstance(stats_obj.get("max"), dict) else {}
        board = u.get("abilityBoard") if isinstance(u.get("abilityBoard"), dict) else {}
        board_stats = board.get("stats") if isinstance(board.get("stats"), dict) else {}

        merged_stats = {
            k: to_int(max_stats.get(k)) + to_int(board_stats.get(k))
            for k in ("hp", "mp", "str", "def", "int", "mnd")
        }

        attr_res = u.get("attributeResist") if isinstance(u.get("attributeResist"), dict) else {}
        board_res = board.get("attributeResists") if isinstance(board.get("attributeResists"), dict) else {}
        merged_res = {
            k: to_int(attr_res.get(k)) + to_int(board_res.get(k))
            for k in ("fire", "ice", "earth", "thunder", "light", "dark")
        }

        traits_raw = u.get("traits") if isinstance(u.get("traits"), dict) else {}
        traits: list[dict[str, str]] = []
        for tkey in ("trait1", "trait2"):
            t = traits_raw.get(tkey)
            if isinstance(t, dict) and t.get("name"):
                effects = t.get("effects") if isinstance(t.get("effects"), dict) else {}
                eff0 = effects.get("0") or (next(iter(effects.values())) if effects else {})
                traits.append({
                    "name": str(t.get("name") or ""),
                    "desc": pick_effect_desc(eff0),
                    "descZh": "",
                })

        attacks_raw = u.get("attacks") if isinstance(u.get("attacks"), dict) else {}
        attacks: list[dict[str, Any]] = []
        for slot in ("skill1", "skill2", "skill3", "special"):
            atk = attacks_raw.get(slot)
            if isinstance(atk, dict) and atk.get("name"):
                eff_list = atk.get("effects") if isinstance(atk.get("effects"), list) else []
                eff_desc = pick_effect_desc(eff_list[0]) if eff_list else ""
                atk_attr = str(atk.get("attribute") or "neutral").lower()
                attacks.append({
                    "slot": slot,
                    "name": str(atk.get("name") or ""),
                    "attr": atk_attr,
                    "attrZh": attr_zh_map.get(atk_attr, atk_attr),
                    "sct": atk.get("sct") or 0,
                    "stock": atk.get("stock") or 0,
                    "hitCount": atk.get("hitCount") or "",
                    "scaling": str(atk.get("scaling") or ""),
                    "desc": eff_desc,
                    "descZh": "",
                })

        board_skills = [str(s) for s in (board.get("skills") or []) if s is not None]
        insight_raw = u.get("insightSkills")
        insight_skills: list[str] = []
        if isinstance(insight_raw, list):
            for item in insight_raw:
                if isinstance(item, dict) and item.get("id"):
                    insight_skills.append(str(item["id"]))
                elif item is not None:
                    insight_skills.append(str(item))

        equippables = [str(eq) for eq in (u.get("equippables") or [])]

        out.append({
            "id": uid,
            "name": name,
            "characterName": char_name,
            "shiftName": shift_name,
            "nameZh": infer_unit_zh(name, char_name, shift_name, unit_map_zh),
            "icon": cdn_url(u.get("icon")),
            "type": utype,
            "typeZh": type_zh_map.get(utype, utype or "未知"),
            "attr": primary_attr,
            "attrZh": attr_zh_map.get(primary_attr, primary_attr),
            "equippables": equippables,
            "equippablesZh": [equip_zh_map.get(eq, eq) for eq in equippables],
            "baseSC": to_int(u.get("baseSC"), 20),
            "releaseDate": str(u.get("releaseDate") or ""),
            "releaseType": rel_type,
            "releaseTypeZh": rel_zh_map.get(rel_type, rel_type),
            "stats": merged_stats,
            "attrResists": merged_res,
            "traits": traits,
            "attacks": attacks,
            "boardSkillIds": board_skills,
            "insightSkillIds": insight_skills,
        })
    return out


def normalize_goldmine_arks(raw_arks: list[dict[str, Any]], glossary: dict[str, Any]) -> list[dict[str, Any]]:
    ark_map_zh = glossary.get("arks", {})
    rel_zh_map = glossary.get("release_types", {})
    out: list[dict[str, Any]] = []

    for a in raw_arks:
        aid = str(a.get("_id") or "").strip()
        if not aid:
            continue
        name = str(a.get("name") or "").strip()
        rarity = str(a.get("rarity") or "").upper()
        rel_type = str(a.get("releaseType") or "")

        eff_dict = a.get("effect") if isinstance(a.get("effect"), dict) else {}
        max_lvl_key = None
        if eff_dict:
            numeric_keys = [k for k in eff_dict.keys() if str(k).isdigit()]
            max_lvl_key = max(numeric_keys, key=lambda k: int(k)) if numeric_keys else list(eff_dict.keys())[-1]
        ark_trait_desc = pick_effect_desc(eff_dict.get(max_lvl_key)) if max_lvl_key else ""

        learnable: list[dict[str, Any]] = []
        for ls in (a.get("learnableSkills") or []):
            if isinstance(ls, dict) and ls.get("id") is not None:
                learnable.append({
                    "id": str(ls["id"]),
                    "level": to_int(ls.get("level"), 1),
                    "apRate": to_int(ls.get("apRate"), 1),
                })

        aer = a.get("aer") if isinstance(a.get("aer"), dict) else {}
        aer_info = None
        if aer and aer.get("id") is not None:
            aer_info = {
                "type": str(aer.get("type") or ""),
                "id": str(aer.get("id")),
                "amount": to_int(aer.get("amount"), 1),
            }

        ark_skill = a.get("arkSkill") if isinstance(a.get("arkSkill"), dict) else None
        ark_skill_info = None
        if ark_skill and ark_skill.get("name"):
            effs = ark_skill.get("effects") if isinstance(ark_skill.get("effects"), dict) else {}
            last_eff = list(effs.values())[-1] if effs else {}
            ark_skill_info = {
                "name": str(ark_skill.get("name")),
                "desc": pick_effect_desc(last_eff),
                "descZh": "",
            }

        out.append({
            "id": aid,
            "name": name,
            "nameZh": ark_map_zh.get(name, ""),
            "icon": cdn_url(a.get("icon")),
            "rarity": rarity,
            "releaseDate": str(a.get("releaseDate") or ""),
            "releaseType": rel_type,
            "releaseTypeZh": rel_zh_map.get(rel_type, rel_type),
            "traitDesc": ark_trait_desc,
            "traitDescZh": "",
            "learnableSkills": learnable,
            "aer": aer_info,
            "arkSkill": ark_skill_info,
        })
    return out


def normalize_equips(raw_equips: list[dict[str, Any]], glossary: dict[str, Any]) -> list[dict[str, Any]]:
    equip_zh_map = glossary.get("equip_types", {})
    attr_zh_map = glossary.get("attributes", {})
    out: list[dict[str, Any]] = []

    for eq in raw_equips:
        eid = str(eq.get("_id") or "").strip()
        if not eid:
            continue
        etype = str(eq.get("type") or "").lower()
        attr = str(eq.get("attribute") or "neutral").lower()
        stats = eq.get("stats") if isinstance(eq.get("stats"), dict) else {}
        max_lvl = stats.get("maxLevel") if isinstance(stats.get("maxLevel"), dict) else {}
        if not max_lvl:
            max_lvl = stats.get("base") if isinstance(stats.get("base"), dict) else {}

        eff_desc = ""
        effects = eq.get("effect") or eq.get("effects")
        if isinstance(effects, dict):
            eff_desc = pick_effect_desc(effects)
            if not eff_desc and effects:
                eff_desc = pick_effect_desc(next(iter(effects.values())))
        elif isinstance(effects, list) and effects:
            eff_desc = pick_effect_desc(effects[0])

        out.append({
            "id": eid,
            "name": str(eq.get("name") or "").strip(),
            "icon": cdn_url(eq.get("icon")),
            "rarity": normalize_rarity_label(eq.get("rarity")),
            "rarityRank": rarity_rank(eq.get("rarity")),
            "type": etype,
            "typeZh": equip_zh_map.get(etype, etype),
            "attr": attr,
            "attrZh": attr_zh_map.get(attr, attr),
            "stats": {k: to_int(max_lvl.get(k)) for k in ("hp", "mp", "str", "def", "int", "mnd")},
            "desc": eff_desc,
            "descZh": "",
        })
    out.sort(key=lambda x: (-x["rarityRank"], x["name"]))
    return out


def normalize_materials(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for it in raw_items:
        iid = str(it.get("_id") or "").strip()
        if not iid:
            continue
        cat = str(it.get("category") or "")
        itype = str(it.get("type") or "")
        if cat != "Material" and "Crystal" not in itype and "Enhance" not in itype:
            continue
        loc = it.get("location")
        loc_text = ""
        if isinstance(loc, str):
            loc_text = clean_desc(loc)
        elif isinstance(loc, list):
            loc_text = " / ".join(clean_desc(str(x)) for x in loc if x)
        elif isinstance(loc, dict):
            loc_text = clean_desc(loc.get("description") or "")

        out.append({
            "id": iid,
            "name": str(it.get("name") or "").strip(),
            "icon": cdn_url(it.get("icon")),
            "rarity": normalize_rarity_label(it.get("rarity")),
            "rarityRank": rarity_rank(it.get("rarity")),
            "type": itype or "Material",
            "desc": pick_effect_desc(it.get("effect")),
            "descZh": "",
            "location": loc_text,
        })
    out.sort(key=lambda x: (-x["rarityRank"], x["type"], x["name"]))
    return out


# ================= 日服 Wiki 補充來源（Goldmine 缺角時） =================
# lastcloudiawiki.xyz.ci 為玩家整理的日服主數據快照。僅補 Goldmine 尚未
# 收錄、且實裝日不晚於快照日的角色／聖物（以遊戲 ID 去重，Goldmine 優先，
# 其更新後補充條目自然消失）；另為既有條目回填缺漏的繁中名／聖物特性。
# 補充角色面板為滿級基礎值（無星盤加成資料），與 Goldmine 合計口徑不同，
# 以 dataSource 標記並在 summaryZh 明示。任何失敗皆降級跳過，不中斷同步。

WIKI_DATA_URL = "https://data.lastcloudiawiki.xyz.ci/"
WIKI_SPECIES = {
    1001: "soldier", 1002: "sniper", 1003: "knight", 1004: "sorcerer",
    1005: "sorcerer", 2001: "beast", 2002: "plant", 2003: "insect",
    2004: "bird", 2005: "creature", 2006: "undead", 2007: "stone",
    2008: "machine", 2009: "spirit", 2010: "dragon", 2011: "god",
    2012: "fish",
}
WIKI_EQUIP = {
    10: "sword", 11: "axe", 12: "spear", 13: "hammer", 14: "bow",
    15: "machine", 16: "claw", 17: "staff", 20: "armor", 21: "cloth",
    22: "robe", 30: "accessory", 40: "skin",
}
WIKI_ELEM = {0: "neutral", 1: "fire", 2: "ice", 3: "earth",
             4: "thunder", 5: "light", 6: "dark"}
WIKI_ARK_RARITY = {1: "R", 2: "SR", 3: "SSR", 4: "LR", 5: "UR"}


def _wiki_zh(text: Any) -> str:
    """簡中原文轉繁中並套術語校正；含假名者視為未譯，不採信。"""
    s = post_edit_zh(str(text or "").strip())
    return s if s and has_cjk(s) and not has_kana(s) else ""


def _wiki_max_level_text(levels: Any) -> tuple[str, str]:
    rows = [r for r in levels if isinstance(r, dict)] if isinstance(levels, list) else []
    if not rows:
        return "", ""
    top = max(rows, key=lambda r: to_int(r.get("lv")))
    return str(top.get("textJa") or ""), _wiki_zh(top.get("text"))


def apply_wiki_supplement(
    units_merged: list[dict[str, Any]],
    arks_merged: list[dict[str, Any]],
    skills_norm: list[dict[str, Any]],
    skill_by_id: dict[str, dict[str, Any]],
    equips_norm: list[dict[str, Any]],
    glossary: dict[str, Any],
) -> dict[str, Any]:
    current = fetch_json(WIKI_DATA_URL + "v1/current.json", timeout=20)
    release = str((current or {}).get("release") or "")
    if not re.fullmatch(r"[a-f0-9]{64}", release):
        raise ValueError("wiki current.json release 無效")
    base = f"{WIKI_DATA_URL}v1/releases/{release}/"
    manifest = fetch_json(base + "data/manifest.json", timeout=20)
    snapshot = str(manifest.get("snapshotDate") or "")
    wiki_units = fetch_json(base + "data/units.json", timeout=30)
    wiki_arks = fetch_json(base + "data/arks.json", timeout=30)

    attr_zh_map = glossary.get("attributes", {})
    type_zh_map = glossary.get("unit_types", {})
    equip_zh_map = glossary.get("equip_types", {})
    info: dict[str, Any] = {"snapshot": snapshot, "units": 0, "arks": 0,
                            "skills": 0, "equips": 0, "zhBackfill": 0}

    wiki_unit_by_id = {str(u.get("id")): u for u in wiki_units if isinstance(u, dict)}
    wiki_ark_by_id = {str(a.get("id")): a for a in wiki_arks if isinstance(a, dict)}

    # 既有條目繁中回填（僅補缺漏，不覆寫詞庫／BWIKI／既有譯文）。
    # 只限快照日前 45 天內的新條目，避免整批取代英譯繁管線的既有譯文品質。
    try:
        recent_since = (datetime.strptime(snapshot, "%Y-%m-%d")
                        - timedelta(days=45)).strftime("%Y-%m-%d")
    except ValueError:
        recent_since = snapshot
    for u in units_merged:
        if not u.get("releaseDate") or u["releaseDate"] < recent_since:
            continue
        w = wiki_unit_by_id.get(u["id"].replace("_insight", ""))
        if w and (not has_cjk(re.sub("【啟示】", "", u.get("nameZh", "")))
                  or has_kana(u.get("nameZh", ""))):
            zh = _wiki_zh(w.get("name"))
            if zh:
                u["nameZh"] = ("【啟示】" if u.get("isInsight") else "") + zh
                info["zhBackfill"] += 1
    for a in arks_merged:
        if not a.get("releaseDate") or a["releaseDate"] < recent_since:
            continue
        w = wiki_ark_by_id.get(a["id"])
        if not w:
            continue
        if not has_cjk(a.get("nameZh", "")) or has_kana(a.get("nameZh", "")):
            zh = _wiki_zh(w.get("name"))
            if zh:
                a["nameZh"] = zh
                info["zhBackfill"] += 1
        if not a.get("traitDescZh") or not has_cjk(a["traitDescZh"]):
            _, zh = _wiki_max_level_text(w.get("levels"))
            if zh:
                a["traitDescZh"] = zh
                info["zhBackfill"] += 1

    existing_unit_ids = {u["id"].replace("_insight", "") for u in units_merged}
    existing_ark_ids = {a["id"] for a in arks_merged}
    missing_units = [
        u for u in wiki_units
        if str(u.get("id")) not in existing_unit_ids
        and u.get("date") and snapshot and str(u["date"]) <= snapshot
    ]
    missing_arks = [
        a for a in wiki_arks
        if str(a.get("id")) not in existing_ark_ids
        and a.get("date") and snapshot and str(a["date"]) <= snapshot
    ]
    if not missing_units and not missing_arks:
        return info

    passives = fetch_json(base + "data/passives.json", timeout=60)
    media = fetch_json(base + "data/media.json", timeout=30)
    equipment = fetch_json(base + "data/equipment.json", timeout=30)
    skill_rows = fetch_json(base + "data/skills.json", timeout=30)
    skill_row_by_id = {str(r[0]): r for r in skill_rows if isinstance(r, list) and r}
    equip_by_id = {str(e.get("id")): e for e in equipment if isinstance(e, dict)}
    active_cache: dict[int, dict[str, Any]] = {}

    def active_detail(skill_id: int) -> dict[str, Any]:
        shard_no = skill_id // 100000
        if shard_no not in active_cache:
            active_cache[shard_no] = fetch_json(
                base + f"data/active/{shard_no}.json", timeout=60)
        return active_cache[shard_no].get(str(skill_id)) or {}

    def media_url(kind: str, key: str, index: int = 0) -> str:
        val = (media.get(kind) or {}).get(key)
        if isinstance(val, list):
            val = val[index] if len(val) > index else ""
        return base + val if isinstance(val, str) and val.startswith("media/") else ""

    referenced_skill_ids: set[str] = set()
    referenced_equip_ids: set[str] = set()

    for w in missing_units:
        uid = str(w["id"])
        utype = WIKI_SPECIES.get(to_int(w.get("species")), "monster")
        equippables = [WIKI_EQUIP[t] for t in (w.get("weapons") or []) + (w.get("armor") or [])
                       if to_int(t) in WIKI_EQUIP]
        if "accessory" not in equippables:
            equippables.append("accessory")
        exclusive = [e for e in equipment if str(e.get("unit")) == uid]
        if any(to_int(e.get("type")) == 40 for e in exclusive) and "skin" not in equippables:
            equippables.append("skin")
        referenced_equip_ids.update(str(e["id"]) for e in exclusive)

        attacks: list[dict[str, Any]] = []
        attr_counts: dict[str, int] = {}
        for slot in sorted(w.get("actions") or [], key=lambda s: to_int(s.get("slot"))):
            slot_no = to_int(slot.get("slot"))
            if slot_no < 1 or slot_no > 4:
                continue
            detail = active_detail(to_int(slot.get("id")))
            if not detail:
                continue
            atk_attr = WIKI_ELEM.get(to_int(detail.get("elem")), "neutral")
            if atk_attr != "neutral":
                attr_counts[atk_attr] = attr_counts.get(atk_attr, 0) + 1
            texts = detail.get("text") if isinstance(detail.get("text"), dict) else {}
            texts_ja = detail.get("textJa") if isinstance(detail.get("textJa"), dict) else {}
            top_key = str(max((int(k) for k in texts if str(k).isdigit()), default=0))
            attacks.append({
                "slot": ("skill1", "skill2", "skill3", "special")[slot_no - 1],
                "name": _wiki_zh(detail.get("name")) or str(detail.get("alias") or ""),
                "attr": atk_attr,
                "attrZh": attr_zh_map.get(atk_attr, atk_attr),
                "sct": to_int(detail.get("charge")),
                "stock": to_int(detail.get("uses")),
                "hitCount": "???",
                "scaling": "",
                "desc": str(texts_ja.get(top_key) or ""),
                "descZh": _wiki_zh(texts.get(top_key)),
            })
        primary_attr = max(attr_counts, key=attr_counts.get) if attr_counts else "neutral"

        traits: list[dict[str, str]] = []
        for ranks in w.get("talents") or []:
            if not ranks:
                continue
            p = passives.get(str(ranks[-1][1])) or {}
            if p:
                traits.append({
                    "name": _wiki_zh(p.get("name")) or str(p.get("nameJa") or ""),
                    "desc": str(p.get("textJa") or ""),
                    "descZh": _wiki_zh(p.get("text")),
                })

        board_ids = [str(pid) for pid, _ in (w.get("innates") or []) if to_int(pid) < 70000000]
        insight_ids = [str(pid) for pid, _ in (w.get("innates") or []) if to_int(pid) >= 70000000]
        magic_ids = [str(m) for m in (w.get("magic") or [])]
        referenced_skill_ids.update(board_ids + insight_ids + magic_ids)

        stats_rows = w.get("stats") or []
        units_merged.append({
            "id": uid,
            "name": str(w.get("nameJa") or w.get("alias") or ""),
            "characterName": str(w.get("short") or ""),
            "shiftName": str(w.get("form") or ""),
            "nameZh": _wiki_zh(w.get("name")) or str(w.get("nameJa") or ""),
            "icon": media_url("units", uid, 1) or media_url("units", uid, 0),
            "type": utype,
            "typeZh": type_zh_map.get(utype, utype),
            "attr": primary_attr,
            "attrZh": attr_zh_map.get(primary_attr, primary_attr),
            "equippables": equippables,
            "equippablesZh": [equip_zh_map.get(eq, eq) for eq in equippables],
            "baseSC": 20,
            "releaseDate": str(w.get("date") or ""),
            "releaseType": "Limited" if w.get("gacha") else "",
            "releaseTypeZh": "期間限定" if w.get("gacha") else "",
            "stats": {k: to_int(stats_rows[i][1]) if i < len(stats_rows)
                      and isinstance(stats_rows[i], list) and len(stats_rows[i]) > 1 else 0
                      for i, k in enumerate(("hp", "mp", "str", "def", "int", "mnd"))},
            "attrResists": {WIKI_ELEM[i + 1]: to_int((w.get("elements") or [0] * 6)[i])
                            if i < len(w.get("elements") or []) else 0
                            for i in range(6)},
            "traits": traits,
            "attacks": attacks,
            "boardSkillIds": board_ids,
            "insightSkillIds": insight_ids,
            "sheetName": str(w.get("nameJa") or ""),
            "isInsight": False,
            "scores": {"pve": None, "arena": None, "gvgAtk": None, "gvgDef": None},
            "tierLabel": "未列榜",
            "rolesZh": [type_zh_map.get(utype, utype)],
            "arenaRolesZh": [],
            "gvgRolesZh": [],
            "availabilityZh": "期間限定" if w.get("gacha") else "",
            "summaryEn": "日服先行資料（Goldmine 尚未收錄），面板為滿級基礎值，"
                         "未含星盤加成；強度評分待強度榜更新。",
            "summaryZh": "",
            "dataSource": "jpWiki",
        })
        info["units"] += 1

    for w in missing_arks:
        aid = str(w["id"])
        trait_ja, trait_zh = _wiki_max_level_text(w.get("levels"))
        learnable = [{"id": str(ls["id"]), "level": to_int(ls.get("lv"), 1),
                      "apRate": to_int(ls.get("ap"), 1)}
                     for ls in (w.get("learn") or []) if isinstance(ls, dict)]
        referenced_skill_ids.update(ls["id"] for ls in learnable)
        aer = None
        reward_id = str(w.get("reward") or "")
        if reward_id and reward_id != "0" and reward_id in equip_by_id:
            aer = {"type": "Equip", "id": reward_id, "amount": 1}
            referenced_equip_ids.add(reward_id)
        ark_skill = None
        action_id = to_int(w.get("action"))
        if action_id:
            detail = active_detail(action_id)
            if detail:
                texts = detail.get("text") if isinstance(detail.get("text"), dict) else {}
                texts_ja = detail.get("textJa") if isinstance(detail.get("textJa"), dict) else {}
                top_key = str(max((int(k) for k in texts if str(k).isdigit()), default=0))
                ark_skill = {
                    "name": _wiki_zh(detail.get("name")) or str(detail.get("alias") or ""),
                    "desc": str(texts_ja.get(top_key) or ""),
                    "descZh": _wiki_zh(texts.get(top_key)),
                }
        arks_merged.append({
            "id": aid,
            "name": str(w.get("nameJa") or w.get("alias") or ""),
            "nameZh": _wiki_zh(w.get("name")) or str(w.get("nameJa") or ""),
            "icon": media_url("arks", aid),
            "rarity": WIKI_ARK_RARITY.get(to_int(w.get("rare")), ""),
            "releaseDate": str(w.get("date") or ""),
            "releaseType": "",
            "releaseTypeZh": "",
            "traitDesc": trait_ja,
            "traitDescZh": trait_zh,
            "learnableSkills": learnable,
            "aer": aer,
            "arkSkill": ark_skill,
            "scores": {"trait": None, "learnables": None, "aer": None,
                       "pvp": None, "arkSkill": None, "best": None},
            "availabilityZh": "",
            "summaryEn": "日服先行資料（Goldmine 尚未收錄），強度評分待強度榜更新。",
            "summaryZh": "",
            "dataSource": "jpWiki",
        })
        info["arks"] += 1

    # 補齊被引用但 Goldmine 尚無的技能（星盤／超越／自帶魔法／聖物可學技）
    for sid in sorted(referenced_skill_ids):
        if sid in skill_by_id:
            continue
        row = skill_row_by_id.get(sid)
        p = passives.get(sid) or {}
        if not row and not p:
            continue
        entry = {
            "id": sid,
            "name": str((row[2] if row and len(row) > 2 else "") or p.get("nameJa") or ""),
            "nameZh": _wiki_zh(row[1] if row and len(row) > 1 else p.get("name")),
            "icon": media_url("skills", f"p{sid}"),
            "types": ["passive"] if p else ["active"],
            "sc": to_int(p.get("cost")) if p else to_int(row[4] if row and len(row) > 4 else 0),
            "ap": to_int(p.get("ap")),
            "desc": str(p.get("textJa") or ""),
            "descZh": _wiki_zh(p.get("text")),
            "dataSource": "jpWiki",
        }
        skills_norm.append(entry)
        skill_by_id[sid] = entry
        info["skills"] += 1

    # 補齊專屬裝備／乙太獎勵裝備（僅限本次補充條目引用者）
    existing_equip_ids = {e["id"] for e in equips_norm}
    for eid in sorted(referenced_equip_ids):
        if eid in existing_equip_ids:
            continue
        e = equip_by_id.get(eid)
        if not e:
            continue
        etype = WIKI_EQUIP.get(to_int(e.get("type")), "")
        attr = WIKI_ELEM.get(to_int(e.get("elem")), "neutral")
        max_stats = e.get("maxStats") or e.get("stats") or []
        effects = e.get("effects") or []
        eff = effects[-1] if effects and isinstance(effects[-1], dict) else {}
        equips_norm.append({
            "id": eid,
            "name": str(e.get("nameJa") or ""),
            "nameZh": _wiki_zh(e.get("name")),
            "icon": media_url("items", eid),
            "rarity": normalize_rarity_label(e.get("rare")),
            "rarityRank": rarity_rank(e.get("rare")),
            "type": etype,
            "typeZh": equip_zh_map.get(etype, etype),
            "attr": attr,
            "attrZh": attr_zh_map.get(attr, attr),
            "stats": {k: to_int(max_stats[i]) if i < len(max_stats) else 0
                      for i, k in enumerate(("hp", "mp", "str", "def", "int", "mnd"))},
            "desc": str(eff.get("textJa") or e.get("textJa") or ""),
            "descZh": _wiki_zh(eff.get("text") or e.get("text")),
            "dataSource": "jpWiki",
        })
        info["equips"] += 1

    units_merged.sort(key=lambda u: (
        -(u["scores"]["pve"] if u["scores"]["pve"] is not None else -1.0),
        -(u["scores"]["gvgAtk"] if u["scores"]["gvgAtk"] is not None else -1.0),
        u.get("releaseDate") or "",
    ))
    arks_merged.sort(key=lambda a: (
        -(a["scores"]["best"] if a["scores"]["best"] is not None else -1.0),
        -rarity_rank(a.get("rarity")),
    ))
    return info

def tier_badge_from_score(score: float | None) -> str:
    if score is None:
        return "待評定"
    if score >= 9.7:
        return "T0 幻神"
    if score >= 9.2:
        return "T1 強權"
    if score >= 8.5:
        return "T2 實用"
    if score > 0:
        return "T3 過渡/特化"
    return "待評定"


def merge_unit_tiers(
    sheet_rows: list[list[str]],
    gm_units: list[dict[str, Any]],
    glossary: dict[str, Any],
) -> list[dict[str, Any]]:
    role_map = glossary.get("roles", {})
    unit_map_zh = glossary.get("units", {})
    rel_zh_map = glossary.get("release_types", {})

    merged: list[dict[str, Any]] = []
    matched_gm_ids: set[str] = set()

    for idx, r in enumerate(sheet_rows[1:]):
        if len(r) < 2:
            continue
        raw_name = (r[1] or "").strip()
        if not raw_name or raw_name.lower() == "unit" or re.search(r"^the meta\b|\[\d+\.\d+\s+and above\]", raw_name, re.I):
            continue

        is_insight = "[insight]" in raw_name.lower()
        clean_sheet_name = raw_name.replace("\n", " ").strip()
        pve = to_score(r[3] if len(r) > 3 else "")
        pve_roles_raw = r[4] if len(r) > 4 else ""
        arena = to_score(r[5] if len(r) > 5 else "")
        arena_roles_raw = r[6] if len(r) > 6 else ""
        gvg_atk = to_score(r[7] if len(r) > 7 else "")
        gvg_def = to_score(r[8] if len(r) > 8 else "")
        gvg_roles_raw = r[9] if len(r) > 9 else ""
        avail = re.sub(r"\s+", " ", (r[10] if len(r) > 10 else "")).strip()
        base_summary = (r[13] if len(r) > 13 else "").strip() or (r[12] if len(r) > 12 else "").strip()
        niche_summary = (r[15] if len(r) > 15 else "").strip() or (r[14] if len(r) > 14 else "").strip()
        if base_summary and niche_summary and niche_summary not in base_summary:
            summary_en = f"{base_summary}\n【特化亮點】{niche_summary}"
        else:
            summary_en = base_summary or niche_summary
            niche_summary = "" if base_summary else niche_summary
        rel_date = (r[16] if len(r) > 16 else "").strip()

        gm = match_goldmine_unit(raw_name, gm_units)
        if gm:
            matched_gm_ids.add(gm["id"])
            entry = dict(gm)
            # 若為啟示版本，建立獨立 id 並保留本體數值＋星盤＋啟示技
            entry["id"] = f"{gm['id']}_insight" if is_insight else gm["id"]
            entry["sheetName"] = clean_sheet_name
            entry["isInsight"] = is_insight
            if is_insight:
                entry["nameZh"] = infer_unit_zh(clean_sheet_name, gm["characterName"], gm["shiftName"], unit_map_zh, is_insight=True)
                # 啟示版合入 insightSkills 作為星盤免費技
                entry["boardSkillIds"] = list(dict.fromkeys(gm["boardSkillIds"] + gm.get("insightSkillIds", [])))
        else:
            entry = {
                "id": f"sheet_{idx}_{clean_name_key(clean_sheet_name).replace(' ', '_')}",
                "name": clean_sheet_name,
                "characterName": clean_sheet_name,
                "shiftName": "",
                "nameZh": infer_unit_zh(clean_sheet_name, clean_sheet_name, "", unit_map_zh, is_insight=is_insight),
                "sheetName": clean_sheet_name,
                "isInsight": is_insight,
                "icon": "",
                "type": "",
                "typeZh": "未分類",
                "attr": "neutral",
                "attrZh": "無",
                "equippables": [],
                "equippablesZh": [],
                "baseSC": 20,
                "releaseDate": rel_date,
                "releaseType": avail,
                "releaseTypeZh": rel_zh_map.get(avail, avail),
                "stats": {"hp": 0, "mp": 0, "str": 0, "def": 0, "int": 0, "mnd": 0},
                "attrResists": {},
                "traits": [],
                "attacks": [],
                "boardSkillIds": [],
                "insightSkillIds": [],
            }

        pve_roles_zh = translate_roles(pve_roles_raw, role_map)
        arena_roles_zh = translate_roles(arena_roles_raw, role_map)
        gvg_roles_zh = translate_roles(gvg_roles_raw, role_map)

        entry["scores"] = {
            "pve": pve,
            "arena": arena,
            "gvgAtk": gvg_atk,
            "gvgDef": gvg_def,
        }
        entry["tierLabel"] = tier_badge_from_score(pve)
        entry["rolesZh"] = pve_roles_zh or arena_roles_zh or gvg_roles_zh
        entry["arenaRolesZh"] = arena_roles_zh
        entry["gvgRolesZh"] = gvg_roles_zh
        entry["availabilityZh"] = rel_zh_map.get(avail, entry.get("releaseTypeZh") or avail)
        entry["summaryBaseEn"] = base_summary
        entry["summaryNicheEn"] = niche_summary
        entry["summaryEn"] = summary_en
        entry["summaryZh"] = ""
        merged.append(entry)

    # 將試算表尚未收錄的 Goldmine 角色（通常是魔物或極新角）補在後面
    for gm in gm_units:
        if gm["id"] not in matched_gm_ids:
            entry = dict(gm)
            entry["sheetName"] = gm["name"]
            entry["isInsight"] = False
            entry["scores"] = {"pve": None, "arena": None, "gvgAtk": None, "gvgDef": None}
            entry["tierLabel"] = "未列榜"
            entry["rolesZh"] = [gm.get("typeZh", "")]
            entry["arenaRolesZh"] = []
            entry["gvgRolesZh"] = []
            entry["availabilityZh"] = gm.get("releaseTypeZh", "")
            entry["summaryEn"] = ""
            entry["summaryZh"] = ""
            merged.append(entry)

    # 預設按 PvE 評分降序排列，其次為 GVG 與發布日
    merged.sort(
        key=lambda u: (
            -(u["scores"]["pve"] if u["scores"]["pve"] is not None else -1.0),
            -(u["scores"]["gvgAtk"] if u["scores"]["gvgAtk"] is not None else -1.0),
            u.get("releaseDate") or "",
        )
    )
    return merged


def merge_ark_tiers(
    sheet_rows: list[list[str]],
    gm_arks: list[dict[str, Any]],
    glossary: dict[str, Any],
) -> list[dict[str, Any]]:
    rel_zh_map = glossary.get("release_types", {})
    merged: list[dict[str, Any]] = []
    matched_ids: set[str] = set()

    for idx, r in enumerate(sheet_rows[1:]):
        if len(r) < 3:
            continue
        raw_name = (r[2] or "").strip()
        if not raw_name or raw_name.lower() == "ark name":
            continue

        trait_sc = to_score(r[3] if len(r) > 3 else "")
        learn_sc = to_score(r[4] if len(r) > 4 else "")
        aer_sc = to_score(r[5] if len(r) > 5 else "")
        pvp_sc = to_score(r[6] if len(r) > 6 else "")
        ark_skill_sc = to_score(r[7] if len(r) > 7 else "")
        avail = re.sub(r"\s+", " ", (r[8] if len(r) > 8 else "")).strip()
        summary_en = (r[9] if len(r) > 9 else "").strip()

        gm = match_goldmine_ark(raw_name, gm_arks)
        if gm:
            matched_ids.add(gm["id"])
            entry = dict(gm)
        else:
            entry = {
                "id": f"sheet_ark_{idx}",
                "name": raw_name,
                "nameZh": glossary.get("arks", {}).get(raw_name, ""),
                "icon": "",
                "rarity": (r[1] or "").strip().upper() or "SSR",
                "releaseDate": "",
                "releaseType": avail,
                "releaseTypeZh": rel_zh_map.get(avail, avail),
                "traitDesc": "",
                "traitDescZh": "",
                "learnableSkills": [],
                "aer": None,
                "arkSkill": None,
            }

        vals = [v for v in (trait_sc, learn_sc, aer_sc, pvp_sc, ark_skill_sc) if v is not None]
        best_sc = max(vals) if vals else None

        entry["scores"] = {
            "trait": trait_sc,
            "learnables": learn_sc,
            "aer": aer_sc,
            "pvp": pvp_sc,
            "arkSkill": ark_skill_sc,
            "best": best_sc,
        }
        entry["availabilityZh"] = rel_zh_map.get(avail, avail) or entry.get("releaseTypeZh", "")
        entry["summaryEn"] = summary_en
        entry["summaryZh"] = ""
        merged.append(entry)

    for gm in gm_arks:
        if gm["id"] not in matched_ids:
            entry = dict(gm)
            entry["scores"] = {"trait": None, "learnables": None, "aer": None, "pvp": None, "arkSkill": None, "best": None}
            entry["availabilityZh"] = gm.get("releaseTypeZh", "")
            entry["summaryEn"] = ""
            entry["summaryZh"] = ""
            merged.append(entry)

    merged.sort(key=lambda a: (-(a["scores"]["best"] if a["scores"]["best"] is not None else -1.0), -rarity_rank(a.get("rarity"))))
    return merged


def build_skill_sources_index(arks: list[dict[str, Any]]) -> dict[str, list[dict[str, str]]]:
    idx: dict[str, list[dict[str, str]]] = {}
    for a in arks:
        for ls in a.get("learnableSkills") or []:
            sid = ls["id"]
            idx.setdefault(sid, []).append({
                "id": a["id"],
                "name": a.get("nameZh") or a["name"],
                "rarity": a.get("rarity", ""),
            })
    return idx


def generate_unit_build_guide(
    unit: dict[str, Any],
    skill_by_id: dict[str, dict[str, Any]],
    skill_sources: dict[str, list[dict[str, str]]],
) -> dict[str, Any]:
    """依角色定位、星盤自帶技能、可裝備武器與屬性，自動產生繁中實戰配裝建議。"""
    board_ids = set(unit.get("boardSkillIds") or [])
    board_names = {skill_by_id[sid]["name"] for sid in board_ids if sid in skill_by_id}
    traits_text = " ".join((t.get("name", "") + " " + t.get("desc", "")) for t in unit.get("traits", [])).lower()

    roles = unit.get("rolesZh") or []
    is_mage = any("法師" in r or "魔法" in r for r in roles) or unit.get("type") == "sorcerer"
    is_healer = any("補師" in r or "輔助" in r for r in roles)
    is_tank = any("坦克" in r for r in roles)
    is_pdps = any("物理" in r or "鬥士" in r or "破防" in r for r in roles) or not (is_mage or is_healer or is_tank)

    # 判定是否已內建二刀流
    has_dw = "Dual Wield" in board_names or "dual wield" in traits_text
    # 檢查是否主打單手武器（看個性/星盤或評語是否寫 single wield）
    summary_low = (unit.get("summaryEn") or "").lower()
    prefers_single = "single wield" in summary_low or "one weapon" in traits_text

    # 挑出星盤中特別有價值的免費核心技能（取有中文名且 SC >= 4 的關鍵技）
    highlight_board: list[str] = []
    for sid in unit.get("boardSkillIds") or []:
        sk = skill_by_id.get(sid)
        if not sk:
            continue
        if sk.get("nameZh") or sk.get("sc", 0) >= 8:
            label = sk["nameZh"] or sk["name"]
            if label not in highlight_board:
                highlight_board.append(label)
        if len(highlight_board) >= 6:
            break

    # 按優先名稱清單反查 skill_id 與來源聖物
    skill_name_to_id = {sk["name"]: sk["id"] for sk in skill_by_id.values()}

    def make_rec(en_name: str, reason: str) -> dict[str, Any] | None:
        sid = skill_name_to_id.get(en_name)
        if not sid or sid in board_ids:
            return None
        sk = skill_by_id[sid]
        srcs = skill_sources.get(sid, [])[:2]
        src_text = " / ".join(f"{s['name']}({s['rarity']})" for s in srcs) if srcs else "特定聖物／活動"
        return {
            "name": sk.get("nameZh") or sk["name"],
            "enName": sk["name"],
            "sc": sk.get("sc", 0),
            "reason": reason,
            "source": src_text,
        }

    recommended_skills: list[dict[str, Any]] = []
    candidate_list: list[tuple[str, str]] = []

    if is_pdps:
        if not has_dw and not prefers_single:
            candidate_list.append(("Dual Wield", "物理爆發核心（雙武器大幅提高 Hit 數與上限）"))
        equips = unit.get("equippables") or []
        weapon_boost_map = {
            "sword": [("Sword High Boost", "劍主手高階增傷"), ("Sword Mega Boost", "劍超階增傷與上限")],
            "axe": [("Axe High Boost", "斧高階增傷")],
            "spear": [("Spear High Boost", "槍高階增傷")],
            "hammer": [("Hammer High Boost", "槌高階增傷")],
            "bow": [("Bow High Boost", "弓高階增傷")],
            "claw": [("Claw High Boost", "爪高階增傷")],
            "machine": [("Machine High Boost", "機械高階增傷")],
        }
        for w in equips:
            if w in weapon_boost_map:
                candidate_list.extend(weapon_boost_map[w])
        candidate_list.extend([
            ("Sharp Eyes", "特技傷害大幅提升"),
            ("Pose of Honor", "擊殺回氣，刷關連發核心"),
            ("Pirate Feast", "過波回滿所有特技（打多波圖神技）"),
            ("Goddess Kiss", "普攻有機率吸回 MP（配合蜂蜜靈藥）"),
            ("Fast Brave", "開場自動物攻 +20%"),
            ("Fast Critical", "開場自動爆擊率提升"),
            ("Advanced Aim: Vitals", "爆擊傷害倍率與上限補強"),
            ("Pride", "滿血狀態常駐增傷"),
        ])

    if is_mage:
        candidate_list.extend([
            ("High Level Magic Chant", "縮短魔法詠唱時間核心"),
            ("Radmoon Stone", "無詠唱時間大幅推進"),
            ("Magic Up MAX", "大幅提高 INT 魔攻面板"),
            ("Fast Metis", "開場自動提升 INT"),
            ("Auto Aura", "常駐提升 INT"),
            ("Pose of Honor", "擊殺回 MP／特技循環"),
            ("Goddess Kiss", "普攻回藍續戰"),
        ])

    if is_healer or is_tank:
        candidate_list.extend([
            ("Auto Haste", "全場加速，縮短特技與詠唱節奏"),
            ("HP Up MAX", "核心生存血量撐高"),
            ("Awaken", "瀕死緊急大回血＋防禦強化"),
            ("Decoy", "鎖血復活防翻車保險"),
            ("God Heal", "單體強效救場補血魔法"),
            ("Glass Record", "全體回復並補充特技 SCT"),
        ])

    for en_name, reason in candidate_list:
        rec = make_rec(en_name, reason)
        if rec and len(recommended_skills) < 7:
            recommended_skills.append(rec)

    equip_tips: list[str] = []
    recommended_arks: list[dict[str, str]] = []
    if is_pdps:
        if prefers_single:
            equip_tips.append("單武器流派：裝單一把本屬性頂級武器，飾品撐物理傷害上限或屬性增傷。")
        elif has_dw or any(r["enName"] == "Dual Wield" for r in recommended_skills):
            equip_tips.append("二刀流：主手配本屬性神武；對高抗性關卡建議搭榮光的卡爾迪納乙太「無屬槍 (Trishula)」無視抗性。")
        equip_tips.append(f"可裝備類型：{'、'.join(unit.get('equippablesZh') or ['依星盤'])}")
        recommended_arks = [
            {"name": "破神大戰 / 建御雷 / 素戔鳴 (UR)", "reason": "物理高上限與強力聖物主動技"},
            {"name": "超沙獸的靈帝牙 (SSR) / 飛艇隆瓦里歐號 (SSR)", "reason": "常駐可習得二刀流與榮耀之姿等核心技"},
        ]
    elif is_mage:
        equip_tips.append("法師流派：裝備高 INT 雙杖或縮短詠唱時間之武器與飾品。")
        recommended_arks = [
            {"name": "神都失落的瑪古奈斯 / 天照 (UR)", "reason": "大幅提升魔法傷害與上限"},
            {"name": "空中要塞索拉利斯 / 秘寶瑪律邱羅登 (UR/SR)", "reason": "補齊高階詠唱、MP 與屬性魔傷"},
        ]
    else:
        equip_tips.append("輔助/坦克流派：優先堆疊生存減傷、異常抗性與 SCT 回復速度。")
        recommended_arks = [
            {"name": "祓獸的巫女 / 天聖女的凱旋 / 貝爾奧格", "reason": "全隊減傷、回氣輔助與異常防護"},
            {"name": "大天使的微笑 / 少女的祈禱 (SSR/SR)", "reason": "強化補量、MP 續戰與救場能力"},
        ]

    return {
        "highlightBoardSkills": highlight_board,
        "recommendedSkills": recommended_skills,
        "recommendedArks": recommended_arks,
        "equipTips": equip_tips,
    }


def fetch_baha_posts(url: str, category_label: str, limit: int = 16) -> list[dict[str, Any]]:
    raw_html = fetch_text(url, timeout=12)
    rows = re.findall(r'<tr class="b-list__row[^"]*">(.*?)</tr>', raw_html, re.S)
    posts: list[dict[str, Any]] = []
    seen_links: set[str] = set()

    for row in rows:
        is_sticky = "置頂" in row or "b-list__row--sticky" in row
        sub_m = re.search(r'<p class="b-list__summary__sort"><a[^>]*>(.*?)</a></p>', row, re.S)
        sub_tag = html.unescape(re.sub(r"<[^>]+>", "", sub_m.group(1)).strip()) if sub_m else category_label
        gp_m = re.search(r'<span class="b-list__summary__gp[^"]*">([^<]+)</span>', row)
        gp = gp_m.group(1).strip() if gp_m else "0"

        href_m = re.search(r'href="(C\.php\?[^"]+)"', row)
        t_m = re.search(r'class="b-list__main__title"[^>]*>(.*?)</(?:p|a)>', row, re.S)
        if not href_m or not t_m:
            continue
        href = href_m.group(1)
        title = html.unescape(re.sub(r"<[^>]+>", "", t_m.group(1))).strip()
        if not title or "刪除" in title:
            continue

        full_url = href if href.startswith("http") else f"https://forum.gamer.com.tw/{href}"
        base_key = full_url.split("&tnum=")[0]
        if base_key in seen_links:
            continue
        seen_links.add(base_key)

        time_m = re.search(r'<p class="b-list__time__edittime"><a[^>]*>(.*?)</a></p>', row, re.S)
        edittime = html.unescape(time_m.group(1).strip()) if time_m else ""

        posts.append({
            "title": title,
            "tag": sub_tag,
            "gp": gp,
            "sticky": is_sticky,
            "updatedAt": edittime,
            "url": full_url,
            "source": "巴哈姆特哈啦區",
        })
        if len(posts) >= limit:
            break
    return posts


def parse_reroll_guide(rows: list[list[str]]) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for r in rows:
        non_empty = [c.strip() for c in r if c.strip()]
        if not non_empty:
            continue
        title = non_empty[0]
        body = " — ".join(non_empty[1:]) if len(non_empty) > 1 else ""
        if title or body:
            items.append({"title": title, "body": body})
    return items


def build_curated_guides() -> dict[str, Any]:
    return {
        "latestNotice": {
            "badge": "12/10 聖誕改版已實裝",
            "title": "聖想的傑克斯 ＆ LR「聖夜的幻想」登場！",
            "updatedAt": "2026-12-10 18:00 (CST) 維護後已實裝",
            "note": "Goldmine 圖鑑預計於遊戲開機解包後收錄完整數值與星盤，屆時將自動同步進角色／聖物分頁。",
            "highlights": [
                {
                    "label": "新角色：聖想的傑克斯（期間限定・光屬性單刀劍）",
                    "detail": "光屬性 Break 兼全隊光屬光環輔（CV：逢坂良太）。單刀裝備時光屬傷 +40%、上限 +12 萬；4 名光特技隊友＋Break 狀態下全隊光傷最高 +60%、上限 +23 萬（魅力 18 萬＋魂 5 萬），極適配龍王阿爾克與神託真騎聖亞克。",
                },
                {
                    "label": "新 LR 聖物：聖夜的幻想",
                    "detail": "特性含炎／雷／光上限 +5,000、Break 敵人上限 +20,000、人類 3 人以上 Boss 減傷 -25% 與開場隊友 Break +50%；可學「遠距離攻擊界限突破」「破防增幅II」「光驅動界限突破」「雙璧之誓」，乙太 100% 獎勵為法師衣「冬華衣ロゼリア」。",
                },
                {
                    "label": "神域開眼＆免費福利",
                    "detail": "「扎伊庫斯」開放神域開眼與真證強化（5000 免費水晶必得 Lv120）；登入送「★復刻聖夜的兌換券」（往期 5 位聖夜角／5 張聖夜聖物任選 1）及免費 150 連抽，克雷斯特持有上限由 200 提升至 400。",
                },
            ],
            "links": [
                {"label": "巴哈 10499：新角／聖物完整技能情報 ↗", "url": "https://forum.gamer.com.tw/C.php?bsn=35735&snA=10499"},
                {"label": "巴哈 10498：12/10 官方維護更新公告 ↗", "url": "https://forum.gamer.com.tw/C.php?bsn=35735&snA=10498"},
            ],
        },
        "starterChecklist": [
            {
                "title": "開局核心觀念：SSR/UR 聖物優先度高於一般常駐角色",
                "summary": "角色隨卡池更新快，但關鍵 R/SR/SSR 聖物能讓全隊學到「二刀流」「海盜饗宴」「女神之吻」「榮耀之姿」等核心被動，決定隊伍上限。",
                "tags": ["開局", "聖物優先"],
            },
            {
                "title": "新手必抽／必練常駐聖物推薦",
                "summary": "SSR【超沙獸的靈帝牙 (Sandwyrm)】學二刀流；SSR【榮光的卡爾迪納】乙太獎勵無屬槍無視抗性；SSR【海盜船雷古尼斯號】學海盜饗宴（過波回滿特技）；SSR【飛艇隆瓦里歐號】學榮耀之姿。",
                "tags": ["SSR聖物", "必學神技"],
            },
            {
                "title": "SC 技能點數與星盤雙軌機制",
                "summary": "角色自身星盤點出的技能「不消耗 SC」，從聖物額外學會的技能才消耗 SC；配裝時應先看星盤已有技，再以聖物補齊缺口。",
                "tags": ["SC配裝", "星盤機制"],
            },
        ],
        "farmingSpots": [
            {
                "stage": "活動特訓／界限突破關卡（活動期優先）",
                "target": "各色大晶石、神晶石與覺醒素材",
                "tip": "活動育成關卡掉落率遠高於主線，平時掛機建議攜帶掉落加成／偷竊角色提高收益。",
            },
            {
                "stage": "每日免費能力晶石之戰 / 黃金之城",
                "target": "基礎晶石、大量澤爾幣 (Zell)",
                "tip": "角色升 100→120 級極缺金幣與晶石，每日限次關卡務必清完。",
            },
            {
                "stage": "聖物乙太 (AER) 100% 掛機速刷",
                "target": "聖物乙太獎勵裝備",
                "tip": "選第 1 部最快的 1 Wave 主線關卡開自動連刷，兼刷紅藍魂與乙太進度。",
            },
        ],
    }


def main() -> int:
    glossary = load_json_file(GLOSSARY_PATH, {})
    bwiki_tw = load_json_file(BWIKI_TW_PATH, {"units": {}, "arks": {}, "skills": {}, "equips": {}})
    translator = BatchTranslator(ZH_CACHE_PATH)

    status_log: dict[str, Any] = {
        "syncedAt": datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds"),
        "sources": {},
        "counts": {},
    }

    print("[1/5] 正在抓取 Goldmine 基礎圖鑑資料...", flush=True)
    units_pkg = fetch_json(GOLDMINE_API + "game/card/units")["data"]
    arks_pkg = fetch_json(GOLDMINE_API + "game/card/arks")["data"]
    skills_pkg = fetch_json(GOLDMINE_API + "game/card/skills")["data"]
    equips_pkg = fetch_json(GOLDMINE_API + "game/card/equips")["data"]
    items_pkg = fetch_json(GOLDMINE_API + "game/card/items")["data"]

    skills_norm, skill_by_id = normalize_skills(skills_pkg.get("skills", []), glossary)
    gm_units = normalize_goldmine_units(units_pkg.get("units", []), glossary)
    gm_arks = normalize_goldmine_arks(arks_pkg.get("arks", []), glossary)
    equips_norm = normalize_equips(equips_pkg.get("equips", []), glossary)
    status_log["sources"]["goldmine"] = "ok"

    print("[2/5] 正在抓取 Google 試算表權威強度榜（角色／聖物／首抽指引）...", flush=True)
    sheet_ok = True
    try:
        u_rows = fetch_sheet_csv(SHEET_UNIT_TIER_GID)
        a_rows = fetch_sheet_csv(SHEET_ARK_TIER_GID)
        r_rows = fetch_sheet_csv(SHEET_REROLL_GID)

        units_merged = merge_unit_tiers(u_rows, gm_units, glossary)
        arks_merged = merge_ark_tiers(a_rows, gm_arks, glossary)
        reroll_raw = parse_reroll_guide(r_rows)
        status_log["sources"]["tierSheet"] = "ok"
        print(f"  [OK] 試算表合併完成：角色 {len(units_merged)} 筆 / 聖物 {len(arks_merged)} 筆 / 首抽條目 {len(reroll_raw)} 筆")
    except Exception as exc:
        sheet_ok = False
        status_log["sources"]["tierSheet"] = f"error: {exc}"
        print(f"  [WARN] 試算表抓取失敗，使用本地降級資料：{exc}", file=sys.stderr)
        units_merged = merge_unit_tiers([], gm_units, glossary)
        arks_merged = merge_ark_tiers([], gm_arks, glossary)
        reroll_raw = []

    print("[2.5/5] 正在檢查日服 Wiki 補充來源（Goldmine 缺角）...", flush=True)
    try:
        wiki_info = apply_wiki_supplement(
            units_merged, arks_merged, skills_norm, skill_by_id, equips_norm, glossary)
        status_log["sources"]["jpWiki"] = (
            f"ok snapshot={wiki_info['snapshot']} +units={wiki_info['units']} "
            f"+arks={wiki_info['arks']} +skills={wiki_info['skills']} "
            f"+equips={wiki_info['equips']} zhBackfill={wiki_info['zhBackfill']}")
        print(f"  [OK] 日服 Wiki 快照 {wiki_info['snapshot']}：補角色 {wiki_info['units']} / "
              f"聖物 {wiki_info['arks']} / 技能 {wiki_info['skills']} / 裝備 {wiki_info['equips']}，"
              f"繁中回填 {wiki_info['zhBackfill']} 處")
    except Exception as exc:
        status_log["sources"]["jpWiki"] = f"error: {exc}"
        print(f"  [WARN] 日服 Wiki 補充來源失敗，跳過：{exc}", file=sys.stderr)

    print("[3/5] 正在執行三層繁體中文翻譯管線（帶本地快取）...", flush=True)
    # 收集需翻譯文本（優先確保玩家會看到的短評、特性、特技、核心技能、乙太裝備全面繁中化）
    active_skill_ids: set[str] = set()
    for a in arks_merged:
        for ls in a.get("learnableSkills") or []:
            active_skill_ids.add(ls["id"])
    for u in units_merged:
        for sid in u.get("boardSkillIds") or []:
            active_skill_ids.add(sid)
        for sid in u.get("insightSkillIds") or []:
            active_skill_ids.add(sid)

    texts_summaries = (
        [u.get("summaryBaseEn", u.get("summaryEn", "")) for u in units_merged
         if u.get("dataSource") != "jpWiki"]
        + [u.get("summaryNicheEn", "") for u in units_merged]
        + [a.get("summaryEn", "") for a in arks_merged if a.get("dataSource") != "jpWiki"]
        + [item["title"] for item in reroll_raw]
        + [item["body"] for item in reroll_raw]
    )
    translator.translate_missing(texts_summaries, "強度榜評語與首抽指南")

    texts_unit_details = []
    for u in units_merged:
        if u.get("dataSource") == "jpWiki":
            continue
        for t in u.get("traits", []):
            texts_unit_details.append(t.get("desc", ""))
        for atk in u.get("attacks", []):
            texts_unit_details.append(atk.get("desc", ""))
    for a in arks_merged:
        if a.get("dataSource") == "jpWiki":
            continue
        texts_unit_details.append(a.get("traitDesc", ""))
        if a.get("arkSkill"):
            texts_unit_details.append(a["arkSkill"].get("desc", ""))
    translator.translate_missing(texts_unit_details, "角色個性／特技與聖物特性")

    texts_skills = [
        sk["desc"]
        for sk in skills_norm
        if sk["id"] in active_skill_ids and sk.get("desc")
        and sk.get("dataSource") != "jpWiki"
    ]
    # 針對所有聖物可學技（玩家配裝真正會看）與高消費核心技補齊中文名稱
    texts_skill_names = [
        sk["name"]
        for sk in skills_norm
        if sk["id"] in active_skill_ids and not sk.get("nameZh")
    ]
    translator.translate_missing(texts_skills, "技能效果說明")
    translator.translate_missing(texts_skill_names, "星盤與聖物可學技能名稱")

    aer_equip_ids = {a["aer"]["id"] for a in arks_merged if a.get("aer") and a["aer"].get("type") == "Equip"}
    texts_equips = [
        eq["desc"]
        for eq in equips_norm
        if eq.get("desc") and eq.get("dataSource") != "jpWiki"
        and (eq["id"] in aer_equip_ids or eq.get("rarityRank", 0) >= 6)
    ]
    translator.translate_missing(texts_equips, "核心／乙太裝備效果")

    unit_map_zh = glossary.get("units", {})
    ark_map_zh = glossary.get("arks", {})

    # 名稱類文本（角色／聖物／個性／特技／裝備）：優先序在說明文之後，受時間預算保護
    texts_names = (
        [
            u["name"]
            for u in units_merged
            if not exact_glossary_match(u, unit_map_zh)
            and (not has_cjk(re.sub("【啟示】", "", u.get("nameZh", ""))) or has_kana(u.get("nameZh", "")))
        ]
        + [
            a["name"]
            for a in arks_merged
            if not exact_glossary_match(a, ark_map_zh)
            and (not has_cjk(a.get("nameZh", "")) or has_kana(a.get("nameZh", "")))
        ]
        + [t.get("name", "") for u in units_merged if u.get("dataSource") != "jpWiki"
           for t in u.get("traits", [])]
        + [atk.get("name", "") for u in units_merged if u.get("dataSource") != "jpWiki"
           for atk in u.get("attacks", [])]
        + [eq["name"] for eq in equips_norm if eq["id"] in aer_equip_ids and (not has_cjk(eq.get("nameZh", "")) or has_kana(eq.get("nameZh", "")))]
    )
    translator.translate_missing(texts_names, "角色／聖物／個性／特技／乙太裝備名稱")

    # 其餘低優先裝備說明與裝備名稱（量大，續跑式補齊）
    texts_rest = (
        [eq["desc"] for eq in equips_norm
         if eq.get("desc") and eq.get("dataSource") != "jpWiki"]
        + [eq["name"] for eq in equips_norm
           if eq.get("name") and eq.get("rarityRank", 0) >= 6
           and eq.get("dataSource") != "jpWiki"]
    )
    translator.translate_missing(texts_rest, "其餘裝備效果與高稀有裝備名稱")

    # 回填翻譯與 BWIKI 官方繁體中文資料進所有物件
    bw_units = bwiki_tw.get("units", {})
    bw_arks = bwiki_tw.get("arks", {})
    bw_skills = bwiki_tw.get("skills", {})
    bw_equips = bwiki_tw.get("equips", {})

    for u in units_merged:
        base_en = u.pop("summaryBaseEn", None)
        if base_en is None:
            base_en = u.get("summaryEn", "")
        niche_en = u.pop("summaryNicheEn", "")
        base_zh = translator.get(base_en) or base_en
        niche_zh = (translator.get(niche_en) or niche_en) if niche_en else ""
        if base_zh and niche_zh and niche_zh not in base_zh:
            u["summaryZh"] = f"{base_zh}\n【特化亮點】{niche_zh}"
        else:
            u["summaryZh"] = base_zh or niche_zh
        base_uid = u["id"].replace("_insight", "")
        bw_u = bw_units.get(base_uid)
        exact_unit_zh = exact_glossary_match(u, unit_map_zh)
        if exact_unit_zh:
            u["nameZh"] = ("【啟示】" if u.get("isInsight") else "") + exact_unit_zh
        if bw_u:
            bw_uname = pick_clean_zh(bw_u.get("nameZh"))
            if not exact_unit_zh and bw_uname:
                u["nameZh"] = ("【啟示】" if u.get("isInsight") else "") + bw_uname
            if bw_u.get("traits"):
                for idx, t in enumerate(u.get("traits", [])):
                    if idx < len(bw_u["traits"]):
                        bw_tn = pick_clean_zh(bw_u["traits"][idx].get("name"))
                        bw_td = pick_clean_zh(bw_u["traits"][idx].get("desc"))
                        if bw_tn:
                            t["name"] = bw_tn
                        if bw_td:
                            t["descZh"] = bw_td
            if bw_u.get("attacks"):
                for atk in u.get("attacks", []):
                    bw_atk = bw_u["attacks"].get(atk.get("slot"))
                    if bw_atk:
                        bw_an = pick_clean_zh(bw_atk.get("name"))
                        bw_ad = pick_clean_zh(bw_atk.get("desc"))
                        if bw_an:
                            atk["name"] = bw_an
                        if bw_ad:
                            atk["descZh"] = bw_ad
        for t in u.get("traits", []):
            if not t.get("descZh"):
                t["descZh"] = translator.get(t.get("desc", "")) or t.get("desc", "")
            else:
                t["descZh"] = post_edit_zh(t["descZh"])
            cached_tn = pick_clean_zh(translator.cache.get(t.get("name", ""), ""))
            if cached_tn:
                t["name"] = cached_tn
            else:
                t["name"] = post_edit_zh(t.get("name", ""))
        for atk in u.get("attacks", []):
            if not atk.get("descZh"):
                atk["descZh"] = translator.get(atk.get("desc", "")) or atk.get("desc", "")
            else:
                atk["descZh"] = post_edit_zh(atk["descZh"])
            cached_an = pick_clean_zh(translator.cache.get(atk.get("name", ""), ""))
            if cached_an:
                atk["name"] = cached_an
            else:
                atk["name"] = post_edit_zh(atk.get("name", ""))

    for a in arks_merged:
        a["summaryZh"] = translator.get(a.get("summaryEn", "")) or a.get("summaryEn", "")
        bw_a = bw_arks.get(a["id"])
        exact_ark_zh = exact_glossary_match(a, ark_map_zh)
        if exact_ark_zh:
            a["nameZh"] = exact_ark_zh
        if bw_a:
            bw_name = pick_clean_zh(bw_a.get("nameZh"))
            if not exact_ark_zh and bw_name:
                a["nameZh"] = bw_name
            bw_td = pick_clean_zh(bw_a.get("traitDescZh"))
            if bw_td:
                a["traitDescZh"] = bw_td
            bw_sd = pick_clean_zh(bw_a.get("arkSkillDescZh"))
            if a.get("arkSkill") and bw_sd:
                a["arkSkill"]["descZh"] = bw_sd
        if not a.get("traitDescZh"):
            a["traitDescZh"] = translator.get(a.get("traitDesc", "")) or a.get("traitDesc", "")
        if a.get("arkSkill") and not a["arkSkill"].get("descZh"):
            a["arkSkill"]["descZh"] = translator.get(a["arkSkill"].get("desc", "")) or a["arkSkill"].get("desc", "")

    # 名稱快取回填：角色／聖物／裝備（手動精譯與機翻皆經快取；須含漢字且非日文）
    def zh_name_from_cache(en_name: str) -> str:
        z = translator.cache.get((en_name or "").strip(), "")
        return post_edit_zh(z) if z and has_cjk(z) and not has_kana(z) else ""

    for u in units_merged:
        if exact_glossary_match(u, unit_map_zh):
            continue
        cur_name = re.sub("【啟示】", "", u.get("nameZh", ""))
        if not has_cjk(cur_name) or has_kana(cur_name):
            z = zh_name_from_cache(u.get("name", ""))
            if z:
                u["nameZh"] = ("【啟示】" if u.get("isInsight") else "") + z
    for a in arks_merged:
        if exact_glossary_match(a, ark_map_zh):
            continue
        if not has_cjk(a.get("nameZh", "")) or has_kana(a.get("nameZh", "")):
            z = zh_name_from_cache(a.get("name", ""))
            if z:
                a["nameZh"] = z
    for eq in equips_norm:
        if not has_cjk(eq.get("nameZh", "")) or has_kana(eq.get("nameZh", "")):
            z = zh_name_from_cache(eq.get("name", ""))
            if z:
                eq["nameZh"] = z

    for sk in skills_norm:
        bw_s = bw_skills.get(sk["id"])
        if bw_s:
            bw_sn = post_edit_zh(bw_s.get("nameZh") or "")
            if bw_sn and has_cjk(bw_sn) and not has_kana(bw_sn):
                sk["nameZh"] = bw_sn
            if bw_s.get("descZh") and has_cjk(bw_s["descZh"]) and not has_kana(bw_s["descZh"]):
                sk["descZh"] = post_edit_zh(bw_s["descZh"])
        if not sk.get("nameZh") and sk["id"] in active_skill_ids:
            # 優先使用詞庫／快取（需確定含漢字且非日文）或結構化名稱規則轉換
            cached_n = translator.cache.get(sk["name"], "")
            if cached_n and has_cjk(cached_n) and not has_kana(cached_n):
                sk["nameZh"] = post_edit_zh(translate_skill_name_rule(cached_n) or cached_n)
            else:
                sk["nameZh"] = post_edit_zh(translate_skill_name_rule(sk["name"]))
        elif sk.get("nameZh"):
            sk["nameZh"] = post_edit_zh(translate_skill_name_rule(sk["nameZh"]) or sk["nameZh"])
        if not sk.get("descZh"):
            sk["descZh"] = translator.get(sk.get("desc", "")) or sk.get("desc", "")
        else:
            sk["descZh"] = post_edit_zh(sk["descZh"])
            if not has_cjk(sk["descZh"]):
                sk["descZh"] = translator.get(sk.get("desc", "")) or sk["descZh"]

    for eq in equips_norm:
        bw_e = bw_equips.get(eq["id"])
        if bw_e:
            bw_en = post_edit_zh(bw_e.get("nameZh") or "")
            if bw_en and has_cjk(bw_en) and not has_kana(bw_en):
                eq["nameZh"] = bw_en
            if bw_e.get("descZh"):
                eq["descZh"] = post_edit_zh(bw_e["descZh"])
            if bw_e.get("sourceZh"):
                eq["sourceZh"] = post_edit_zh(bw_e["sourceZh"])
        if not eq.get("descZh"):
            eq["descZh"] = translator.get(eq.get("desc", "")) or eq.get("desc", "")
        else:
            eq["descZh"] = post_edit_zh(eq["descZh"])

    reroll_zh = [
        {
            "title": translator.get(item["title"]) or item["title"],
            "body": translator.get(item["body"]) or item["body"],
        }
        for item in reroll_raw
    ]

    print("[4/5] 正在產生角色實戰推薦配裝指南並抓取巴哈姆特攻略...", flush=True)
    skill_sources = build_skill_sources_index(arks_merged)
    for u in units_merged:
        u["buildGuide"] = generate_unit_build_guide(u, skill_by_id, skill_sources)

    baha_posts: list[dict[str, Any]] = []
    try:
        g_posts = fetch_baha_posts(BAHA_GUIDE_URL, "攻略心得", limit=15)
        i_posts = fetch_baha_posts(BAHA_INFO_URL, "官方情報", limit=8)
        f_posts = fetch_baha_posts(BAHA_FORUM_URL, "熱門討論", limit=10)
        latest_info = [p for p in i_posts if not p.get("sticky")][:4]
        seen_urls: set[str] = set()
        for p in latest_info + g_posts + i_posts + f_posts:
            k = p["url"].split("&tnum=")[0]
            if k not in seen_urls:
                seen_urls.add(k)
                baha_posts.append(p)
        status_log["sources"]["bahamut"] = "ok"
    except Exception as exc:
        status_log["sources"]["bahamut"] = f"error: {exc}"
        print(f"  [WARN] 巴哈姆特抓取失敗：{exc}", file=sys.stderr)

    guides_path = DATA_DIR / "guides.json"
    existing_guides = load_json_file(guides_path, {}) if guides_path.exists() else {}
    if not baha_posts and existing_guides:
        baha_posts = existing_guides.get("bahaPosts", [])

    # 保留由 scripts/check_jp_news.py 維護的日版官方快訊（jpPosts / jpSources）
    jp_news_data = load_json_file(DATA_DIR / "jp_news.json", {})
    jp_posts = jp_news_data.get("posts") if isinstance(jp_news_data, dict) else None
    if not isinstance(jp_posts, list):
        jp_posts = existing_guides.get("jpPosts") if isinstance(existing_guides, dict) else None
    jp_sources = jp_news_data.get("sources") if isinstance(jp_news_data, dict) else None
    if not isinstance(jp_sources, dict):
        jp_sources = existing_guides.get("jpSources") if isinstance(existing_guides, dict) else None

    print("[5/5] 正在原子寫入所有繁中結構化 JSON 至 data/...", flush=True)
    atomic_write_json(DATA_DIR / "skills.json", skills_norm)
    atomic_write_json(DATA_DIR / "units.json", units_merged)
    atomic_write_json(DATA_DIR / "arks.json", arks_merged)
    atomic_write_json(DATA_DIR / "equips.json", equips_norm)
    guides_payload: dict[str, Any] = {
        "updatedAt": status_log["syncedAt"],
        "rerollGuide": reroll_zh,
        "bahaPosts": baha_posts,
        "curated": build_curated_guides(),
    }
    if isinstance(jp_posts, list):
        guides_payload["jpPosts"] = jp_posts
    if isinstance(jp_sources, dict):
        guides_payload["jpSources"] = jp_sources
    atomic_write_json(guides_path, guides_payload)

    status_log["counts"] = {
        "units": len(units_merged),
        "arks": len(arks_merged),
        "skills": len(skills_norm),
        "equips": len(equips_norm),
        "bahaPosts": len(baha_posts),
        "zhCacheEntries": len(translator.cache),
    }
    existing_meta = load_json_file(DATA_DIR / "meta.json", {})
    if isinstance(existing_meta, dict):
        if existing_meta.get("newsCheckedAt"):
            status_log["newsCheckedAt"] = existing_meta["newsCheckedAt"]
        if existing_meta.get("newsSources"):
            status_log["newsSources"] = existing_meta["newsSources"]
    atomic_write_json(DATA_DIR / "meta.json", status_log)
    print(
        f"[DONE] 同步完成：角色 {len(units_merged)} / 聖物 {len(arks_merged)} / "
        f"翻譯快取 {len(translator.cache)} 條 / 巴哈 {len(baha_posts)} 篇"
    )
    return 0 if sheet_ok else 0


if __name__ == "__main__":
    raise SystemExit(main())
