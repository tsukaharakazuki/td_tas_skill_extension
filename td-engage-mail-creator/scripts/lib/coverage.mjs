// 元の HTML と、ブロックから作り直した HTML を比べ、落ちた文言・リンク・画像・差し込みを見つける。
// AI が HTML を読んで design.json に直したときの取りこぼしを、blockize で止めるための検査。
// ヒューリスティック。色・余白・フォント・配置は比べない（近似として別途報告する）。
// 比べないもの: コメント・<head>・<style>・<script>・<title>・display:none の要素（プリヘッダー用の隠し文字など）。
// Node 専用（エディタには埋め込まない）。

const LIQUID = /{{[\s\S]*?}}|{%[\s\S]*?%}/g;
const BLOCK_TAG = /^(br|p|div|tr|td|th|li|ul|ol|h[1-6]|table|section|article|header|footer|blockquote|hr)$/i;
const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

export function decodeEntities(s) {
  return String(s).replace(/&(#[xX][0-9a-fA-F]+|#\d+|[a-zA-Z]+);/g, (m, e) => {
    if (e[0] === '#') {
      const cp = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return cp > 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : m;
    }
    const k = e.toLowerCase();
    return Object.prototype.hasOwnProperty.call(NAMED, k) ? NAMED[k] : m;
  });
}

// 表示されない部分を取り除く（コメント・head・style・script・title・display:none の要素）
export function visibleHtml(html) {
  return String(html)
    .replace(/<!--[\s\S]*?-->/g, ' ')
    .replace(/<head\b[\s\S]*?<\/head\s*>/gi, ' ')
    .replace(/<(script|style|title)\b[\s\S]*?<\/\1\s*>/gi, ' ')
    .replace(/<([a-z][a-z0-9]*)\b[^>]*\bstyle\s*=\s*(["'])[^"']*display\s*:\s*none[^"']*\2[^>]*>[\s\S]*?<\/\1\s*>/gi, ' ');
}

// 比べる文字の並び。差し込みと装飾タグを除き、ブロック要素の境目を改行にする
export function plainText(html) {
  const body = visibleHtml(html).replace(LIQUID, '');
  return decodeEntities(body.replace(/<\/?([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>/g, (tag, name) => (BLOCK_TAG.test(name) ? '\n' : '')));
}

const squash = (s) => String(s).replace(/\s+/g, '');

function attrValues(html, name) {
  const out = [];
  const re = new RegExp(`\\s${name}\\s*=\\s*(?:"([^"]*)"|'([^']*)')`, 'gi');
  for (let m = re.exec(html); m; m = re.exec(html)) out.push(decodeEntities(m[1] ?? m[2]).trim());
  return out.filter(Boolean);
}

function tally(list) {
  const m = new Map();
  for (const t of list) m.set(t, (m.get(t) || 0) + 1);
  return m;
}

// 元にあって変換後に無いものを返す。文言は行（ブロックの境目）ごとに、空白を除いて部分一致で比べる。
export function checkCoverage(originalHtml, renderedHtml) {
  const renderedText = squash(plainText(renderedHtml));
  // 報告には原文の行（空白を整えたもの）を出し、比べるときは空白を除いた形を使う
  const lines = plainText(originalHtml).split('\n')
    .map((l) => ({ raw: l.trim().replace(/\s+/g, ' '), key: squash(l) }))
    .filter((l) => l.key.length >= 2);
  const seen = new Set();
  const uniqueLines = lines.filter((l) => (seen.has(l.key) ? false : seen.add(l.key)));
  const text = uniqueLines.filter((l) => !renderedText.includes(l.key)).map((l) => l.raw);
  const units = uniqueLines;

  const origVisible = visibleHtml(originalHtml);
  const renderedVisible = visibleHtml(renderedHtml);

  const links = [...new Set(attrValues(origVisible, 'href'))];
  const renderedLinks = new Set(attrValues(renderedVisible, 'href'));

  const images = [...new Set(attrValues(origVisible, 'src'))];
  const renderedImages = new Set(attrValues(renderedVisible, 'src'));

  const wantTokens = tally(origVisible.match(LIQUID) || []);
  const haveTokens = tally(renderedVisible.match(LIQUID) || []);
  const liquid = [...wantTokens.entries()]
    .filter(([t, n]) => (haveTokens.get(t) || 0) < n)
    .map(([t, n]) => `${t}（元 ${n} 個・変換後 ${haveTokens.get(t) || 0} 個）`);

  return {
    missing: {
      text,
      links: links.filter((h) => !renderedLinks.has(h)),
      images: images.filter((s) => !renderedImages.has(s)),
      liquid,
    },
    checked: { text: units.length, links: links.length, images: images.length, liquid: [...wantTokens.values()].reduce((a, b) => a + b, 0) },
  };
}

export const hasMissing = (missing) => Object.values(missing).some((list) => list.length > 0);
