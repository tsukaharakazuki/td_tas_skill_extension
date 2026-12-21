/* Pure shared model for td-wf-line-creator: usable by Node and by the standalone, offline editor.
   Compiles design.json into LINE Messaging API message objects (all native types) and rich menu definitions.
   Variables {{ profile.<column> }} stay as placeholders; the Workflow's Python sender resolves them per recipient. */
export const PRESETS = [
  { id: 'text', label: 'テキスト', type: 'text', note: 'text・差し込み可・5,000文字まで' },
  { id: 'text_v2', label: 'テキスト（LINE絵文字）', type: 'textV2', note: 'textV2・{キー}をLINE絵文字に置換' },
  { id: 'sticker', label: 'スタンプ', type: 'sticker', note: 'packageId / stickerId（送信可能なスタンプのみ）' },
  { id: 'image', label: '画像', type: 'image', note: 'JPEG/PNG 10MB・プレビュー1MB' },
  { id: 'video', label: '動画', type: 'video', note: 'MP4 200MB・プレビュー画像が必要' },
  { id: 'audio', label: '音声', type: 'audio', note: 'M4A/MP3・再生時間（ミリ秒）が必要' },
  { id: 'location', label: '位置情報', type: 'location', note: 'タイトル・住所・緯度経度' },
  { id: 'coupon', label: 'クーポン', type: 'coupon', note: 'LINE公式アカウントで作成済みのcouponId' },
  { id: 'imagemap', label: 'イメージマップ', type: 'imagemap', note: 'baseUrl/{幅} で画像を返せる配信元が必要' },
  { id: 'buttons', label: 'ボタン（テンプレート）', type: 'template', note: '画像・タイトル・本文＋最大4ボタン' },
  { id: 'confirm', label: '確認（テンプレート）', type: 'template', note: '本文＋2ボタン' },
  { id: 'template_carousel', label: 'カルーセル（テンプレート）', type: 'template', note: '最大10列・各列のボタン数を揃える' },
  { id: 'image_carousel', label: '画像カルーセル（テンプレート）', type: 'template', note: '最大10枚・画像ごとに1アクション' },
  { id: 'flex_card', label: 'Flexカード', type: 'flex', note: '画像・見出し・本文・ボタンのbubble' },
  { id: 'flex_product_carousel', label: '商品カルーセル（Flex）', type: 'flex', note: '画像・ブランド・商品名・説明・CTA（最大12枚）' },
  { id: 'flex_outfit_carousel', label: 'コーディネートカルーセル（Flex）', type: 'flex', note: '画像タップでリンク・紹介文（最大12枚）' },
  { id: 'flex_image_button_carousel', label: '画像＋ボタンカルーセル（Flex）', type: 'flex', note: '画像とリンクボタン（最大12枚）' },
  { id: 'flex', label: '自由なFlex', type: 'flex', note: 'bubble / carousel のJSON' }
];
export const CAROUSEL_PRESETS = ['template_carousel', 'image_carousel', 'flex_product_carousel', 'flex_outfit_carousel', 'flex_image_button_carousel'];
export const ACTION_TYPES = ['uri', 'message', 'postback', 'clipboard'];
export const QUICK_REPLY_TYPES = ['uri', 'message', 'postback', 'camera', 'cameraRoll', 'location'];
const CREATIVE_ID = /^[a-z][a-z0-9_]{1,39}$/;

export function newCard(preset = 'text') {
  const flexProduct = preset === 'flex_product_carousel', outfit = preset === 'flex_outfit_carousel';
  const base = { title: '', body: '', brand: '', imageUrl: '', previewUrl: '', videoUrl: '', audioUrl: '', duration: '', trackingId: '', packageId: '', stickerId: '', couponId: '', deliveryTag: '', latitude: '', longitude: '', address: '', aspectRatio: '20:13', aspectMode: 'cover', imageAspectRatio: 'rectangle', imageSize: 'cover', imageBackgroundColor: '', linkUrl: '', buttonLabel: '', defaultActionUrl: '', backgroundColor: '#FFFFFF', color: '#222222', gravity: 'top', layout: 'vertical', emojis: [], actions: [] };
  if (preset === 'text' || preset === 'text_v2') base.body = '本文を入力してください';
  if (preset === 'buttons') Object.assign(base, { title: 'タイトル', body: '本文を入力してください', actions: [{ type: 'uri', label: '詳しく見る', uri: '' }] });
  if (preset === 'confirm') Object.assign(base, { body: '本文を入力してください', actions: [{ type: 'message', label: 'はい', text: 'はい' }, { type: 'message', label: 'いいえ', text: 'いいえ' }] });
  if (preset === 'template_carousel') Object.assign(base, { title: 'タイトル', body: '本文を入力してください', actions: [{ type: 'uri', label: '詳しく見る', uri: '' }] });
  if (preset === 'image_carousel') Object.assign(base, { actions: [{ type: 'uri', label: '', uri: '' }] });
  if (preset === 'location') Object.assign(base, { title: '店舗名' });
  if (preset === 'flex_card') Object.assign(base, { title: 'タイトル', body: '本文を入力してください', buttonLabel: '詳しく見る' });
  if (flexProduct) Object.assign(base, { title: '商品名', buttonLabel: '詳しく見る' });
  if (outfit) Object.assign(base, { body: '本文を入力してください' });
  if (preset === 'flex_image_button_carousel') Object.assign(base, { buttonLabel: '詳しく見る' });
  return base;
}

export function newMessage(preset = 'text') {
  if (!PRESETS.some(p => p.id === preset)) throw new Error('Unknown preset: ' + preset);
  const count = CAROUSEL_PRESETS.includes(preset) ? 3 : 1;
  return { preset, altText: '', cards: Array.from({ length: count }, () => newCard(preset)), flexOverride: null, quickReply: [], sender: null, ...(preset === 'imagemap' ? { imagemap: { baseUrl: '', baseHeight: 1040, areas: [], video: null } } : {}) };
}

export function newTracking() {
  return { utm: { enabled: false, source: 'line', medium: 'message', campaign: '', content: '', term: '' }, mapping: { enabled: false, param: 'trk_id' }, domains: [], openExternalBrowser: false };
}

export function newDesign(kind = 'message', name = 'LINE下書き') {
  if (!['message', 'richmenu'].includes(kind)) throw new Error('Invalid design kind');
  return { schemaVersion: 1, kind, name, creativeId: '', dam: false, altText: 'LINEからのお知らせ', notificationDisabled: false, variables: [], tracking: newTracking(), messages: [newMessage('text')], richMenu: { width: 2500, height: 1686, rows: 2, columns: 3, layout: 'grid', chatBarText: 'メニュー', tabHeight: 240, tabs: [{ name: 'メニューA', alias: 'menu-a', imageUrl: '', actions: Array.from({ length: 6 }, (_, i) => ({ type: 'uri', label: 'メニュー' + (i + 1), uri: '' })) }] } };
}

const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const bytes = v => unescape(encodeURIComponent(JSON.stringify(v))).length;
const chars = v => Array.from(v).length;
const visiblePlaceholder = v => typeof v === 'string' && /^(?:タイトル|本文を入力してください|未設定|商品名|店舗名)$/.test(v.trim());
const placeholder = v => !v || visiblePlaceholder(v) || /(?:example\.(?:com|org|net)|\.invalid(?:\/|$)|__REQUIRED|YOUR[_ -]|TODO)|^\.{2,}$/i.test(v);
const colorOK = v => /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/i.test(v);
export const VARIABLE_RE = /\{\{\s*profile\.([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*default:\s*"((?:[^"\\]|\\.)*)"\s*)?\}\}/g;
export const RESERVED_COLUMNS = ['line_uid', 'trk_id'];

/* Rich menu geometry. Absent colWidths/rowHeights/tabWidths mean an equal split; gap insets internal boundaries only. */
export const RICH_MIN = 40, RICH_GAP_MAX = 60;
const equalSplit = (total, n) => Number.isInteger(total) && total > 0 && Number.isInteger(n) && n > 0 ? Array.from({ length: n }, (_, i) => Math.floor((i + 1) * total / n) - Math.floor(i * total / n)) : [];
// Effective sizes before gap insets. Field names: gap, tabHeight, colWidths, rowHeights, tabWidths.
export function richLayout(rm) {
  const menu = object(rm) ? rm : {};
  const grid = menu.layout === 'grid-tabs';
  const tabHeight = grid ? menu.tabHeight : 0;
  const given = (value, fallback) => value === undefined ? fallback : Array.isArray(value) ? value.slice() : [];
  return {
    gap: menu.gap === undefined ? 0 : menu.gap,
    tabHeight,
    colWidths: given(menu.colWidths, equalSplit(menu.width, menu.columns)),
    rowHeights: given(menu.rowHeights, equalSplit(menu.height - tabHeight, menu.rows)),
    tabWidths: grid ? given(menu.tabWidths, equalSplit(menu.width, Array.isArray(menu.tabs) ? menu.tabs.length : 0)) : []
  };
}
// The exact integer boxes compile() emits for richMenus areas: strip cells in tab order, body cells row-major.
export function richCellBounds(rm) {
  const L = richLayout(rm), half = Math.floor(L.gap / 2), strip = L.tabHeight;
  const columns = L.colWidths.length, rows = L.rowHeights.length, tabCount = L.tabWidths.length;
  const ranges = sizes => { let acc = 0; return sizes.map(s => { const r = { from: acc, to: acc + s }; acc += s; return r; }); };
  const tabs = ranges(L.tabWidths).map((r, t) => {
    const x = r.from + (t > 0 ? half : 0), right = r.to - (t < tabCount - 1 ? half : 0);
    return { x, y: 0, width: right - x, height: strip - half };
  });
  const colR = ranges(L.colWidths), rowR = ranges(L.rowHeights), cells = [];
  rowR.forEach((rr, r) => colR.forEach((cr, c) => {
    const x = cr.from + (c > 0 ? half : 0), right = cr.to - (c < columns - 1 ? half : 0);
    const y = strip + rr.from + (r > 0 || strip > 0 ? half : 0), bottom = strip + rr.to - (r < rows - 1 ? half : 0);
    cells.push({ x, y, width: right - x, height: bottom - y });
  }));
  return { tabs: strip ? tabs : [], cells };
}
// Moves the boundary between sizes[k] and sizes[k+1] to pos, changing only those two and keeping the total.
export function moveBoundary(sizes, k, pos, min = RICH_MIN) {
  if (!Array.isArray(sizes) || sizes.length < 2 || !Number.isInteger(k) || k < 0 || k > sizes.length - 2) throw new RangeError('moveBoundary: k must index a boundary between two sizes');
  if (!Number.isFinite(pos)) throw new RangeError('moveBoundary: pos must be a finite number');
  const before = sizes.slice(0, k).reduce((a, b) => a + b, 0), through = before + sizes[k] + sizes[k + 1];
  const lo = before + min, hi = through - min;
  if (hi < lo) return sizes.slice();
  const target = Math.min(hi, Math.max(lo, Math.round(pos)));
  const out = sizes.slice();
  out[k] = target - before;
  out[k + 1] = through - target;
  return out;
}
// Moves the strip/body line. rowHeights[0] absorbs the opposite delta so the total stays fixed.
export function moveStrip(tabHeight, rowHeights, newTabHeight, min = RICH_MIN) {
  if (!Array.isArray(rowHeights) || rowHeights.length < 1) throw new RangeError('moveStrip: rowHeights must have at least one row');
  const total = tabHeight + rowHeights.reduce((a, b) => a + b, 0);
  const lo = min, hi = Math.min(total - min, tabHeight + rowHeights[0] - min);
  if (hi < lo || !Number.isFinite(newTabHeight)) return { tabHeight, rowHeights: rowHeights.slice() };
  const target = Math.min(hi, Math.max(lo, Math.round(newTabHeight)));
  const rows = rowHeights.slice();
  rows[0] = rowHeights[0] + tabHeight - target;
  return { tabHeight: target, rowHeights: rows };
}
// Integers summing exactly to total, proportional to sizes (largest-remainder), each at least 1.
export function rescaleSizes(sizes, total) {
  if (!Array.isArray(sizes) || sizes.length < 1 || !Number.isInteger(total) || total < sizes.length || sizes.some(s => !Number.isFinite(s) || s <= 0)) throw new RangeError('rescaleSizes requires positive sizes and an integer total of at least the number of sizes');
  const sum = sizes.reduce((a, b) => a + b, 0);
  const ideal = sizes.map(s => s * total / sum);
  const out = ideal.map(v => Math.max(1, Math.floor(v)));
  let diff = total - out.reduce((a, b) => a + b, 0);
  while (diff > 0) { let best = 0; for (let i = 1; i < out.length; i++) if (ideal[i] - out[i] > ideal[best] - out[best]) best = i; out[best]++; diff--; }
  while (diff < 0) { let best = -1; for (let i = 0; i < out.length; i++) if (out[i] > 1 && (best < 0 || out[i] - ideal[i] > out[best] - ideal[best])) best = i; out[best]--; diff++; }
  return out;
}

export function compile(design) {
  const messages = [];
  const result = { api: { messages, notificationDisabled: false }, variables: [], personalized: false, tracking: newTracking(), routes: [], richMenus: [], aliases: [], connector: {}, errors: [], warnings: [] };
  const error = (path, text) => result.errors.push(path + ': ' + text);
  const warn = (path, text) => result.warnings.push(path + ': ' + text);
  const columns = new Set();
  let allowVars = false;
  // Variables are {{ profile.column }} with an optional | default: "...". Liquid tags are not supported by the Python sender.
  const vars = (value, path) => {
    if (typeof value !== 'string') return false;
    let found = false;
    const remainder = value.replace(VARIABLE_RE, (_, col) => {
      found = true;
      if (!allowVars) error(path, 'variables are not allowed in this field');
      else if (RESERVED_COLUMNS.includes(col)) error(path, '{{ profile.' + col + ' }} is reserved; use tracking.mapping for click keys and never expose line_uid');
      else columns.add(col);
      return '';
    });
    if (/\{\{|\}\}/.test(remainder)) error(path, 'only {{ profile.column }} with optional | default: "..." is supported');
    if (/\{%|%\}/.test(remainder)) error(path, 'Liquid tags ({% %}) are not supported; the Workflow sender only substitutes {{ profile.column }}');
    return found;
  };
  const scanStrings = (value, path, depth = 0) => {
    if (depth > 24) return;
    if (typeof value === 'string') { vars(value, path); if (value.trim() && visiblePlaceholder(value)) error(path, 'replace the visible draft placeholder'); }
    else if (Array.isArray(value)) value.forEach((v, i) => scanStrings(v, path + '[' + i + ']', depth + 1));
    else if (object(value)) Object.keys(value).forEach(k => scanStrings(value[k], path + '.' + k, depth + 1));
  };
  const text = (v, path, max, required = false) => {
    if (v === undefined || v === null) v = '';
    if (typeof v === 'number') v = String(v);
    if (typeof v !== 'string') { error(path, 'must be a string'); return ''; }
    if (required && !v.trim()) error(path, 'is required');
    if (chars(v) > max) error(path, 'exceeds ' + max + ' characters');
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(v)) error(path, 'contains control characters');
    return v;
  };
  const body = (v, path, max, required = true) => {
    v = text(v, path, max, required);
    if (v && visiblePlaceholder(v)) error(path, 'replace the visible draft placeholder');
    if (vars(v, path)) warn(path, 'length after variable substitution is checked by the sender; resolved text must stay within ' + max + ' characters');
    return v;
  };
  const url = (v, path, image = false, required = true) => {
    v = text(v, path, 2000, required);
    if (!v) return '';
    if (placeholder(v)) error(path, 'replace the draft placeholder with a real URL');
    const hasVars = vars(v, path);
    if (hasVars && /^\{\{[^{}]*\}\}$/.test(v.trim())) { warn(path, 'the whole URL comes from a column; the sender rejects values that are not HTTPS'); return v; }
    if (hasVars) warn(path, 'URL after variable substitution is unverified; the sender percent-encodes substituted values');
    const candidate = v.replace(VARIABLE_RE, 'value');
    try {
      const parsed = new URL(candidate);
      if (/[\u0000- \u007f]/.test(candidate) || !(image ? parsed.protocol === 'https:' : ['https:', 'http:', 'line:', 'tel:'].includes(parsed.protocol)) || (['https:', 'http:'].includes(parsed.protocol) && !parsed.hostname) || parsed.username || parsed.password) throw new Error();
      if (!image && parsed.protocol === 'http:') warn(path, 'http links are allowed by LINE but https is recommended');
    } catch { error(path, image ? 'requires an absolute HTTPS URL without credentials' : 'requires an absolute https, http, line, or tel URL without credentials'); }
    return v;
  };
  const action = (a, path, labelLimit = 20, opts = {}) => {
    const { switchAliases = null, labelRequired = false, types = ACTION_TYPES } = opts;
    if (!object(a)) { error(path, 'action must be an object'); return { type: 'message', label: '未設定', text: '未設定' }; }
    const label = text(a.label, path + '.label', labelLimit, labelRequired);
    if (label && placeholder(label)) error(path + '.label', 'replace the draft placeholder');
    vars(label, path + '.label');
    const labelPart = label ? { label } : {};
    if (a.type === 'richmenuswitch' && switchAliases) {
      const alias = text(a.richMenuAliasId, path + '.richMenuAliasId', 32, true);
      if (!/^[a-z0-9_-]{1,32}$/.test(alias) || !switchAliases.has(alias)) error(path + '.richMenuAliasId', 'must reference an existing rich menu tab alias');
      return { type: 'richmenuswitch', ...labelPart, richMenuAliasId: alias, data: text(a.data, path + '.data', 300, true) };
    }
    if (!types.includes(a.type)) { error(path, 'supported action types are ' + types.join(', ') + (switchAliases ? ', richmenuswitch' : '')); return { type: 'message', ...labelPart, text: '未設定' }; }
    if (a.type === 'uri') return { type: 'uri', ...labelPart, uri: url(a.uri, path + '.uri') };
    if (a.type === 'message') { const t = text(a.text, path + '.text', 300, true); vars(t, path + '.text'); return { type: 'message', ...labelPart, text: t }; }
    if (a.type === 'postback') {
      const out = { type: 'postback', ...labelPart, data: text(a.data, path + '.data', 300, true) };
      if (a.displayText) { out.displayText = text(a.displayText, path + '.displayText', 300); vars(out.displayText, path + '.displayText'); }
      warn(path, 'postback needs a webhook receiver; nothing happens without one');
      return out;
    }
    if (a.type === 'clipboard') { const t = text(a.clipboardText, path + '.clipboardText', 1000, true); vars(t, path + '.clipboardText'); return { type: 'clipboard', ...labelPart, clipboardText: t }; }
    return { type: a.type, label: label || text(a.label, path + '.label', labelLimit, true) };
  };
  const actionList = (list, path, min, max, labelLimit, labelRequired = true) => {
    if (!Array.isArray(list) || list.length < min || list.length > max) error(path, 'requires ' + (min === max ? min : min + ' to ' + max) + ' actions');
    return (Array.isArray(list) ? list.slice(0, max + 1) : []).map((a, k) => action(a, path + '[' + k + ']', labelLimit, { labelRequired }));
  };
  const aspectOf = (card, cp) => {
    const aspectRatio = card.aspectRatio || '20:13', aspectMode = card.aspectMode || 'cover';
    const ratio = typeof aspectRatio === 'string' && /^(?:\d+(?:\.\d+)?):(?:\d+(?:\.\d+)?)$/.test(aspectRatio) ? aspectRatio.split(':').map(Number) : [];
    if (ratio.length !== 2 || ratio[0] <= 0 || ratio[1] <= 0 || ratio[0] / ratio[1] < 0.1 || ratio[0] / ratio[1] > 10) error(cp + '.aspectRatio', 'requires width:height with ratio 1:10..10:1');
    if (!['cover', 'fit'].includes(aspectMode)) error(cp + '.aspectMode', 'must be cover or fit');
    return { aspectRatio, aspectMode };
  };
  const cardBox = (card, cp) => {
    const gravity = card.gravity || 'top', layout = card.layout || 'vertical';
    if (!['top', 'center', 'bottom'].includes(gravity)) error(cp + '.gravity', 'must be top, center, or bottom');
    if (!['vertical', 'horizontal', 'baseline'].includes(layout)) error(cp + '.layout', 'must be vertical, horizontal, or baseline');
    if (card.backgroundColor && !colorOK(card.backgroundColor)) error(cp + '.backgroundColor', 'requires #RRGGBB or #RRGGBBAA');
    if (card.color && !colorOK(card.color)) error(cp + '.color', 'requires #RRGGBB or #RRGGBBAA');
    const box = { type: 'box', layout, contents: [], spacing: 'md' };
    if (layout === 'vertical') box.justifyContent = ({ top: 'flex-start', center: 'center', bottom: 'flex-end' })[gravity] || 'flex-start';
    if (card.backgroundColor) box.backgroundColor = card.backgroundColor;
    const line = (value, { bold = false, small = false } = {}) => {
      if (!value) return;
      box.contents.push({ type: 'text', text: value, wrap: true, flex: 0, ...(layout !== 'baseline' ? { gravity } : {}), ...(small ? { size: 'sm' } : {}), ...(bold ? { weight: 'bold', size: 'lg' } : {}), ...(card.color ? { color: card.color } : {}) });
    };
    return { box, line };
  };
  const flexBubble = (preset, card, cp) => {
    const { aspectRatio, aspectMode } = aspectOf(card, cp);
    const { box, line } = cardBox(card, cp);
    const hero = (tap) => ({ type: 'image', url: url(card.imageUrl, cp + '.imageUrl', true), size: 'full', aspectRatio, aspectMode, ...(tap ? { action: { type: 'uri', uri: url(card.linkUrl, cp + '.linkUrl') } } : {}) });
    const cta = (required) => {
      if (!required && !card.linkUrl && !card.buttonLabel) return null;
      const label = text(card.buttonLabel, cp + '.buttonLabel', 40, true);
      if (placeholder(label)) error(cp + '.buttonLabel', 'replace the draft placeholder');
      return { type: 'button', action: { type: 'uri', label, uri: url(card.linkUrl, cp + '.linkUrl') } };
    };
    if (preset === 'flex_outfit_carousel') {
      line(body(card.body, cp + '.body', 2000));
      return { type: 'bubble', size: 'mega', hero: hero(true), body: box };
    }
    if (preset === 'flex_image_button_carousel') {
      const button = cta(true);
      return { type: 'bubble', size: 'mega', hero: hero(false), footer: { type: 'box', layout: 'vertical', contents: [button] } };
    }
    if (preset === 'flex_product_carousel') {
      line(text(card.brand, cp + '.brand', 200), { small: true });
      line(body(card.title, cp + '.title', 200), { bold: true });
      line(body(card.body, cp + '.body', 2000, false));
      return { type: 'bubble', size: 'mega', hero: hero(false), body: box, footer: { type: 'box', layout: 'vertical', contents: [cta(true)] } };
    }
    // flex_card
    line(body(card.title, cp + '.title', 200, false), { bold: true });
    line(body(card.body, cp + '.body', 2000, false));
    const bubble = { type: 'bubble', size: 'mega' };
    if (card.imageUrl) bubble.hero = hero(false);
    const buttons = [];
    const main = cta(false); if (main) buttons.push(main);
    if (Array.isArray(card.actions)) card.actions.slice(0, 11).forEach((a, k) => buttons.push({ type: 'button', action: action(a, cp + '.actions[' + k + ']', 40, { labelRequired: true }) }));
    if (Array.isArray(card.actions) && card.actions.length > 10) error(cp + '.actions', 'supports at most 10 buttons');
    if (box.contents.length) bubble.body = box;
    if (buttons.length) bubble.footer = { type: 'box', layout: 'vertical', contents: buttons };
    if (!bubble.body && !bubble.hero && !bubble.footer) error(cp, 'requires text, image, or a button');
    return bubble;
  };
  const altTextOf = (msg, p, max) => {
    const alt = text(msg.altText || design.altText, p + '.altText', max, true);
    if (placeholder(alt)) error(p + '.altText', 'replace the visible draft placeholder');
    vars(alt, p + '.altText');
    return alt;
  };
  const card0 = (msg, p) => { if (!Array.isArray(msg.cards) || msg.cards.length !== 1 || !object(msg.cards[0])) { error(p + '.cards', 'this preset requires exactly one card'); return {}; } return msg.cards[0]; };
  const integerText = (v, path, re, label) => { const s = text(v, path, 100, true); if (s && !re.test(s)) error(path, label); return s; };

  if (!object(design)) { error('design', 'must be an object'); return result; }
  if (design.schemaVersion !== 1) error('schemaVersion', 'must be 1');
  if (!['message', 'richmenu'].includes(design.kind)) { error('kind', 'must be message or richmenu'); return result; }
  const name = text(design.name, 'name', 300, true);
  if (!CREATIVE_ID.test(design.creativeId || '')) error('creativeId', 'requires 2..40 chars: lowercase letter first, then lowercase letters, digits or _ (used for the Workflow folder and dig names)');

  if (design.kind === 'message') {
    result.api.notificationDisabled = design.notificationDisabled === true;
    if (!Array.isArray(design.messages) || design.messages.length < 1 || design.messages.length > 5) error('messages', 'requires 1 to 5 messages (LINE limit per request)');
    for (const [i, msg] of (Array.isArray(design.messages) ? design.messages.slice(0, 6) : []).entries()) {
      const p = 'messages[' + i + ']';
      if (!object(msg) || !PRESETS.some(x => x.id === msg.preset)) { error(p, 'unknown preset'); continue; }
      const preset = PRESETS.find(x => x.id === msg.preset);
      result.routes.push({ index: i, preset: msg.preset, type: preset.type });
      allowVars = true;
      if (preset.type !== 'flex' && msg.flexOverride != null) error(p + '.flexOverride', 'only Flex presets use Flex JSON overrides');
      let out = null;
      if (msg.preset === 'text') {
        out = { type: 'text', text: body(card0(msg, p).body, p + '.cards[0].body', 5000) };
      } else if (msg.preset === 'text_v2') {
        const c = card0(msg, p), t = body(c.body, p + '.cards[0].body', 5000);
        const substitution = {};
        const emojis = Array.isArray(c.emojis) ? c.emojis : [];
        if (emojis.length > 100) error(p + '.cards[0].emojis', 'supports at most 100 substitutions');
        emojis.slice(0, 101).forEach((e, k) => {
          const ep = p + '.cards[0].emojis[' + k + ']';
          if (!object(e) || !/^[A-Za-z0-9_]{1,20}$/.test(e.key || '')) { error(ep + '.key', 'requires 1..20 letters, digits or _'); return; }
          if (!/^[0-9a-f]{24}$/i.test(e.productId || '') || !/^\d{3}$/.test(e.emojiId || '')) error(ep, 'requires a LINE emoji productId (24 hex) and emojiId (3 digits)');
          substitution[e.key] = { type: 'emoji', productId: e.productId, emojiId: e.emojiId };
        });
        // In textV2, {key} is a substitution and {{ / }} are literal braces; our {{ profile.x }} variables are resolved before sending.
        const keys = [...t.replace(VARIABLE_RE, '').matchAll(/\{([A-Za-z0-9_]{1,20})\}/g)].map(m => m[1]);
        keys.forEach(k => { if (!substitution[k]) error(p + '.cards[0].body', '{' + k + '} has no emoji substitution'); });
        Object.keys(substitution).forEach(k => { if (!keys.includes(k)) warn(p + '.cards[0].emojis', 'substitution ' + k + ' is not used in the text'); });
        out = { type: 'textV2', text: t, ...(Object.keys(substitution).length ? { substitution } : {}) };
      } else if (msg.preset === 'sticker') {
        const c = card0(msg, p);
        out = { type: 'sticker', packageId: integerText(c.packageId, p + '.cards[0].packageId', /^\d{1,20}$/, 'requires a numeric packageId'), stickerId: integerText(c.stickerId, p + '.cards[0].stickerId', /^\d{1,20}$/, 'requires a numeric stickerId') };
        warn(p, 'only stickers listed as sendable by the Messaging API can be sent; confirm in the test send');
      } else if (msg.preset === 'image') {
        const c = card0(msg, p), original = url(c.imageUrl, p + '.cards[0].imageUrl', true);
        const preview = c.previewUrl ? url(c.previewUrl, p + '.cards[0].previewUrl', true) : original;
        if (!c.previewUrl) warn(p, 'previewImageUrl reuses the original image; LINE requires the preview to be JPEG/PNG <= 1 MB');
        out = { type: 'image', originalContentUrl: original, previewImageUrl: preview };
      } else if (msg.preset === 'video') {
        const c = card0(msg, p);
        out = { type: 'video', originalContentUrl: url(c.videoUrl, p + '.cards[0].videoUrl', true), previewImageUrl: url(c.previewUrl, p + '.cards[0].previewUrl', true) };
        if (c.trackingId) { const t = text(c.trackingId, p + '.cards[0].trackingId', 100); if (!/^[A-Za-z0-9!$%&'()*+,\-./:;=@_~]{1,100}$/.test(t)) error(p + '.cards[0].trackingId', 'uses unsupported characters'); out.trackingId = t; }
        warn(p, 'video must be MP4 <= 200 MB and preview JPEG/PNG <= 1 MB; playback is confirmed only by the test send');
      } else if (msg.preset === 'audio') {
        const c = card0(msg, p), d = Number(c.duration);
        if (!Number.isInteger(d) || d < 1) error(p + '.cards[0].duration', 'requires the audio length in milliseconds (positive integer)');
        out = { type: 'audio', originalContentUrl: url(c.audioUrl, p + '.cards[0].audioUrl', true), duration: Number.isInteger(d) ? d : 0 };
        warn(p, 'audio must be M4A or MP3 <= 200 MB');
      } else if (msg.preset === 'location') {
        const c = card0(msg, p), lat = Number(c.latitude), lng = Number(c.longitude);
        const coord = v => (typeof v === 'number' || (typeof v === 'string' && v.trim() !== '')) && Number.isFinite(Number(v));
        if (!coord(c.latitude) || !coord(c.longitude) || Math.abs(lat) > 90 || Math.abs(lng) > 180) error(p + '.cards[0]', 'latitude/longitude must be valid coordinates');
        out = { type: 'location', title: body(c.title, p + '.cards[0].title', 100), address: body(c.address, p + '.cards[0].address', 100), latitude: lat || 0, longitude: lng || 0 };
      } else if (msg.preset === 'coupon') {
        const c = card0(msg, p);
        out = { type: 'coupon', couponId: text(c.couponId, p + '.cards[0].couponId', 100, true) };
        if (out.couponId && placeholder(out.couponId)) error(p + '.cards[0].couponId', 'replace the placeholder');
        if (c.deliveryTag) { const t = text(c.deliveryTag, p + '.cards[0].deliveryTag', 30); out.deliveryTag = t; }
        warn(p, 'couponId must be created in the same LINE Official Account (LINE OA Manager / coupon API) and still be valid');
      } else if (msg.preset === 'imagemap') {
        const map = object(msg.imagemap) ? msg.imagemap : {};
        if (!object(msg.imagemap)) error(p + '.imagemap', 'requires imagemap configuration');
        const baseUrl = url(map.baseUrl, p + '.imagemap.baseUrl', true);
        if (/\.(?:png|jpe?g)$/i.test(baseUrl.split(/[?#]/)[0])) warn(p + '.imagemap.baseUrl', 'LINE requests {baseUrl}/{240|300|460|700|1040}; a plain image file URL usually fails unless the host serves those paths. See references/imagemap.md');
        if (!Number.isInteger(map.baseHeight) || map.baseHeight < 1 || map.baseHeight > 10000) error(p + '.imagemap.baseHeight', 'requires an integer from 1 to 10000');
        const altText = altTextOf(msg, p, 1500);
        if (!Array.isArray(map.areas) || map.areas.length < 1 || map.areas.length > 50) error(p + '.imagemap.areas', 'requires 1 to 50 tappable areas');
        const inside = (b, ap) => { const area = { x: b.x, y: b.y, width: b.width, height: b.height }; if (!Object.values(area).every(Number.isInteger) || area.x < 0 || area.y < 0 || area.width < 1 || area.height < 1 || area.x + area.width > 1040 || area.y + area.height > map.baseHeight) error(ap, 'integer bounds must be positive-sized and remain inside 1040 x baseHeight'); return area; };
        const actions = (Array.isArray(map.areas) ? map.areas.slice(0, 51) : []).map((entry, j) => {
          const ap = p + '.imagemap.areas[' + j + ']';
          if (!object(entry)) { error(ap, 'must be an object'); entry = {}; }
          const area = inside(object(entry.area) ? entry.area : entry, ap + '.area');
          const type = entry.type || 'uri';
          const out = { type, area };
          if (type === 'uri') out.linkUri = url(entry.linkUri, ap + '.linkUri');
          else if (type === 'message') { out.text = text(entry.text, ap + '.text', 400, true); vars(out.text, ap + '.text'); }
          else if (type === 'clipboard') { out.clipboardText = text(entry.clipboardText, ap + '.clipboardText', 1000, true); vars(out.clipboardText, ap + '.clipboardText'); }
          else error(ap + '.type', 'imagemap supports uri, message, clipboard');
          if (entry.label) { out.label = text(entry.label, ap + '.label', 100); if (placeholder(out.label)) error(ap + '.label', 'replace the draft placeholder'); }
          return out;
        });
        out = { type: 'imagemap', baseUrl, altText, baseSize: { width: 1040, height: map.baseHeight }, actions };
        if (object(map.video) && (map.video.videoUrl || map.video.previewUrl)) {
          const v = map.video, vp = p + '.imagemap.video';
          out.video = { originalContentUrl: url(v.videoUrl, vp + '.videoUrl', true), previewImageUrl: url(v.previewUrl, vp + '.previewUrl', true), area: inside(object(v.area) ? v.area : { x: 0, y: 0, width: 1040, height: map.baseHeight }, vp + '.area') };
          if (v.linkUri || v.label) out.video.externalLink = { linkUri: url(v.linkUri, vp + '.linkUri'), label: text(v.label, vp + '.label', 30, true) };
          warn(vp, 'imagemap video plays only on supported LINE versions; confirm with the test send');
        }
      } else if (msg.preset === 'buttons') {
        const c = card0(msg, p), hasImage = !!c.imageUrl, hasTitle = !!c.title;
        const t = { type: 'buttons' };
        if (hasImage) {
          t.thumbnailImageUrl = url(c.imageUrl, p + '.cards[0].imageUrl', true);
          if (!['rectangle', 'square'].includes(c.imageAspectRatio || 'rectangle')) error(p + '.cards[0].imageAspectRatio', 'must be rectangle or square');
          if (!['cover', 'contain'].includes(c.imageSize || 'cover')) error(p + '.cards[0].imageSize', 'must be cover or contain');
          t.imageAspectRatio = c.imageAspectRatio || 'rectangle'; t.imageSize = c.imageSize || 'cover';
          if (c.imageBackgroundColor) { if (!/^#[0-9a-f]{6}$/i.test(c.imageBackgroundColor)) error(p + '.cards[0].imageBackgroundColor', 'requires #RRGGBB'); t.imageBackgroundColor = c.imageBackgroundColor; }
        }
        if (hasTitle) t.title = body(c.title, p + '.cards[0].title', 40);
        t.text = body(c.body, p + '.cards[0].body', hasImage || hasTitle ? 60 : 160);
        if (c.defaultActionUrl) t.defaultAction = { type: 'uri', label: 'open', uri: url(c.defaultActionUrl, p + '.cards[0].defaultActionUrl') };
        t.actions = actionList(c.actions, p + '.cards[0].actions', 1, 4, 20);
        out = { type: 'template', altText: altTextOf(msg, p, 400), template: t };
      } else if (msg.preset === 'confirm') {
        const c = card0(msg, p);
        out = { type: 'template', altText: altTextOf(msg, p, 400), template: { type: 'confirm', text: body(c.body, p + '.cards[0].body', 240), actions: actionList(c.actions, p + '.cards[0].actions', 2, 2, 20) } };
      } else if (msg.preset === 'template_carousel') {
        const cards = Array.isArray(msg.cards) ? msg.cards : [];
        if (cards.length < 1 || cards.length > 10) error(p + '.cards', 'template carousel requires 1 to 10 columns');
        const withImage = cards.some(c => c && c.imageUrl), withTitle = cards.some(c => c && c.title);
        const counts = new Set(cards.map(c => Array.isArray(c && c.actions) ? c.actions.length : 0));
        if (counts.size > 1) error(p + '.cards', 'every column must have the same number of actions');
        if (withImage && cards.some(c => !c.imageUrl)) error(p + '.cards', 'if one column has an image, every column needs one');
        if (withTitle && cards.some(c => !c.title)) error(p + '.cards', 'if one column has a title, every column needs one');
        const columns = cards.slice(0, 11).map((c, j) => {
          const cp = p + '.cards[' + j + ']';
          if (!object(c)) { error(cp, 'must be an object'); c = {}; }
          const col = {};
          if (c.imageUrl) { col.thumbnailImageUrl = url(c.imageUrl, cp + '.imageUrl', true); if (c.imageBackgroundColor) col.imageBackgroundColor = c.imageBackgroundColor; }
          if (c.title) col.title = body(c.title, cp + '.title', 40);
          col.text = body(c.body, cp + '.body', withImage || withTitle ? 60 : 120);
          if (c.defaultActionUrl) col.defaultAction = { type: 'uri', label: 'open', uri: url(c.defaultActionUrl, cp + '.defaultActionUrl') };
          col.actions = actionList(c.actions, cp + '.actions', 1, 3, 20);
          return col;
        });
        const first = cards[0] || {};
        if (!['rectangle', 'square'].includes(first.imageAspectRatio || 'rectangle') || !['cover', 'contain'].includes(first.imageSize || 'cover')) error(p + '.cards[0]', 'imageAspectRatio must be rectangle/square and imageSize cover/contain');
        out = { type: 'template', altText: altTextOf(msg, p, 400), template: { type: 'carousel', columns, ...(withImage ? { imageAspectRatio: first.imageAspectRatio || 'rectangle', imageSize: first.imageSize || 'cover' } : {}) } };
      } else if (msg.preset === 'image_carousel') {
        const cards = Array.isArray(msg.cards) ? msg.cards : [];
        if (cards.length < 1 || cards.length > 10) error(p + '.cards', 'image carousel requires 1 to 10 columns');
        const columns = cards.slice(0, 11).map((c, j) => {
          const cp = p + '.cards[' + j + ']';
          if (!object(c)) { error(cp, 'must be an object'); c = {}; }
          const list = Array.isArray(c.actions) ? c.actions : [];
          if (list.length !== 1) error(cp + '.actions', 'each image needs exactly one action');
          return { imageUrl: url(c.imageUrl, cp + '.imageUrl', true), action: action(list[0], cp + '.actions[0]', 12) };
        });
        out = { type: 'template', altText: altTextOf(msg, p, 400), template: { type: 'image_carousel', columns } };
      } else {
        // Flex presets
        const altText = altTextOf(msg, p, 1500);
        let contents;
        if (msg.flexOverride !== null && msg.flexOverride !== undefined) {
          try { contents = JSON.parse(JSON.stringify(msg.flexOverride)); validateFlex(contents, p + '.flexOverride', error, text, url); }
          catch { error(p + '.flexOverride', 'must be JSON-serializable Flex contents'); }
        } else if (msg.preset === 'flex') {
          error(p + '.flexOverride', 'free Flex requires bubble or carousel JSON');
        } else {
          const carousel = CAROUSEL_PRESETS.includes(msg.preset);
          if (!Array.isArray(msg.cards) || msg.cards.length < 1 || msg.cards.length > (carousel ? 12 : 1)) error(p + '.cards', carousel ? 'requires 1 to 12 cards' : 'requires exactly one card');
          const bubbles = (Array.isArray(msg.cards) ? msg.cards.slice(0, 13) : []).map((card, j) => flexBubble(msg.preset, object(card) ? card : {}, p + '.cards[' + j + ']'));
          contents = carousel ? { type: 'carousel', contents: bubbles } : bubbles[0];
        }
        if (contents) {
          try { if (bytes(contents) > (contents.type === 'carousel' ? 50000 : 30000)) error(p, 'Flex contents exceed the LINE JSON byte limit'); } catch { error(p, 'invalid Unicode or JSON'); }
          scanStrings(contents, p + '.contents');
          out = { type: 'flex', altText, contents };
        }
      }
      if (!out) continue;
      // Quick reply and sender are common message properties.
      if (msg.quickReply !== undefined && !Array.isArray(msg.quickReply)) error(p + '.quickReply', 'must be an array');
      const qr = Array.isArray(msg.quickReply) ? msg.quickReply : [];
      if (qr.length > 13) error(p + '.quickReply', 'supports at most 13 buttons');
      if (qr.length) {
        if (i !== design.messages.length - 1) warn(p + '.quickReply', 'LINE shows quick reply buttons only for the last message in the request');
        out.quickReply = { items: qr.slice(0, 14).map((q, k) => {
          const qp = p + '.quickReply[' + k + ']';
          const item = { type: 'action', action: action(q, qp, 20, { labelRequired: true, types: QUICK_REPLY_TYPES }) };
          if (q && q.imageUrl) item.imageUrl = url(q.imageUrl, qp + '.imageUrl', true);
          return item;
        }) };
      }
      if (msg.sender != null) {
        if (!object(msg.sender)) error(p + '.sender', 'must be an object');
        else if (msg.sender.name || msg.sender.iconUrl) {
          const s = {};
          if (msg.sender.name) { s.name = text(msg.sender.name, p + '.sender.name', 20); if (/line/i.test(s.name)) error(p + '.sender.name', 'must not contain the word LINE'); }
          if (msg.sender.iconUrl) s.iconUrl = url(msg.sender.iconUrl, p + '.sender.iconUrl', true);
          out.sender = s;
        }
      }
      messages.push(out);
    }
    allowVars = false;
    result.variables = [...columns].sort();
    // Tracking: UTM parameters and the hashed click mapping key are appended by the sender to every http(s) link.
    const tr = object(design.tracking) ? design.tracking : newTracking();
    const utm = object(tr.utm) ? tr.utm : {};
    const mapping = object(tr.mapping) ? tr.mapping : {};
    const t = result.tracking;
    t.utm.enabled = utm.enabled === true;
    for (const key of ['source', 'medium', 'campaign', 'content', 'term']) {
      const v = text(utm[key], 'tracking.utm.' + key, 200, t.utm.enabled && ['source', 'medium', 'campaign'].includes(key));
      if (v && !/^[A-Za-z0-9_\-.~{}| ":]+$/.test(v.replace(VARIABLE_RE, 'x'))) error('tracking.utm.' + key, 'use ASCII letters, digits, _ - . ~ (or a {{ profile.column }} variable)');
      allowVars = true; vars(v, 'tracking.utm.' + key); allowVars = false;
      t.utm[key] = v;
    }
    t.mapping.enabled = mapping.enabled === true;
    t.mapping.param = mapping.param === undefined ? 'trk_id' : mapping.param;
    if (!/^[a-z][a-z0-9_]{1,30}$/.test(t.mapping.param)) error('tracking.mapping.param', 'requires a lowercase query parameter name');
    if (t.utm.enabled && ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term'].includes(t.mapping.param)) error('tracking.mapping.param', 'must not collide with UTM parameter names');
    t.domains = Array.isArray(tr.domains) ? tr.domains.filter(d => typeof d === 'string' && d.trim()).map(d => d.trim().toLowerCase()) : [];
    t.domains.forEach((d, k) => { if (!/^(?:\*\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+$/.test(d)) error('tracking.domains[' + k + ']', 'requires a host name such as shop.example.co.jp or *.example.co.jp'); });
    t.openExternalBrowser = tr.openExternalBrowser === true;
    if ((t.utm.enabled || t.mapping.enabled) && !t.domains.length) warn('tracking.domains', 'no domain allowlist: UTM and the click key are appended to every http(s) link, including third-party sites');
    result.variables = [...columns].sort();
    result.personalized = result.variables.length > 0 || t.mapping.enabled;
    if (result.variables.length) warn('variables', 'columns ' + result.variables.join(', ') + ' must exist in the audience SQL output; NULL becomes the default value or an empty string');
    const declared = Array.isArray(design.variables) ? design.variables.map(v => v && v.column).filter(Boolean) : [];
    if (declared.length) result.variables.forEach(c => { if (!declared.includes(c)) warn('variables', c + ' is not in the variable catalog fetched at setup; check the column name'); });
  } else {
    const menu = design.richMenu;
    if (!object(menu)) { error('richMenu', 'must be an object'); return result; }
    const { width, height, rows, columns } = menu;
    if (!Number.isInteger(width) || width < 800 || width > 2500 || !Number.isInteger(height) || height < 250 || width / height < 1.45) error('richMenu.size', 'width 800..2500, height >= 250 and width/height >= 1.45 are required');
    if (!Number.isInteger(rows) || rows < 1 || rows > 6 || !Number.isInteger(columns) || columns < 1 || columns > 6) error('richMenu.grid', 'rows/columns must be integers from 1 to 6');
    if (!['grid', 'grid-tabs'].includes(menu.layout)) error('richMenu.layout', 'must be grid or grid-tabs');
    const tabs = Array.isArray(menu.tabs) ? menu.tabs : [];
    if (tabs.length < 1 || tabs.length > 10) error('richMenu.tabs', 'requires 1 to 10 tabs');
    if (menu.layout === 'grid' && tabs.length !== 1) error('richMenu.tabs', 'multiple tabs require grid-tabs layout');
    const strip = menu.layout === 'grid-tabs' ? menu.tabHeight : 0;
    if (!Number.isInteger(strip) || strip < 0 || strip >= height || (menu.layout === 'grid-tabs' && strip < 1)) error('richMenu.tabHeight', 'must be a positive integer smaller than height for grid-tabs');
    if (rows * columns + (strip ? tabs.length : 0) > 20) error('richMenu.areas', 'LINE allows at most 20 areas per rich menu');
    const aliases = new Set();
    for (const [i, tab] of tabs.slice(0, 11).entries()) {
      if (!object(tab)) { error('richMenu.tabs[' + i + ']', 'must be an object'); continue; }
      if (typeof tab.alias !== 'string' || !/^[a-z0-9_-]{1,32}$/.test(tab.alias)) error('richMenu.tabs[' + i + '].alias', 'requires 1..32 lowercase letters, digits, underscores or hyphens');
      if (aliases.has(tab.alias)) error('richMenu.tabs[' + i + '].alias', 'must be unique');
      aliases.add(tab.alias);
    }
    // Custom geometry. Each list is checked only when the grid dimensions are valid.
    const dimsOK = [width, height, rows, columns].every(Number.isInteger) && (menu.layout !== 'grid-tabs' || Number.isInteger(menu.tabHeight));
    const sizeList = (value, path, count, total, label) => {
      if (!Array.isArray(value) || value.length !== count) { error(path, 'must be an array of exactly ' + count + ' positive integers'); return; }
      let valid = true;
      value.forEach((v, i) => { if (!Number.isInteger(v) || v <= 0) { error(path + '[' + i + ']', 'must be a positive integer'); valid = false; } });
      if (valid && value.reduce((a, b) => a + b, 0) !== total) error(path, 'must sum to ' + total + ' (' + label + ')');
    };
    if (menu.gap !== undefined && (!Number.isInteger(menu.gap) || menu.gap < 0 || menu.gap > RICH_GAP_MAX)) error('richMenu.gap', 'must be an integer from 0 to ' + RICH_GAP_MAX);
    if (dimsOK) {
      if (menu.colWidths !== undefined) sizeList(menu.colWidths, 'richMenu.colWidths', columns, width, 'width');
      if (menu.rowHeights !== undefined) sizeList(menu.rowHeights, 'richMenu.rowHeights', rows, height - (menu.layout === 'grid-tabs' ? menu.tabHeight : 0), 'height minus tabHeight');
      if (menu.layout === 'grid-tabs') { if (menu.tabWidths !== undefined) sizeList(menu.tabWidths, 'richMenu.tabWidths', tabs.length, width, 'width'); }
      else if (menu.tabWidths !== undefined) warn('richMenu.tabWidths', 'ignored on grid layout; tabWidths applies only to grid-tabs');
    }
    const layoutOK = !result.errors.some(e => /^richMenu\.(size|grid|tabHeight|areas|colWidths|rowHeights|tabWidths|gap)[:\[]/.test(e));
    let cells = null;
    if (layoutOK) {
      cells = richCellBounds(menu);
      cells.tabs.forEach((box, t) => { if (box.width < RICH_MIN) error('richMenu.tabWidths[' + t + ']', 'cell too small: width ' + box.width + ' after gap inset is below ' + RICH_MIN); });
      if (cells.tabs.length && cells.tabs[0].height < RICH_MIN) error('richMenu.tabHeight', 'cell too small: tab strip height ' + cells.tabs[0].height + ' after gap inset is below ' + RICH_MIN);
      for (let c = 0; c < columns; c++) if (cells.cells[c].width < RICH_MIN) error('richMenu.colWidths[' + c + ']', 'cell too small: width ' + cells.cells[c].width + ' after gap inset is below ' + RICH_MIN);
      for (let r = 0; r < rows; r++) if (cells.cells[r * columns].height < RICH_MIN) error('richMenu.rowHeights[' + r + ']', 'cell too small: height ' + cells.cells[r * columns].height + ' after gap inset is below ' + RICH_MIN);
    }
    if (layoutOK) {
      for (const [i, tab] of tabs.slice(0, 10).entries()) {
        if (!object(tab)) continue;
        const p = 'richMenu.tabs[' + i + ']';
        const tabName = text(tab.name, p + '.name', 300, true);
        const chatBarText = text(menu.chatBarText || 'メニュー', 'richMenu.chatBarText', 14, true);
        const imageUrl = url(tab.imageUrl, p + '.imageUrl', true);
        const areas = [];
        const box = b => ({ x: b.x, y: b.y, width: b.width, height: b.height });
        cells.tabs.forEach((b, t) => {
          const target = tabs[t];
          areas.push({ bounds: box(b), action: { type: 'richmenuswitch', richMenuAliasId: target && target.alias, data: 'tab=' + encodeURIComponent(target && target.alias || '') } });
        });
        if (!Array.isArray(tab.actions) || tab.actions.length !== rows * columns) error(p + '.actions', 'requires exactly rows * columns actions');
        cells.cells.forEach((b, k) => {
          areas.push({ bounds: box(b), action: action(tab.actions && tab.actions[k], p + '.actions[' + k + ']', 20, { switchAliases: aliases }) });
        });
        const symbolicId = 'richmenu-' + (i + 1);
        result.richMenus.push({ symbolicId, alias: tab.alias, imageUrl, create: { size: { width, height }, selected: false, name: name + ' / ' + tabName, chatBarText, areas } });
        if (chars(name + ' / ' + tabName) > 300) error(p + '.name', 'combined rich menu name exceeds 300 characters');
        result.aliases.push({ richMenuAliasId: tab.alias, richMenuId: '__REQUIRED_RICH_MENU_ID__:' + symbolicId });
      }
    }
    result.connector = { outputColumns: ['line_uid'], connector_config: { target: 'rich_menu', rich_menu_action: 'link', use_rich_menu_id: true, rich_menu_id: '${rich_menu_id}', rich_menu_skip_invalid_users: true }, note: 'The Workflow creates the menus and aliases with the Messaging API, then links the first tab to the audience through the LINE Messaging connector (or bulk link API). rich_menu_id is filled in at run time.' };
    warn('richMenu.images', 'the Workflow downloads each image URL and uploads it to LINE; JPEG/PNG <= 1 MB with exactly the menu width and height');
  }
  return result;
}


function validateFlex(root, path, error, text, url) {
  const visit = (node, p, depth = 0, context = {}) => {
    if (depth > 20 || !object(node)) { error(p, 'invalid or excessively nested Flex component'); return; }
    const type = node.type;
    if (type === 'bubble') {
      if (node.size && !['nano', 'micro', 'deca', 'hecto', 'kilo', 'mega', 'giga'].includes(node.size)) error(p + '.size', 'unsupported bubble size');
      if (bytes(node) > 30000) error(p, 'bubble exceeds the 30000 byte limit');
      if (!node.body && !node.hero && !node.header && !node.footer) error(p, 'bubble requires content');
      for (const part of ['header', 'hero', 'body', 'footer']) if (node[part]) {
        if (part !== 'hero' && node[part].type !== 'box') error(p + '.' + part, 'bubble section must be a box');
        if (part === 'hero' && !['box', 'image', 'video'].includes(node[part].type)) error(p + '.hero', 'hero must be an image, box, or constrained native video');
        visit(node[part], p + '.' + part, depth + 1, { directVideoHero: part === 'hero' && depth === 0 && root.type === 'bubble', bubbleSize: node.size || 'mega' });
      }
    } else if (type === 'carousel') {
      if (depth !== 0 || !Array.isArray(node.contents) || node.contents.length < 1 || node.contents.length > 12) error(p, 'carousel requires 1..12 bubbles at the root');
      if (Array.isArray(node.contents)) {
        if (new Set(node.contents.map(v => v && (v.size || 'mega'))).size > 1) error(p, 'carousel bubbles must have uniform size');
        node.contents.slice(0, 13).forEach((v, i) => { if (v && v.type !== 'bubble') error(p, 'carousel children must be bubbles'); visit(v, p + '.contents[' + i + ']', depth + 1); });
      }
    } else if (type === 'box') {
      if (!['vertical', 'horizontal', 'baseline'].includes(node.layout)) error(p + '.layout', 'invalid box layout');
      if (!Array.isArray(node.contents) || !node.contents.length || node.contents.length > 100) error(p, 'box requires 1..100 components');
      if (Array.isArray(node.contents)) node.contents.slice(0, 101).forEach((v, i) => {
        if (v && ['bubble', 'carousel', 'span'].includes(v.type)) error(p, 'invalid box child type');
        if (node.layout === 'baseline' && (!v || !['text', 'icon', 'filler'].includes(v.type))) error(p, 'baseline boxes only allow text, icon, or filler children');
        visit(v, p + '.contents[' + i + ']', depth + 1);
      });
    } else if (type === 'text' || type === 'span') {
      if (node.text !== undefined) {
        const value = text(node.text, p + '.text', 2000, true);
        if (visiblePlaceholder(value)) error(p + '.text', 'replace the visible draft placeholder');
      }
      else if (!Array.isArray(node.contents) || !node.contents.length) error(p, 'text requires text or spans');
      if (Array.isArray(node.contents)) node.contents.forEach((v, i) => { if (!v || v.type !== 'span') error(p, 'text children must be spans'); visit(v, p + '.contents[' + i + ']', depth + 1); });
    } else if (type === 'image' || type === 'icon') url(node.url, p + '.url', true);
    else if (type === 'video') {
      if (!context.directVideoHero) error(p, 'native video is only allowed directly in a root bubble.hero, never in a carousel or nested box');
      if (!['kilo', 'mega', 'giga'].includes(context.bubbleSize)) error(p, 'native video requires bubble size kilo, mega, or giga');
      url(node.url, p + '.url', true); url(node.previewUrl, p + '.previewUrl', true);
      const ratio = typeof node.aspectRatio === 'string' && /^(?:\d+(?:\.\d+)?):(?:\d+(?:\.\d+)?)$/.test(node.aspectRatio) ? node.aspectRatio.split(':').map(Number) : [];
      if (ratio.length !== 2 || !ratio.every(v => Number.isFinite(v) && v > 0)) error(p + '.aspectRatio', 'native video requires a positive width:height aspectRatio');
      if (!object(node.altContent) || !['box', 'image'].includes(node.altContent.type)) error(p + '.altContent', 'native video requires an alternative box or image');
      else visit(node.altContent, p + '.altContent', depth + 1);
    } else if (type === 'button') { if (!object(node.action)) error(p, 'button requires an action'); }
    else if (!['separator', 'filler'].includes(type)) error(p, 'unsupported Flex component');
    if (node.action) {
      const a = node.action;
      if (!object(a)) error(p + '.action', 'must be an object');
      else {
        if (a.label !== undefined || type === 'button') text(a.label, p + '.action.label', 40, type === 'button');
        if (a.type === 'uri') url(a.uri, p + '.action.uri');
        else if (a.type === 'message') text(a.text, p + '.action.text', 300, true);
        else if (a.type === 'postback') text(a.data, p + '.action.data', 300, true);
        else error(p + '.action', 'unsupported action type');
      }
    }
    for (const key of ['color', 'backgroundColor', 'borderColor']) if (node[key] && !colorOK(node[key])) error(p + '.' + key, 'invalid color');
    if (node.gravity && (!['text', 'image', 'icon', 'button'].includes(type) || !['top', 'center', 'bottom'].includes(node.gravity))) error(p + '.gravity', 'gravity is only supported on text/image/icon/button components with top, center, or bottom');
  };
  if (!object(root) || !['bubble', 'carousel'].includes(root.type)) error(path, 'Flex contents must be a bubble or carousel');
  else visit(root, path);
}
