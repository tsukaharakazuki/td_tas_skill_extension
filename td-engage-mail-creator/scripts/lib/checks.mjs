// メール本文のチェック。plan（Node）とエディタ（ブラウザ）の両方で同じ規則を使う。
// エディタには、このファイルの本文を editor.mjs がそのまま埋め込む。
// そのため、この関数は import を使わず、ブラウザでも動く書き方にする（export は埋め込み時に外す）。
export function lintMail(m) {
  const out = [];
  const add = (level, code, text) => out.push({ level, code, text });
  const html = m.html || '';
  const subject = m.subject || '';
  const pre = m.preheader || '';
  const text = m.plaintext || '';
  const has = (re) => re.test(html);
  const count = (re) => (html.match(re) || []).length;
  const bytes = (s) => (typeof TextEncoder !== 'undefined' ? new TextEncoder().encode(s).length : s.length);

  if (!subject.trim()) add('error', 'subject-empty', '件名が空です。');
  if (!html.trim()) add('error', 'html-empty', 'HTML が空です。');
  if (pre.length > 220) add('error', 'preheader-long', `プレヘッダーが ${pre.length} 文字です（220 文字まで）。`);
  if (has(/<script[\s>]/i)) add('error', 'script', '<script> は使えません。2026-12-08 の検証では Engage が API 保存時に除去しなかったため（画面の保存は未確認）、送る前に削除してください。');
  if (has(/<form[\s>]/i)) add('warn', 'form', '<form> は多くのメールソフトで動きません。');

  // CSSのネストした閉じ括弧（}}）はLiquidではない。元HTMLは変更せず検査用だけ除外する。
  const htmlBody = stripLiquidLiteral(html)
    .replace(/<!--[\s\S]*?(?:-->|$)/g, '')
    .replace(/<(style|script)\b[^>]*>[\s\S]*?(?:<\/\1\s*>|$)/gi, '');
  // <style> の中の差し込みも Engage が置き換える。CSS の }} と見分けるため、開きごとに閉じを探す
  const styled = stripLiquidLiteral(html).replace(/<style\b[^>]*>|<!--[\s\S]*?(?:-->|$)/gi, (s) => (/^<style/i.test(s) ? s : ''));
  const brokenInStyle = (styled.match(/<style\b[^>]*>[\s\S]*?(?:<\/style\s*>|$)/gi) || []).some(unclosedLiquid);
  const textBody = stripLiquidLiteral(text);
  const braces = (open, close) => htmlBody.split(open).length !== htmlBody.split(close).length;
  if (braces('{{', '}}') || braces('{%', '%}') || brokenInStyle) add('error', 'liquid', '差し込み（{{ }} / {% %}）の開き・閉じの数が合いません。');
  const textBraces = (open, close) => textBody.split(open).length !== textBody.split(close).length;
  if (textBraces('{{', '}}') || textBraces('{%', '%}')) add('error', 'liquid-text', 'テキスト版の差し込み（{{ }} / {% %}）の開き・閉じの数が合いません。');

  const noScript = styled.replace(/<(script)\b[^>]*>[\s\S]*?(?:<\/\1\s*>|$)/gi, '');
  const badHtml = liquidBlocks(noScript); const badText = liquidBlocks(text);
  if (badHtml) add('error', 'liquid-block', `差し込みの ${badHtml} の対応が合いません。`);
  if (badText) add('error', 'liquid-block-text', `テキスト版の差し込みの ${badText} の対応が合いません。`);
  // Beefree 由来の HTML（class=row-content）で、スマホ用の @media が無い（2026-12 より前の保存で消された版）
  const classes = html.match(/\bclass\s*=\s*["'][^"']*["']/gi) || [];
  if (classes.some((c) => /["'\s]row-content["'\s]/i.test(c)) && !hasMobileCss(html)) {
    add('error', 'beefree-mobile-css', 'Beefree の HTML から、スマホ用の CSS（<style> の @media）が消えています。スマホで帯の幅・列の並び・文字サイズが崩れます。restore_beefree_css.py で元の Beefree から戻してください。');
  }
  const relative = count(/\s(?:src|href)=["'](?!https?:|mailto:|tel:|#|{{|{%)[^"']+["']/gi);
  if (relative) add('warn', 'relative-url', `相対パスのリンク・画像が ${relative} 件あります。https:// から始まる URL にしてください。`);
  const insecure = count(/\ssrc=["']http:\/\//gi);
  if (insecure) add('warn', 'http-image', `http:// の画像が ${insecure} 件あります（表示されないメールソフトがあります）。`);
  const noAlt = count(/<img(?![^>]*\salt=)[^>]*>/gi);
  if (noAlt) add('warn', 'img-alt', `alt の無い画像が ${noAlt} 件あります。`);
  if (!/unsubscribe|配信停止|購読停止|配信解除/i.test(html)) add('warn', 'unsubscribe', '配信停止のリンク・文言が見つかりません。');
  const size = bytes(html);
  if (size > 102 * 1024) add('warn', 'size', `HTML が ${Math.round(size / 1024)}KB あります。102KB を超えると Gmail で本文が途中で切られます。`);
  if (!text.trim()) add('warn', 'plaintext-empty', 'テキスト版が空です（「HTML から作る」で作れます）。');
  if (!pre.trim()) add('info', 'preheader-empty', 'プレヘッダーが空です（受信一覧で件名の後ろに本文の冒頭が表示されます）。');
  return out;
}

// <style> の中に、閉じていない差し込みがあるか。CSS の { } と混ざるので数では比べず、開きごとに閉じを見る。
// a{{% if x %} や a{{{ x }}} の 1 つめの { は CSS の括弧
export function unclosedLiquid(css) {
  const closed = /^\{(?:\{(?:(?:"[^"]*"|'[^']*'|[^{}"'])*|[^{}]*)\}\}|%(?:(?:"[^"]*"|'[^']*'|[^{}"'])*|[^{}]*)%\})/;
  const open = /\{%|\{\{(?![{%])/;
  let rest = css;
  while (open.test(rest)) {
    rest = rest.slice(rest.search(open));
    const m = closed.exec(rest);
    if (!m) return true;
    rest = rest.slice(m[0].length);
  }
  return false;
}

// 幅の狭い画面向けの @media の中に、.row-content の指定があるか。
// Outlook 用のコメント・CSS のコメント・印刷用は数えない。
// scripts/beefree_css.py と同じ決まり（例は tests/mobile_css_cases.json。両方のテストが読む）
export function hasMobileCss(html) {
  const isNot = (q) => /^\s*not\b/i.test(q);
  const forScreen = (media) => media.split(',').some((q) => !(isNot(q) ? /\b(?:screen|all)\b/i : /\bprint\b/i).test(q));
  const narrow = /\bmax-(?:device-)?width\b|\bwidth\s*<|>=?\s*width\b/i; // max-width / width <= 600px / 600px >= width
  // not は全体を裏返すので、「not 印刷」「not 広い幅」も幅の狭い画面に効く
  const forNarrow = (q) => (isNot(q) ? /\bprint\b|\bmin-(?:device-)?width\b/i.test(q) : forScreen(q) && narrow.test(q));
  let css = '';
  for (const m of html.matchAll(/<!--[\s\S]*?-->|<style\b([^>]*)>([\s\S]*?)<\/style\s*>/gi)) {
    const media = /(?<![\w-])media\s*=\s*["']?([^"'>]*)/i.exec(m[1] || '');
    if (m[2] !== undefined && (!media || forScreen(media[1]))) css += `${m[2].replace(/\/\*[\s\S]*?(?:\*\/|$)/g, '')}\n`;
  }
  const blockAfter = (start) => {
    let depth = 1;
    for (let i = start; i < css.length; i += 1) {
      if (css[i] === '{') depth += 1;
      else if (css[i] === '}') depth -= 1;
      if (!depth) return css.slice(start, i);
    }
    return css.slice(start);
  };
  return [...css.matchAll(/@media\b([^{};]*)\{/gi)].some((m) => (
    m[1].split(',').some(forNarrow) && /\.row-content(?![\w-])/i.test(blockAfter(m.index + m[0].length))));
}

// 保存ファイルの中身が、エディタで保存した時から変わっていないかを確かめる目印。
// コピーしてチャットに貼った内容を AI がファイルにし直すとき、1 文字の欠けも見つけるために使う
// （改ざん対策ではない）。FNV-1a 32bit を UTF-16 の単位で計算する。
export function contentSum(c) {
  const s = JSON.stringify([c.subject || '', c.preheader || null, c.html || '', c.plaintext || null]);
  let h = 0x811c9dc5;
  for (let i = 0; i < s.length; i += 1) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 0x01000193) >>> 0;
  }
  return `${s.length}-${h.toString(16)}`;
}

// {% if %}…{% endif %} などの入れ子の対応を確かめる。raw / comment の中は数えない。
// 問題があれば最初に見つかったタグ名を返し、無ければ null。
// raw / comment の中身は文字として扱われるので、チェックの前に取り除く
export function stripLiquidLiteral(src) {
  return (src || '').replace(/{%-?\s*raw\s*-?%}[\s\S]*?{%-?\s*endraw\s*-?%}/g, '')
    .replace(/{%-?\s*comment\s*-?%}[\s\S]*?{%-?\s*endcomment\s*-?%}/g, '');
}

export function liquidBlocks(src) {
  const body = stripLiquidLiteral(src);
  const stack = [];
  const re = /{%-?\s*(end)?(if|unless|for|case|capture)\b/g;
  let m = re.exec(body);
  while (m) {
    if (!m[1]) stack.push(m[2]);
    else if (stack.pop() !== m[2]) return `end${m[2]}`;
    m = re.exec(body);
  }
  return stack.length ? stack[stack.length - 1] : null;
}
