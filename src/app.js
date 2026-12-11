import { closeModal, showToast } from './utils.js';
import { renderUnitsView } from './views/unitsView.js';
import { renderArksView } from './views/arksView.js';
import { renderGuidesView } from './views/guidesView.js';

const state = {
  activeTab: 'units',
  ui: {
    units: { query: '', sort: 'pve', role: 'all', attr: 'all', limit: 60, filtersOpen: false },
    arks: { query: '', sort: 'best', rarity: 'all', limit: 48, filtersOpen: false },
    guides: { subTab: 'reroll', bahaQuery: '', jpQuery: '' }
  }
};

let db = null;
let deferredInstallPrompt = null;
let forceBypassHttpCache = false;

function consumeCacheBustQuery() {
  try {
    const url = new URL(window.location.href);
    if (url.searchParams.has('cacheBust')) {
      forceBypassHttpCache = true;
      url.searchParams.delete('cacheBust');
      window.history.replaceState({}, '', url.toString());
    }
  } catch {
    // 靜默忽略
  }
}

async function loadJson(path) {
  const mode = forceBypassHttpCache ? 'reload' : 'no-cache';
  const target = forceBypassHttpCache ? `${path}?t=${Date.now()}` : path;
  const res = await fetch(target, { cache: mode });
  if (!res.ok) throw new Error(`無法載入 ${path} (${res.status})`);
  return res.json();
}

async function clearAppCachesAndReload() {
  if (!navigator.onLine) {
    showToast('目前處於離線狀態，無法重新抓取最新版資料');
    return;
  }

  const btn = document.getElementById('clear-cache-btn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = '清理中…';
  }

  try {
    if ('caches' in window) {
      const keys = await caches.keys();
      await Promise.all(keys.map((k) => caches.delete(k)));
    }
    if ('serviceWorker' in navigator) {
      const regs = await navigator.serviceWorker.getRegistrations();
      await Promise.all(regs.map((r) => r.unregister()));
    }
    showToast('已清除暫存，正在重新載入最新版…');
  } catch {
    showToast('清理暫存時發生例外，將強制重新整理…');
  }

  const nextUrl = new URL(window.location.href);
  nextUrl.searchParams.set('cacheBust', String(Date.now()));
  window.location.replace(nextUrl.toString());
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
  document.getElementById('modal-footer-close-btn')?.addEventListener('click', closeModal);
  document.getElementById('detail-modal')?.addEventListener('click', (e) => {
    if (e.target.id === 'detail-modal') closeModal();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeModal();
  });

  const topBtn = document.getElementById('back-to-top-btn');
  if (topBtn) {
    const syncTopBtn = () => {
      topBtn.hidden = window.scrollY < 320;
    };
    window.addEventListener('scroll', syncTopBtn, { passive: true });
    topBtn.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    syncTopBtn();
  }

  window.addEventListener('online', updateNetworkBadge);
  window.addEventListener('offline', updateNetworkBadge);
  updateNetworkBadge();

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    const btn = document.getElementById('install-pwa-btn');
    if (btn) btn.hidden = false;
  });

  document.getElementById('clear-cache-btn')?.addEventListener('click', clearAppCachesAndReload);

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
      const hadController = Boolean(navigator.serviceWorker.controller);
      let reloading = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (hadController && !reloading) {
          reloading = true;
          window.location.reload();
        }
      });
      const reg = await navigator.serviceWorker.register('./sw.js', { updateViaCache: 'none' });
      reg.update().catch(() => {});
    } catch {
      // 靜默降級
    }
  }
}

function formatSyncedLabel(iso) {
  if (!iso || typeof iso !== 'string') return '最新';
  const dt = new Date(iso);
  if (!Number.isNaN(dt.getTime())) {
    const parts = new Intl.DateTimeFormat('en-US', {
      timeZone: 'Asia/Taipei',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    }).formatToParts(dt);
    const get = (type) => parts.find((p) => p.type === type)?.value || '';
    const hour = get('hour') === '24' ? '00' : get('hour');
    if (get('month') && get('day') && hour && get('minute')) {
      return `${get('month')}-${get('day')} ${hour}:${get('minute')}`;
    }
  }
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/);
  if (m) return `${m[2]}-${m[3]} ${m[4]}:${m[5]}`;
  return iso.slice(0, 10);
}

async function bootstrap() {
  consumeCacheBustQuery();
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
      const synced = formatSyncedLabel(meta?.syncedAt);
      const checked = meta?.newsCheckedAt ? formatSyncedLabel(meta.newsCheckedAt) : '';
      statusEl.textContent = checked
        ? `角色 ${units.length} · 聖物 ${arks.length} · 圖鑑 ${synced} · 巡檢 ${checked}`
        : `角色 ${units.length} · 聖物 ${arks.length} · 圖鑑 ${synced}`;
    }

    if (forceBypassHttpCache) {
      showToast('已清除暫存並載入最新資料');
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
