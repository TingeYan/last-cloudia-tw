import {
  escapeHtml,
  formatDisplayName,
  formatSkillTitle,
  renderAvatar,
  rarityBadgeClass,
  formatScore,
  openModal
} from '../utils.js';

const ARK_MODES = [
  { key: 'best', label: '綜合最強榜' },
  { key: 'learnables', label: '必學神技榜' },
  { key: 'aer', label: '乙太神器 (AER) 榜' },
  { key: 'trait', label: '聖物特性榜' },
  { key: 'pvp', label: 'PvP 推薦榜' }
];

const RARITY_OPTIONS = ['all', 'UR', 'LR', 'SSR', 'SR', 'R'];
const PAGE_SIZE = 48;

export function renderArksView(container, ctx) {
  const { db, state } = ctx;
  const ui = state.ui.arks;

  container.innerHTML = `
    <section class="toolbar" aria-label="聖物排行榜切換與篩選">
      <div class="mode-tabs" id="a-sort-tabs">
        ${ARK_MODES.map((m) => `
          <button type="button" class="chip ${ui.sort === m.key ? 'is-active' : ''}" data-sort="${escapeHtml(m.key)}">
            ${escapeHtml(m.label)}
          </button>
        `).join('')}
      </div>
      <div class="toolbar-row">
        <input type="search" class="input search-input" id="a-search"
               placeholder="搜尋聖物名稱、評價，或反查技能來源（如 二刀流、海盜饗宴、神聖治癒）…"
               value="${escapeHtml(ui.query)}" />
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

  const sortTabs = container.querySelector('#a-sort-tabs');
  const searchInput = container.querySelector('#a-search');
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
      if (ui.rarity !== 'all' && a.rarity !== ui.rarity) return false;
      if (!q) return true;
      const hay = [
        a.name,
        a.nameZh,
        a.summaryZh,
        a.traitDescZh,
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
    const activeLabel = ARK_MODES.find((m) => m.key === ui.sort)?.label || '綜合最強榜';

    metaEl.innerHTML = `
      <span><strong>${escapeHtml(activeLabel)}</strong>：共 <strong>${filtered.length}</strong> 張聖物</span>
      <span>可直接搜尋技能中文名反查是哪張聖物習得</span>
    `;

    if (filtered.length === 0) {
      gridEl.innerHTML = `<div class="empty-box" style="grid-column:1/-1;">查無符合條件的聖物。</div>`;
      moreWrap.hidden = true;
      return;
    }

    gridEl.innerHTML = visible.map((a) => {
      const sc = a.scores || {};
      const skillsPreview = (a.learnableSkills || [])
        .slice(0, 4)
        .map((ls) => db.skillMap.get(ls.id))
        .filter(Boolean)
        .map((sk) => sk.nameZh || sk.name);

      return `
        <article class="item-card" data-action="detail" data-id="${escapeHtml(a.id)}" style="cursor:pointer;">
          <div class="item-card-top">
            ${renderAvatar(a.icon, a.rarity || a.name, a.name)}
            <div class="card-title-group">
              <h3 class="card-title">${escapeHtml(formatDisplayName(a))}</h3>
              <p class="card-sub">${escapeHtml(a.availabilityZh || a.releaseTypeZh || '')}</p>
            </div>
            <span class="badge ${rarityBadgeClass(a.rarity)}" style="font-size:12px;padding:3px 7px;flex-shrink:0;">
              ${escapeHtml(a.rarity)}
            </span>
          </div>

          <div class="score-strip">
            <div class="score-box ${(sc.trait ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">特性</div><div class="score-box-val">${escapeHtml(formatScore(sc.trait))}</div></div>
            <div class="score-box ${(sc.learnables ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">神技</div><div class="score-box-val">${escapeHtml(formatScore(sc.learnables))}</div></div>
            <div class="score-box ${(sc.aer ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">乙太</div><div class="score-box-val">${escapeHtml(formatScore(sc.aer))}</div></div>
            <div class="score-box ${(sc.pvp ?? 0) >= 8 ? 'is-high' : ''}"><div class="score-box-lbl">PvP</div><div class="score-box-val">${escapeHtml(formatScore(sc.pvp))}</div></div>
          </div>

          <p class="card-desc">${escapeHtml(a.summaryZh || a.traitDescZh || '點擊查看乙太獎勵與可習得技能。')}</p>
          ${skillsPreview.length ? `<div class="card-sub">可學：${escapeHtml(skillsPreview.join('、'))}</div>` : ''}

          <div class="card-actions" style="justify-content:space-between;">
            <span class="card-sub">${sc.arkSkill ? `聖物技 ${escapeHtml(sc.arkSkill)} 分` : ''}</span>
            <span style="color:var(--primary);font-weight:700;font-size:13px;">乙太與技能詳情 →</span>
          </div>
        </article>
      `;
    }).join('');

    moreWrap.hidden = visible.length >= filtered.length;
    if (!moreWrap.hidden) {
      moreBtn.textContent = `展開更多聖物（尚餘 ${filtered.length - visible.length} 張）`;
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
        <h4 class="wiki-h4">實戰評價與抽取價值</h4>
        <div class="rec-box">${escapeHtml(a.summaryZh)}</div>
      ` : ''}

      <h4 class="wiki-h4">滿等聖物特性</h4>
      <div class="panel" style="margin-bottom:12px;background:#F8FAFC;">
        ${escapeHtml(a.traitDescZh || a.traitDesc || '無資料').replace(/\n/g, '<br>')}
      </div>

      ${a.arkSkill ? `
        <h4 class="wiki-h4">聖物主動技：${escapeHtml(a.arkSkill.name)}</h4>
        <div class="panel" style="margin-bottom:12px;background:#FFFBEB;">
          ${escapeHtml(a.arkSkill.descZh || a.arkSkill.desc).replace(/\n/g, '<br>')}
        </div>
      ` : ''}

      ${aerEquip ? `
        <h4 class="wiki-h4">乙太 100% 獎勵裝備（AER）</h4>
        <div class="skill-row" style="margin-bottom:12px;">
          <div class="skill-row-main">
            <div class="skill-row-title">${escapeHtml(formatDisplayName(aerEquip))} <span class="badge">${escapeHtml(aerEquip.typeZh)}</span></div>
            <div class="skill-row-desc">${escapeHtml(aerEquip.descZh || aerEquip.desc || '純數值強化裝備')}</div>
          </div>
        </div>
      ` : ''}

      <h4 class="wiki-h4">可習得技能一覽</h4>
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>技能名稱</th><th>等級</th><th>SC</th><th>效果</th></tr>
          </thead>
          <tbody>
            ${(a.learnableSkills || []).map((ls) => {
              const sk = db.skillMap.get(ls.id);
              if (!sk) return '';
              return `
                <tr>
                  <td><strong>${escapeHtml(formatSkillTitle(sk))}</strong></td>
                  <td>Lv.${escapeHtml(ls.level)}</td>
                  <td>${escapeHtml(sk.sc)}</td>
                  <td>${escapeHtml(sk.descZh || sk.desc)}</td>
                </tr>
              `;
            }).join('') || '<tr><td colspan="4">無可習得技能</td></tr>'}
          </tbody>
        </table>
      </div>
    `;

    openModal(formatDisplayName(a), html);
  }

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
  gridEl.addEventListener('click', (e) => {
    const card = e.target.closest('[data-action="detail"]');
    if (card) showArkDetail(card.dataset.id);
  });

  paint();
}
