import {
  escapeHtml,
  formatDisplayName,
  formatSkillTitle,
  renderAvatar,
  attrBadgeClass,
  tierBadgeClass,
  formatScore,
  openModal,
  closeModal,
  showToast
} from '../utils.js';

const ATTR_OPTIONS = [
  { key: 'all', label: '全部屬性' },
  { key: 'fire', label: '火' },
  { key: 'ice', label: '冰' },
  { key: 'earth', label: '樹' },
  { key: 'thunder', label: '雷' },
  { key: 'light', label: '光' },
  { key: 'dark', label: '闇' },
  { key: 'neutral', label: '無' }
];

const ROLE_FILTERS = ['all', '物理輸出', '法師輸出', '輔助', '補師', '坦克', '破防手'];
const PAGE_SIZE = 36;

export function renderUnitsView(container, ctx) {
  const { db, state, actions } = ctx;
  const ui = state.ui.units;
  const starredSet = new Set(state.user.starredUnits || []);

  container.innerHTML = `
    <section class="toolbar" aria-label="角色強度榜篩選條件">
      <div class="toolbar-row">
        <input type="search" class="input search-input" id="u-search"
               placeholder="搜尋角色中／英名稱、評語或推薦技能…"
               value="${escapeHtml(ui.query)}" />
        <select class="select" id="u-sort" aria-label="排序依據">
          <option value="pve" ${ui.sort === 'pve' ? 'selected' : ''}>依 PvE 強度排序</option>
          <option value="arena" ${ui.sort === 'arena' ? 'selected' : ''}>依競技場 (Arena) 排序</option>
          <option value="gvgAtk" ${ui.sort === 'gvgAtk' ? 'selected' : ''}>依公會戰進攻排序</option>
          <option value="gvgDef" ${ui.sort === 'gvgDef' ? 'selected' : ''}>依公會戰防守排序</option>
          <option value="release" ${ui.sort === 'release' ? 'selected' : ''}>依實裝日期由新到舊</option>
        </select>
        <button type="button" class="chip ${ui.onlyStarred ? 'is-active' : ''}" id="u-star-toggle">
          ⭐ 只看星標 (${starredSet.size})
        </button>
      </div>
      <div class="chip-group" id="u-role-chips">
        ${ROLE_FILTERS.map((r) => `
          <button type="button" class="chip ${ui.role === r ? 'is-active' : ''}" data-role="${escapeHtml(r)}">
            ${r === 'all' ? '全部定位' : escapeHtml(r)}
          </button>
        `).join('')}
      </div>
      <div class="chip-group" id="u-attr-chips">
        ${ATTR_OPTIONS.map((a) => `
          <button type="button" class="chip ${ui.attr === a.key ? 'is-active' : ''}" data-attr="${escapeHtml(a.key)}">
            ${escapeHtml(a.label)}
          </button>
        `).join('')}
      </div>
    </section>

    <div class="result-meta" id="u-result-meta"></div>
    <div class="card-grid" id="u-grid"></div>
    <div class="load-more-wrap" id="u-more-wrap" hidden>
      <button type="button" class="btn btn-outline" id="u-load-more">載入更多角色</button>
    </div>
  `;

  const searchInput = container.querySelector('#u-search');
  const sortSelect = container.querySelector('#u-sort');
  const starToggle = container.querySelector('#u-star-toggle');
  const roleChips = container.querySelector('#u-role-chips');
  const attrChips = container.querySelector('#u-attr-chips');
  const metaEl = container.querySelector('#u-result-meta');
  const gridEl = container.querySelector('#u-grid');
  const moreWrap = container.querySelector('#u-more-wrap');
  const moreBtn = container.querySelector('#u-load-more');

  function scoreValue(u, key) {
    const v = u.scores?.[key];
    return v === null || v === undefined ? -1 : Number(v);
  }

  function getFilteredAndSorted() {
    const q = ui.query.trim().toLowerCase();
    const list = db.units.filter((u) => {
      if (ui.onlyStarred && !starredSet.has(u.id)) return false;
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
        u.summaryEn,
        ...(u.rolesZh || []),
        ...(u.equippablesZh || [])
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

  function paint() {
    const filtered = getFilteredAndSorted();
    const visible = filtered.slice(0, ui.limit);

    metaEl.innerHTML = `
      <span>共 <strong>${filtered.length}</strong> 名角色（依 ${escapeHtml(sortSelect.options[sortSelect.selectedIndex]?.text || 'PvE')} 排列）</span>
      <span>評分同步自全球 Tier 試算表 · 點卡片看推薦配裝</span>
    `;

    if (filtered.length === 0) {
      gridEl.innerHTML = `<div class="empty-box" style="grid-column:1/-1;">查無符合條件的角色，請調整搜尋或篩選條件。</div>`;
      moreWrap.hidden = true;
      return;
    }

    gridEl.innerHTML = visible.map((u) => {
      const isStarred = starredSet.has(u.id);
      const sc = u.scores || {};
      const roles = (u.rolesZh || []).slice(0, 3);
      return `
        <article class="item-card">
          <div class="item-card-top">
            ${renderAvatar(u.icon, u.characterName || u.name, u.name)}
            <div class="card-title-group">
              <h3 class="card-title">${escapeHtml(formatDisplayName(u))}</h3>
              <p class="card-sub">${escapeHtml(u.availabilityZh || u.releaseTypeZh || '未知卡池')}${u.releaseDate ? ` · ${escapeHtml(u.releaseDate)}` : ''}</p>
            </div>
            <button type="button" class="btn-star ${isStarred ? 'is-starred' : ''}" data-action="star" data-id="${escapeHtml(u.id)}" title="切換關注星標">
              ${isStarred ? '★' : '☆'}
            </button>
          </div>

          <div class="tag-row">
            <span class="badge ${tierBadgeClass(u.tierLabel)}">${escapeHtml(u.tierLabel || '待評定')}</span>
            <span class="badge ${attrBadgeClass(u.attr)}">${escapeHtml(u.attrZh)}屬</span>
            ${roles.map((r) => `<span class="badge">${escapeHtml(r)}</span>`).join('')}
          </div>

          <div class="score-strip">
            <div class="score-box ${(sc.pve ?? 0) >= 9.2 ? 'is-high' : ''}">
              <div class="score-box-lbl">PvE</div>
              <div class="score-box-val">${escapeHtml(formatScore(sc.pve))}</div>
            </div>
            <div class="score-box ${(sc.arena ?? 0) >= 9.2 ? 'is-high' : ''}">
              <div class="score-box-lbl">競技</div>
              <div class="score-box-val">${escapeHtml(formatScore(sc.arena))}</div>
            </div>
            <div class="score-box ${(sc.gvgAtk ?? 0) >= 9.2 ? 'is-high' : ''}">
              <div class="score-box-lbl">GVG攻</div>
              <div class="score-box-val">${escapeHtml(formatScore(sc.gvgAtk))}</div>
            </div>
            <div class="score-box ${(sc.gvgDef ?? 0) >= 9.2 ? 'is-high' : ''}">
              <div class="score-box-lbl">GVG防</div>
              <div class="score-box-val">${escapeHtml(formatScore(sc.gvgDef))}</div>
            </div>
          </div>

          <p class="card-desc">
            ${escapeHtml(u.summaryZh || (u.traits?.[0]?.descZh) || '尚無實戰總評，點擊「配裝與攻略」查看推薦技能與星盤分析。')}
          </p>

          <div class="card-actions">
            <button type="button" class="btn btn-sm btn-outline" data-action="build" data-id="${escapeHtml(u.id)}">SC 試算</button>
            <button type="button" class="btn btn-sm btn-primary" data-action="detail" data-id="${escapeHtml(u.id)}">配裝與詳細攻略</button>
          </div>
        </article>
      `;
    }).join('');

    moreWrap.hidden = visible.length >= filtered.length;
    if (!moreWrap.hidden) {
      moreBtn.textContent = `載入更多角色（尚餘 ${filtered.length - visible.length} 名）`;
    }
  }

  function showUnitDetail(unitId) {
    const u = db.unitMap.get(unitId);
    if (!u) return;
    const sc = u.scores || {};
    const s = u.stats || {};
    const res = u.attrResists || {};
    const guide = u.buildGuide || {};
    const boardSkills = (u.boardSkillIds || []).map((sid) => db.skillMap.get(sid)).filter(Boolean);

    const html = `
      <div class="item-card-top" style="margin-bottom:10px;">
        ${renderAvatar(u.icon, u.characterName || u.name, u.name)}
        <div class="card-title-group">
          <h3 class="card-title">${escapeHtml(formatDisplayName(u))}</h3>
          <p class="card-sub">${escapeHtml(u.typeZh)} · ${escapeHtml(u.availabilityZh || u.releaseTypeZh)} · 基礎 SC ${escapeHtml(u.baseSC)}</p>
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
        <div class="rec-box">
          <strong>實戰總評（Tier List）：</strong>
          <div style="margin-top:4px;">${escapeHtml(u.summaryZh)}</div>
        </div>
      ` : ''}

      <h4>推薦實戰配裝思路（直抄作業）</h4>
      <div class="rec-box">
        ${(guide.equipTips || []).map((tip) => `<div style="margin-bottom:4px;">• ${escapeHtml(tip)}</div>`).join('')}
        ${(guide.highlightBoardSkills || []).length ? `
          <div style="margin-top:6px;">
            <strong>星盤已內建核心技（免費 0 SC）：</strong>
            ${guide.highlightBoardSkills.map((n) => `<span class="badge badge-owned" style="margin:2px;">${escapeHtml(n)}</span>`).join('')}
          </div>
        ` : ''}
      </div>

      ${(guide.recommendedSkills || []).length ? `
        <h4>建議優先補齊之聖物技能（已自動排除星盤重複）</h4>
        <div class="skill-list" style="max-height:240px;margin-bottom:12px;">
          ${guide.recommendedSkills.map((rec) => `
            <div class="skill-row">
              <div class="skill-row-main">
                <div class="skill-row-title">${escapeHtml(rec.name)} <span class="badge">${escapeHtml(rec.sc)} SC</span></div>
                <div class="skill-row-desc">${escapeHtml(rec.reason)}</div>
                <div class="card-sub">習得聖物：<strong>${escapeHtml(rec.source)}</strong></div>
              </div>
            </div>
          `).join('')}
        </div>
      ` : ''}

      <div style="margin-bottom:14px;">
        <button type="button" class="btn btn-primary btn-sm" id="modal-send-builder">一鍵帶入 SC 配裝試算器 →</button>
      </div>

      ${u.traits?.length ? `
        <h4>角色個性（Traits）</h4>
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
        <h4>特技與超必殺技</h4>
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

      <h4>滿級基礎＋星盤六維與元素抗性</h4>
      <div class="stat-grid">
        <div class="stat-cell"><div class="stat-label">HP</div><div class="stat-val">${escapeHtml(s.hp ?? 0)}</div></div>
        <div class="stat-cell"><div class="stat-label">MP</div><div class="stat-val">${escapeHtml(s.mp ?? 0)}</div></div>
        <div class="stat-cell"><div class="stat-label">STR</div><div class="stat-val">${escapeHtml(s.str ?? 0)}</div></div>
        <div class="stat-cell"><div class="stat-label">DEF</div><div class="stat-val">${escapeHtml(s.def ?? 0)}</div></div>
        <div class="stat-cell"><div class="stat-label">INT</div><div class="stat-val">${escapeHtml(s.int ?? 0)}</div></div>
        <div class="stat-cell"><div class="stat-label">MND</div><div class="stat-val">${escapeHtml(s.mnd ?? 0)}</div></div>
      </div>
      <div class="tag-row" style="margin-bottom:12px;">
        <span class="badge badge-fire">火 ${escapeHtml(res.fire ?? 0)}</span>
        <span class="badge badge-ice">冰 ${escapeHtml(res.ice ?? 0)}</span>
        <span class="badge badge-earth">樹 ${escapeHtml(res.earth ?? 0)}</span>
        <span class="badge badge-thunder">雷 ${escapeHtml(res.thunder ?? 0)}</span>
        <span class="badge badge-light">光 ${escapeHtml(res.light ?? 0)}</span>
        <span class="badge badge-dark">闇 ${escapeHtml(res.dark ?? 0)}</span>
      </div>

      <h4>星盤完整技能（共 ${boardSkills.length} 項，配裝不扣 SC）</h4>
      <div class="skill-list" style="max-height:240px;">
        ${boardSkills.map((sk) => `
          <div class="skill-row is-board">
            <div class="skill-row-main">
              <div class="skill-row-title">${escapeHtml(formatSkillTitle(sk))}</div>
              <div class="skill-row-desc">${escapeHtml(sk.descZh || sk.desc)}</div>
            </div>
            <span class="badge">${escapeHtml(sk.sc)} SC</span>
          </div>
        `).join('') || '<div class="empty-box">無星盤技能紀錄</div>'}
      </div>
    `;

    openModal(formatDisplayName(u), html);
    document.getElementById('modal-send-builder')?.addEventListener('click', () => {
      closeModal();
      actions.openBuilderForUnit(u.id);
    });
  }

  searchInput.addEventListener('input', (e) => {
    ui.query = e.target.value;
    ui.limit = PAGE_SIZE;
    paint();
  });
  sortSelect.addEventListener('change', (e) => {
    ui.sort = e.target.value;
    ui.limit = PAGE_SIZE;
    paint();
  });
  starToggle.addEventListener('click', () => {
    ui.onlyStarred = !ui.onlyStarred;
    starToggle.classList.toggle('is-active', ui.onlyStarred);
    ui.limit = PAGE_SIZE;
    paint();
  });
  roleChips.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-role]');
    if (!btn) return;
    ui.role = btn.dataset.role;
    roleChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.role === ui.role));
    ui.limit = PAGE_SIZE;
    paint();
  });
  attrChips.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-attr]');
    if (!btn) return;
    ui.attr = btn.dataset.attr;
    attrChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.attr === ui.attr));
    ui.limit = PAGE_SIZE;
    paint();
  });
  moreBtn.addEventListener('click', () => {
    ui.limit += PAGE_SIZE;
    paint();
  });

  gridEl.addEventListener('click', async (e) => {
    const btn = e.target.closest('[data-action]');
    if (!btn) return;
    const id = btn.dataset.id;
    const action = btn.dataset.action;
    if (action === 'detail') {
      showUnitDetail(id);
    } else if (action === 'build') {
      actions.openBuilderForUnit(id);
    } else if (action === 'star') {
      const nowStar = await actions.toggleStarUnit(id);
      if (nowStar) starredSet.add(id);
      else starredSet.delete(id);
      starToggle.textContent = `⭐ 只看星標 (${starredSet.size})`;
      paint();
      showToast(nowStar ? '已加入星標關注' : '已取消星標');
    }
  });

  paint();
}
