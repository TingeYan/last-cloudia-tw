# 最後的克勞迪亞（Last Cloudia）繁中攻略強度榜 PWA

免編譯、可安裝至手機桌面、支援離線瀏覽的《最後的克勞迪亞》繁體中文攻略應用。

## 核心功能
- **🏆 最強角色排行＆配裝（`unitsView.js`）**：整合社群權威 Google 試算表與 Goldmine 圖鑑數值，提供 PvE / 競技場 / 公會戰（GVG 攻防）／最新實裝排序與屬性／定位篩選，點擊角色即可查看實戰總評（含特化亮點）、個性、特技／超必殺技、星盤免費技與自動產出之推薦補齊聖物技能。
- **📜 最強聖物排行（`arksView.js`）**：支援依綜合最強／必學神技／乙太神器 (AER)／聖物特性／PvP 排序與稀有度篩選，並支援以技能中文或英文名稱反查習得聖物與乙太 100% 獎勵裝備。
- **🌱 首抽＆新手攻略（`guidesView.js`）**：彙整試算表首抽指引（繁中化）、開局推薦常駐／降臨祭角色與必取 SSR 聖物、新手農關指南與巴哈姆特《最後的克勞迪亞》哈啦區最新攻略文章索引；另有每 2 小時更新的日版官方與 wiki 情報（`data/jp_news.json` 的 `jpPosts`，見下方資料來源說明）。

## 資料來源與繁中翻譯架構
資料管線由 `scripts/sync_data.py` 驅動，整合四大來源並透過多層繁中化管線輸出至 `data/*.json`：
1. **資料來源**：
   - **Last Cloudia Goldmine API**：角色基礎數值、星盤技能、聖物特性與可學技、裝備圖鑑。
   - **社群權威 Google 試算表**：`Unit Tier List`（含 PvE/Arena/GVG 評分與第 13/15 欄實戰評語及特化亮點）、`Ark Tier List`（特性／可學技／乙太／PvP／聖物技評分）、`Reroll Guide`（首抽指引）。
   - **BWIKI 繁中對照庫（`data/bwiki_tw.json`）**：提供已校對之角色、聖物、技能與裝備譯名（強制檢核須含漢字且不含日文假名，阻斷生肉假名回流）。
   - **巴哈姆特哈啦區**：自動抓取攻略心得、官方情報與熱門討論索引。
   - **日版官方與 wiki 情報（`scripts/check_jp_news.py`，每 2 小時）**：官方英文 news（`lastcloudia.com/en/news/`）、官方日文 news（`lastcloudia.com/news/`）、Gamerch（`gamerch.com/lastcloudia/`），只取標題／連結／日期（原文，不翻譯），寫入 `data/jp_news.json` 並同步進 `data/guides.json` 的 `jpPosts`。Altema 速報因連續實測回 HTTP 403，已於 v2.3.4 移除。ラスクラデータ保管庫是 DPS 數據站、不是新聞站，故不列入；官方 WP REST API 實測回 HTTP 403，故不使用。
2. **三層繁體中文翻譯管線（`scripts/zh_rules.py` + `scripts/sync_data.py`）**：
   - **第一層・專業詞庫與本地快取**：優先採用 `data/zh_tw_glossary.json`、`data/bwiki_tw.json` 與 `data/zh_cache.json`（目前已累積 7,618 條精譯與快取），並將星盤技、啟示技、聖物可學技、乙太獎勵裝備與角色／聖物／個性／特技名稱全面納入回填。
   - **第二層・本地規則引擎（`scripts/zh_rules.py`）**：詞組表依長度由長到短精準匹配並加上詞元邊界防護，提供 0ms 離線直譯（涵蓋純面板數值 `STR／DEF／HP +X%`、種族殺手、屬性護盾、武器精通／增幅、異常與條件句型），並攔截半中半英殘缺譯名。
   - **第三層・時間預算續跑與 429 退避保護**：取消舊版固定 25 批硬截斷，改以 `ZH_TRANSLATE_BUDGET_SEC`（預設 900 秒）控制翻譯預算並於遭遇 `429` 限流時採遞增等待（20s / 60s）後安全熔斷存檔，保留成果供下次排程接續；所有譯文統一經 `post_edit_zh()` 修正遊戲專有名詞（如二刀流、英雄降臨祭、闇／樹屬性、霸體等）並保護「里／台」字形不被誤轉。

## 本機開發與手動同步

### 啟動本機預覽伺服器
```powershell
.\start_app.ps1
# 或指定連接埠並在啟動前先同步資料：
.\start_app.ps1 -Port 8080 -SyncFirst
```

### 手動執行資料同步
```powershell
# 啟用 Gemini AI 自動精譯機器人執行完整同步（推薦，需先申請 Google AI Studio 免費金鑰）
$env:GEMINI_API_KEY="你的_GEMINI_API_KEY"; python scripts/sync_data.py

# 預設無金鑰時自動降級使用免費翻譯端點（需安裝 Python 3.12+ 與 zhconv）
python scripts/sync_data.py

# 僅使用本地規則引擎與快取快速重建 data/*.json（跳過外部翻譯 API 等待）
$env:ZH_TRANSLATE_BUDGET_SEC="0"; python scripts/sync_data.py
```

## 自動化排程與檔案結構
- **GitHub Actions（`.github/workflows/sync-and-pages.yml`）**：每天台灣時間凌晨 04:23（UTC 20:23，避開整點擁塞）自動執行 `scripts/sync_data.py` 更新 `data/` 並自動部署至 GitHub Pages；亦支援手動觸發 `workflow_dispatch`。若於倉庫 Settings → Secrets and variables → Actions 新增 `GEMINI_API_KEY`，排程機器人將自動切換為 Gemini AI（預設 `gemini-3.5-flash-lite`）進行遊戲術語級繁中精譯。
- **GitHub Actions（`.github/workflows/news-check.yml`）**：每天台灣時間 08:17–22:17 每 2 小時自動執行 `scripts/check_jp_news.py`（標準函式庫限定，無外部依賴），檢查日版官方與 wiki 有無新情報，有差異才 commit `data/jp_news.json` 與 `data/guides.json` 回 main 並由內建 `deploy-pages` job 直接部署至 GitHub Pages；無變動不推空 commit。亦支援手動觸發 `workflow_dispatch`。來源失敗或空白時單一來源標記 `error`／`empty`、不中斷整次執行；全部來源都無文章時保留舊 `jpPosts`。完整資料同步仍維持每天 04:23 跑 `sync_data.py`（翻譯預算 900 秒、Gemini 429 風險高，不適合每 2 小時跑）。
- **主要檔案**：
  - `scripts/sync_data.py`：主資料抓取、試算表合併、翻譯管線與推薦配裝產生器
  - `scripts/check_jp_news.py`：日版官方與 wiki 最新情報輕量檢查（每 2 小時，標準函式庫限定）
  - `.github/workflows/news-check.yml`：日版官方與 wiki 情報每 2 小時檢查並自動提交
  - `scripts/zh_rules.py`：繁體中文技能名稱／效果本地規則轉換引擎
  - `scripts/parse_bwiki.py`：BWIKI 原始資料解析與繁中詞彙正規化工具
  - `CHANGELOG.md`：各版本功能更新與資料管線發佈日誌
  - `data/`：`units.json`、`arks.json`、`skills.json`、`equips.json`、`guides.json`、`meta.json`、`zh_cache.json`、`zh_tw_glossary.json`、`bwiki_tw.json`、`jp_news.json`（日版官方與 wiki 最新情報）
  - `src/`：`app.js`、`utils.js` 與 `views/`（`unitsView.js`、`arksView.js`、`guidesView.js`）
