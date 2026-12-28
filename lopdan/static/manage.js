const L = (vi, en) => document.documentElement.lang === 'en' ? en : vi;
document.addEventListener('click', async e => {
  const c = e.target.closest('[data-copy]'); if (c) { const old = c.textContent; try { await navigator.clipboard.writeText(c.dataset.copy); c.textContent = L('Đã chép', 'Copied'); setTimeout(() => { c.textContent = old; }, 1800); } catch { prompt(L('Chép link này:', 'Copy this link:'), c.dataset.copy); } }
  const a = e.target.closest('[data-ask]'); if (a && !confirm(a.dataset.ask)) e.preventDefault();
});
for (const f of document.querySelectorAll('[data-busy]')) f.addEventListener('submit', () => { const b = f.querySelector('button'); b.textContent = f.dataset.busy; setTimeout(() => { b.disabled = true; }); });
