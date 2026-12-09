import {
  escapeHtml,
  formatDisplayName,
  formatSkillTitle,
  renderAvatar,
  attrBadgeClass,
  tierBadgeClass,
  formatScore,
  openModal,
  buildTranslatePortalUrl
} from '../utils.js';

const SORT_MODES = [
  { key: 'pve', label: 'PvE 綜合最強榜' },
  { key: 'arena', label: '競技場 (Arena) 榜' },
  { key: 'gvgAtk', label: '公會戰進攻榜' },
  { key: 'gvgDef', label: '公會戰防守榜' },
  { key: 'release', label: '最新實裝一覽' }
];

const ATTR_OPTIONS = [
  { key: 'all', label: '全屬性' },
  { key: 'fire', label: '火' },
  { key: 'ice', label: '冰' },
  { key: 'earth', label: '樹' },
  { key: 'thunder', label: '雷' },
  { key: 'light', label: '光' },
  { key: 'dark', label: '闇' },
  { key: 'neutral', label: '無' }
];

const ROLE_FILTERS = ['all', '物理輸出', '法師輸出', '輔助', '補師', '坦克', '破防手'];
const PAGE_SIZE = 60;

function getTierGroup(score) {
  if (score === null || score === undefined || Number(score) <= 0) {
    return { key: 'B', cls: 'is-b', title: 'B 級 / 新角待評定與特化角色' };
  }
  const s = Number(score);
  if (s >= 9.7) return { key: 'SS', cls: 'is-ss', title: 'SS 級｜環境人權幻神（9.7～10.0 分）' };
  if (s >= 9.2) return { key: 'S', cls: 'is-s', title: 'S 級｜一線主力強權（9.2～9.6 分）' };
  if (s >= 8.5) return { key: 'A', cls: 'is-a', title: 'A 級｜高實用與過渡主力（8.5～9.1 分）' };
  return { key: 'B', cls: 'is-b', title: 'B 級以下｜前期過渡或特定對策（< 8.5 分）' };
}

export function showUnitWikiModal(db, unitId) {
  const u = db.unitMap.get(unitId);
  if (!u) return;
  const sc = u.scores || {};
  const res = u.attrResists || {};
  const guide = u.buildGuide || {};
  const boardSkills = (u.boardSkillIds || []).map((sid) => db.skillMap.get(sid)).filter(Boolean);

  function resCell(label, val) {
    const n = Number(val ?? 0);
    const cls = n < 0 ? 'res-weak' : n >= 15 ? 'res-strong' : '';
    return `<div class="stat-cell"><div class="stat-label">${label}</div><div class="stat-val ${cls}">${n > 0 ? `+${n}` : n}</div></div>`;
  }

  const html = `
    <div class="item-card-top" style="margin-bottom:10px;">
      ${renderAvatar(u.icon, u.characterName || u.name, u.name)}
      <div class="card-title-group">
        <h3 class="card-title">${escapeHtml(formatDisplayName(u))}</h3>
        <p class="card-sub">${escapeHtml(u.typeZh)} · ${escapeHtml(u.availabilityZh || u.releaseTypeZh)}${u.releaseDate ? ` · ${escapeHtml(u.releaseDate)}` : ''}</p>
        <div class="tag-row" style="margin-top:4px;">
          <span class="badge ${tierBadgeClass(u.tierLabel)}">${escapeHtml(u.tierLabel)}</span>
          <span class="badge ${attrBadgeClass(u.attr)}">${escapeHtml(u.attrZh)}屬</span>
          ${(u.rolesZh || []).map((r) => `<span class="badge">${escapeHtml(r)}</span>`).join('')}
        </div>
      </div>
    </div>

    <div class="score-strip" style="margin-bottom:12px;">
      <div class="score-box ${(sc.pve ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">PvE 評分</div><div class="score-box-val">${escapeHtml(formatScore(sc.pve))}</div></div>
      <div class="score-box ${(sc.arena ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">競技場</div><div class="score-box-val">${escapeHtml(formatScore(sc.arena))}</div></div>
      <div class="score-box ${(sc.gvgAtk ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">GVG 進攻</div><div class="score-box-val">${escapeHtml(formatScore(sc.gvgAtk))}</div></div>
      <div class="score-box ${(sc.gvgDef ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">GVG 防守</div><div class="score-box-val">${escapeHtml(formatScore(sc.gvgDef))}</div></div>
    </div>

    ${u.summaryZh ? `
      <h4 class="wiki-h4">實戰評價與優勢分析</h4>
      <div class="rec-box">${escapeHtml(u.summaryZh)}</div>
    ` : ''}

    <h4 class="wiki-h4">推薦配裝與裝備方向（抄作業區）</h4>
    <div class="rec-box">
      ${(guide.equipTips || []).map((tip) => `<div style="margin-bottom:4px;">• ${escapeHtml(tip)}</div>`).join('')}
      ${(guide.recommendedArks || []).length ? `
        <div style="margin-top:8px;">
          <strong>推薦搭配聖物：</strong>
          ${guide.recommendedArks.map((rk) => `<div style="margin-top:3px;">🔹 <strong>${escapeHtml(rk.name)}</strong> — ${escapeHtml(rk.reason)}</div>`).join('')}
        </div>
      ` : ''}
      ${(guide.highlightBoardSkills || []).length ? `
        <div style="margin-top:8px;">
          <strong>星盤已內建核心技（免費不用再學）：</strong>
          <div class="tag-row" style="margin-top:4px;">
            ${guide.highlightBoardSkills.map((n) => `<span class="badge badge-owned">${escapeHtml(n)}</span>`).join('')}
          </div>
        </div>
      ` : ''}
    </div>

    ${(guide.recommendedSkills || []).length ? `
      <h4 class="wiki-h4">建議優先補齊之聖物技能</h4>
      <div class="table-wrap has-mobile-cards" style="margin-bottom:12px;">
        <table class="data-table mobile-cards">
          <thead>
            <tr><th>技能名稱</th><th>SC</th><th>推薦理由</th><th>習得聖物出處</th></tr>
          </thead>
          <tbody>
            ${guide.recommendedSkills.map((rec) => `
              <tr>
                <td data-label="技能名稱"><strong>${escapeHtml(rec.name)}</strong></td>
                <td data-label="SC 消耗">${escapeHtml(rec.sc)}</td>
                <td data-label="推薦理由" data-full="true">${escapeHtml(rec.reason)}</td>
                <td data-label="習得聖物出處" data-full="true">${escapeHtml(rec.source)}</td>
              </tr>
            `).join('')}
          </tbody>
        </table>
      </div>
    ` : ''}

    ${u.traits?.length ? `
      <h4 class="wiki-h4">角色個性（Traits）</h4>
      <div class="skill-list" style="max-height:none;margin-bottom:12px;">
        ${u.traits.map((t) => `
          <div class="skill-row">
            <div class="skill-row-main">
              <div class="skill-row-title">${escapeHtml(t.name)}</div>
              <div class="skill-row-desc">${escapeHtml(t.descZh || t.desc)}</div>
            </div>
          </div>
        `).join('')}
      </div>
    ` : ''}

    ${u.attacks?.length ? `
      <h4 class="wiki-h4">特技與超必殺技</h4>
      <div class="skill-list" style="max-height:none;margin-bottom:12px;">
        ${u.attacks.map((a) => `
          <div class="skill-row">
            <div class="skill-row-main">
              <div class="skill-row-title">
                [${escapeHtml(a.slot.toUpperCase())}] ${escapeHtml(a.name)}
                <span class="badge ${attrBadgeClass(a.attr)}">${escapeHtml(a.attrZh)}</span>
                ${a.sct ? `<span class="badge">SCT ${escapeHtml(a.sct)} · 庫存 ${escapeHtml(a.stock)}</span>` : ''}
              </div>
              <div class="skill-row-desc">${escapeHtml(a.descZh || a.desc)}</div>
            </div>
          </div>
        `).join('')}
      </div>
    ` : ''}

    <h4 class="wiki-h4">屬性弱點與耐性（負數紅字為弱點）</h4>
    <div class="res-grid">
      ${resCell('火', res.fire)}
      ${resCell('冰', res.ice)}
      ${resCell('樹', res.earth)}
      ${resCell('雷', res.thunder)}
      ${resCell('光', res.light)}
      ${resCell('闇', res.dark)}
    </div>

    ${boardSkills.length ? `
      <h4 class="wiki-h4">星盤內建技能一覽（共 ${boardSkills.length} 項）</h4>
      <div class="skill-list" style="max-height:240px;">
        ${boardSkills.map((sk) => `
          <div class="skill-row is-board">
            <div class="skill-row-main">
              <div class="skill-row-title">${escapeHtml(formatSkillTitle(sk))}</div>
              <div class="skill-row-desc">${escapeHtml(sk.descZh || sk.desc)}</div>
            </div>
          </div>
        `).join('')}
      </div>
    ` : ''}

    <div class="modal-ext-links">
      <span class="card-sub">🌐 即時外部評測與數據：</span>
      <a class="btn btn-outline btn-sm" href="${escapeHtml(buildTranslatePortalUrl('https://altema.jp/lastcloudia/', 'ja'))}" target="_blank" rel="noopener noreferrer">Altema 繁中版 ↗</a>
      <a class="btn btn-outline btn-sm" href="${escapeHtml(buildTranslatePortalUrl('https://cf163808.cloudfree.jp/', 'ja'))}" target="_blank" rel="noopener noreferrer">數據保管庫 繁中版 ↗</a>
      <a class="btn btn-outline btn-sm" href="https://www.lastcloudia-goldmine.com/" target="_blank" rel="noopener noreferrer">Goldmine 原文 ↗</a>
    </div>
  `;

  openModal(formatDisplayName(u), html);
}

export function renderUnitsView(container, ctx) {
  const { db, state } = ctx;
  const ui = state.ui.units;
  const activeFilterCount = (ui.role !== 'all' ? 1 : 0) + (ui.attr !== 'all' ? 1 : 0);

  container.innerHTML = `
    <section class="toolbar" aria-label="排行榜切換與篩選">
      <div class="mode-tabs" id="u-sort-tabs">
        ${SORT_MODES.map((m) => `
          <button type="button" class="chip ${ui.sort === m.key ? 'is-active' : ''}" data-sort="${escapeHtml(m.key)}">
            ${escapeHtml(m.label)}
          </button>
        `).join('')}
      </div>
      <div class="toolbar-row">
        <input type="search" class="input search-input" id="u-search"
               placeholder="搜尋角色名稱、定位或評語（如：凱爾、希達、輔助）…"
               value="${escapeHtml(ui.query)}" />
        <button type="button" class="btn btn-outline btn-sm filter-toggle-btn" id="u-filter-toggle"
                aria-expanded="${ui.filtersOpen ? 'true' : 'false'}">
          🎛️ 篩選${activeFilterCount ? ` (${activeFilterCount})` : ''}
        </button>
      </div>
      <div class="filter-drawer" id="u-filter-drawer" data-collapsed="${ui.filtersOpen ? 'false' : 'true'}">
        <div class="filter-section">
          <div class="filter-label">定位篩選（可左右滑動）</div>
          <div class="chip-group is-scroll-mobile" id="u-role-chips">
            ${ROLE_FILTERS.map((r) => `
              <button type="button" class="chip ${ui.role === r ? 'is-active' : ''}" data-role="${escapeHtml(r)}">
                ${r === 'all' ? '全部定位' : escapeHtml(r)}
              </button>
            `).join('')}
          </div>
        </div>
        <div class="filter-section">
          <div class="filter-label">屬性篩選（可左右滑動）</div>
          <div class="chip-group is-scroll-mobile" id="u-attr-chips">
            ${ATTR_OPTIONS.map((a) => `
              <button type="button" class="chip ${ui.attr === a.key ? 'is-active' : ''}" data-attr="${escapeHtml(a.key)}">
                ${escapeHtml(a.label)}
              </button>
            `).join('')}
          </div>
        </div>
      </div>
    </section>

    <div class="ux-hint-bar">
      <span>💡 點擊任一角色卡片即可查看「推薦配裝、聖物建議與免費星盤技」；上方膠囊可橫向滑動切換榜單。</span>
    </div>

    <div class="result-meta" id="u-result-meta"></div>
    <div id="u-list-wrap"></div>
    <div class="load-more-wrap" id="u-more-wrap" hidden>
      <button type="button" class="btn btn-outline" id="u-load-more">載入更多角色</button>
    </div>
  `;

  const sortTabs = container.querySelector('#u-sort-tabs');
  const searchInput = container.querySelector('#u-search');
  const filterToggle = container.querySelector('#u-filter-toggle');
  const filterDrawer = container.querySelector('#u-filter-drawer');
  const roleChips = container.querySelector('#u-role-chips');
  const attrChips = container.querySelector('#u-attr-chips');
  const metaEl = container.querySelector('#u-result-meta');
  const listWrap = container.querySelector('#u-list-wrap');
  const moreWrap = container.querySelector('#u-more-wrap');
  const moreBtn = container.querySelector('#u-load-more');

  function syncFilterButton() {
    const cnt = (ui.role !== 'all' ? 1 : 0) + (ui.attr !== 'all' ? 1 : 0);
    if (filterToggle) {
      filterToggle.textContent = `${ui.filtersOpen ? '▲ 收合篩選' : '🎛️ 篩選'}${cnt ? ` (${cnt})` : ''}`;
      filterToggle.setAttribute('aria-expanded', ui.filtersOpen ? 'true' : 'false');
    }
    if (filterDrawer) {
      filterDrawer.setAttribute('data-collapsed', ui.filtersOpen ? 'false' : 'true');
    }
  }

  function scoreValue(u, key) {
    const v = u.scores?.[key];
    return v === null || v === undefined ? -1 : Number(v);
  }

  function getFilteredAndSorted() {
    const q = ui.query.trim().toLowerCase();
    const list = db.units.filter((u) => {
      if (ui.attr !== 'all' && u.attr !== ui.attr) return false;
      if (ui.role !== 'all') {
        const allRoles = [...(u.rolesZh || []), ...(u.arenaRolesZh || []), ...(u.gvgRolesZh || [])].join(' ');
        if (!allRoles.includes(ui.role)) return false;
      }
      if (!q) return true;
      const hay = [
        u.name,
        u.nameZh,
        u.characterName,
        u.sheetName,
        u.summaryZh,
        ...(u.rolesZh || [])
      ].join(' ').toLowerCase();
      return hay.includes(q);
    });

    list.sort((a, b) => {
      if (ui.sort === 'release') {
        return (b.releaseDate || '').localeCompare(a.releaseDate || '');
      }
      const diff = scoreValue(b, ui.sort) - scoreValue(a, ui.sort);
      if (diff !== 0) return diff;
      return scoreValue(b, 'pve') - scoreValue(a, 'pve');
    });
    return list;
  }

  function renderCard(u) {
    const sc = u.scores || {};
    const roles = (u.rolesZh || []).slice(0, 3);
    const activeScore = ui.sort === 'release' ? sc.pve : sc[ui.sort];
    return `
      <article class="item-card" data-action="detail" data-id="${escapeHtml(u.id)}" style="cursor:pointer;">
        <div class="item-card-top">
          ${renderAvatar(u.icon, u.characterName || u.name, u.name)}
          <div class="card-title-group">
            <h3 class="card-title">${escapeHtml(formatDisplayName(u))}</h3>
            <p class="card-sub">${escapeHtml(u.availabilityZh || u.releaseTypeZh || '未知卡池')}${u.releaseDate ? ` · ${escapeHtml(u.releaseDate)}` : ''}</p>
          </div>
          <span class="badge ${tierBadgeClass(u.tierLabel)}" style="font-size:13px;padding:4px 8px;flex-shrink:0;">
            ${activeScore !== null && activeScore !== undefined && Number(activeScore) > 0 ? `${escapeHtml(activeScore)} 分` : escapeHtml(u.tierLabel)}
          </span>
        </div>

        <div class="tag-row">
          <span class="badge ${attrBadgeClass(u.attr)}">${escapeHtml(u.attrZh)}屬</span>
          ${roles.map((r) => `<span class="badge">${escapeHtml(r)}</span>`).join('')}
        </div>

        <div class="score-strip">
          <div class="score-box ${(sc.pve ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">PvE</div><div class="score-box-val">${escapeHtml(formatScore(sc.pve))}</div></div>
          <div class="score-box ${(sc.arena ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">競技</div><div class="score-box-val">${escapeHtml(formatScore(sc.arena))}</div></div>
          <div class="score-box ${(sc.gvgAtk ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">GVG攻</div><div class="score-box-val">${escapeHtml(formatScore(sc.gvgAtk))}</div></div>
          <div class="score-box ${(sc.gvgDef ?? 0) >= 9.2 ? 'is-high' : ''}"><div class="score-box-lbl">GVG防</div><div class="score-box-val">${escapeHtml(formatScore(sc.gvgDef))}</div></div>
        </div>

        <p class="card-desc">${escapeHtml(u.summaryZh || (u.traits?.[0]?.descZh) || '點擊查看詳細配裝攻略與技能推薦。')}</p>

        <div class="card-actions" style="justify-content:flex-end;">
          <span style="color:var(--primary);font-weight:700;font-size:13px;">查看配裝與攻略 →</span>
        </div>
      </article>
    `;
  }

  function paint() {
    const filtered = getFilteredAndSorted();
    const visible = filtered.slice(0, ui.limit);
    const activeLabel = SORT_MODES.find((m) => m.key === ui.sort)?.label || 'PvE 綜合最強榜';
    const hasFilter = Boolean(ui.query.trim() || ui.role !== 'all' || ui.attr !== 'all');

    metaEl.innerHTML = `
      <span><strong>${escapeHtml(activeLabel)}</strong>：共 <strong>${filtered.length}</strong> 名角色</span>
      ${hasFilter
        ? '<button type="button" class="btn btn-outline btn-sm" id="u-reset-btn">✕ 清除篩選</button>'
        : '<span class="card-sub">顯示 SS / S / A / B 分級</span>'}
    `;
    metaEl.querySelector('#u-reset-btn')?.addEventListener('click', () => {
      ui.query = '';
      ui.role = 'all';
      ui.attr = 'all';
      ui.limit = PAGE_SIZE;
      searchInput.value = '';
      roleChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.role === 'all'));
      attrChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.attr === 'all'));
      syncFilterButton();
      paint();
    });

    if (filtered.length === 0) {
      listWrap.innerHTML = `<div class="empty-box">查無符合條件的角色，請調整搜尋或點擊「清除篩選」。</div>`;
      moreWrap.hidden = true;
      return;
    }

    if (ui.sort === 'release') {
      listWrap.innerHTML = `<div class="card-grid">${visible.map(renderCard).join('')}</div>`;
    } else {
      // Wiki 分段展示（SS / S / A / B）
      const groups = [];
      const byKey = new Map();
      for (const u of visible) {
        const g = getTierGroup(u.scores?.[ui.sort]);
        if (!byKey.has(g.key)) {
          const bucket = { ...g, items: [] };
          byKey.set(g.key, bucket);
          groups.push(bucket);
        }
        byKey.get(g.key).items.push(u);
      }

      listWrap.innerHTML = groups.map((g) => `
        <section class="tier-section">
          <div class="tier-header ${g.cls}">
            <span>${escapeHtml(g.title)}</span>
            <span>${g.items.length} 名</span>
          </div>
          <div class="card-grid">${g.items.map(renderCard).join('')}</div>
        </section>
      `).join('');
    }

    moreWrap.hidden = visible.length >= filtered.length;
    if (!moreWrap.hidden) {
      moreBtn.textContent = `展開更多角色（尚餘 ${filtered.length - visible.length} 名）`;
    }
  }

  filterToggle?.addEventListener('click', () => {
    ui.filtersOpen = !ui.filtersOpen;
    syncFilterButton();
  });
  sortTabs.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-sort]');
    if (!btn) return;
    ui.sort = btn.dataset.sort;
    sortTabs.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.sort === ui.sort));
    ui.limit = PAGE_SIZE;
    paint();
  });
  searchInput.addEventListener('input', (e) => {
    ui.query = e.target.value;
    ui.limit = PAGE_SIZE;
    paint();
  });
  roleChips.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-role]');
    if (!btn) return;
    ui.role = btn.dataset.role;
    roleChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.role === ui.role));
    ui.limit = PAGE_SIZE;
    syncFilterButton();
    paint();
  });
  attrChips.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-attr]');
    if (!btn) return;
    ui.attr = btn.dataset.attr;
    attrChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.attr === ui.attr));
    ui.limit = PAGE_SIZE;
    syncFilterButton();
    paint();
  });
  moreBtn.addEventListener('click', () => {
    ui.limit += PAGE_SIZE;
    paint();
  });
  listWrap.addEventListener('click', (e) => {
    const card = e.target.closest('[data-action="detail"]');
    if (card) showUnitWikiModal(db, card.dataset.id);
  });

  syncFilterButton();
  paint();
}
