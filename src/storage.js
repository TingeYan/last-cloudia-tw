const DB_NAME = 'lc_guide_pwa_db_v2';
const STORE_NAME = 'user_prefs';
const STATE_KEY = 'bookmarks_and_builds_v2';
const LS_FALLBACK_KEY = 'lc_guide_prefs_v2';

const DEFAULT_STATE = {
  starredUnits: [],
  starredArks: [],
  savedBuilds: []
};

function normalizeState(raw) {
  if (!raw || typeof raw !== 'object') {
    return { starredUnits: [], starredArks: [], savedBuilds: [] };
  }
  const starredUnits = Array.isArray(raw.starredUnits) ? [...new Set(raw.starredUnits.map(String))] : [];
  const starredArks = Array.isArray(raw.starredArks) ? [...new Set(raw.starredArks.map(String))] : [];
  const savedBuilds = Array.isArray(raw.savedBuilds)
    ? raw.savedBuilds
        .filter((b) => b && typeof b === 'object' && b.id && b.unitId)
        .map((b) => ({
          id: String(b.id),
          name: String(b.name || '未命名配裝'),
          unitId: String(b.unitId),
          arkId: b.arkId ? String(b.arkId) : '',
          maxSc: Number.isFinite(Number(b.maxSc)) ? Math.max(0, Math.min(200, Number(b.maxSc))) : 110,
          skillIds: Array.isArray(b.skillIds) ? [...new Set(b.skillIds.map(String))] : [],
          equipIds: Array.isArray(b.equipIds) ? b.equipIds.map(String).slice(0, 4) : [],
          updatedAt: String(b.updatedAt || new Date().toISOString())
        }))
    : [];

  return { starredUnits, starredArks, savedBuilds };
}

function openIdb() {
  return new Promise((resolve, reject) => {
    if (!('indexedDB' in window)) {
      reject(new Error('IndexedDB unavailable'));
      return;
    }
    const req = indexedDB.open(DB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(STORE_NAME)) {
        db.createObjectStore(STORE_NAME);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

export async function loadUserState() {
  try {
    const db = await openIdb();
    const result = await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readonly');
      const req = tx.objectStore(STORE_NAME).get(STATE_KEY);
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
    if (result) return normalizeState(result);
  } catch {
    // 降級改讀 localStorage
  }

  try {
    const lsRaw = localStorage.getItem(LS_FALLBACK_KEY);
    if (lsRaw) return normalizeState(JSON.parse(lsRaw));
  } catch {
    // 忽略異常格式
  }
  return { ...DEFAULT_STATE };
}

export async function persistUserState(state) {
  const clean = normalizeState(state);
  try {
    localStorage.setItem(LS_FALLBACK_KEY, JSON.stringify(clean));
  } catch {
    // 忽略容量限制
  }

  try {
    const db = await openIdb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE_NAME, 'readwrite');
      const req = tx.objectStore(STORE_NAME).put(clean, STATE_KEY);
      req.onsuccess = () => resolve();
      req.onerror = () => reject(req.error);
    });
  } catch {
    // 已存於 localStorage
  }
  return clean;
}
