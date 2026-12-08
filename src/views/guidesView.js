import { escapeHtml } from '../utils.js';

export function renderGuidesView(container, ctx) {
  const { db, state } = ctx;
  const ui = state.ui.guides;
  const guides = db.guides || {};
  const curated = guides.curated || {};
  const reroll = guides.rerollGuide || [];

  container.innerHTML = `
    <div class="guide-tabs" id="g-tabs">
      <button type="button" class="chip ${ui.subTab === 'reroll' ? 'is-active' : ''}" data-sub="reroll">最新首抽＆開局攻略</button>
      <button type="button" class="chip ${ui.subTab === 'baha' ? 'is-active' : ''}" data-sub="baha">巴哈姆特攻略精選 (${(guides.bahaPosts || []).length})</button>
      <button type="button" class="chip ${ui.subTab === 'materials' ? 'is-active' : ''}" data-sub="materials">素材與養成掉落 (${db.materials.length})</button>
    </div>
    <div id="g-body"></div>
  `;

  const bodyEl = container.querySelector('#g-body');
  const tabsEl = container.querySelector('#g-tabs');

  function paint() {
    if (ui.subTab === 'reroll') {
      const checklist = curated.starterChecklist || [];
      const spots = curated.farmingSpots || [];
      bodyEl.innerHTML = `
        ${reroll.length ? `
          <div class="panel" style="margin-bottom:14px;">
            <h2 class="panel-title">試算表同步：最新首抽與開局指引（繁中化）</h2>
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

        <div class="panel" style="margin-bottom:14px;">
          <h2 class="panel-title">系統觀念與新手必知懶人包</h2>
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
          <h2 class="panel-title">常駐農素材／刷乙太 (AER) 指南</h2>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr><th>推薦關卡類型</th><th>主要目標</th><th>操作要點</th></tr>
              </thead>
              <tbody>
                ${spots.map((s) => `
                  <tr>
                    <td><strong>${escapeHtml(s.stage)}</strong></td>
                    <td>${escapeHtml(s.target)}</td>
                    <td>${escapeHtml(s.tip)}</td>
                  </tr>
                `).join('')}
              </tbody>
            </table>
          </div>
        </div>
      `;
      return;
    }

    if (ui.subTab === 'baha') {
      const posts = guides.bahaPosts || [];
      const q = (ui.bahaQuery || '').trim().toLowerCase();
      const filtered = posts.filter((p) => !q || `${p.title} ${p.tag}`.toLowerCase().includes(q));

      bodyEl.innerHTML = `
        <section class="toolbar">
          <div class="toolbar-row">
            <input type="search" class="input search-input" id="baha-search"
                   placeholder="篩選巴哈文章關鍵字（如：首抽、配裝、高難、聖物）…"
                   value="${escapeHtml(ui.bahaQuery || '')}" />
            <a class="btn btn-outline btn-sm" href="https://forum.gamer.com.tw/B.php?bsn=35735" target="_blank" rel="noopener noreferrer">
              前往巴哈哈啦區 ↗
            </a>
          </div>
        </section>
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
      return;
    }

    const q = (ui.matQuery || '').trim().toLowerCase();
    const matFiltered = db.materials.filter((m) => !q || `${m.name} ${m.type} ${m.desc} ${m.location}`.toLowerCase().includes(q));
    const visible = matFiltered.slice(0, 60);

    bodyEl.innerHTML = `
      <section class="toolbar">
        <div class="toolbar-row">
          <input type="search" class="input search-input" id="mat-search"
                 placeholder="搜尋素材名稱、結晶類型或取得用途…"
                 value="${escapeHtml(ui.matQuery || '')}" />
        </div>
      </section>
      <div class="result-meta">
        <span>共 <strong>${matFiltered.length}</strong> 項素材（顯示前 ${visible.length} 項）</span>
      </div>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>素材名稱</th><th>類型</th><th>稀有度</th><th>用途與取得提示</th></tr>
          </thead>
          <tbody>
            ${visible.map((m) => `
              <tr>
                <td><strong>${escapeHtml(m.name)}</strong></td>
                <td><span class="badge">${escapeHtml(m.type)}</span></td>
                <td>${escapeHtml(m.rarity)}</td>
                <td>
                  <div>${escapeHtml(m.desc || '—')}</div>
                  ${m.location ? `<div class="card-sub">出處：${escapeHtml(m.location)}</div>` : ''}
                </td>
              </tr>
            `).join('') || '<tr><td colspan="4">查無符合條件的素材</td></tr>'}
          </tbody>
        </table>
      </div>
    `;

    bodyEl.querySelector('#mat-search')?.addEventListener('input', (e) => {
      ui.matQuery = e.target.value;
      paint();
    });
  }

  tabsEl.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-sub]');
    if (!btn) return;
    ui.subTab = btn.dataset.sub;
    tabsEl.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.sub === ui.subTab));
    paint();
  });

  paint();
}
