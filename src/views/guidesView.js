import {
  escapeHtml,
  formatDisplayName,
  renderAvatar,
  formatScore,
  attrBadgeClass,
  buildTranslatePortalUrl,
  LIVE_WIKI_PORTALS
} from '../utils.js';
import { showUnitWikiModal } from './unitsView.js';
import { showArkDetail } from './arksView.js';

const JP_SOURCE_LABELS = {
  altema_rss: 'Altema 攻略',
  official_jp: '官方日文',
  official_en: '官方英文',
  gamerch: 'Gamerch'
};

export function renderGuidesView(container, ctx) {
  const { db, state } = ctx;
  const ui = state.ui.guides;
  const guides = db.guides || {};
  const curated = guides.curated || {};
  const reroll = guides.rerollGuide || [];
  const latestNotice = curated.latestNotice || null;

  // 自動整理首抽推薦角色（常駐與降臨祭 PvE >= 9.4 前 12 名）與必搶常駐 SSR 聖物
  const topRerollUnits = db.units
    .filter((u) => {
      const pve = u.scores?.pve ?? 0;
      const avail = (u.availabilityZh || '').toLowerCase();
      const isPermOrDoh = avail.includes('常駐') || avail.includes('英雄降臨') || avail.includes('doh');
      return pve >= 9.3 && isPermOrDoh && !u.isInsight;
    })
    .slice(0, 12);

  const mustHaveSsrArks = db.arks
    .filter((a) => {
      const best = a.scores?.best ?? 0;
      return a.rarity === 'SSR' && (a.availabilityZh || '').includes('常駐') && best >= 8;
    })
    .slice(0, 8);

  container.innerHTML = `
    <section class="portal-panel" aria-label="外站整頁即時繁中翻譯傳送門">
      <div class="portal-head">
        <strong>🌐 一線活攻略站・整頁即時繁中傳送門</strong>
        <span class="card-sub">免爬蟲、免維護，點擊即以 Google 整頁繁中翻譯瀏覽最新日／英原站</span>
      </div>
      <div class="portal-grid">
        ${LIVE_WIKI_PORTALS.map((p) => `
          <a class="portal-link" href="${escapeHtml(buildTranslatePortalUrl(p.url, p.lang))}" target="_blank" rel="noopener noreferrer">
            <span class="portal-icon" aria-hidden="true">${p.icon}</span>
            <span class="portal-info">
              <span class="portal-title">${escapeHtml(p.title)} ↗</span>
              <span class="portal-sub">${escapeHtml(p.sub)}</span>
            </span>
          </a>
        `).join('')}
      </div>
    </section>

    ${latestNotice ? `
      <details class="portal-panel notice-panel" open>
        <summary class="notice-summary">
          <div class="notice-summary-main">
            <span class="badge badge-tier-0">${escapeHtml(latestNotice.badge || '最新情報')}</span>
            <strong>${escapeHtml(latestNotice.title || '')}</strong>
          </div>
          <span class="notice-toggle-hint">收合／展開</span>
        </summary>
        <div class="notice-body">
          ${latestNotice.updatedAt ? `<div class="card-sub" style="margin-bottom:8px;">🕒 ${escapeHtml(latestNotice.updatedAt)}</div>` : ''}
          <div class="notice-items">
            ${(latestNotice.highlights || []).map((h) => `
              <div class="notice-item">
                <div class="skill-row-title">${escapeHtml(h.label)}</div>
                <div class="skill-row-desc">${escapeHtml(h.detail)}</div>
              </div>
            `).join('')}
          </div>
          ${latestNotice.note ? `<p class="card-sub" style="margin:8px 0 0;">⚠️ ${escapeHtml(latestNotice.note)}</p>` : ''}
          ${(latestNotice.links || []).length ? `
            <div class="notice-links">
              ${latestNotice.links.map((lk) => `
                <a class="btn btn-outline btn-sm" href="${escapeHtml(lk.url)}" target="_blank" rel="noopener noreferrer">
                  ${escapeHtml(lk.label)}
                </a>
              `).join('')}
            </div>
          ` : ''}
        </div>
      </details>
    ` : ''}

    <div class="guide-tabs" id="g-tabs">
      <button type="button" class="chip ${ui.subTab === 'reroll' ? 'is-active' : ''}" data-sub="reroll">🌟 首抽推薦榜 (Reroll)</button>
      <button type="button" class="chip ${ui.subTab === 'starter' ? 'is-active' : ''}" data-sub="starter">📘 新手開局與刷關攻略</button>
      <button type="button" class="chip ${ui.subTab === 'baha' ? 'is-active' : ''}" data-sub="baha">💬 巴哈姆特精華精選 (${(guides.bahaPosts || []).length})</button>
      <button type="button" class="chip ${ui.subTab === 'jpnews' ? 'is-active' : ''}" data-sub="jpnews">📰 日版／Altema 速報 (${(guides.jpPosts || []).length})</button>
    </div>
    <div id="g-body"></div>
  `;

  const bodyEl = container.querySelector('#g-body');
  const tabsEl = container.querySelector('#g-tabs');

  function paint() {
    if (ui.subTab === 'reroll') {
      bodyEl.innerHTML = `
        <div class="ux-hint-bar">
          <span>💡 直接點擊下方推薦角色或 SSR 聖物列，即可立刻開啟該角色配裝／星盤與聖物詳情。</span>
        </div>
        <div class="panel" style="margin-bottom:14px;">
          <h2 class="panel-title">首抽推薦角色（常駐／降臨祭 PvE ≥ 9.3）</h2>
          <p class="card-sub" style="margin:0 0 10px;">
            依最新強度榜自動篩選目前開局最值得鎖定的常駐與英雄降臨祭（DoH）頂級角色（點擊列可看配裝）。
          </p>
          <div class="table-wrap has-mobile-cards">
            <table class="data-table mobile-cards">
              <thead>
                <tr><th>角色</th><th>PvE</th><th>屬性／定位</th><th>卡池</th><th>開局簡評</th></tr>
              </thead>
              <tbody>
                ${topRerollUnits.map((u) => `
                  <tr class="is-clickable-row" data-unit-id="${escapeHtml(u.id)}" style="cursor:pointer;">
                    <td data-label="角色" data-full="true">
                      <div style="display:flex;align-items:center;gap:8px;justify-content:space-between;width:100%;">
                        <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                          <div class="avatar-sm" style="flex-shrink:0;">${renderAvatar(u.icon, u.name, u.name)}</div>
                          <strong style="overflow-wrap:anywhere;">${escapeHtml(formatDisplayName(u))}</strong>
                        </div>
                        <span style="color:var(--primary);font-size:12px;font-weight:700;flex-shrink:0;">配裝 →</span>
                      </div>
                    </td>
                    <td data-label="PvE 評分"><strong>${escapeHtml(formatScore(u.scores?.pve))}</strong></td>
                    <td data-label="屬性／定位">
                      <span>
                        <span class="badge ${attrBadgeClass(u.attr)}">${escapeHtml(u.attrZh)}</span>
                        ${(u.rolesZh || []).slice(0, 2).map((r) => `<span class="badge">${escapeHtml(r)}</span>`).join(' ')}
                      </span>
                    </td>
                    <td data-label="卡池分類">${escapeHtml(u.availabilityZh)}</td>
                    <td data-label="開局簡評" data-full="true">${escapeHtml((u.summaryZh || '').slice(0, 95))}${(u.summaryZh || '').length > 95 ? '…' : ''}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>

        <div class="panel" style="margin-bottom:14px;">
          <h2 class="panel-title">開局必拿常駐 SSR 聖物（無限首抽／自選目標）</h2>
          <div class="table-wrap has-mobile-cards">
            <table class="data-table mobile-cards">
              <thead>
                <tr><th>聖物</th><th>技能/乙太分</th><th>核心必取原因</th></tr>
              </thead>
              <tbody>
                ${mustHaveSsrArks.map((a) => `
                  <tr class="is-clickable-row" data-ark-id="${escapeHtml(a.id)}" style="cursor:pointer;">
                    <td data-label="聖物名稱" data-full="true">
                      <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;width:100%;">
                        <strong>${escapeHtml(formatDisplayName(a))}</strong>
                        <span style="color:var(--primary);font-size:12px;font-weight:700;flex-shrink:0;">詳情 →</span>
                      </div>
                    </td>
                    <td data-label="技能／乙太分">技能 ${escapeHtml(formatScore(a.scores?.learnables))} / 乙太 ${escapeHtml(formatScore(a.scores?.aer))}</td>
                    <td data-label="核心必取原因" data-full="true">${escapeHtml((a.summaryZh || '').slice(0, 120))}${(a.summaryZh || '').length > 120 ? '…' : ''}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>

        ${reroll.length ? `
          <div class="panel">
            <h2 class="panel-title">快速重刷步驟與序號指引（試算表同步）</h2>
            <div class="skill-list" style="max-height:none;">
              ${reroll.map((r) => `
                <div class="skill-row">
                  <div class="skill-row-main">
                    <div class="skill-row-title">${escapeHtml(r.title)}</div>
                    ${r.body ? `<div class="skill-row-desc">${escapeHtml(r.body)}</div>` : ''}
                  </div>
                </div>
              `).join('')}
            </div>
          </div>
        ` : ''}
      `;
      return;
    }

    if (ui.subTab === 'starter') {
      const checklist = curated.starterChecklist || [];
      const spots = curated.farmingSpots || [];
      bodyEl.innerHTML = `
        <div class="panel" style="margin-bottom:14px;">
          <h2 class="panel-title">新手入門與育成核心觀念</h2>
          <div class="skill-list" style="max-height:none;">
            ${checklist.map((c) => `
              <div class="skill-row">
                <div class="skill-row-main">
                  <div class="skill-row-title">${escapeHtml(c.title)}</div>
                  <div class="skill-row-desc">${escapeHtml(c.summary)}</div>
                </div>
                <div class="tag-row" style="flex-shrink:0;">
                  ${(c.tags || []).map((t) => `<span class="badge">${escapeHtml(t)}</span>`).join('')}
                </div>
              </div>
            `).join('')}
          </div>
        </div>

        <div class="panel">
          <h2 class="panel-title">常駐農素材／刷乙太 (AER) 推薦關卡</h2>
          <div class="table-wrap has-mobile-cards">
            <table class="data-table mobile-cards">
              <thead>
                <tr><th>推薦關卡</th><th>主要目標</th><th>操作要點</th></tr>
              </thead>
              <tbody>
                ${spots.map((s) => `
                  <tr>
                    <td data-label="推薦關卡"><strong>${escapeHtml(s.stage)}</strong></td>
                    <td data-label="主要目標" data-full="true">${escapeHtml(s.target)}</td>
                    <td data-label="操作要點" data-full="true">${escapeHtml(s.tip)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
      return;
    }

    if (ui.subTab === 'jpnews') {
      const jpPosts = guides.jpPosts || [];
      const renderJpRows = () => {
        const jq = (ui.jpQuery || '').trim().toLowerCase();
        const matched = jpPosts.filter((p) => !jq || `${p.title} ${p.category || ''} ${p.summary || ''} ${p.source || ''}`.toLowerCase().includes(jq));
        return matched.map((p) => {
          const srcLabel = JP_SOURCE_LABELS[p.source] || p.source || '日版情報';
          const srcLang = p.source === 'official_en' ? 'en' : 'ja';
          return `
            <div class="baha-item jp-news-item">
              <div style="min-width:0;flex:1 1 240px;">
                <div class="skill-row-title">${escapeHtml(p.title)}</div>
                ${p.summary ? `<div class="skill-row-desc" style="margin:4px 0;">${escapeHtml(p.summary)}</div>` : ''}
                <div class="card-sub">
                  <span class="badge">${escapeHtml(srcLabel)}</span>
                  ${p.category ? `<span class="badge">${escapeHtml(p.category)}</span>` : ''}
                  ${p.date ? `<span>📅 ${escapeHtml(p.date)}</span>` : ''}
                </div>
              </div>
              <div class="jp-news-actions">
                <a class="btn btn-primary btn-sm" href="${escapeHtml(buildTranslatePortalUrl(p.url, srcLang))}" target="_blank" rel="noopener noreferrer">🌐 繁中直譯 ↗</a>
                <a class="btn btn-outline btn-sm" href="${escapeHtml(p.url)}" target="_blank" rel="noopener noreferrer">原文 ↗</a>
              </div>
            </div>
          `;
        }).join('') || '<div class="empty-box">目前尚無符合關鍵字的日版／Altema 速報文章。</div>';
      };

      bodyEl.innerHTML = `
        <section class="toolbar">
          <div class="toolbar-row baha-toolbar-row">
            <input type="search" class="input search-input" id="jp-search"
                   placeholder="篩選日版與 Altema 更新關鍵字（如：開眼、スキル、ガチャ、コラボ）…"
                   value="${escapeHtml(ui.jpQuery || '')}" />
            <a class="btn btn-outline btn-sm" href="${escapeHtml(buildTranslatePortalUrl('https://altema.jp/lastcloudia/', 'ja'))}" target="_blank" rel="noopener noreferrer">
              開啟 Altema 繁中首頁 ↗
            </a>
          </div>
        </section>
        <div class="ux-hint-bar">
          <span>💡 自動彙整 Altema RSS 與日版官網最新異動（無須爬蟲破防），點擊「🌐 繁中直譯」即以 Google 整頁翻譯閱讀原文攻略。</span>
        </div>
        <div class="baha-list" id="jp-news-list">${renderJpRows()}</div>
      `;

      const jpListEl = bodyEl.querySelector('#jp-news-list');
      bodyEl.querySelector('#jp-search')?.addEventListener('input', (e) => {
        ui.jpQuery = e.target.value;
        if (jpListEl) jpListEl.innerHTML = renderJpRows();
      });
      return;
    }

    const posts = guides.bahaPosts || [];
    const q = (ui.bahaQuery || '').trim().toLowerCase();
    const filtered = posts.filter((p) => !q || `${p.title} ${p.tag}`.toLowerCase().includes(q));

    bodyEl.innerHTML = `
      <section class="toolbar">
        <div class="toolbar-row baha-toolbar-row">
          <input type="search" class="input search-input" id="baha-search"
                 placeholder="篩選巴哈攻略關鍵字（如：首抽、配裝、高難、聖物）…"
                 value="${escapeHtml(ui.bahaQuery || '')}" />
          <a class="btn btn-outline btn-sm" href="https://forum.gamer.com.tw/B.php?bsn=35735" target="_blank" rel="noopener noreferrer">
            前往巴哈哈啦區 ↗
          </a>
        </div>
      </section>
      <div class="ux-hint-bar">
        <span>💡 點擊任一文章將另開新視窗前往巴哈姆特《最後的克勞迪亞》哈啦區閱讀完整內文。</span>
      </div>
      <div class="baha-list">
        ${filtered.map((p) => `
          <a class="baha-item" href="${escapeHtml(p.url)}" target="_blank" rel="noopener noreferrer">
            <div style="min-width:0;">
              <div class="skill-row-title">${escapeHtml(p.title)}</div>
              <div class="card-sub">
                <span class="badge">${escapeHtml(p.tag)}</span>
                ${p.sticky ? '<span class="badge badge-tier-0">置頂</span>' : ''}
                <span>推 ${escapeHtml(p.gp)}</span>
                ${p.updatedAt ? `<span>· ${escapeHtml(p.updatedAt)}</span>` : ''}
              </div>
            </div>
            <span style="flex-shrink:0;color:var(--primary);font-weight:700;">閱讀 ↗</span>
          </a>
        `).join('') || '<div class="empty-box">目前無符合關鍵字的攻略文章。</div>'}
      </div>
    `;

    bodyEl.querySelector('#baha-search')?.addEventListener('input', (e) => {
      ui.bahaQuery = e.target.value;
      paint();
    });
  }

  bodyEl.addEventListener('click', (e) => {
    const unitRow = e.target.closest('[data-unit-id]');
    if (unitRow) {
      showUnitWikiModal(db, unitRow.dataset.unitId);
      return;
    }
    const arkRow = e.target.closest('[data-ark-id]');
    if (arkRow) {
      showArkDetail(db, arkRow.dataset.arkId);
    }
  });

  tabsEl.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-sub]');
    if (!btn) return;
    ui.subTab = btn.dataset.sub;
    tabsEl.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.sub === ui.subTab));
    paint();
  });

  paint();
}
