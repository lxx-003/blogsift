/* ---------------- weekly：从夯到拉周报 ---------------- */
const TIERS = [
  { key: '夯',     cls: 'hang', sub: '必读' },
  { key: '顶级',   cls: 'top',  sub: '值得精读' },
  { key: '人上人', cls: 'mid',  sub: '选读' },
  { key: 'NPC',    cls: 'npc',  sub: '可跳过' },
  { key: '拉完了', cls: 'la',   sub: '本周垫底' },
];
const rankedArticles = DATA.articles.filter(a => a.rank && a.rank.week && a.rank.tier);
const weekKeys = [...new Set(rankedArticles.map(a => a.rank.week))].sort().reverse();
let curWeek = weekKeys[0] || '';
let curPage = 'list';

/* "2026-W45" → "2026 第 45 周（11.02 – 11.08）"；ISO 周：含 1 月 4 日的那周是 W1 */
function weekLabel(w){
  const m = w.match(/^(\d{4})-W(\d{2})$/);
  if (!m) return w;
  const jan4 = new Date(Number(m[1]), 0, 4);
  const monday = new Date(jan4);
  monday.setDate(jan4.getDate() - ((jan4.getDay() + 6) % 7) + (Number(m[2]) - 1) * 7);
  const sunday = new Date(monday);
  sunday.setDate(monday.getDate() + 6);
  const f = d => String(d.getMonth() + 1).padStart(2, '0') + '.' + String(d.getDate()).padStart(2, '0');
  return m[1] + ' 第 ' + Number(m[2]) + ' 周（' + f(monday) + ' – ' + f(sunday) + '）';
}

function wkCardHTML(a){
  const pname = displayPlatformName(a);
  const cover = a.cover
    ? '<img class="wk-img" src="' + esc(a.cover) + '" alt="" loading="lazy" decoding="async">'
    : '<div class="wk-img ph" style="background:' + colorOf(a.platform) + '"><b>' + esc(pname.replace(/^X\s*·\s*/, '')) + '</b></div>';
  const icon = a.platformIcon
    ? '<img class="picon" src="' + esc(a.platformIcon) + '" alt="" width="14" height="14" loading="lazy" decoding="async">'
    : '';
  return '<a class="wk-card" href="#/' + encodeURIComponent(a.id) + '" target="_blank" rel="noopener"'
    + ' title="' + esc(a.rank.reason || '') + '">'
    + cover
    + '<h3>' + esc(a.headline || a.title) + '</h3>'
    + '<div class="wk-pf">' + icon + '<span>' + esc(pname) + '</span></div>'
    + '</a>';
}

function renderWeekly(){
  const sel = $('#weekSel');
  sel.innerHTML = weekKeys.map(w => {
    const n = rankedArticles.filter(a => a.rank.week === w).length;
    return '<option value="' + esc(w) + '"' + (w === curWeek ? ' selected' : '') + '>'
      + esc(weekLabel(w)) + ' · ' + n + ' 篇</option>';
  }).join('');
  const items = rankedArticles.filter(a => a.rank.week === curWeek);
  $('#wkEmpty').hidden = items.length > 0;
  $('#tierRows').innerHTML = TIERS.map(t => {
    const list = items.filter(a => a.rank.tier === t.key)
      .sort((a, b) => (b.published || '').localeCompare(a.published || ''));
    return '<div class="wk-row"><div class="wk-label ' + t.cls + '">' + t.key + '<small>' + t.sub + '</small></div>'
      + '<div class="wk-cells">'
      + (list.length ? list.map(wkCardHTML).join('') : '<span class="wk-none">本周无</span>')
      + '</div></div>';
  }).join('');
}

function showPage(p){
  curPage = p;
  $('#listPage').hidden = p !== 'list';
  $('#weeklyPage').hidden = p !== 'weekly';
  document.querySelectorAll('#pageSeg button').forEach(b =>
    b.setAttribute('aria-pressed', String(b.dataset.page === p)));
  if (p === 'weekly') renderWeekly(); else syncStickyTop();
  $('#lscroll').scrollTop = 0;
}

if (!weekKeys.length){
  $('#pageSeg button[data-page="weekly"]').hidden = true;
} else {
  document.querySelectorAll('#pageSeg button').forEach(b =>
    b.onclick = () => { if (curPage !== b.dataset.page) showPage(b.dataset.page); });
  $('#weekSel').onchange = e => { curWeek = e.target.value; renderWeekly(); };
}