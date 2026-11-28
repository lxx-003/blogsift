/* ---------------- reader ---------------- */
let current = null, mode = 'summary';

function parseHashId(){
  if (!location.hash.startsWith('#/')) return '';
  let id = location.hash.slice(2);
  try { id = decodeURIComponent(id); } catch (e) {}
  return id;
}
function openReader(id, push){
  let wantRaw = false;
  try { id = decodeURIComponent(id); } catch (e) {}
  if (id.endsWith('/raw')) { wantRaw = true; id = id.slice(0, -4); }
  const a = DATA.articles.find(x => x.id === id);
  if (!a) return;
  current = a;
  mode = (a.hasSummary && !wantRaw) ? 'summary' : 'raw';
  $('#rPlat').style.setProperty('--pc', a.platform === 'inbox' ? FROM_MANUAL_COLOR : colorOf(a.platform));
  const rMark = a.platformIcon
    ? '<img class="picon" src="' + esc(a.platformIcon) + '" alt="" width="14" height="14">'
    : '<i></i>';
  $('#rPlat').innerHTML = rMark + '<span>' + esc(displayPlatformName(a)) + '</span>';
  $('#rTitle').textContent = a.headline || a.title;
  $('#rCrumbPlat').textContent = displayPlatformName(a);
  const src = a.linkedUrl || a.url || '';
  $('#rSrc').href = src || '#';
  $('#rSrc').style.display = src ? '' : 'none';
  $('#modeSummary').disabled = !a.hasSummary;
  $('#modeSummary').title = a.hasSummary ? '' : '这篇还没有写总结';
  const qaBtn = $('#modeQa');
  if (qaBtn){
    qaBtn.disabled = !a.hasQa;
    qaBtn.title = a.hasQa ? '' : '这篇还没有问答';
  }
  const tweetBtn = $('#modeTweet');
  if (tweetBtn){
    const hasTweet = !!(a.tweet && a.tweet.trim());
    tweetBtn.hidden = !hasTweet;
    tweetBtn.disabled = !hasTweet;
  }
  $('#reader').hidden = false;
  document.body.classList.add('lock');
  paint();
  if (push !== false && location.hash !== '#/' + id) history.pushState({ id }, '', '#/' + id);
}

function paintSide(){
  const a = current;
  if (!a){ $('#rside').innerHTML = ''; return; }
  const rows = [];
  const pName = displayPlatformName(a);
  const filterP = a.platform === 'inbox' ? FROM_MANUAL : a.platform;
  const filterHref = location.pathname + '?platform=' + encodeURIComponent(filterP);
  rows.push(['平台', '<a class="pname" href="' + esc(filterHref) + '" target="_blank" rel="noopener" title="新标签筛选此来源" style="--pc:'
    + (a.platform === 'inbox' ? FROM_MANUAL_COLOR : colorOf(a.platform)) + '">'
    + articleIcon(a) + '<span class="ptxt">' + esc(pName) + '</span></a>']);
  // 频道单独一行；平台名已含频道名（如 Anthropic Engineering · Engineering）时不重复
  const ch = a.channel ? displayChannel(a.channel) : '';
  if (ch && !pName.toLowerCase().includes(String(ch).toLowerCase())) rows.push(['频道', esc(ch)]);
  rows.push(['发布', esc(a.published || '未注明') + (a.estimated ? ' <span style="color:var(--muted)">（推定）</span>' : '')]);
  if (a.author) rows.push(['作者', esc(a.author)]);
  if (a.metrics){
    const m = a.metrics;
    const act = [m.favorites != null ? '❤️ ' + kfmt(+m.favorites) : '',
      m.retweets != null ? '🔁 ' + kfmt(+m.retweets) : '',
      m.replies != null ? '💬 ' + kfmt(+m.replies) : ''].filter(Boolean).join(' · ');
    if (act) rows.push(['互动', act]);
    if (m.views != null) rows.push(['阅读', '👁 ' + kfmt(+m.views)]);
  }
  rows.push(['篇幅', '原文 ' + kfmt(a.chars) + ' 字符' + (a.summaryChars ? ' · 总结 ' + kfmt(a.summaryChars) + ' 字' : '')]);
  if (a.value) rows.push(['价值', esc(VALUE_LABEL[a.value] || a.value)]);
  const srcUrl = a.linkedUrl || a.url;
  if (srcUrl){
    let host = srcUrl; try { host = new URL(srcUrl).host; } catch(e){}
    rows.push(['来源', esc(host)]);
  }
  if (a.linkedUrl && a.url) rows.push(['推文', '<a href="' + esc(a.url) + '" target="_blank" rel="noopener">打开 X</a>']);
  const openUrl = a.linkedUrl || a.url;
  const hint = mode === 'summary'
    ? '中文总结由 AI 按原文重写，' + kfmt(a.summaryChars) + ' 字，约 3 分钟。'
    : (mode === 'qa'
      ? '按论证骨架抽出的问答：结论、形式化、步骤与边界。'
      : (mode === 'tweet'
        ? '推文原文；外链正文见「原文」Tab。'
        : (a.hasLinked
          ? '此处是外链正文；推文在「推文」Tab。'
          : '正文为脚本自动抽取，可能残留排版噪音。')));
  $('#rside').innerHTML = (a.cover ? '<figure class="scover"><img src="' + esc(a.cover) + '" alt="' + esc(a.headline || a.title) + '" decoding="async" onerror="this.parentNode.remove()"></figure>' : '')
    + '<dl>' + rows.map(([k, v]) => '<dt>' + k + '</dt><dd>' + v + '</dd>').join('') + '</dl>'
    + (openUrl ? '<a class="sbtn" href="' + esc(openUrl) + '" target="_blank" rel="noopener">'
      + (a.linkedUrl ? '打开外链' : '打开原站')
      + '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6M20 4l-8.5 8.5"/><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5"/></svg></a>' : '')
    + '<div class="shint">' + hint + '</div>';
}

function loadRaw(a){
  if ((a._raw != null && !a._rawError) || a._rawLoading) return;
  a._rawLoading = true;
  a._rawError = false;
  fetch(a.rawFile)
    .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.text(); })
    .then(t => { a._raw = t; })
    .catch(() => { a._raw = ''; a._rawError = true; })
    .finally(() => {
      a._rawLoading = false;
      if (current === a && mode === 'raw') paint();
    });
}

function paint(){
  const a = current;
  if (!a) return;
  $('#modeSummary').setAttribute('aria-pressed', mode === 'summary');
  const qaBtn = $('#modeQa');
  if (qaBtn) qaBtn.setAttribute('aria-pressed', mode === 'qa');
  $('#modeRaw').setAttribute('aria-pressed', mode === 'raw');
  const tweetBtn = $('#modeTweet');
  if (tweetBtn) tweetBtn.setAttribute('aria-pressed', mode === 'tweet');
  $('#rNotice').hidden = mode === 'summary' || mode === 'qa';
  $('#rdoc').className = 'doc' + (mode === 'qa' ? ' qa' : '') + (mode !== 'summary' && mode !== 'qa' ? ' raw' : '');
  let body;
  if (mode === 'summary') body = a.summary;
  else if (mode === 'qa') body = a.qa || '';
  else if (mode === 'tweet') body = a.tweet || '';
  else if (a._rawError) body = '_（原文加载失败，请打开原站查看）_';
  else if (a._raw != null) body = a._raw;
  else {
    loadRaw(a);
    body = '_原文加载中…_';
  }
  // 问答稿多为 # 小节；压成 ## 以复用总结页子标题的强调底色
  if (mode === 'qa' && body){
    body = String(body).replace(/^#{1}\s+/gm, '## ');
  }
  let html = md(body || '_（无内容）_');
  if (mode === 'summary' && a.cover){
    const fig = '<figure class="rcover"><img src="' + esc(a.cover) + '" alt="' + esc(a.headline || a.title) + '" decoding="async" onerror="this.parentNode.remove()"></figure>';
    html = html.includes('</h1>') ? html.replace('</h1>', '</h1>' + fig) : fig + html;
  }
  $('#rdoc').innerHTML = html;
  paintSide();
  $('#rscroll').scrollTop = 0;
  $('#progress').style.transform = 'scaleX(0)';
  syncBarTitle();
  document.title = (a.headline || a.title) + ' · 博客聚合';
}

function closeReader(){
  if (!current) return;
  const lastId = current.id;
  current = null;
  $('#reader').hidden = true;
  document.body.classList.remove('lock');
  document.title = '博客聚合 · 3 分钟读一篇';
  if (location.hash) history.pushState({}, '', location.pathname + location.search);
  markJustRead(lastId);
}

// 回到列表后定位并短暂高亮刚读过的卡片，避免「刚才读到哪」迷路
function markJustRead(id){
  const card = $('#grid').querySelector('.card[data-id="' + CSS.escape(id) + '"]');
  if (!card) return;
  const r = card.getBoundingClientRect();
  if (r.top < 80 || r.bottom > innerHeight) card.scrollIntoView({ block: 'center' });
  card.classList.remove('just-read');
  void card.offsetWidth;
  card.classList.add('just-read');
  setTimeout(() => card.classList.remove('just-read'), 1800);
}

$('#rHome').onclick = e => { e.preventDefault(); closeReader(); };
$('#modeSummary').onclick = () => { mode = 'summary'; paint(); };
if ($('#modeQa')) $('#modeQa').onclick = () => { mode = 'qa'; paint(); };
$('#modeRaw').onclick = () => { mode = 'raw'; paint(); };
if ($('#modeTweet')) $('#modeTweet').onclick = () => { mode = 'tweet'; paint(); };
$('#rscroll').addEventListener('scroll', e => {
  const el = e.target;
  const max = el.scrollHeight - el.clientHeight;
  $('#progress').style.transform = 'scaleX(' + (max > 0 ? (el.scrollTop / max) : 0) + ')';
  syncBarTitle();
});

// 顶栏标题与正文 H1 重复：H1 滚出顶栏后才淡入
function syncBarTitle(){
  const h1 = $('#rdoc').querySelector('h1');
  const past = h1 ? h1.getBoundingClientRect().bottom < 58 : $('#rscroll').scrollTop > 80;
  $('#reader').classList.toggle('past-h1', past);
}

