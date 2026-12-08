import { closeModal } from './utils.js';
import { renderUnitsView } from './views/unitsView.js';
import { renderArksView } from './views/arksView.js';
import { renderGuidesView } from './views/guidesView.js';

const state = {
  activeTab: 'units',
  ui: {
    units: { query: '', sort: 'pve', role: 'all', attr: 'all', limit: 60 },
    arks: { query: '', sort: 'best', rarity: 'all', limit: 48 },
    guides: { subTab: 'reroll', bahaQuery: '' }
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

  return {
    ...raw,
    unitMap,
    arkMap,
    skillMap,
    equipMap
  };
}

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
  const ctx = { db, state };

  if (state.activeTab === 'units') renderUnitsView(main, ctx);
  else if (state.activeTab === 'arks') renderArksView(main, ctx);
  else if (state.activeTab === 'guides') renderGuidesView(main, ctx);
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
    const [units, arks, skills, equips, guides, meta] = await Promise.all([
      loadJson('./data/units.json'),
      loadJson('./data/arks.json'),
      loadJson('./data/skills.json'),
      loadJson('./data/equips.json'),
      loadJson('./data/guides.json'),
      loadJson('./data/meta.json')
    ]);

    db = buildIndices({ units, arks, skills, equips, guides, meta });

    if (statusEl) {
      const synced = meta?.syncedAt ? meta.syncedAt.slice(0, 10) : '最新';
      statusEl.textContent = `Wiki 強度榜 · 角色 ${units.length} · 聖物 ${arks.length} · 更新 ${synced}`;
    }

    renderCurrentTab();
  } catch (err) {
    const main = document.getElementById('app-main');
    if (main) {
      main.innerHTML = `
        <div class="empty-box">
          <h3>資料載入失敗</h3>
          <p>請透過網頁伺服器開啟，勿直接雙擊本機檔案。</p>
          <p class="card-sub">${String(err?.message || err)}</p>
        </div>
      `;
    }
  }
}

bootstrap();
