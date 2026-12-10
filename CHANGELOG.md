# 發佈版本日誌（Changelog）

本文件記錄《最後的克勞迪亞（Last Cloudia）》繁中攻略強度榜 PWA 之版本更新與資料管線變更。

## [v2.3.5] - 2026-12-10

### ⚙️ 修復自動排程延遲／漏跑與 `news-check` 未部署 Pages 問題
- **錯開整點 `:00` 排程尖峰（`.github/workflows/sync-and-pages.yml`、`.github/workflows/news-check.yml`）**：
  - 將每日完整同步排程從 `0 20 * * *` 改為 `23 20 * * *`（台灣時間 `04:23`），情報檢查排程從 `0 0,2,... * * *` 改為 `17 0,2,4,6,8,10,12,14 * * *`（台灣時間 `08:17`–`22:17`），避開 GitHub Actions 全球整點擁塞；並將 `concurrency.cancel-in-progress` 設為 `false`，防止後續推送誤砍進行中的排程同步。
- **解決 `GITHUB_TOKEN` 推送不觸發部署的架構斷層（`.github/workflows/news-check.yml`）**：
  - GitHub 安全規則禁止預設 `GITHUB_TOKEN` 的 `git push` 觸發另一支 workflow 的 `on: push`。已於 `news-check.yml` 補齊 `pages: write`／`id-token: write` 權限與內建 `deploy-pages` job（當 `pushed == 'true'` 或 `workflow_dispatch` 時直接部署 Pages）。
- **防止每日完整同步覆蓋日版快訊（`scripts/sync_data.py`）**：
  - 重寫 `data/guides.json` 時自動讀取並保留 `data/jp_news.json` 的 `jpPosts` 與 `jpSources`，確保兩套自動化排程無縫銜接。

## [v2.3.4] - 2026-12-10

### 🗑️ 移除 Altema 速報來源（`scripts/check_jp_news.py`）
- Altema 速報（`altema.jp/lastcloudia/sokuhou`）自 2026-12-10 起連續實測回 HTTP 403（疑似機器人防護），每次執行都多一條 error 警告，故直接從檢查來源移除；`data/jp_news.json` 與 `data/guides.json` 的 `sources`／`jpSources` 也同步清除 `altema` 欄位。檢查來源現為官方英文 news、官方日文 news、Gamerch 三個。站內 Altema 傳送門連結（`src/utils.js`，使用者點開瀏覽用）不受影響。

## [v2.3.3] - 2026-12-10

### 📰 日版官方與 wiki 情報每 2 小時自動檢查（GitHub Actions 自行提交）
- **新增輕量情報檢查腳本（`scripts/check_jp_news.py`）**：
  - 標準函式庫限定、無外部依賴，每 2 小時檢查官方英文 news（`lastcloudia.com/en/news/`）、官方日文 news（`lastcloudia.com/news/`）、Altema 速報與 Gamerch 首頁，只取標題／連結／日期（原文，不翻譯），每來源最多 10 篇、總數最多 20 篇，寫入 `data/jp_news.json` 並同步進 `data/guides.json` 的 `jpPosts`／`jpSources`（保留既有 `rerollGuide`／`bahaPosts`／`curated`）。
  - 每來源獨立容錯：失敗或空白時標記 `error`／`empty`、不中斷整次執行；全部來源都無文章時保留舊 `jpPosts`、不清空。ラスクラデータ保管庫是 DPS 數據站、不是新聞站，故不列入；官方 WP REST API 實測回 HTTP 403，故不使用。
  - 支援 `--dry-run`（只印出、不寫檔）與 `--data-dir`。
- **新增排程（`.github/workflows/news-check.yml`）**：
  - 每天台灣時間 08:00–22:00 每 2 小時（UTC cron `0 0,2,4,6,8,10,12,14 * * *`）執行 `check_jp_news.py`，有差異才以 `github-actions[bot]` commit `data/jp_news.json` 與 `data/guides.json` 回 main；無變動不推空 commit。亦支援手動觸發 `workflow_dispatch`。
  - 本 workflow 不部署 Pages，push 到 main 後由 `sync-and-pages.yml` 的 push 觸發負責部署；完整資料同步（`sync_data.py`）仍維持每天 04:00 跑一次。
- **已知限制**：Altema 速報頁面偏舊、Gamerch 首頁多為舊文，兩者僅供補充；官方英文 news 為 JS 渲染、純 HTML 抓不到文章，Altema 實測回 HTTP 403；新角色完整數值仍需等維護結束、Goldmine 解包後才有。

## [v2.3.2] - 2026-12-10

### 🎄 12/10 聖誕改版搶先看與巴哈官方情報置頂
- **攻略分頁新增可收合「12/10 聖誕改版搶先看」卡片（`scripts/sync_data.py`、`src/views/guidesView.js`、`styles/main.css`）**：
  - 整理 **新角色 `聖想的傑克斯`**（光屬性單刀 Break 兼隊伍光屬光環輔）、**新 LR 聖物 `聖夜的幻想`**、**`扎伊庫斯` 神域開眼** 與免費 150 連／聖誕自選福利摘要，並附巴哈 [snA=10499](https://forum.gamer.com.tw/C.php?bsn=35735&snA=10499) 與 [snA=10498](https://forum.gamer.com.tw/C.php?bsn=35735&snA=10498) 直達連結。
- **巴哈精華／情報排序優化（`scripts/sync_data.py`）**：
  - 將「官方情報」最新非置頂文章優先排入 `bahaPosts` 前列，確保當期新角色與停機維護公告第一時間出現在列表最上方。
- **PWA 快取更新**：`sw.js` 快取版本升至 `lc-guide-v15`。

## [v2.3.1] - 2026-12-09

### 📜 全面對齊台服官方遊戲內角色與聖物繁中譯名
- **權威譯名總整校準（`data/zh_tw_glossary.json`、`data/units.json`、`data/arks.json`）**：
  - 逐一比對巴哈姆特官方維護／聯動公告截圖（2024/12～2026/12）、聖物 Excel 總表與角色整理樓層，修正 **106 名基礎角色**（含開眼 `【啟示】` 同步繼承）與 **136 張聖物** 官方譯名（例如：`神葬希達`、`界士雷尼烏斯`、`神託真騎聖亞克`、`霸炎神瓦爾加斯`、`魔人羅蘭德`、`超沙獸的靈帝牙`、`終極莉莉`、`天聖女的凱旋`、`神戒`、`魔神瓦斯`、`悠久的羈絆`、`神葬劍阿布扎埃爾`、`<七大罪>`、`<豬帽子>亭`、`神機『阿斯拉特隆』` 等）。
- **推薦配裝與攻略指引同步對齊（`scripts/sync_data.py`、`data/guides.json`）**：
  - 同步更新 `recommendArks` 與開局常駐聖物推薦文案內的聖物名稱，避免混用舊譯。
- **PWA 快取更新**：`sw.js` 快取版本升至 `lc-guide-v14`。

## [v2.3.0] - 2026-12-09

### 🤖 Gemini AI 自動翻譯機器人＋一線活攻略傳送門
- **升級後端翻譯機器人（`scripts/sync_data.py`、`scripts/translate_top_units.py`、`.github/workflows/sync-and-pages.yml`）**：
  - `BatchTranslator` 新增原生 **Gemini API（預設 `gemini-3.5-flash-lite`）** 批次 JSON 精譯引擎，注入《最後的克勞迪亞》專屬台灣繁中術語詞庫與「里／台」字形保護，並透過 `x-goog-api-key` Header 安全傳遞金鑰。
  - 若環境變數／GitHub Secret 未設定 `GEMINI_API_KEY` 或金鑰無效，自動安全降級回原免費翻譯端點；`translate_top_units.py` 改為共用 `BatchTranslator` 消除重複連線邏輯。
- **外站整頁即時繁中翻譯傳送門（`src/utils.js`、`guidesView.js`、`unitsView.js`、`arksView.js`、`styles/main.css`）**：
  - 攻略分頁頂部新增 **「🌐 一線活攻略站・整頁即時繁中傳送門」**，一鍵以 Google 整頁繁中翻譯開啟 Altema、ラスクラデータ保管庫（DPS／公會戰防衛）、Gamerch 與官方公告，免除死文章維護與爬蟲阻擋。
  - 角色與聖物詳情彈窗底部新增即時外部評測連結列（Altema 繁中版／數據保管庫繁中版／Gamerch 繁中版／Goldmine 原文）。
- **PWA 快取更新**：`sw.js` 快取版本升至 `lc-guide-v13`。

## [v2.2.0] - 2026-12-08

### 📱 行動端 UI / UX 全面重構與零溢出優化
- **頂部列分層減壓（`index.html`、`styles/main.css`）**：
  - 行動端將頂部重整為雙層乾淨版面（第一層：品牌標題與連線狀態；第二層：清理暫存操作提示與功能按鈕），解決原本單行擠壓與標題過度截斷問題。
- **單行橫向滑動切換列＋可收合篩選抽屜（`unitsView.js`、`arksView.js`、`guidesView.js`）**：
  - 榜單切換與攻略分頁改為單行不折行橫向滑動膠囊列，徹底消除多顆按鈕參差折行問題。
  - 行動端將定位／屬性／稀有度標籤收合進「🎛️ 篩選」抽屜並加上明確分類小標題與「✕ 清除篩選」按鈕，首屏直接讓位給角色／聖物卡片。
- **杜絕螢幕外溢出（卡片化表格、響應式網格與防爆邊框）**：
  - 首抽推薦角、必拿 SSR 聖物、農素材關卡、角色推薦技能與聖物可學技表格於 `< 768px` 自動轉為直向卡片列（`mobile-cards`），實現 375px 手機版零橫向溢出。
  - 屬性耐性網格（`.res-grid`）於窄螢幕自動轉為 `3×2` 排列；詳情彈窗改為貼底抽屜式並補上底部大顆「關閉詳情視窗」按鈕；`.toast` 限制最大寬度防止凸出螢幕；新增懸浮「↑ 頂部」按鈕。
- **操作引導與互動升級**：
  - 全三頁加入操作小提示條（`.ux-hint-bar`），首抽攻略表格列改為可點擊並直接開啟角色配裝／聖物詳情彈窗。
  - `sw.js` 快取版本升級至 `lc-guide-v12`。

## [v2.1.2] - 2026-12-08

### ✨ PWA 快取清理與即時更新機制
- **新增「🔄 清理暫存」一鍵強制更新功能（`index.html`、`src/app.js`、`styles/main.css`）**：
  - 頂部工具列新增清理暫存按鈕（支援離線防呆提示與 375px 手機版不溢出排版），點擊後自動清空全站 Cache Storage、註銷舊版 Service Worker 並附加一次性 `cacheBust` 參數繞過瀏覽器／CDN HTTP 快取重新載入（載入完成自動還原乾淨網址）。
- **Service Worker 全面改採連線驗證優先（`sw.js` `lc-guide-v11`）**：
  - 所有同源靜態資源（HTML / JS / CSS）與 `data/*.json` 均改以 `fetch(req, { cache: 'no-cache' })` 向伺服器核對最新版本，僅於離線時降級讀取本地快取；背景偵測到新版 Service Worker 接管控制權時自動重整頁面，並於頂部狀態列顯示精確至分（`MM-DD HH:mm`）的同步時間。

## [v2.1.1] - 2026-12-08

### 🔧 角色英文殘留與退化根因修復
- **獨立翻譯主評語與特化亮點（`scripts/sync_data.py`）**：修正 `summaryEn` 拼接 `【特化亮點】` 導致無法命中 `zh_cache.json`（201 筆主評語無法對應、182 筆退回英文）之問題，改採 `summaryBaseEn`／`summaryNicheEn` 分離翻譯後合併，並補齊全部 193 筆特化亮點評語；同步修正 `BatchTranslator` 超過 700 字長文快取鍵值截斷問題。
- **補齊角色卡片欄位詞庫與英裝稱號（`data/zh_tw_glossary.json`）**：
  - 補全 `unit_types`（10 種進階種族）、`equip_types`（`robe`、`skin`）、`roles`（18 種試算表職能標籤）與 `release_types`（含換行正規化處理）。
  - 補齊 30 位原廠英裝角色完整繁中名稱（如冥墓神希達、龍王阿爾克、蒼麗的聖女塞拉、冰皇澤克斯·弗蓋特、白炎騎士凱爾、幻武者凱爾、破神英雄亞德爾等），並過濾試算表分段假列（`The Meta [9.0 and above]`）與 `~+` 分隔符（角色校準為 307 名）。
- **全面阻斷 BWIKI 日文假名回填與連字術語修復**：
  - 透過 `pick_clean_zh()` 嚴格檢核角色個性／特技與聖物文案，並補齊 74 筆個性名稱、15 筆個性說明、154 筆特技名稱與 1 筆特技說明（`zh_cache.json` 累計 **7,618 條**）。
  - 以 ASCII 詞界正規表達式修正 `post_edit_zh()` 連字替換，全數角色欄位達 **0 筆純英文、0 筆日文假名**。
- **PWA 快取更新**：`sw.js` 快取版本升至 `lc-guide-v10`。

## [v2.1.0] - 2026-12-08

### ✨ 新增與重大改進
- **全站繁中補譯與覆蓋率提升（快取累計 7,297 條）**：
  - **角色全集（308 名）**：角色名稱、個性名稱／說明、特技與超必殺技名稱／說明、實戰評語達成 **0 筆純英文、0 筆日文假名**。
  - **聖物全集（309 張）**：聖物名稱、滿等聖物特性（含前 10 名頂級聖物）與實戰評語達成 **0 筆純英文、0 筆日文假名**。
  - **活躍技能（星盤＋聖物可學 2,836 項）**：技能名稱達成 **0 筆缺漏**；說明文缺漏降至僅餘 20 筆純面板數值標籤。
  - **乙太獎勵裝備（301 件）**：名稱、效果說明達成 **0 筆缺漏、0 筆假名**（全體 2,119 件裝備假名殘留亦由 183 筆降至 **0**）。
- **試算表欄位與首抽指南補完**：
  - `scripts/sync_data.py` 新增擷取 Google 試算表 `Unit Tier List` 第 15 欄「特化亮點（Niche Uses）」評語（補齊梅林、梅利奧達斯、拉達多爾等角色評價）。
  - 全面重譯潤飾 `Reroll Guide` 首抽指引文案，取代生硬機翻。

### 🔧 管線修復與規則引擎升級
- **取消 25 批翻譯硬截斷（`scripts/sync_data.py`）**：改採 `ZH_TRANSLATE_BUDGET_SEC`（預設 900 秒）時間預算＋斷點續跑機制，並在遭遇 `429` 限流時以遞增等待（20s / 60s）安全熔斷存檔。
- **日文假名與半中半英防護**：
  - `bwiki_tw.json` 回填角色、聖物、技能、裝備時全面驗證 `has_cjk` 且 `not has_kana`（排除「・」間隔號誤判）。
  - `scripts/zh_rules.py` 的 `NAME_PHRASES` 強制依詞長由長到短排序，並加入詞元邊界防護與殘留英文守衛，解決短詞搶先截斷複合詞（如 `Mastery` 截斷 `Hammer Mastery`）問題。
- **術語與字形後處理修正**：
  - 修正機翻誤譯（`DoH → 衛生部` 改為「英雄降臨祭」、`GOAT → 山羊` 改為「最強神角」、`perm → 燙髮` 改為「常駐」、`reroll → 重新滾動／捲動` 改為「刷首抽」等）。
  - `post_edit_zh()` 與 `scripts/parse_bwiki.py` 保護「里／台」字形不被 `zhconv` 誤轉為「裡／臺」，並清零圖鑑中的「裡維／瓦爾基裡／塞裡歐斯／託裡修拉／舞臺／遺蹟」殘留。
- **詞庫優先序與聯動角色譯名校對**：
  - `scripts/sync_data.py` 新增 `exact_glossary_match()`，確保 `data/zh_tw_glossary.json` 的精確條目不被 `bwiki_tw.json` 或快取覆寫（保護 `JOKER`、`2B`、`9S`、`A2`、`V`、`CROW`、`VIOLET` 等純英數原稱與台版譯名）。
  - 補齊並校對聯動角色譯名（如聖夜愛蜜莉雅、聖夜雷姆、暴風龍 維爾德拉、克羅姆、坂口日向、蓓優妮塔、摩爾加納、金·布拉德雷、路克·馮·法布雷、尤里·羅威爾、蕾娜絲·瓦爾基里、艾絲蒂爾／約書亞（準遊擊士）等）。
- **PWA 與說明文件更新**：
  - `sw.js` 快取版本升級至 `lc-guide-v9`。
  - 完整翻新 `README.md` 並新增本版本日誌 `CHANGELOG.md`。

## [v2.0.0] - 初始自動化攻略管線
- 建立 `scripts/sync_data.py` 資料管線，整合 Goldmine API、Google 試算表強度榜與巴哈姆特攻略列表，支援 GitHub Actions 每日排程同步與 GitHub Pages 自動部署。
