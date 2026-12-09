const HTML_ESCAPE_MAP = {
  '&': '&amp;',
  '<': '&lt;',
  '>': '&gt;',
  '"': '&quot;',
  "'": '&#39;'
};

export function escapeHtml(input) {
  if (input === null || input === undefined) return '';
  return String(input).replace(/[&<>"']/g, (ch) => HTML_ESCAPE_MAP[ch]);
}

export function formatDisplayName(item) {
  if (!item) return '';
  const en = item.name || '';
  const zh = item.nameZh || '';
  if (zh && en && zh !== en && !zh.includes(en)) return `${zh}（${en}）`;
  return zh || en || item.id || '';
}

export function formatSkillTitle(sk) {
  if (!sk) return '';
  const zh = sk.nameZh || '';
  const en = sk.name || '';
  if (zh && en && zh !== en) return `${zh}（${en}）`;
  return zh || en;
}

export function getInitials(name) {
  const clean = String(name || '?').replace(/\[Insight\]/i, '').trim();
  return clean.slice(0, 2).toUpperCase();
}

export function renderAvatar(iconUrl, fallbackText, altText = '') {
  const safeFallback = escapeHtml(getInitials(fallbackText));
  const safeAlt = escapeHtml(altText || fallbackText || '');
  if (!iconUrl) {
    return `<div class="avatar-wrap"><span>${safeFallback}</span></div>`;
  }
  const safeUrl = escapeHtml(iconUrl);
  return `
    <div class="avatar-wrap" style="position:relative;">
      <img src="${safeUrl}" alt="${safeAlt}" loading="lazy"
           style="position:relative;z-index:1;background:#F1F5F9;"
           onerror="this.remove();" />
      <span aria-hidden="true" style="position:absolute;z-index:0;">${safeFallback}</span>
    </div>
  `;
}

export function attrBadgeClass(attr) {
  const key = String(attr || 'neutral').toLowerCase();
  const valid = new Set(['fire', 'ice', 'earth', 'thunder', 'light', 'dark']);
  return valid.has(key) ? `badge-${key}` : '';
}

export function rarityBadgeClass(rarity) {
  const key = String(rarity || '').toLowerCase();
  const valid = new Set(['ur', 'lr', 'ssr', 'sr']);
  return valid.has(key) ? `badge-${key}` : '';
}

export function tierBadgeClass(tierLabel) {
  if (!tierLabel) return 'badge-tier-3';
  if (tierLabel.startsWith('T0')) return 'badge-tier-0';
  if (tierLabel.startsWith('T1')) return 'badge-tier-1';
  if (tierLabel.startsWith('T2')) return 'badge-tier-2';
  return 'badge-tier-3';
}

export function formatScore(val) {
  if (val === null || val === undefined || val === '') return '—';
  const n = Number(val);
  if (!Number.isFinite(n)) return '—';
  return n === 0 ? '0' : String(n);
}

let toastTimer = null;
export function showToast(message) {
  const el = document.getElementById('toast');
  if (!el) return;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    el.hidden = true;
  }, 2400);
}

export function openModal(title, bodyHtml) {
  const backdrop = document.getElementById('detail-modal');
  const titleEl = document.getElementById('modal-title');
  const bodyEl = document.getElementById('modal-body');
  if (!backdrop || !titleEl || !bodyEl) return;
  titleEl.textContent = title;
  bodyEl.innerHTML = bodyHtml;
  backdrop.hidden = false;
  document.body.style.overflow = 'hidden';
}

export function closeModal() {
  const backdrop = document.getElementById('detail-modal');
  const bodyEl = document.getElementById('modal-body');
  if (!backdrop) return;
  backdrop.hidden = true;
  if (bodyEl) bodyEl.innerHTML = '';
  document.body.style.overflow = '';
}

export function buildTranslatePortalUrl(targetUrl, sourceLang = 'ja') {
  return `https://translate.google.com/translate?sl=${encodeURIComponent(sourceLang)}&tl=zh-TW&u=${encodeURIComponent(targetUrl)}`;
}

export const LIVE_WIKI_PORTALS = [
  {
    id: 'altema',
    icon: '🏆',
    title: 'Altema 日版攻略 Wiki',
    sub: '最新評分與聯動排行（繁中翻譯版）',
    url: 'https://altema.jp/lastcloudia/',
    lang: 'ja'
  },
  {
    id: 'cloudfree',
    icon: '📊',
    title: 'ラスクラデータ保管庫',
    sub: '實測 DPS／公會戰防衛解析（繁中翻譯版）',
    url: 'https://cf163808.cloudfree.jp/',
    lang: 'ja'
  },
  {
    id: 'gamerch',
    icon: '📖',
    title: 'Gamerch 攻略 Wiki',
    sub: '活動關卡與隱藏要素（繁中翻譯版）',
    url: 'https://gamerch.com/lastcloudia/',
    lang: 'ja'
  },
  {
    id: 'official',
    icon: '📰',
    title: 'Last Cloudia 官方公告',
    sub: '版本更新與新角情報（繁中翻譯版）',
    url: 'https://www.lastcloudia.com/en/news/',
    lang: 'en'
  }
];
