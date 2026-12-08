import {
  escapeHtml,
  formatDisplayName,
  formatSkillTitle,
  showToast,
  rarityBadgeClass
} from '../utils.js';

export function renderBuilderView(container, ctx) {
  const { db, state, actions } = ctx;
  const builder = state.ui.builder;

  if (!builder.unitId && db.units.length > 0) {
    builder.unitId = db.units[0].id;
  }

  const unit = db.unitMap.get(builder.unitId) || db.units[0];
  if (!unit) {
    container.innerHTML = `<div class="empty-box">尚無角色資料。</div>`;
    return;
  }

  const boardSkillSet = new Set(unit.boardSkillIds || []);
  const selectedSkillSet = new Set(builder.skillIds || []);
  for (const sid of [...selectedSkillSet]) {
    if (boardSkillSet.has(sid)) selectedSkillSet.delete(sid);
  }
  builder.skillIds = [...selectedSkillSet];

  const equippables = new Set(unit.equippables || []);
  const eligibleEquips = db.equips.filter(
    (eq) => eq.type === 'accessory' || !equippables.size || equippables.has(eq.type)
  );

  const savedBuilds = state.user.savedBuilds || [];

  container.innerHTML = `
    <div class="builder-layout">
      <section class="panel">
        <h2 class="panel-title">
          <span>SC 配裝試算器</span>
          <span class="badge">${escapeHtml(unit.tierLabel || '')} · ${escapeHtml(unit.attrZh)}屬</span>
        </h2>

        <div class="toolbar-row" style="margin-bottom:10px;">
          <label style="flex:1 1 200px;min-width:0;">
            <div class="card-sub" style="margin-bottom:4px;">目標角色</div>
            <select class="select" id="b-unit-select" name="unit_id" style="width:100%;">
              ${db.units.map((u) => `<option value="${escapeHtml(u.id)}" ${u.id === unit.id ? 'selected' : ''}>${escapeHtml(formatDisplayName(u))}</option>`).join('')}
            </select>
          </label>
          <label style="width:100px;">
            <div class="card-sub" style="margin-bottom:4px;">SC 上限</div>
            <input type="number" class="input" id="b-max-sc" name="max_sc" min="0" max="200" style="width:100%;" value="${escapeHtml(builder.maxSc)}" />
          </label>
        </div>

        <label style="display:block;margin-bottom:12px;">
          <div class="card-sub" style="margin-bottom:4px;">搭配聖物（Ark）</div>
          <select class="select" id="b-ark-select" name="ark_id" style="width:100%;">
            <option value="">（未指定聖物）</option>
            ${db.arks.map((a) => `<option value="${escapeHtml(a.id)}" ${a.id === builder.arkId ? 'selected' : ''}>[${escapeHtml(a.rarity)}] ${escapeHtml(formatDisplayName(a))}</option>`).join('')}
          </select>
        </label>

        <div class="sc-meter" id="b-sc-meter"></div>

        <div style="margin-bottom:12px;">
          <div class="card-sub" style="margin-bottom:6px;">
            裝備配置（已篩選可裝備類型：${escapeHtml((unit.equippablesZh || []).join('、') || '全部')}）
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;">
            ${[0, 1, 2, 3].map((slotIdx) => {
              const curEqId = (builder.equipIds || [])[slotIdx] || '';
              return `
                <select class="select b-equip-slot" id="b-equip-${slotIdx}" name="equip_${slotIdx}" data-slot="${slotIdx}" aria-label="裝備欄位 ${slotIdx + 1}">
                  <option value="">裝備格 ${slotIdx + 1}（空）</option>
                  ${eligibleEquips.slice(0, 260).map((eq) => `
                    <option value="${escapeHtml(eq.id)}" ${eq.id === curEqId ? 'selected' : ''}>[${escapeHtml(eq.typeZh)}] ${escapeHtml(eq.name)}</option>
                  `).join('')}
                </select>
              `;
            }).join('')}
          </div>
        </div>

        <h3 style="margin:12px 0 6px;font-size:14px;">已選取聖物技能（點擊移除）</h3>
        <div class="skill-list" id="b-selected-list" style="max-height:200px;margin-bottom:12px;"></div>

        <div class="toolbar-row" style="margin-bottom:10px;">
          <input type="text" class="input" id="b-build-name" name="build_name" placeholder="方案名稱…" style="flex:1 1 140px;" value="${escapeHtml(builder.buildName || '')}" />
          <button type="button" class="btn btn-primary btn-sm" id="b-save-btn">儲存方案</button>
          <button type="button" class="btn btn-outline btn-sm" id="b-share-btn">複製分享碼</button>
          <button type="button" class="btn btn-outline btn-sm" id="b-import-btn">匯入分享碼</button>
        </div>

        ${savedBuilds.length ? `
          <div style="border-top:1px solid var(--border);padding-top:10px;">
            <div class="card-sub" style="margin-bottom:6px;">已儲存的配裝方案（${savedBuilds.length}）</div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;">
              ${savedBuilds.map((b) => `
                <div class="badge" style="padding:4px 8px;gap:6px;">
                  <button type="button" style="border:none;background:none;cursor:pointer;font-weight:700;padding:0;" data-load-build="${escapeHtml(b.id)}">${escapeHtml(b.name)}</button>
                  <button type="button" style="border:none;background:none;cursor:pointer;color:var(--danger);padding:0;" data-del-build="${escapeHtml(b.id)}" title="刪除">✕</button>
                </div>
              `).join('')}
            </div>
          </div>
        ` : ''}
      </section>

      <section class="panel">
        <h2 class="panel-title">
          <span>繁中技能庫挑選（星盤免費技已排除）</span>
        </h2>
        <div class="toolbar-row" style="margin-bottom:8px;">
          <input type="search" class="input search-input" id="b-skill-search" name="skill_search"
                 placeholder="搜尋技能繁中／英文或效果（如 二刀流、爆擊、傷害上限）…"
                 value="${escapeHtml(builder.skillQuery || '')}" />
        </div>
        <div class="card-sub" style="margin-bottom:8px;">
          該角色星盤已內建 <strong>${boardSkillSet.size}</strong> 項免費技（0 SC）。下方列出額外配裝技與可習得聖物來源。
        </div>
        <div class="skill-list" id="b-skill-pool"></div>
      </section>
    </div>
  `;

  const meterEl = container.querySelector('#b-sc-meter');
  const selectedListEl = container.querySelector('#b-selected-list');
  const poolEl = container.querySelector('#b-skill-pool');
  const skillSearchEl = container.querySelector('#b-skill-search');

  function calcUsedSc() {
    let total = 0;
    for (const sid of builder.skillIds) {
      const sk = db.skillMap.get(sid);
      if (sk) total += Number(sk.sc || 0);
    }
    return total;
  }

  function paintMeterAndSelected() {
    const used = calcUsedSc();
    const max = Math.max(0, Number(builder.maxSc) || 0);
    const over = used > max;
    const pct = max > 0 ? Math.min(100, Math.round((used / max) * 100)) : (used > 0 ? 100 : 0);

    meterEl.className = `sc-meter ${over ? 'is-over' : ''}`;
    meterEl.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;font-weight:700;font-size:14px;">
        <span>已用 SC：${used} / ${max}</span>
        <span>${over ? `⚠️ 超出上限 ${used - max} SC` : `剩餘 ${max - used} SC`}</span>
      </div>
      <div class="sc-bar-track"><div class="sc-bar-fill" style="width:${pct}%"></div></div>
    `;

    if (!builder.skillIds.length) {
      selectedListEl.innerHTML = `<div class="empty-box" style="padding:14px;">尚未加入額外聖物技能，請從右側挑選。</div>`;
    } else {
      selectedListEl.innerHTML = builder.skillIds.map((sid) => {
        const sk = db.skillMap.get(sid);
        if (!sk) return '';
        return `
          <div class="skill-row">
            <div class="skill-row-main">
              <div class="skill-row-title">${escapeHtml(formatSkillTitle(sk))}</div>
              <div class="skill-row-desc">${escapeHtml(sk.descZh || sk.desc)}</div>
            </div>
            <button type="button" class="btn btn-sm btn-danger-outline" data-remove-skill="${escapeHtml(sid)}">
              移除 (${escapeHtml(sk.sc)} SC)
            </button>
          </div>
        `;
      }).join('');
    }
  }

  function paintPool() {
    const q = (builder.skillQuery || '').trim().toLowerCase();
    const chosenSet = new Set(builder.skillIds);

    const candidates = db.skills.filter((sk) => {
      if (sk.sc <= 0) return false;
      if (boardSkillSet.has(sk.id)) return false;
      if (!q) return true;
      const sources = db.skillSourcesMap.get(sk.id) || [];
      const srcNames = sources.map((s) => `${s.arkName} ${s.arkNameZh || ''}`).join(' ');
      return `${sk.name} ${sk.nameZh || ''} ${sk.descZh || ''} ${sk.desc} ${srcNames}`.toLowerCase().includes(q);
    });

    const visible = candidates.slice(0, 60);
    if (!visible.length) {
      poolEl.innerHTML = `<div class="empty-box" style="padding:20px;">查無符合條件的技能。</div>`;
      return;
    }

    poolEl.innerHTML = visible.map((sk) => {
      const isPicked = chosenSet.has(sk.id);
      const sources = db.skillSourcesMap.get(sk.id) || [];
      const sourceBadges = sources.slice(0, 3).map((src) =>
        `<span class="badge ${rarityBadgeClass(src.rarity)}">${escapeHtml(src.arkNameZh || src.arkName)}</span>`
      ).join('');

      return `
        <div class="skill-row">
          <div class="skill-row-main">
            <div class="skill-row-title">${escapeHtml(formatSkillTitle(sk))} <span class="badge">${escapeHtml(sk.sc)} SC</span></div>
            <div class="skill-row-desc">${escapeHtml(sk.descZh || sk.desc)}</div>
            ${sourceBadges ? `<div class="tag-row" style="margin-top:4px;">${sourceBadges}</div>` : ''}
          </div>
          <button type="button" class="btn btn-sm ${isPicked ? 'btn-primary' : 'btn-outline'}"
                  data-toggle-skill="${escapeHtml(sk.id)}" style="flex-shrink:0;">
            ${isPicked ? '已選 ✓' : '+ 加入'}
          </button>
        </div>
      `;
    }).join('');
  }

  container.querySelector('#b-unit-select')?.addEventListener('change', (e) => {
    builder.unitId = e.target.value;
    builder.equipIds = [];
    renderBuilderView(container, ctx);
  });

  container.querySelector('#b-max-sc')?.addEventListener('input', (e) => {
    const val = Number(e.target.value);
    builder.maxSc = Number.isFinite(val) ? Math.max(0, Math.min(200, val)) : 110;
    paintMeterAndSelected();
  });

  container.querySelector('#b-ark-select')?.addEventListener('change', (e) => {
    builder.arkId = e.target.value;
  });

  container.querySelectorAll('.b-equip-slot').forEach((sel) => {
    sel.addEventListener('change', (e) => {
      const idx = Number(e.target.dataset.slot);
      if (!Array.isArray(builder.equipIds)) builder.equipIds = [];
      builder.equipIds[idx] = e.target.value;
    });
  });

  container.querySelector('#b-build-name')?.addEventListener('input', (e) => {
    builder.buildName = e.target.value;
  });

  skillSearchEl?.addEventListener('input', (e) => {
    builder.skillQuery = e.target.value;
    paintPool();
  });

  selectedListEl.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-remove-skill]');
    if (!btn) return;
    const sid = btn.dataset.removeSkill;
    builder.skillIds = builder.skillIds.filter((id) => id !== sid);
    paintMeterAndSelected();
    paintPool();
  });

  poolEl.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-toggle-skill]');
    if (!btn) return;
    const sid = btn.dataset.toggleSkill;
    const set = new Set(builder.skillIds);
    if (set.has(sid)) {
      set.delete(sid);
    } else {
      if (boardSkillSet.has(sid)) {
        showToast('該技能已內建於星盤，無需再扣 SC');
        return;
      }
      set.add(sid);
    }
    builder.skillIds = [...set];
    paintMeterAndSelected();
    paintPool();
  });

  container.querySelector('#b-save-btn')?.addEventListener('click', async () => {
    const name = (builder.buildName || '').trim() || `${unit.nameZh || unit.name} 配裝`;
    await actions.saveBuild({
      id: `build_${Date.now()}`,
      name,
      unitId: unit.id,
      arkId: builder.arkId || '',
      maxSc: builder.maxSc,
      skillIds: [...builder.skillIds],
      equipIds: [...(builder.equipIds || [])].filter(Boolean),
      updatedAt: new Date().toISOString()
    });
    showToast(`已儲存配裝：「${name}」`);
    renderBuilderView(container, ctx);
  });

  container.querySelectorAll('[data-load-build]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const b = savedBuilds.find((x) => x.id === btn.dataset.loadBuild);
      if (b) actions.loadBuildIntoBuilder(b);
    });
  });

  container.querySelectorAll('[data-del-build]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      await actions.deleteBuild(btn.dataset.delBuild);
      showToast('已刪除方案');
      renderBuilderView(container, ctx);
    });
  });

  container.querySelector('#b-share-btn')?.addEventListener('click', async () => {
    const payload = {
      u: unit.id,
      a: builder.arkId || '',
      m: builder.maxSc,
      s: builder.skillIds,
      e: (builder.equipIds || []).filter(Boolean)
    };
    const code = btoa(unescape(encodeURIComponent(JSON.stringify(payload))));
    try {
      await navigator.clipboard.writeText(code);
      showToast('已複製配裝分享碼');
    } catch {
      window.prompt('請複製以下配裝分享碼：', code);
    }
  });

  container.querySelector('#b-import-btn')?.addEventListener('click', () => {
    const code = window.prompt('請貼上配裝分享碼：');
    if (!code) return;
    try {
      const parsed = JSON.parse(decodeURIComponent(escape(atob(code.trim()))));
      if (!parsed || !db.unitMap.has(String(parsed.u))) throw new Error('無效角色');
      builder.unitId = String(parsed.u);
      builder.arkId = parsed.a ? String(parsed.a) : '';
      builder.maxSc = Number(parsed.m) || 110;
      builder.skillIds = Array.isArray(parsed.s) ? parsed.s.map(String) : [];
      builder.equipIds = Array.isArray(parsed.e) ? parsed.e.map(String) : [];
      renderBuilderView(container, ctx);
      showToast('已匯入配裝分享碼');
    } catch {
      showToast('分享碼格式無效');
    }
  });

  paintMeterAndSelected();
  paintPool();
}
