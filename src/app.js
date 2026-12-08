import { closeModal, showToast } from './utils.js';
import { loadUserState, persistUserState } from './storage.js';
import { renderUnitsView } from './views/unitsView.js';
import { renderArksView } from './views/arksView.js';
import { renderBuilderView } from './views/builderView.js';
import { renderGuidesView } from './views/guidesView.js';

const state = {
  activeTab: 'units',
  user: { starredUnits: [], starredArks: [], savedBuilds: [] },
  ui: {
    units: { query: '', sort: 'pve', role: 'all', attr: 'all', onlyStarred: false, limit: 36 },
    arks: { query: '', sort: 'best', rarity: 'all', onlyStarred: false, limit: 36 },
    builder: { unitId: '', arkId: '', maxSc: 110, skillIds: [], equipIds: [], skillQuery: '', buildName: '' },
    guides: { subTab: 'reroll', bahaQuery: '', matQuery: '' }
  }
};

let db = null;
let deferredInstallPrompt = null;

async function loadJson(path) {
  const res = await fetch(path);
  if (!res.ok) throw new Error(`無法載入 ${path} (${res.status})`);
  return res.json();
}

function buildIndices(raw) {
  const unitMap = new Map(raw.units.map((u) => [u.id, u]));
  const arkMap = new Map(raw.arks.map((a) => [a.id, a]));
  const skillMap = new Map(raw.skills.map((s) => [s.id, s]));
  const equipMap = new Map(raw.equips.map((e) => [e.id, e]));

  const skillSourcesMap = new Map();
  for (const ark of raw.arks) {
    for (const ls of (ark.learnableSkills || [])) {
      const list = skillSourcesMap.get(ls.id) || [];
      list.push({
        arkId: ark.id,
        arkName: ark.name,
        arkNameZh: ark.nameZh || '',
        rarity: ark.rarity
      });
      skillSourcesMap.set(ls.id, list);
    }
  }

  return {
    ...raw,
    unitMap,
    arkMap,
    skillMap,
    equipMap,
    skillSourcesMap
  };
}

const actions = {
  async toggleStarUnit(unitId) {
    const set = new Set(state.user.starredUnits);
    let starred = false;
    if (set.has(unitId)) set.delete(unitId);
    else {
      set.add(unitId);
      starred = true;
    }
    state.user.starredUnits = [...set];
    await persistUserState(state.user);
    return starred;
  },

  async toggleStarArk(arkId) {
    const set = new Set(state.user.starredArks);
    let starred = false;
    if (set.has(arkId)) set.delete(arkId);
    else {
      set.add(arkId);
      starred = true;
    }
    state.user.starredArks = [...set];
    await persistUserState(state.user);
    return starred;
  },

  async saveBuild(build) {
    state.user.savedBuilds = [build, ...state.user.savedBuilds.filter((b) => b.id !== build.id)];
    await persistUserState(state.user);
  },

  async deleteBuild(buildId) {
    state.user.savedBuilds = state.user.savedBuilds.filter((b) => b.id !== buildId);
    await persistUserState(state.user);
  },

  openBuilderForUnit(unitId) {
    state.ui.builder.unitId = unitId;
    state.ui.builder.skillIds = [];
    state.ui.builder.equipIds = [];
    switchTab('builder');
  },

  loadBuildIntoBuilder(build) {
    state.ui.builder.unitId = build.unitId;
    state.ui.builder.arkId = build.arkId || '';
    state.ui.builder.maxSc = build.maxSc || 110;
    state.ui.builder.skillIds = [...(build.skillIds || [])];
    state.ui.builder.equipIds = [...(build.equipIds || [])];
    state.ui.builder.buildName = build.name || '';
    switchTab('builder');
    showToast(`已載入方案：「${build.name}」`);
  }
};

function switchTab(tabKey) {
  state.activeTab = tabKey;
  document.querySelectorAll('[data-tab]').forEach((btn) => {
    btn.classList.toggle('is-active', btn.dataset.tab === tabKey);
  });
  renderCurrentTab();
  window.scrollTo({ top: 0, behavior: 'instant' });
}

function renderCurrentTab() {
  const main = document.getElementById('app-main');
  if (!main || !db) return;
  const ctx = { db, state, actions };

  if (state.activeTab === 'units') renderUnitsView(main, ctx);
  else if (state.activeTab === 'arks') renderArksView(main, ctx);
  else if (state.activeTab === 'guides') renderGuidesView(main, ctx);
  else if (state.activeTab === 'builder') renderBuilderView(main, ctx);
}

function updateNetworkBadge() {
  const badge = document.getElementById('network-badge');
  if (!badge) return;
  const online = navigator.onLine;
  badge.textContent = online ? '連線正常' : '離線模式';
  badge.classList.toggle('is-offline', !online);
}

function bindGlobalEvents() {
  document.querySelectorAll('[data-tab]').forEach((btn) => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  document.getElementById('modal-close-btn')?.addEventListener('click', closeModal);
  document.getElementById('detail-modal')?.addEventListener('click', (e) => {
    if (e.target.id === 'detail-modal') closeModal();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
  });

  window.addEventListener('online', updateNetworkBadge);
  window.addEventListener('offline', updateNetworkBadge);
  updateNetworkBadge();

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    const btn = document.getElementById('install-pwa-btn');
    if (btn) btn.hidden = false;
  });

  document.getElementById('install-pwa-btn')?.addEventListener('click', async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    await deferredInstallPrompt.userChoice;
    deferredInstallPrompt = null;
    document.getElementById('install-pwa-btn').hidden = true;
  });
}

async function registerServiceWorker() {
  if ('serviceWorker' in navigator) {
    try {
      await navigator.serviceWorker.register('./sw.js');
    } catch {
      // 靜默降級
    }
  }
}

async function bootstrap() {
  bindGlobalEvents();
  registerServiceWorker();

  const statusEl = document.getElementById('sync-status-text');
  try {
    const [units, arks, skills, equips, materials, guides, meta, userState] = await Promise.all([
      loadJson('./data/units.json'),
      loadJson('./data/arks.json'),
      loadJson('./data/skills.json'),
      loadJson('./data/equips.json'),
      loadJson('./data/materials.json'),
      loadJson('./data/guides.json'),
      loadJson('./data/meta.json'),
      loadUserState()
    ]);

    db = buildIndices({ units, arks, skills, equips, materials, guides, meta });
    state.user = userState;

    if (statusEl) {
      const synced = meta?.syncedAt ? meta.syncedAt.slice(0, 10) : '本地快取';
      statusEl.textContent = `全繁中強度榜 · 角色 ${units.length} · 聖物 ${arks.length} · ${synced}`;
    }

    renderCurrentTab();
  } catch (err) {
    const main = document.getElementById('app-main');
    if (main) {
      main.innerHTML = `
        <div class="empty-box">
          <h3>資料載入失敗</h3>
          <p>請透過 <code>start_app.ps1</code> 啟動本機伺服器後瀏覽。</p>
          <p class="card-sub">${String(err?.message || err)}</p>
        </div>
      `;
    }
  }
}

bootstrap();
