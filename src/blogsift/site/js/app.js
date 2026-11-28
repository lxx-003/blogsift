// build.py 拼接顺序：本段 → js/md.js → 状态段 → js/list.js + js/weekly.js + js/reader.js → 事件段。
// 下面两行标记会被替换掉，不要删。
/* ---------------- utils ---------------- */
const $ = (s, r) => (r || document).querySelector(s);
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const PLAT_COLOR = {
  anthropic:  '#b8532f',
  claude:     '#8f3b1f',
  claude_dev: '#c9713a',
  x_anthropic:'#d98a4a',
  manus:      '#3f7080',
  openhands:  '#2f6f6f',
  openai:     '#3a4a42',
  llamaindex: '#6e4b86',
  perplexity: '#1a6a8a',
  kimi:       '#1f4f7a',
  cursor:     '#3f6cc0',
  x_cursor:   '#5b4b8a',
  devin:      '#5b3f7a',
  x_cognition:'#7a5f9a',
  langchain:  '#2f7d5d',
  x_langchain:'#4a9c78',
  crewai:     '#8a3d63',
  x_crewai:   '#a85c82',
  replit:     '#a86a1f',
  x_openai:   '#3c4a3f',
};
const colorOf = p => PLAT_COLOR[p] || '#8a8a8a';

function kfmt(n){
  if (!n) return '—';
  if (n < 1000) return String(n);
  if (n >= 1e6) return (n / 1e6).toFixed(1) + 'm';
  return (n / 1000).toFixed(n < 10000 ? 1 : 0) + 'k';
}
const stripMd = s => s.replace(/\n#{1,6}\s/g,' ').replace(/[*_`|>#-]/g,' ').replace(/\s+/g,' ').trim();

/*__APP_MD__*/
const initView = (() => {
  let v = new URLSearchParams(location.search).get('view');
  if (v !== 'media' && v !== 'grid') v = null;
  // 默认图文（带封面）；localStorage 用 v2 key，避免旧默认 grid 把人锁死
  if (!v) { try { v = localStorage.getItem('blog-view-v2') || localStorage.getItem('blog-view'); } catch(e){} }
  if (v !== 'grid') v = 'media';
  document.documentElement.dataset.view = v;
  return v;
})();

const VALUE_LABEL = { signal: '干货', pulse: '动态', noise: '噪音', all: '全部' };
/* 入库通道筛（正交于平台）：inbox 单篇或带 meta.from 的文章 → 手动收藏 */
const FROM_MANUAL = 'from:manual';
const FROM_MANUAL_NAME = '手动收藏';
const FROM_MANUAL_COLOR = '#5b7c99'; /* 与平台色盘区分的中性蓝灰 */

/* ?platform=<id>：新标签打开首页并按来源筛选（阅读页侧栏平台点进） */
const initPlatform = (() => {
  const p = new URLSearchParams(location.search).get('platform');
  if (!p || p === 'all') return 'all';
  if (p === FROM_MANUAL || p.startsWith('group:') || p.startsWith('from:')) return p;
  if ((DATA.platforms || []).some(x => x.id === p)) return p;
  return 'all';
})();

/* 筛选变更写回 URL，否则刷新会按旧 ?platform= 复活 */
function syncPlatformUrl(){
  const u = new URL(location.href);
  if (!state.platform || state.platform === 'all') u.searchParams.delete('platform');
  else u.searchParams.set('platform', state.platform);
  const next = u.pathname + u.search + u.hash;
  if (next === location.pathname + location.search + location.hash) return;
  history.replaceState(history.state, '', next);
}

/* ---------------- state ---------------- */
const state = { q: '', platform: initPlatform, value: 'signal', sort: 'new', view: initView };
const GROUP_META = {
  /* inbox 单篇并入「手动收藏」，不进博客组 */
  'group:blog': { name: '博客', test: id => !!id && id !== 'inbox' && !id.startsWith('x_') && !id.startsWith('wechat_') },
  'group:x': { name: 'X 账号', test: id => id.startsWith('x_') },
  'group:wechat': { name: '公众号', test: id => id.startsWith('wechat_') },
};
function isManualCollect(a){
  return a.platform === 'inbox' || !!a.fromType;
}
function displayPlatformName(a){
  if (a.platform === 'inbox') return FROM_MANUAL_NAME;
  return a.platformName || '';
}
function displayChannel(ch){
  if (!ch) return '';
  if (ch === 'mp' || ch === '公众号') return '微信公众号';
  return ch;
}


/*__APP_REST__*/
/* ---------------- events ---------------- */
let timer = null;
$('#q').addEventListener('input', e => {
  state.q = e.target.value;
  clearTimeout(timer);
  timer = setTimeout(() => { renderFacets(); renderList(); }, 90);
});
$('#sort').addEventListener('change', e => { state.sort = e.target.value; renderList(); });
document.querySelectorAll('#viewSeg button').forEach(b => b.onclick = () => {
  if (state.view === b.dataset.view) return;
  state.view = b.dataset.view;
  document.documentElement.dataset.view = state.view;
  try {
    localStorage.setItem('blog-view-v2', state.view);
    localStorage.setItem('blog-view', state.view); // 兼容旧 key
  } catch(e){}
  paintViewBtn();
  renderList();
  syncStickyTop();
});
document.addEventListener('keydown', e => {
  const typing = /input|textarea|select/i.test((e.target.tagName || ''));
  if (e.key === 'Escape'){
    const menu = $('#srcmenu');
    if (menu && !menu.hidden) closeMenu();
    else if (current) closeReader();
    else if (typing){ e.target.value = ''; state.q = ''; e.target.blur(); renderFacets(); renderList(); }
    return;
  }
  if (e.key === '/' && !typing && !current){ e.preventDefault(); $('#q').focus(); }
});
document.addEventListener('click', e => {
  const wrap = document.querySelector('.moresrc');
  if (wrap && !wrap.contains(e.target)) closeMenu();
});
window.addEventListener('popstate', () => {
  const id = parseHashId();
  if (id) openReader(id, false); else closeReader();
});

/* 日期分组标题要贴在工具条下方；顶栏已在 .lscroll 外，sticky 只相对工具条高度。
   工具条高度随平台数与换行变化，硬编码 top 会压到工具条底下，所以实测后回写。 */
function syncStickyTop(){
  const tb = document.querySelector('.toolbar');
  if (!tb) return;
  document.documentElement.style.setProperty('--sticky-top', (tb.offsetHeight + 4) + 'px');
}
/* 「更多」下拉：窄屏靠 JS 把面板夹在视口内，避免被右边缘截断 */
function closeMenu(){
  const m = $('#srcmenu'), b = $('#moreBtn');
  if (!m || m.hidden) return;
  m.hidden = true;
  b.setAttribute('aria-expanded', 'false');
}
function placeMenu(){
  const m = $('#srcmenu'), b = $('#moreBtn');
  if (!m || m.hidden) return;
  const r = b.getBoundingClientRect();
  const left = Math.min(Math.max(8, r.left), Math.max(8, window.innerWidth - m.offsetWidth - 8));
  m.style.left = (left - r.left) + 'px';
}
function render(){ renderFacets(); renderStats(); renderList(); paintViewBtn(); if (current) paintSide(); syncStickyTop(); }
render();
window.addEventListener('resize', () => { syncStickyTop(); placeMenu(); });
{ const boot = parseHashId(); if (boot) openReader(boot, false); }
