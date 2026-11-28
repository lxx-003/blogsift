/* ---------------- markdown ---------------- */
const inlCache = {};
function inline(src){
  if (inlCache[src]) return inlCache[src];
  const codes = [], links = [];
  let s = esc(src);
  s = s.replace(/`([^`]+)`/g, (_, a) => { codes.push(a); return '\u0001' + (codes.length-1) + '\u0001'; });
  s = s.replace(/\[([^\]]*)\]\(([^)\s]+)(?:\s+&quot;[^&]*&quot;)?\)/g, (_, t, h) => {
    links.push('<a href="' + h + '" target="_blank" rel="noopener">' + (t || h) + '</a>');
    return '\u0002' + (links.length-1) + '\u0002';
  });
  s = s.replace(/(^|[\s（(>：])(https?:\/\/[^\s<）)]+)/g, (_, p, u) =>
    p + '<a href="' + u + '" target="_blank" rel="noopener">' + u + '</a>');
  s = s.replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>');
  s = s.replace(/(^|[^*\w])\*([^*\n]+)\*/g, '$1<em>$2</em>');
  s = s.replace(/~~([^~\n]+)~~/g, '<del>$1</del>');
  s = s.replace(/\u0001(\d+)\u0001/g, (_, i) => '<code>' + codes[i] + '</code>');
  s = s.replace(/\u0002(\d+)\u0002/g, (_, i) => links[i]);
  return (inlCache[src] = s);
}

function md(src){
  const lines = String(src || '').replace(/\r\n?/g, '\n').split('\n');
  const blank = l => !l.trim();
  const startBlock = l => /^\s*(#{1,6}\s|>|[-*+]\s+|\d+[.)]\s+|```)/.test(l);
  let out = '', i = 0;

  while (i < lines.length){
    const line = lines[i];
    if (blank(line)) { i++; continue; }

    // fenced code
    if (/^\s*```/.test(line)){
      const buf = []; i++;
      while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) buf.push(lines[i++]);
      i++;
      out += '<pre><code>' + esc(buf.join('\n')) + '</code></pre>';
      continue;
    }
    // heading
    let m = line.match(/^(#{1,6})\s+(.+?)\s*#*\s*$/);
    if (m){
      const lv = Math.min(m[1].length, 4);
      const n = lv === 2 && (
        m[2].match(/^(\d{1,2})[.、]\s*(.+)$/) ||
        m[2].match(/^Q(\d{1,2})[:：]\s*(.+)$/i)
      );
      const body = n ? '<span class="hn">'+n[1].padStart(2, '0')+'</span>'+inline(n[2]) : inline(m[2]);
      out += '<h'+lv+'>'+body+'</h'+lv+'>'; i++; continue;
    }
    // hr
    if (/^\s*([-*_])\s*(\1\s*){2,}$/.test(line)){ out += '<hr>'; i++; continue; }
    // table
    if (line.includes('|') && i+1 < lines.length && /^\s*\|?[\s:|-]*-[\s:|-]*\|?\s*$/.test(lines[i+1])){
      const cells = row => row.replace(/^\s*\|/, '').replace(/\|\s*$/, '').split('|').map(c => c.trim());
      const head = cells(line); i += 2;
      const rows = [];
      while (i < lines.length && lines[i].includes('|') && !blank(lines[i])) rows.push(cells(lines[i++]));
      if (head.join('|') === '项|值') continue;
      out += '<div class="tbl"><table><thead><tr>' + head.map(c => '<th>'+inline(c)+'</th>').join('') + '</tr></thead><tbody>' +
        rows.map(r => '<tr>' + r.map(c => '<td>'+inline(c)+'</td>').join('') + '</tr>').join('') +
        '</tbody></table></div>';
      continue;
    }
    // blockquote
    if (/^\s*>/.test(line)){
      const buf = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, ''));
      if (/^\*\*一句话\*\*/.test(buf[0] || '')) continue;
      out += '<blockquote>' + md(buf.join('\n')) + '</blockquote>';
      continue;
    }
    // ordered list
    if (/^\s*\d+[.)]\s+/.test(line)){
      const items = [];
      while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])){
        items.push(lines[i++].replace(/^\s*\d+[.)]\s+/, ''));
        while (i < lines.length && /^\s{2,}\S/.test(lines[i])) items[items.length-1] += ' ' + lines[i++].trim();
      }
      out += '<ol>' + items.map(t => '<li>'+inline(t)+'</li>').join('') + '</ol>';
      continue;
    }
    // unordered list
    if (/^\s*[-*+]\s+/.test(line)){
      const items = [];
      while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])){
        items.push(lines[i++].replace(/^\s*[-*+]\s+/, ''));
        while (i < lines.length && /^\s{2,}\S/.test(lines[i])) items[items.length-1] += ' ' + lines[i++].trim();
      }
      out += '<ul>' + items.map(t => '<li>'+inline(t)+'</li>').join('') + '</ul>';
      continue;
    }
    // paragraph
    const buf = [];
    while (i < lines.length && !blank(lines[i]) && !startBlock(lines[i])) buf.push(lines[i++]);
    if (!buf.length) { i++; continue; }
    out += '<p>' + inline(buf.join(' ')) + '</p>';
  }
  return out;
}

