import {
  escapeHtml,
  formatDisplayName,
  formatSkillTitle,
  renderAvatar,
  rarityBadgeClass,
  formatScore,
  openModal,
  showToast
} from '../utils.js';

const RARITY_OPTIONS = ['all', 'UR', 'LR', 'SSR', 'SR', 'R'];
const PAGE_SIZE = 36;

export function renderArksView(container, ctx) {
  const { db, state, actions } = ctx;
  const ui = state.ui.arks;
  const starredSet = new Set(state.user.starredArks || []);

  container.innerHTML = `
    <section class="toolbar" aria-label="聖物強度榜篩選條件">
      <div class="toolbar-row">
        <input type="search" class="input search-input" id="a-search"
               placeholder="搜尋聖物中／英名、實戰評語，或反查技能（如 二刀流、海盜饗宴）…"
               value="${escapeHtml(ui.query)}" />
        <select class="select" id="a-sort" aria-label="聖物排序依據">
          <option value="best" ${ui.sort === 'best' ? 'selected' : ''}>依綜合最高推薦度排序</option>
          <option value="learnables" ${ui.sort === 'learnables' ? 'selected' : ''}>依「可學神技」評分排序</option>
          <option value="aer" ${ui.sort === 'aer' ? 'selected' : ''}>依「乙太獎勵 (AER)」排序</option>
          <option value="trait" ${ui.sort === 'trait' ? 'selected' : ''}>依「聖物特性」評分排序</option>
          <option value="pvp" ${ui.sort === 'pvp' ? 'selected' : ''}>依「PvP 推薦度」排序</option>
        </select>
        <button type="button" class="chip ${ui.onlyStarred ? 'is-active' : ''}" id="a-star-toggle">
          ⭐ 只看星標 (${starredSet.size})
        </button>
      </div>
      <div class="chip-group" id="a-rarity-chips">
        ${RARITY_OPTIONS.map((r) => `
          <button type="button" class="chip ${ui.rarity === r ? 'is-active' : ''}" data-rarity="${escapeHtml(r)}">
            ${r === 'all' ? '全部稀有度' : escapeHtml(r)}
          </button>
        `).join('')}
      </div>
    </section>

    <div class="result-meta" id="a-result-meta"></div>
    <div class="card-grid" id="a-grid"></div>
    <div class="load-more-wrap" id="a-more-wrap" hidden>
      <button type="button" class="btn btn-outline" id="a-load-more">載入更多聖物</button>
    </div>
  `;

  const searchInput = container.querySelector('#a-search');
  const sortSelect = container.querySelector('#a-sort');
  const starToggle = container.querySelector('#a-star-toggle');
  const rarityChips = container.querySelector('#a-rarity-chips');
  const metaEl = container.querySelector('#a-result-meta');
  const gridEl = container.querySelector('#a-grid');
  const moreWrap = container.querySelector('#a-more-wrap');
  const moreBtn = container.querySelector('#a-load-more');

  function getArkSkillTexts(ark) {
    return (ark.learnableSkills || []).map((ls) => {
      const sk = db.skillMap.get(ls.id);
      return sk ? `${sk.name} ${sk.nameZh || ''} ${sk.descZh || ''}` : '';
    });
  }

  function scoreVal(ark, key) {
    const v = ark.scores?.[key];
    return v === null || v === undefined ? -1 : Number(v);
  }

  function getFilteredAndSorted() {
    const q = ui.query.trim().toLowerCase();
    const list = db.arks.filter((a) => {
      if (ui.onlyStarred && !starredSet.has(a.id)) return false;
      if (ui.rarity !== 'all' && a.rarity !== ui.rarity) return false;
      if (!q) return true;
      const hay = [
        a.name,
        a.nameZh,
        a.summaryZh,
        a.summaryEn,
        a.traitDescZh,
        a.traitDesc,
        a.availabilityZh,
        ...getArkSkillTexts(a)
      ].join(' ').toLowerCase();
      return hay.includes(q);
    });

    list.sort((a, b) => {
      const diff = scoreVal(b, ui.sort) - scoreVal(a, ui.sort);
      if (diff !== 0) return diff;
      return scoreVal(b, 'best') - scoreVal(a, 'best');
    });
    return list;
  }

  function paint() {
    const filtered = getFilteredAndSorted();
    const visible = filtered.slice(0, ui.limit);

    metaEl.innerHTML = `
      <span>共 <strong>${filtered.length}</strong> 張聖物（依 ${escapeHtml(sortSelect.options[sortSelect.selectedIndex]?.text || '綜合推薦')} 排列）</span>
      <span>支援以技能名反查聖物出處 · 10 分制評價</span>
    `;

    if (filtered.length === 0) {
      gridEl.innerHTML = `<div class="empty-box" style="grid-column:1/-1;">查無符合條件的聖物。</div>`;
      moreWrap.hidden = true;
      return;
    }

    gridEl.innerHTML = visible.map((a) => {
      const isStarred = starredSet.has(a.id);
      const sc = a.scores || {};
      const skillsPreview = (a.learnableSkills || [])
        .slice(0, 4)
        .map((ls) => db.skillMap.get(ls.id))
        .filter(Boolean)
        .map((sk) => sk.nameZh || sk.name);

      return `
        <article class="item-card">
          <div class="item-card-top">
            ${renderAvatar(a.icon, a.rarity || a.name, a.name)}
            <div class="card-title-group">
              <h3 class="card-title">${escapeHtml(formatDisplayName(a))}</h3>
              <p class="card-sub">${escapeHtml(a.availabilityZh || a.releaseTypeZh || '')}</p>
            </div>
            <button type="button" class="btn-star ${isStarred ? 'is-starred' : ''}" data-action="star" data-id="${escapeHtml(a.id)}" title="切換星標">
              ${isStarred ? '★' : '☆'}
            </button>
          </div>

          <div class="tag-row">
            <span class="badge ${rarityBadgeClass(a.rarity)}">${escapeHtml(a.rarity)}</span>
            <span class="badge">可學 ${(a.learnableSkills || []).length} 技</span>
          </div>

          <div class="score-strip">
            <div class="score-box ${(sc.trait ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">特性</div><div class="score-box-val">${escapeHtml(formatScore(sc.trait))}</div></div>
            <div class="score-box ${(sc.learnables ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">技能</div><div class="score-box-val">${escapeHtml(formatScore(sc.learnables))}</div></div>
            <div class="score-box ${(sc.aer ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">乙太</div><div class="score-box-val">${escapeHtml(formatScore(sc.aer))}</div></div>
            <div class="score-box ${(sc.pvp ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">PvP</div><div class="score-box-val">${escapeHtml(formatScore(sc.pvp))}</div></div>
          </div>

          <p class="card-desc">${escapeHtml(a.summaryZh || a.traitDescZh || a.traitDesc || '無聖物實戰評價')}</p>
          ${skillsPreview.length ? `<div class="card-sub">重點可學：${escapeHtml(skillsPreview.join('、'))}</div>` : ''}

          <div class="card-actions">
            <span class="card-sub">${sc.arkSkill ? `聖物技 ${escapeHtml(sc.arkSkill)} 分` : ''}</span>
            <button type="button" class="btn btn-sm btn-primary" data-action="detail" data-id="${escapeHtml(a.id)}">完整技能與評語</button>
          </div>
        </article>
      `;
    }).join('');

    moreWrap.hidden = visible.length >= filtered.length;
    if (!moreWrap.hidden) {
      moreBtn.textContent = `載入更多聖物（尚餘 ${filtered.length - visible.length} 張）`;
    }
  }

  function showArkDetail(arkId) {
    const a = db.arkMap.get(arkId);
    if (!a) return;
    const sc = a.scores || {};
    const aerEquip = a.aer?.type === 'Equip' ? db.equipMap.get(a.aer.id) : null;

    const html = `
      <div class="item-card-top" style="margin-bottom:10px;">
        ${renderAvatar(a.icon, a.rarity || a.name, a.name)}
        <div class="card-title-group">
          <h3 class="card-title">${escapeHtml(formatDisplayName(a))}</h3>
          <p class="card-sub">${escapeHtml(a.rarity)} · ${escapeHtml(a.availabilityZh || a.releaseTypeZh)}</p>
        </div>
      </div>

      <div class="score-strip" style="margin-bottom:12px;">
        <div class="score-box ${(sc.trait ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">特性分</div><div class="score-box-val">${escapeHtml(formatScore(sc.trait))}</div></div>
        <div class="score-box ${(sc.learnables ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">技能分</div><div class="score-box-val">${escapeHtml(formatScore(sc.learnables))}</div></div>
        <div class="score-box ${(sc.aer ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">乙太分</div><div class="score-box-val">${escapeHtml(formatScore(sc.aer))}</div></div>
        <div class="score-box ${(sc.pvp ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">PvP</div><div class="score-box-val">${escapeHtml(formatScore(sc.pvp))}</div></div>
      </div>

      ${a.summaryZh ? `
        <div class="rec-box">
          <strong>聖物實戰評價（Tier List）：</strong>
          <div style="margin-top:4px;">${escapeHtml(a.summaryZh)}</div>
        </div>
      ` : ''}

      <h4>滿等聖物特性</h4>
      <div class="panel" style="margin-bottom:12px;background:#F8FAFC;">
        ${escapeHtml(a.traitDescZh || a.traitDesc || '無資料').replace(/\n/g, '<br>')}
      </div>

      ${a.arkSkill ? `
        <h4>聖物主動技（Ark Skill）：${escapeHtml(a.arkSkill.name)}</h4>
        <div class="panel" style="margin-bottom:12px;background:#FFFBEB;">
          ${escapeHtml(a.arkSkill.descZh || a.arkSkill.desc).replace(/\n/g, '<br>')}
        </div>
      ` : ''}

      ${aerEquip ? `
        <h4>乙太 100% 獎勵裝備（AER）</h4>
        <div class="skill-row" style="margin-bottom:12px;">
          <div class="skill-row-main">
            <div class="skill-row-title">${escapeHtml(aerEquip.name)} <span class="badge">${escapeHtml(aerEquip.typeZh)}</span></div>
            <div class="skill-row-desc">${escapeHtml(aerEquip.descZh || aerEquip.desc || '純數值裝備')}</div>
          </div>
        </div>
      ` : ''}

      <h4>可習得技能列表（全繁中效果）</h4>
      <div class="skill-list" style="max-height:300px;">
        ${(a.learnableSkills || []).map((ls) => {
          const sk = db.skillMap.get(ls.id);
          if (!sk) return '';
          return `
            <div class="skill-row">
              <div class="skill-row-main">
                <div class="skill-row-title">${escapeHtml(formatSkillTitle(sk))}</div>
                <div class="skill-row-desc">${escapeHtml(sk.descZh || sk.desc)}</div>
              </div>
              <div style="display:flex;flex-direction:column;align-items:flex-end;gap:4px;flex-shrink:0;">
                <span class="badge">${escapeHtml(sk.sc)} SC</span>
                <span class="badge">Lv.${escapeHtml(ls.level)}</span>
              </div>
            </div>
          `;
        }).join('') || '<div class="empty-box">無可習得技能</div>'}
      </div>
    `;

    openModal(formatDisplayName(a), html);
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
  rarityChips.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-rarity]');
    if (!btn) return;
    ui.rarity = btn.dataset.rarity;
    rarityChips.querySelectorAll('.chip').forEach((c) => c.classList.toggle('is-active', c.dataset.rarity === ui.rarity));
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
      showArkDetail(id);
    } else if (action === 'star') {
      const nowStar = await actions.toggleStarArk(id);
      if (nowStar) starredSet.add(id);
      else starredSet.delete(id);
      starToggle.textContent = `⭐ 只看星標 (${starredSet.size})`;
      paint();
      showToast(nowStar ? '已加入聖物星標' : '已取消星標');
    }
  });

  paint();
}
