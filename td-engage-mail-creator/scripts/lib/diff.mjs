// 承認用の差分の要約。Engage の HTML は 1 行に詰まっていることが多いので、
// 行の差分ではなく「表示される文」「リンク」「画像」の増減で見せる。

// HTML を、表示される文の並び（ブロックごと 1 行）にする
export function visibleLines(html) {
  return (html || '')
    .replace(/<(style|script|head)[\s\S]*?<\/\1>/gi, '')
    .replace(/<br\s*\/?>/gi, '\n')
    .replace(/<\/(p|div|tr|td|th|h[1-6]|li|table)>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"')
    .split('\n').map((l) => l.replace(/\s+/g, ' ').trim()).filter(Boolean);
}

const plainLines = (t) => (t || '').split(/\r?\n/).map((l) => l.trimEnd()).filter((l) => l.trim());

// タグの属性を先頭から順に読み、指定の名前の値を返す（別の属性値の中の「href=」を拾わない）。
// 値は開いた引用符と同じ引用符で閉じる（中の Liquid に別の引用符があってもよい）。引用符なしも読む
const attrValue = (tag, name) => {
  const re = /\s([^\s=>/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g;
  const attrsText = tag.replace(/^<\w+/, '');
  let m = re.exec(attrsText);
  while (m) {
    if (m[1].toLowerCase() === name) return m[2] ?? m[3] ?? m[4] ?? null;
    m = re.exec(attrsText);
  }
  return null;
};
const tags = (html, name) => (html || '').match(new RegExp(`<${name}\\b(?:"[^"]*"|'[^']*'|[^'">])*>`, 'gi')) || [];
const links = (html) => tags(html, 'a').map((t) => attrValue(t, 'href')).filter(Boolean);
const images = (html) => tags(html, 'img').map((t) => attrValue(t, 'src')).filter(Boolean);

// 多重集合の差（増えたもの・減ったもの）
function bagDiff(before, after) {
  const count = (arr) => arr.reduce((m, x) => m.set(x, (m.get(x) || 0) + 1), new Map());
  const b = count(before); const a = count(after);
  const added = []; const removed = [];
  for (const [k, n] of a) for (let i = 0; i < n - (b.get(k) || 0); i += 1) added.push(k);
  for (const [k, n] of b) for (let i = 0; i < n - (a.get(k) || 0); i += 1) removed.push(k);
  return { added, removed };
}

// 行の差分（LCS）。長すぎるときは多重集合の差で代用する
export function lineDiff(before, after, limit = 1500) {
  if (before.length * after.length > limit * limit) {
    const { added, removed } = bagDiff(before, after);
    return [...removed.map((t) => ({ op: '-', t })), ...added.map((t) => ({ op: '+', t }))];
  }
  const n = before.length; const m = after.length;
  const dp = Array.from({ length: n + 1 }, () => new Int32Array(m + 1));
  for (let i = n - 1; i >= 0; i -= 1) for (let j = m - 1; j >= 0; j -= 1) {
    dp[i][j] = before[i] === after[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
  }
  const out = []; let i = 0; let j = 0;
  while (i < n && j < m) {
    if (before[i] === after[j]) { i += 1; j += 1; } else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push({ op: '-', t: before[i] }); i += 1; } else { out.push({ op: '+', t: after[j] }); j += 1; }
  }
  while (i < n) { out.push({ op: '-', t: before[i] }); i += 1; }
  while (j < m) { out.push({ op: '+', t: after[j] }); j += 1; }
  return out;
}

export function summarize(before, after) {
  const b = before || { subject: '', preheader: null, html: '', plaintext: null };
  const field = (k) => ({ changed: (b[k] ?? '') !== (after[k] ?? ''), before: b[k] ?? null, after: after[k] ?? null });
  return {
    subject: field('subject'),
    preheader: field('preheader'),
    html: { changed: (b.html || '') !== (after.html || ''), beforeBytes: Buffer.byteLength(b.html || ''), afterBytes: Buffer.byteLength(after.html || '') },
    plaintext: { changed: (b.plaintext ?? '') !== (after.plaintext ?? '') },
    text: lineDiff(visibleLines(b.html), visibleLines(after.html)),
    plainText: lineDiff(plainLines(b.plaintext), plainLines(after.plaintext)),
    links: bagDiff(links(b.html), links(after.html)),
    images: bagDiff(images(b.html), images(after.html)),
  };
}

export const anyChange = (s) => s.subject.changed || s.preheader.changed || s.html.changed || s.plaintext.changed;
