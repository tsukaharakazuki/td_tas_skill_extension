// ブロック型の設計データ（design）から、メール HTML とテキスト版を作る。
// Node（取り込み時の照合・AI が design.json を直したとき）とエディタ（ブラウザ）の両方で同じものを使う。
// エディタには editor.mjs がこのファイルの本文をそのまま埋め込むので、import を使わない（export は埋め込み時に外す）。
//
// 見た目は表組み＋インライン style で作る（<style> を読まないメールソフトでも崩れないように）。
// <head> の <style> には、スマホでの余白の調整と、iOS の文字の拡大・自動リンクを止める指定だけを置く
// （Beefree の HTML が入れていたもの。2026-12 以降は Engage も保存時に <style> を消さない）。

export const DESIGN_VERSION = 1;
// HTML の作り方の版。作り方を変えたら上げる（既存の下書きを「設計データが直された」と取り違えないため。design.mjs の rendererOutdated）
// 2: <head> のスマホ用 CSS・iOS 対策、bgcolor 属性、文章・見出しの背景色（2026-12-16）
export const RENDERER = 2;

export const FONTS = {
  gothic: "'Hiragino Sans','Hiragino Kaku Gothic ProN','Noto Sans JP','Yu Gothic',Meiryo,sans-serif",
  mincho: "'Hiragino Mincho ProN','Noto Serif JP','Yu Mincho',serif",
};

// ---- 値の整え ----
export const LIQUID = /({{[\s\S]*?}}|{%[\s\S]*?%})/;
// 差し込み（{{ }} / {% %}）の中は変えずに、それ以外だけを HTML の文字として逃がす
export function escText(s) {
  return String(s ?? '').split(LIQUID).map((p, i) => (i % 2 ? p : p
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'))).join('');
}
const LIQUID_ALL = /{{[\s\S]*?}}|{%[\s\S]*?%}/g;
const SCHEME = /^(https?:\/\/|mailto:|tel:|#)/i;
// 使ってよい URL だけを返す（だめなら空文字）。差し込みで始まる URL は、差し込みを除いた残りが
// 安全な形（空・https:// など・/ ? & で続く）で、javascript: などを含まないときだけ使う
export function safeUrl(u) {
  const v = String(u ?? '').trim();
  if (SCHEME.test(v)) return v;
  if (!/^({{|{%)/.test(v)) return '';
  const rest = v.replace(LIQUID_ALL, '').trim();
  if (/(javascript|vbscript|data):/i.test(rest.replace(/\s+/g, ''))) return '';
  return rest === '' || /^(https?:\/\/|mailto:|tel:|#|\/|\?|&)/i.test(rest) ? v : '';
}
// 1 つの値の差し込み（複数あれば全部）に ' と " の両方があると、属性に安全に入れられない（lintDesign が止める）
export function liquidQuotesMixed(value) {
  const tokens = String(value ?? '').match(LIQUID_ALL) || [];
  return tokens.some((t) => t.includes('"')) && tokens.some((t) => t.includes("'"));
}
// 属性。差し込みの中に " があれば ' で囲む（差し込みの外の ' だけを逃がし、差し込みの中は変えない）
function attr(name, value) {
  const raw = String(value ?? '');
  const tokens = raw.match(LIQUID_ALL) || [];
  if (!tokens.some((t) => t.includes('"'))) return ` ${name}="${escText(raw)}"`;
  const v = raw.split(LIQUID).map((p, i) => (i % 2 ? p : escText(p).replace(/'/g, '&#39;'))).join('');
  return ` ${name}='${v}'`;
}
const color = (c, d) => (/^#[0-9a-f]{3,8}$/i.test(String(c ?? '').trim()) ? String(c).trim() : d);
const num = (n, min, max, d) => { const v = Number(n); return Number.isFinite(v) ? Math.min(max, Math.max(min, Math.round(v))) : d; };
const align = (a) => (['left', 'center', 'right'].includes(a) ? a : 'left');

// 差し込みを目印に置き換えてから記法を処理し、最後に元へ戻す（差し込みの中の ** や改行・空行を記法として扱わない）
const MARK = /\uE000(\d+)\uE001/g;
function protectLiquid(text) {
  const saved = [];
  const s = String(text ?? '').replace(/[\uE000\uE001]/g, '').replace(LIQUID_ALL, (t) => { saved.push(t); return `\uE000${saved.length - 1}\uE001`; });
  return { s, back: (out) => out.replace(MARK, (_, n) => saved[Number(n)]) };
}
const LINK = /(\[[^\]\n]+\]\([^)\s]+\))/;
function markupProtected(text, linkColor, back) {
  return text.split(LINK).map((p, i) => {
    if (i % 2) {
      const m = /^\[([^\]\n]+)\]\(([^)\s]+)\)$/.exec(p);
      const href = safeUrl(back(m[2]));
      // リンク先は差し込みを戻した形で出す（改行を <br> にしない）。属性に入れられない引用符の組み合わせならリンクにしない
      return href && !liquidQuotesMixed(href) ? `<a${attr('href', href)} style="color:${linkColor};text-decoration:underline;">${escText(m[1])}</a>` : escText(m[1]);
    }
    return escText(p).replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>').replace(/\n/g, '<br>');
  }).join('');
}
// 文章の簡単な記法: **太字**、[文言](URL)、空行で段落、改行はそのまま改行
export function inlineMarkup(text, linkColor) {
  const { s, back } = protectLiquid(text);
  return back(markupProtected(s, linkColor, back));
}
function paragraphs(text, style, linkColor) {
  const { s, back } = protectLiquid(text);
  return back(s.split(/\n{2,}/).filter((p) => p.trim())
    .map((p, i, a) => `<p style="margin:0 0 ${i === a.length - 1 ? 0 : 16}px;${style}">${markupProtected(p, linkColor, back)}</p>`).join(''));
}
function stripMarkup(t) {
  const { s, back } = protectLiquid(t);
  return back(s.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, '$1 ($2)').replace(/\*\*([^*\n]+)\*\*/g, '$1'));
}

// ---- 全体の設定 ----
export function settingsOf(design) {
  const s = (design && design.settings) || {};
  return {
    bg: color(s.bg, '#f4f5f7'),
    contentBg: color(s.contentBg, '#ffffff'),
    text: color(s.text, '#1d2430'),
    accent: color(s.accent, '#1a5cd6'),
    font: FONTS[s.font] ? s.font : 'gothic',
  };
}
const fontOf = (st) => `font-family:${FONTS[st.font]};`;

// ---- ブロックの描画（1 ブロック = 外側の表の 1 行） ----
// bg: 背景色（Outlook でも出るよう bgcolor 属性も付ける）。cls: スマホ用の class（m-pad は左右の余白を詰める）
const row = (inner, style = '', bg = '', cls = '') => `<tr><td${cls ? ` class="${cls}"` : ''}${bg ? ` bgcolor="${bg}"` : ''} style="${style}${bg ? `background-color:${bg};` : ''}">${inner}</td></tr>`;
const PAD = 'padding:16px 32px;';
// 長い URL などで横にはみ出さない（スマホで横スクロールにならない）
const WRAP = 'word-break:break-word;overflow-wrap:break-word;';
const bgOf = (c) => color(c, '');
// スマホ（幅 620px 以下）だけで効かせる指定。エディタのスマホ表示でも同じものを使う
export const MOBILE_CSS = '.m-outer{padding:0!important}.m-pad{padding-left:16px!important;padding-right:16px!important}';

function imgTag(src, alt, widthPx, extra = '') {
  return `<img${attr('src', safeUrl(src))}${attr('alt', alt || '')} width="${widthPx}" style="display:block;width:100%;max-width:${widthPx}px;height:auto;border:0;${extra}">`;
}
function linkWrap(href, inner) {
  const h = safeUrl(href);
  return h ? `<a${attr('href', h)} style="text-decoration:none;">${inner}</a>` : inner;
}
function centered(inner, al) {
  return `<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="${al}"><tbody><tr><td>${inner}</td></tr></tbody></table>`;
}
function buttonTable(b, st) {
  const bg = color(b.bg, st.accent);
  const fg = color(b.color, '#ffffff');
  const r = num(b.radius, 0, 40, 4);
  const link = `<a${attr('href', safeUrl(b.href))} style="display:inline-block;padding:14px 32px;${fontOf(st)}font-size:15px;font-weight:bold;color:${fg};text-decoration:none;border-radius:${r}px;">${escText(b.label)}</a>`;
  // Outlook は <a> の padding を無視するので、mso-padding-alt で td 側に同じ余白を付ける
  return `<table role="presentation" cellpadding="0" cellspacing="0" border="0" align="${align(b.align || 'center')}"><tbody><tr><td bgcolor="${bg}" style="background-color:${bg};border-radius:${r}px;mso-padding-alt:14px 32px;" align="center">${link}</td></tr></tbody></table>`;
}

const RENDER = {
  header(b, st) {
    const al = align(b.align || 'center');
    const inner = b.logoUrl
      ? centered(linkWrap(b.href, imgTag(b.logoUrl, b.logoAlt || b.text, num(b.logoWidth, 40, 536, 160))), al)
      : `<div style="${fontOf(st)}font-size:20px;font-weight:bold;letter-spacing:0.08em;color:${color(b.color, st.text)};text-align:${al};">${escText(b.text)}</div>`;
    return row(inner, `padding:24px 32px;border-bottom:1px solid ${color(b.borderColor, '#e5e7eb')};`, color(b.bg, st.contentBg), 'm-pad');
  },
  heading(b, st) {
    const lv2 = Number(b.level) === 2;
    const size = lv2 ? 18 : 22;
    const tag = lv2 ? 'h2' : 'h1';
    const bg = bgOf(b.bg);
    // 背景色があるときは帯に見えるよう上下にも同じ余白をとる
    return row(`<${tag} style="margin:0;${fontOf(st)}font-size:${size}px;line-height:1.5;font-weight:bold;color:${color(b.color, st.text)};text-align:${align(b.align)};${WRAP}">${inlineMarkup(b.text, st.accent)}</${tag}>`, bg ? 'padding:16px 32px;' : 'padding:24px 32px 8px;', bg, 'm-pad');
  },
  text(b, st) {
    return row(paragraphs(b.text, `${fontOf(st)}font-size:15px;line-height:1.8;color:${color(b.color, st.text)};text-align:${align(b.align)};${WRAP}`, st.accent), PAD, bgOf(b.bg), 'm-pad');
  },
  image(b) {
    const w = Math.round(536 * num(b.width, 20, 100, 100) / 100);
    const full = num(b.width, 20, 100, 100) === 100 && b.bleed;
    const img = linkWrap(b.href, imgTag(b.src, b.alt, full ? 600 : w));
    return row(centered(img, align(b.align || 'center')), full ? 'padding:0;' : PAD, '', full ? '' : 'm-pad');
  },
  button(b, st) { return row(buttonTable(b, st), 'padding:16px 32px 24px;', '', 'm-pad'); },
  divider(b) {
    return row(`<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tbody><tr><td style="border-top:${num(b.thickness, 1, 8, 1)}px solid ${color(b.color, '#e5e7eb')};font-size:0;line-height:0;">&nbsp;</td></tr></tbody></table>`, PAD, '', 'm-pad');
  },
  spacer(b) { return row('&nbsp;', `height:${num(b.height, 8, 120, 24)}px;font-size:0;line-height:0;`); },
  products(b, st) { return row(productGrid(b, st), PAD, bgOf(b.bg), 'm-pad'); },
  coupon(b, st) {
    const bd = color(b.borderColor, st.accent);
    const inner = `<div style="${fontOf(st)}font-size:14px;font-weight:bold;color:${color(b.color, st.text)};">${escText(b.title)}</div>`
      + `<div style="margin:8px 0;font-family:Menlo,Consolas,monospace;font-size:24px;font-weight:bold;letter-spacing:0.12em;color:${bd};">${escText(b.code)}</div>`
      + (b.note ? `<div style="${fontOf(st)}font-size:12px;line-height:1.6;color:#5b6472;${WRAP}">${inlineMarkup(b.note, st.accent)}</div>` : '');
    const cbg = color(b.bg, '#f8fafc');
    return row(`<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tbody><tr><td align="center" bgcolor="${cbg}" style="padding:20px;border:2px dashed ${bd};background-color:${cbg};">${inner}</td></tr></tbody></table>`, PAD, '', 'm-pad');
  },
  footer(b, st) {
    const fg = color(b.color, '#5b6472');
    const unsub = b.unsubscribeUrl ? `<p style="margin:12px 0 0;">${escText(b.unsubscribeText)}<a${attr('href', safeUrl(b.unsubscribeUrl))} style="color:${fg};text-decoration:underline;">${escText(b.unsubscribeLabel || '配信停止')}</a></p>` : '';
    const company = b.company ? `<p style="margin:12px 0 0;">${inlineMarkup(b.company, fg)}</p>` : '';
    return row(`<div style="${fontOf(st)}font-size:12px;line-height:1.7;color:${fg};text-align:${align(b.align)};${WRAP}">${paragraphs(b.text, '', fg)}${unsub}${company}</div>`, 'padding:24px 32px;', color(b.bg, '#f4f5f7'), 'm-pad');
  },
  html(b) { return row(String(b.html ?? ''), b.padded ? PAD : 'padding:0;', '', b.padded ? 'm-pad' : ''); },
};

function productCell(it, st, widthPct, imgPx, fg = st.text) {
  const img = it.image ? linkWrap(it.href, imgTag(it.image, it.title, imgPx, 'margin:0 auto 8px;')) : '';
  const title = `<div style="${fontOf(st)}font-size:13px;line-height:1.5;color:${fg};">${escText(it.title)}</div>`;
  const price = it.price ? `<div style="${fontOf(st)}font-size:13px;font-weight:bold;color:${fg};margin-top:4px;">${escText(it.price)}</div>` : '';
  const link = it.href && it.label ? `<div style="margin-top:8px;"><a${attr('href', safeUrl(it.href))} style="${fontOf(st)}font-size:12px;color:${st.accent};text-decoration:underline;">${escText(it.label)}</a></div>` : '';
  return `<td width="${widthPct}%" valign="top" align="center" style="width:${widthPct}%;padding:0 6px 16px;">${img}${title}${price}${link}</td>`;
}
function productGrid(b, st) {
  // 列数は 1〜6。範囲外・未設定は従来どおり 2 列（2・3 列の出力は変わらない）
  const n = Number(b.columns);
  const cols = [1, 2, 3, 4, 5, 6].includes(n) ? n : 2;
  const items = Array.isArray(b.items) ? b.items : [];
  const widthPct = Math.floor(100 / cols);
  const imgPx = Math.floor(536 / cols) - 12;
  const rows = [];
  for (let i = 0; i < items.length; i += cols) {
    const cells = items.slice(i, i + cols).map((it) => productCell(it || {}, st, widthPct, imgPx, color(b.color, st.text)));
    while (cells.length < cols) cells.push(`<td width="${widthPct}%" style="width:${widthPct}%;">&nbsp;</td>`);
    rows.push(`<tr>${cells.join('')}</tr>`);
  }
  return `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tbody>${rows.join('')}</tbody></table>`;
}

// ---- ブロックの種類（エディタの入力欄と初期値） ----
// kind: text / textarea / url / color / select / number / check / items（商品の並び）
const AL = [['left', '左'], ['center', '中央'], ['right', '右']];
export const MAX_ITEMS = 9;
// HTML の属性に入る項目（差し込みの引用符の組み合わせを確かめる）
const ATTR_FIELDS = ['href', 'src', 'logoUrl', 'unsubscribeUrl', 'alt', 'logoAlt'];
const ITEM_ATTR_FIELDS = ['image', 'href', 'title'];
export const BLOCKS = {
  header: { label: 'ヘッダー', fields: [['text', 'ブランド名（ロゴが無いとき）', 'text'], ['logoUrl', 'ロゴ画像の URL', 'url'], ['logoAlt', 'ロゴの代替テキスト', 'text'], ['logoWidth', 'ロゴの幅（px）', 'number'], ['href', 'ロゴのリンク先', 'url'], ['align', '配置', 'select', AL], ['bg', '背景色', 'color'], ['color', '文字色', 'color']],
    defaults: { text: 'BRAND', logoUrl: '', logoAlt: '', logoWidth: 160, href: '', align: 'center', bg: '', color: '' } },
  heading: { label: '見出し', fields: [['text', '見出し', 'textarea'], ['level', '大きさ', 'select', [['1', '大'], ['2', '中']]], ['align', '配置', 'select', AL], ['color', '文字色', 'color'], ['bg', '背景色', 'color']],
    defaults: { text: '見出しを入力', level: '1', align: 'left', color: '', bg: '' } },
  text: { label: '文章', fields: [['text', '文章（空行で段落、**太字**、[文言](URL) でリンク）', 'textarea'], ['align', '配置', 'select', AL], ['color', '文字色', 'color'], ['bg', '背景色', 'color']],
    defaults: { text: 'ここに本文を書きます。', align: 'left', color: '', bg: '' } },
  image: { label: '画像', fields: [['src', '画像の URL（https://）', 'url'], ['alt', '代替テキスト', 'text'], ['href', 'リンク先', 'url'], ['width', '幅（%）', 'number'], ['bleed', '幅 100% のとき余白なしで横いっぱい', 'check'], ['align', '配置', 'select', AL]],
    defaults: { src: '', alt: '', href: '', width: 100, bleed: false, align: 'center' } },
  button: { label: 'ボタン', fields: [['label', 'ボタンの文言', 'text'], ['href', 'リンク先', 'url'], ['align', '配置', 'select', AL], ['bg', 'ボタンの色', 'color'], ['color', '文字色', 'color'], ['radius', '角の丸み（px）', 'number']],
    defaults: { label: '詳しく見る', href: 'https://', align: 'center', bg: '', color: '#ffffff', radius: 4 } },
  divider: { label: '区切り線', fields: [['color', '線の色', 'color'], ['thickness', '太さ（px）', 'number']], defaults: { color: '#e5e7eb', thickness: 1 } },
  spacer: { label: '余白', fields: [['height', '高さ（px）', 'number']], defaults: { height: 24 } },
  products: { label: '商品', fields: [['columns', '列の数', 'select', [['1', '1 列'], ['2', '2 列'], ['3', '3 列'], ['4', '4 列'], ['5', '5 列'], ['6', '6 列']]], ['bg', '背景色', 'color'], ['color', '文字色', 'color'], ['items', '商品', 'items', [['image', '画像の URL', 'url'], ['title', '商品名', 'text'], ['price', '価格', 'text'], ['href', 'リンク先', 'url'], ['label', 'リンクの文言', 'text']]]],
    defaults: { columns: '2', items: [{ image: '', title: '商品名', price: '¥0', href: 'https://', label: '詳しく見る' }, { image: '', title: '商品名', price: '¥0', href: 'https://', label: '詳しく見る' }] } },
  coupon: { label: 'クーポン', fields: [['title', '見出し', 'text'], ['code', 'クーポンコード', 'text'], ['note', '注記', 'textarea'], ['borderColor', '枠と文字の色', 'color'], ['bg', '背景色', 'color']],
    defaults: { title: 'クーポンコード', code: 'CODE', note: '有効期限: ', borderColor: '', bg: '' } },
  footer: { label: 'フッター', fields: [['text', '本文', 'textarea'], ['unsubscribeText', '配信停止の前の文', 'text'], ['unsubscribeLabel', '配信停止リンクの文言', 'text'], ['unsubscribeUrl', '配信停止の URL', 'url'], ['company', '会社名・住所', 'textarea'], ['align', '配置', 'select', AL], ['bg', '背景色', 'color'], ['color', '文字色', 'color']],
    defaults: { text: 'このメールは配信を希望された方にお送りしています。', unsubscribeText: '配信停止は', unsubscribeLabel: 'こちら', unsubscribeUrl: 'https://', company: '会社名・住所', align: 'center', bg: '', color: '' } },
  html: { label: 'HTML', fields: [['html', 'HTML（表の 1 行の中身。インライン style で）', 'code'], ['padded', '左右の余白をつける', 'check']],
    defaults: { html: '<p style="margin:0;">自由な HTML</p>', padded: true } },
};

// 種類の定義（constructor など Object の組み込みの名前は種類として扱わない）
export const blockDef = (type) => (Object.prototype.hasOwnProperty.call(BLOCKS, type) ? BLOCKS[type] : null);

export function newBlock(type, id) {
  return { id, type, ...JSON.parse(JSON.stringify(BLOCKS[type].defaults)) };
}

// ---- 全体 ----
export function renderBlockRow(b, st) {
  const fn = b && blockDef(b.type) ? RENDER[b.type] : null;
  return fn ? fn(b, st) : '';
}
export function renderDesign(design, title) {
  const st = settingsOf(design);
  const rows = (design.blocks || []).map((b) => renderBlockRow(b, st)).join('');
  return '<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
    // iOS が日付・電話番号・住所を青いリンクにしない。ダークモードで色を勝手に反転させない（効くのは Apple メール・iOS の Outlook など。Gmail アプリは反転する）
    + '<meta name="format-detection" content="telephone=no,date=no,address=no,email=no"><meta name="color-scheme" content="light only"><meta name="supported-color-schemes" content="light only">'
    + `<title>${escText(title || '')}</title>`
    + '<style>:root{color-scheme:light only;supported-color-schemes:light only}body{margin:0;padding:0}'
    + 'a[x-apple-data-detectors]{color:inherit!important;text-decoration:inherit!important;font-size:inherit!important;font-weight:inherit!important;line-height:inherit!important}'
    + '#MessageViewBody a{color:inherit;text-decoration:none}p{line-height:inherit}'
    + `@media only screen and (max-width:620px){${MOBILE_CSS}}</style></head>`
    // iOS が小さい文字を勝手に大きくしない（スマホだけ折り返しや背景の帯の高さが変わるのを防ぐ）
    + `<body style="margin:0;padding:0;-webkit-text-size-adjust:none;text-size-adjust:none;background-color:${st.bg};">`
    + `<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="${st.bg}" style="width:100%;background-color:${st.bg};"><tbody><tr><td class="m-outer" align="center" style="padding:24px 12px;">`
    + `<table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" bgcolor="${st.contentBg}" style="width:100%;max-width:600px;background-color:${st.contentBg};"><tbody>${rows}</tbody></table>`
    + '</td></tr></tbody></table></body></html>';
}

// ---- テキスト版 ----
const TEXT = {
  header: (b) => b.text || b.logoAlt || '',
  heading: (b) => stripMarkup(b.text),
  text: (b) => stripMarkup(b.text),
  image: (b) => (b.href && safeUrl(b.href) ? `${b.alt || '画像'} (${b.href})` : ''),
  button: (b) => (safeUrl(b.href) ? `${b.label}: ${b.href}` : b.label || ''),
  divider: () => '----------------------------------------',
  spacer: () => '',
  products: (b) => (b.items || []).map((it) => [it.title, it.price, safeUrl(it.href) ? it.href : ''].filter(Boolean).join('\n')).join('\n\n'),
  coupon: (b) => [b.title, `クーポンコード: ${b.code || ''}`, stripMarkup(b.note)].filter(Boolean).join('\n'),
  footer: (b) => [stripMarkup(b.text), b.unsubscribeUrl ? `${b.unsubscribeText || ''}${b.unsubscribeLabel || '配信停止'}: ${b.unsubscribeUrl}` : '', stripMarkup(b.company)].filter(Boolean).join('\n'),
  html: (b) => String(b.html ?? '').replace(/<br\s*\/?>/gi, '\n').replace(/<\/(p|div|tr|h[1-6]|li)>/gi, '\n').replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ').replace(/&amp;/g, '&').trim(),
};
export function designToText(design) {
  const parts = (design.blocks || []).map((b) => (blockDef(b.type) ? TEXT[b.type](b) : '')).map((t) => String(t).trim()).filter(Boolean);
  return `${parts.join('\n\n')}\n`;
}

// 設計データから本文 2 項目を作る。テキスト版は settings.plaintext があればそれ（手で直したもの）を使う
export function contentFromDesign(design, subject) {
  const manual = design.settings && typeof design.settings.plaintext === 'string' ? design.settings.plaintext : null;
  return { html: renderDesign(design, subject), plaintext: manual ?? designToText(design) };
}

// ---- 設計データのチェック（lintMail と同じ形で返す） ----
export function lintDesign(design) {
  const out = [];
  const add = (level, code, text) => out.push({ level, code, text });
  if (!design || design.version !== DESIGN_VERSION || !Array.isArray(design.blocks)) {
    add('error', 'design-format', '設計データの形式が違います。');
    return out;
  }
  const bad = (u) => u && !safeUrl(u);
  const isObj = (v) => v && typeof v === 'object' && !Array.isArray(v);
  if (design.blocks.some((b) => !isObj(b) || (b.items !== undefined && (!Array.isArray(b.items) || !b.items.every(isObj))))) {
    add('error', 'design-format', 'ブロックの中に、ブロックの形をしていないものがあります。');
    return out;
  }
  design.blocks.forEach((b, i) => {
    const name = `${i + 1} 番目の${blockDef(b.type) ? blockDef(b.type).label : `不明なブロック（${b.type}）`}`;
    if (!blockDef(b.type)) add('error', 'block-type', `${name}は使えません。`);
    if (b.type === 'image' && !safeUrl(b.src)) add('error', 'image-src', `${name}: 画像の URL が https:// から始まっていません。`);
    if (b.type === 'button' && (!safeUrl(b.href) || /^https?:\/\/$/.test(b.href))) add('error', 'button-href', `${name}: リンク先が入っていません。`);
    if (b.type === 'footer' && /^https?:\/\/$/.test(b.unsubscribeUrl || '')) add('error', 'unsubscribe-url', `${name}: 配信停止の URL が入っていません。`);
    if (b.type === 'html' && /<\s*(html|head|body|script)\b|<!doctype/i.test(String(b.html ?? ''))) add('error', 'html-structure', `${name}: html・head・body・script・doctype は入れられません。表の 1 行の中に入る部分だけにしてください。`);
    if (b.type === 'html' && /<\s*style\b/i.test(String(b.html ?? ''))) add('warn', 'html-style', `${name}: <style> は Engage の保存時に消えることがあります。インライン style で書いてください。`);
    ['href', 'logoUrl', 'unsubscribeUrl'].forEach((k) => { if (bad(b[k])) add('error', 'bad-url', `${name}: URL の形が違います（${b[k]}）。`); });
    if ((b.items || []).length > MAX_ITEMS) add('error', 'items-max', `${name}: 商品は ${MAX_ITEMS} 個までです。`);
    const attrValues = ATTR_FIELDS.map((k) => b[k]).concat(b.type === 'header' ? [b.text] : [], (b.items || []).flatMap((it) => ITEM_ATTR_FIELDS.map((k) => it[k])));
    if (attrValues.some(liquidQuotesMixed)) {
      add('error', 'liquid-quotes', `${name}: 差し込みの中に ' と " の両方があります。どちらか一方にしてください。`);
    }
    (b.items || []).forEach((it, j) => {
      if (bad(it.href) || bad(it.image) || /^https?:\/\/$/.test(it.href || '')) add('error', 'item-url', `${name}の ${j + 1} 個目: URL の形が違うか、入っていません。`);
    });
  });
  const ids = design.blocks.map((b) => b.id);
  if (new Set(ids).size !== ids.length) add('error', 'block-id', 'ブロックの id が重複しています。');
  return out;
}

export function defaultDesign() {
  let n = 0;
  const b = (type, props = {}) => { n += 1; return { ...newBlock(type, `b${n}`), ...props }; };
  return {
    version: DESIGN_VERSION,
    settings: { bg: '#f4f5f7', contentBg: '#ffffff', text: '#1d2430', accent: '#1a5cd6', font: 'gothic', plaintext: null },
    blocks: [b('header'), b('heading'), b('text', { text: 'お客様\n\nここに本文を書きます。1 段落は 2〜3 文にすると読みやすくなります。' }), b('button'), b('divider'), b('footer')],
  };
}
