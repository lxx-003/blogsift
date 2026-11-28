/* ---------------- list ---------------- */
function renderStats(){
  $('#footBuild').textContent = '构建于 ' + DATA.build;
}

function platformGroupOf(id){
  if (!id || id === 'inbox') return '';
  if (id.startsWith('x_')) return 'group:x';
  if (id.startsWith('wechat_')) return 'group:wechat';
  return 'group:blog';
}

/* 联动计数（faceted）：每个维度的计数都按「其余条件」实时算，
   否则选了干货再看 Manus 写 48、点进去只有 13，像是两个筛选没叠加 */
function matchPlatform(a){
  if (state.platform === 'all') return true;
  if (state.platform === FROM_MANUAL) return isManualCollect(a);
  const g = GROUP_META[state.platform];
  if (g) return g.test(a.platform);
  return a.platform === state.platform;
}
/* 搜索索引现算并缓存：只覆盖内联字段（原文按需加载，不进索引） */
function searchIndex(a){
  if (a._si == null){
    a._si = stripMd([a.title, a.headline, a.digest, a.summary, a.tweet].filter(Boolean).join(' ')).toLowerCase();
  }
  return a._si;
}
function matchBase(a, skip){
  const q = state.q.trim().toLowerCase();
  return (skip === 'p' || matchPlatform(a))
    && (skip === 'v' || matchValue(a))
    && (!q || searchIndex(a).includes(q));
}
function facetCounts(){
  const v = { signal: 0, pulse: 0, noise: 0, all: 0 }, p = {};
  let pAll = 0;
  DATA.articles.forEach(a => {
    if (matchBase(a, 'v')){ v.all++; if (a.value in v) v[a.value]++; }
    if (matchBase(a, 'p')){
      pAll++;
      if (a.platform !== 'inbox') p[a.platform] = (p[a.platform] || 0) + 1;
      const gid = platformGroupOf(a.platform);
      if (gid) p[gid] = (p[gid] || 0) + 1;
      if (isManualCollect(a)) p[FROM_MANUAL] = (p[FROM_MANUAL] || 0) + 1;
    }
  });
  return { v, p, pAll };
}
function renderFacets(){ const f = facetCounts(); renderValueChips(f); renderChips(f); }

function renderValueChips(f){
  const counts = f.v;
  const order = ['signal', 'pulse', 'noise', 'all'];
  const rail = $('#valueChips');
  if (!rail) return;
  rail.innerHTML = order.map(v => {
    const on = state.value === v;
    return '<button data-v="' + v + '" aria-pressed="' + on + '"' + (!on && !counts[v] ? ' disabled' : '') + '>'
      + VALUE_LABEL[v] + '<span class="n">' + counts[v] + '</span></button>';
  }).join('');
  rail.querySelectorAll('button[data-v]').forEach(b => b.onclick = () => {
    state.value = b.dataset.v;
    renderFacets(); renderList();
  });
}

function chipColor(id){
  if (id === FROM_MANUAL) return FROM_MANUAL_COLOR;
  return colorOf(id);
}
function platIcon(p){
  const src = (p && p.icon) || '';
  if (!src) return '<span class="dot"></span>';
  return '<img class="picon" src="' + esc(src) + '" alt="" width="14" height="14" loading="lazy" decoding="async">';
}
function articleIcon(a){
  const src = (a && a.platformIcon) || '';
  if (!src) return '<i></i>';
  return '<img class="picon" src="' + esc(src) + '" alt="" width="14" height="14" loading="lazy" decoding="async">';
}
function chipHTML(p, sel, n){
  const on = p.id === sel;
  return '<button class="chip" data-p="' + p.id + '" aria-pressed="' + on + '"' + (!on && !n ? ' disabled' : '')
    + ' style="--pc:' + chipColor(p.id) + '">' + platIcon(p)
    + '<span class="nm">' + esc(p.name) + '</span> <span class="n">' + n + '</span></button>';
}

const CHEV = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M6 9l6 6 6-6"/></svg>';
function renderChips(f){
  const sel = state.platform;
  const isFrom = sel === FROM_MANUAL;
  const isGroup = !!GROUP_META[sel];
  const selP = (sel === 'all' || isFrom || isGroup) ? null : DATA.platforms.find(p => p.id === sel);
  const wasOpen = !!($('#srcmenu') && !$('#srcmenu').hidden);
  const blogs = DATA.platforms.filter(p => GROUP_META['group:blog'].test(p.id));
  const xs = DATA.platforms.filter(p => GROUP_META['group:x'].test(p.id));
  const wechats = DATA.platforms.filter(p => GROUP_META['group:wechat'].test(p.id));
  /* inbox 不单独列源，并进「手动收藏」 */
  const inboxPlat = DATA.platforms.find(p => p.id === 'inbox');
  const froms = [{ id: FROM_MANUAL, name: FROM_MANUAL_NAME, icon: (inboxPlat && inboxPlat.icon) || 'icons/inbox.svg' }];
  const group = (gid, list) => {
    if (!list.length) return '';
    const meta = GROUP_META[gid];
    const on = sel === gid;
    const n = f.p[gid] || 0;
    return '<button type="button" class="grp" data-p="' + gid + '" aria-pressed="' + on + '"'
      + (!on && !n ? ' disabled' : '') + ' title="筛选整组：' + esc(meta.name) + '">'
      + esc(meta.name) + '<span class="n">' + n + '</span></button>'
      + list.map(p => chipHTML(p, sel, f.p[p.id] || 0)).join('');
  };

  const activeName = isFrom ? FROM_MANUAL_NAME
    : (isGroup ? GROUP_META[sel].name : (selP ? selP.name : ''));
  const activePc = isFrom ? chipColor(FROM_MANUAL) : (selP ? chipColor(selP.id) : '');
  const activeIcon = (isFrom || isGroup) ? '<span class="dot"></span>' : platIcon(selP);
  const hasActive = isFrom || isGroup || !!selP;
  const btn = hasActive
    ? '<button class="srcbtn on" id="moreBtn" aria-expanded="false" aria-controls="srcmenu"'
      + (activePc ? ' style="--pc:' + activePc + '"' : '') + '>'
      + activeIcon + esc(activeName) + '</button>'
      + '<button class="srcclear" id="srcClear" title="清除来源筛选" aria-label="清除来源筛选"'
      + (activePc ? ' style="--pc:' + activePc + '"' : '') + '>'
      + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg></button>'
    : '<button class="srcbtn" id="moreBtn" aria-expanded="false" aria-controls="srcmenu">'
      + '<span class="k">来源</span>全部 ' + CHEV + '</button>';

  const rail = $('#chips');
  rail.innerHTML = btn
    + '<div class="srcmenu" id="srcmenu" hidden>'
    + '<button class="chip" data-p="all" aria-pressed="' + (sel === 'all') + '"><span class="nm">全部来源</span> <span class="n">' + f.pAll + '</span></button>'
    + group('group:blog', blogs) + group('group:x', xs) + group('group:wechat', wechats)
    + (froms.length ? '<div class="grp" aria-hidden="true" style="cursor:default;pointer-events:none">入库方式</div>'
      + froms.map(p => chipHTML(p, sel, f.p[p.id] || 0)).join('') : '')
    + '</div>';
  const pick = b => {
    const p = b.dataset.p;
    // 再点当前项视为取消勾选 → 全部来源
    state.platform = (p !== 'all' && p === state.platform) ? 'all' : p;
    syncPlatformUrl();
    closeMenu();
    renderFacets(); renderList();
  };
  rail.querySelectorAll('.chip[data-p]').forEach(b => b.onclick = () => pick(b));
  rail.querySelectorAll('.grp[data-p]').forEach(b => {
    b.onclick = () => pick(b);
    if (b.disabled) b.onclick = null;
  });
  const clear = $('#srcClear');
  if (clear) clear.onclick = e => {
    e.stopPropagation();
    state.platform = 'all';
    syncPlatformUrl();
    renderFacets(); renderList();
  };
  const more = $('#moreBtn');
  more.onclick = e => {
    e.stopPropagation();
    const m = $('#srcmenu');
    const open = m.hidden;
    m.hidden = !open;
    more.setAttribute('aria-expanded', String(open));
    if (open) placeMenu();
  };
  if (wasOpen){ $('#srcmenu').hidden = false; more.setAttribute('aria-expanded', 'true'); placeMenu(); }
}

function hl(text, q){
  const t = esc(text);
  if (!q) return t;
  try {
    const re = new RegExp('(' + q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ')', 'gi');
    return t.replace(re, '<mark>$1</mark>');
  } catch(e){ return t; }
}

function matchValue(a){
  if (state.value === 'all') return true;
  // 未打标的先留在「全部」；干货视图只收明确 signal（试跑阶段）
  return (a.value || '') === state.value;
}

function visible(){
  let list = DATA.articles.filter(a => matchBase(a));
  const by = {
    new:  (a, b) => (b.published || '').localeCompare(a.published || ''),
    old:  (a, b) => (a.published || '9').localeCompare(b.published || '9'),
    long: (a, b) => b.chars - a.chars,
    short:(a, b) => a.chars - b.chars,
  }[state.sort];
  return list.sort(by);
}

function cardHTML(a, q, idx, withDate){
  const sc = a.summaryChars || 0;
  const pname = displayPlatformName(a);
  const initial = esc(pname.replace(/^X\s*·\s*/, ''));
  const mins = sc ? Math.max(1, Math.round(sc / 450)) : 0;
  const badges = [];
  // 只标例外：价值只在「全部」视图里有区分度；「已总结」是常态，只标「待总结」
  if (a.value && state.value === 'all') badges.push('<span class="badge">' + esc(VALUE_LABEL[a.value] || a.value) + '</span>');
  if (!a.hasSummary) badges.push('<span class="badge todo">待总结</span>');
  const pc = a.platform === 'inbox' ? FROM_MANUAL_COLOR : colorOf(a.platform);
  return '<article class="card' + (a.cover ? '' : ' no-cover') + '" data-id="' + esc(a.id) + '" style="--pc:' + pc + ';animation-delay:' + Math.min(idx * 22, 300) + 'ms">'
    + '<div class="cover' + (a.cover ? ' has' : '') + '"' + (a.cover ? '' : ' aria-hidden="true"') + '>'
    +   '<div class="ph"><b>' + initial + '</b></div>'
    +   (a.cover ? '<img src="' + esc(a.cover) + '" alt="' + esc(a.headline || a.title) + '" loading="' + (idx < 4 ? 'eager' : 'lazy') + '" decoding="async" onerror="this.parentNode.classList.remove(\'has\');this.remove()">' : '')
    + '</div>'
    + '<div class="card-body">'
    +   '<div class="card-top">'
    +     '<span class="pname">' + articleIcon(a) + esc(pname) + '</span>'
    +     (a.channel ? '<span class="chan">' + esc(displayChannel(a.channel)) + '</span>' : '')
    +     (a.hasLinked ? '<span class="linked" title="推文附带外链正文"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/></svg>外链</span>' : '')
    +     (withDate ? '<time>' + esc(a.published || '未注明') + (a.estimated ? '*' : '') + '</time>' : '')
    +   '</div>'
    +   '<h2>' + hl(a.headline || a.title, q) + '</h2>'
    +   (a.subtitle ? '<p class="orig" title="' + esc(a.subtitle) + '">' + hl(a.subtitle, q) + '</p>' : '')
    +   (a.body ? '<p class="digest">' + hl(a.body, q) + '</p>' : '')
    +   '<div class="card-foot">'
    +     (mins ? '<span>读约 ' + mins + ' 分钟</span><span class="sep"></span>' : '')
    +     '<span class="rt">原文 ' + kfmt(a.chars) + (sc ? ' <span class="arrow">→</span> 总结 ' + kfmt(sc) : '') + ' 字</span>'
    +     (badges.length ? '<span class="badges">' + badges.join('') + '</span>' : '')
    +   '</div>'
    + '</div>'
    + '</article>';
}

function paintViewBtn(){
  const n = DATA.articles.filter(a => a.cover).length;
  document.querySelectorAll('#viewSeg button').forEach(b => {
    b.setAttribute('aria-pressed', String(b.dataset.view === state.view));
    if (b.dataset.view === 'media') b.title = n ? '图文卡片（' + n + ' 篇有封面）' : '图文卡片（暂无封面，显示占位）';
  });
}

const WEEK = ['周日','周一','周二','周三','周四','周五','周六'];
function dayKey(a){ return a.published || '0000-00-00'; }

function dayHead(key, count, estimated, withYear){
  const m = key.match(/^(\d{4})-(\d{2})-(\d{2})$/);
  let date = '<span class="d">日期不详</span>', wd = '';
  if (m){
    const dt = new Date(key + 'T00:00:00');
    wd = isNaN(dt) ? '' : WEEK[dt.getDay()];
    date = '<span class="d">'
      + (withYear ? '<span class="yr">' + m[1] + '</span>' : '') + Number(m[2]) + '月' + Number(m[3]) + '日</span>';
  }
  return '<header class="dayhead">' + date + '<span class="dm">'
    + (wd ? '<span>' + wd + '</span><i class="sep"></i>' : '')
    + '<span>' + count + ' 篇</span>'
    + (estimated ? '<i class="sep"></i><span title="发布日期由脚本推定">推定</span>' : '')
    + '</span></header>';
}

function bindCards(){
  $('#grid').querySelectorAll('.card').forEach(c => c.onclick = () => openReader(c.dataset.id));
}

function renderList(){
  const list = visible();
  const q = state.q.trim();
  $('#empty').hidden = list.length > 0;
  if (!list.length){ $('#grid').innerHTML = ''; return; }

  // 篇幅排序：平铺，不分组
  if (state.sort === 'long' || state.sort === 'short'){
    $('#grid').innerHTML = '<div class="cards">'
      + list.map((a, i) => cardHTML(a, q, i, true)).join('') + '</div>';
    bindCards();
    return;
  }

  // 按天分组
  const groups = [];
  list.forEach(a => {
    const key = dayKey(a);
    const last = groups[groups.length - 1];
    if (last && last.key === key) last.items.push(a);
    else groups.push({ key, items: [a] });
  });

  let prevYM = null, seen = 0;
  $('#grid').innerHTML = groups.map(g => {
    const ym = g.key.slice(0, 7);
    const html = '<section class="daygroup">'
      + dayHead(g.key, g.items.length, g.items.some(a => a.estimated), ym !== prevYM)
      + '<div class="cards">' + g.items.map(a => cardHTML(a, q, seen++, false)).join('') + '</div>'
      + '</section>';
    prevYM = ym;
    return html;
  }).join('');
  bindCards();
}

