(async () => {
  const API = '/lastcloudia/api.php';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const prefixes = ['Unit ', 'Ark ', 'Skill ', 'Equip '];

  async function apiPost(params, retry = 3) {
    const body = new URLSearchParams({ ...params, format: 'json' });
    for (let i = 0; i <= retry; i++) {
      try {
        const res = await fetch(API, { method: 'POST', body });
        if (res.ok) return await res.json();
        console.warn(`[BWIKI] HTTP ${res.status}，${i < retry ? '4秒後重試...' : '放棄'}`);
      } catch (e) {
        console.warn('[BWIKI] 連線錯誤:', e);
      }
      if (i < retry) await sleep(4000);
    }
    throw new Error('BWIKI API 連續重試失敗');
  }

  console.log('=== [1/2] 正在掃描 Unit / Ark / Skill / Equip 頁面清單 ===');
  const titles = [];
  for (const prefix of prefixes) {
    let apcontinue = '';
    while (true) {
      const q = { action: 'query', list: 'allpages', apprefix: prefix, aplimit: '500' };
      if (apcontinue) q.apcontinue = apcontinue;
      const data = await apiPost(q);
      const pages = data?.query?.allpages || [];
      for (const p of pages) titles.push(p.title);
      apcontinue = data?.continue?.apcontinue || '';
      console.log(`  已掃描 [${prefix.trim()}] 累計頁面數: ${titles.length}`);
      if (!apcontinue) break;
      await sleep(350);
    }
  }

  console.log(`=== [2/2] 共找到 ${titles.length} 頁，開始批次抓取原始中文資料 ===`);
  const result = {};
  const BATCH_SIZE = 40;
  for (let i = 0; i < titles.length; i += BATCH_SIZE) {
    const batch = titles.slice(i, i + BATCH_SIZE);
    try {
      const data = await apiPost({
        action: 'query',
        prop: 'revisions',
        rvprop: 'content',
        rvslots: 'main',
        titles: batch.join('|')
      });
      const pages = data?.query?.pages || {};
      for (const p of Object.values(pages)) {
        const content = p?.revisions?.[0]?.slots?.main?.['*'] || p?.revisions?.[0]?.['*'] || '';
        if (p?.title && content) result[p.title] = content;
      }
    } catch (e) {
      console.error(`第 ${i} 批抓取失敗（將略過繼續）:`, e);
    }
    if ((i / BATCH_SIZE) % 5 === 0 || i + BATCH_SIZE >= titles.length) {
      const pct = Math.min(100, Math.round(((i + batch.length) / titles.length) * 100));
      console.log(`  進度：${pct}%（已收錄 ${Object.keys(result).length} 頁）`);
    }
    await sleep(550);
  }

  const blob = new Blob([JSON.stringify(result)], { type: 'application/json;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'bwiki_raw.json';
  a.click();
  URL.revokeObjectURL(a.href);
  console.log(`=== 完成！已觸發下載 bwiki_raw.json（共 ${Object.keys(result).length} 頁） ===`);
})();
