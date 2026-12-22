/* Pure shared model: usable by Node and by the standalone, offline editor. */
export const PRESETS = [
  { id: 'text', label: 'テキスト', note: 'LINEネイティブ textV2', route: 'native-textv2' },
  { id: 'imagemap', label: 'イメージマップ', note: 'LINEネイティブ imagemap・画像アップロード必要', route: 'native-imagemap' },
  { id: 'image', label: '画像', note: 'Flex画像カード', route: 'flex' },
  { id: 'video', label: '動画', note: 'Flex動画（既定はポスター＋リンク、heroモードはネイティブFlex動画）', route: 'flex' },
  { id: 'audio', label: '音声', note: '説明と音声ページへのリンク（プレーヤーではありません）', route: 'flex' },
  { id: 'sticker', label: 'スタンプ風', note: '画像による代替（ネイティブスタンプではありません）', route: 'flex' },
  { id: 'location', label: '位置情報', note: '住所と地図リンクによる代替', route: 'flex' },
  { id: 'coupon', label: 'クーポン風', note: 'クーポンコードの表示のみ（発行・利用・期限管理なし）', route: 'flex' },
  { id: 'buttons', label: 'ボタン', note: 'Flexカードとリンクボタン', route: 'flex' },
  { id: 'confirm', label: '確認', note: 'Flexカードと2つのリンク（ネイティブ確認テンプレートではありません）', route: 'flex' },
  { id: 'carousel', label: '商品カルーセル', note: 'Flex商品カルーセル（最大12枚、Engageは10枚までを推奨）', route: 'flex' },
  { id: 'outfit_carousel', label: 'コーディネートカルーセル', note: 'Flexコーディネートカード（最大12枚）', route: 'flex' },
  { id: 'image_button_carousel', label: '画像＋ボタンカルーセル', note: 'Flex画像とリンクボタン（最大12枚）', route: 'flex' },
  { id: 'image_carousel', label: '画像カルーセル', note: 'LINE基本カルーセル形式（最大12枚、各画像のタップでリンク先へ。タイトル・本文・ボタンは使わない）', route: 'flex' },
  { id: 'flex', label: '自由なFlex', note: 'カードまたは検証対象のFlex JSON', route: 'flex' }
];

export function newMessage(preset = 'text') {
  if (!PRESETS.some(p => p.id === preset)) throw new Error('Unknown preset: ' + preset);
  const imageOnly = ['image', 'image_carousel', 'sticker'].includes(preset);
  const card = () => ({ title: imageOnly ? '' : 'タイトル', body: imageOnly ? '' : '本文を入力してください', brand: '', couponCode: '', imageUrl: '', aspectRatio: '20:13', aspectMode: 'cover', linkUrl: '', buttonLabel: preset === 'confirm' ? '' : '詳しく見る', videoMode: 'link', videoUrl: '', previewUrl: '', latitude: '', longitude: '', address: '', backgroundColor: '#FFFFFF', color: '#222222', gravity: 'top', layout: 'vertical', ...(preset === 'confirm' ? { actions: [{ type: 'uri', label: 'はい', uri: '' }, { type: 'uri', label: 'いいえ', uri: '' }] } : {}) });
  return { preset, altText: '', cards: Array.from({ length: ['carousel', 'image_carousel', 'outfit_carousel', 'image_button_carousel'].includes(preset) ? 3 : 1 }, card), flexOverride: null, ...(preset === 'imagemap' ? { imagemap: { baseUrl: '', baseHeight: 1040, areas: [] } } : {}) };
}

export function newDesign(kind = 'message', name = 'LINE下書き') {
  if (!['message', 'richmenu'].includes(kind)) throw new Error('Invalid design kind');
  return { schemaVersion: 1, kind, name, campaignName: name, lineSenderAccountId: '', altText: 'LINEからのお知らせ', messages: [newMessage('text')], richMenu: { width: 2500, height: 1686, rows: 2, columns: 3, layout: 'grid', chatBarText: 'メニュー', tabHeight: 240, tabs: [{ name: 'メニューA', alias: 'menu-a', imageUrl: '', actions: Array.from({ length: 6 }, (_, i) => ({ type: 'uri', label: 'メニュー' + (i + 1), uri: '' })) }] } };
}

const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const bytes = v => unescape(encodeURIComponent(JSON.stringify(v))).length;
const chars = v => Array.from(v).length;
const utf16 = v => v.length; // LINE counts message text and altText in UTF-16 code units (an emoji counts as 2).
const visiblePlaceholder = v => typeof v === 'string' && /^(?:タイトル|本文を入力してください|未設定)$/.test(v.trim());
const placeholder = v => !v || visiblePlaceholder(v) || /example\.(?:com|org|net)|\.invalid(?:\/|$)|^\.{2,}$/i.test(v) || /__REQUIRED|\bYOUR[_ -]|\bTODO(?![A-Za-z])/.test(v);
const colorOK = v => /^#[0-9a-f]{6}(?:[0-9a-f]{2})?$/i.test(v);
// LINE image/video aspectRatio: "{width}:{height}", each 1..100000, height at most three times width. maxWide keeps a stricter wide limit.
export const aspectRatioOK = (v, maxWide = Infinity) => { const m = typeof v === 'string' && /^(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)$/.exec(v); if (!m) return false; const w = Number(m[1]), h = Number(m[2]); return w >= 1 && h >= 1 && w <= 100000 && h <= 100000 && h <= 3 * w + 1e-9 && w <= maxWide * h + 1e-9; };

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
  const result = { engage: { campaign: { type: 'campaign', name: '', campaign_type: 'line', line: { line_sender_account_id: '', messages } }, messages, liquidColumns: [] }, routes: [], flexMessages: [], richMenus: [], aliases: [], connector: {}, errors: [], warnings: [] };
  const error = (path, text) => result.errors.push(path + ': ' + text);
  const warn = (path, text) => result.warnings.push(path + ': ' + text);
  const columns = new Set();
  let allowLiquid = false;
  const liquid = (value, path) => {
    const expressions = value.match(/\{\{[\s\S]*?\}\}/g) || [];
    let remainder = value;
    for (const expression of expressions) {
      const match = /^\{\{\s*profile\.([A-Za-z_][A-Za-z0-9_]*)\s*(?:\|\s*default:\s*"(?:[^"\\]|\\.)*"\s*)?\}\}$/.exec(expression);
      if (!allowLiquid || !match) error(path, 'only {{ profile.identifier }} with optional | default: "..." is supported');
      else columns.add(match[1]);
      remainder = remainder.replace(expression, '');
    }
    if (remainder.includes('{{')) error(path, 'unclosed or unsupported Liquid expression');
    const tags = remainder.match(/\{%[\s\S]*?%\}/g) || [];
    for (const tag of tags) {
      if (!allowLiquid) error(path, 'Liquid tags are supported only in textV2 and Flex');
      else for (const match of tag.matchAll(/\bprofile\.([A-Za-z_][A-Za-z0-9_]*)/g)) columns.add(match[1]);
      remainder = remainder.replace(tag, '');
    }
    if (remainder.includes('{%')) error(path, 'unclosed Liquid tag');
    return expressions.length > 0 || tags.length > 0;
  };
  const scanStrings = (value, path, depth = 0) => {
    if (depth > 24) return;
    if (typeof value === 'string') { liquid(value, path); if (value.trim() && placeholder(value)) error(path, 'replace the visible draft placeholder'); }
    else if (Array.isArray(value)) value.forEach((v, i) => scanStrings(v, path + '[' + i + ']', depth + 1));
    else if (object(value)) Object.keys(value).forEach(k => scanStrings(value[k], path + '.' + k, depth + 1));
  };
  const text = (v, path, max, required = false, count = chars) => {
    if (v === undefined || v === null) v = '';
    if (typeof v !== 'string') { error(path, 'must be a string'); return ''; }
    if (required && !v.trim()) error(path, 'is required');
    if (count(v) > max) error(path, 'exceeds ' + max + (count === utf16 ? ' characters (UTF-16; an emoji counts as 2)' : ' characters'));
    if (/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(v)) error(path, 'contains control characters');
    return v;
  };
  // image: HTTPS only. max: image URLs allow 2000 characters, tap/link URLs 1000.
  const url = (v, path, image = false, max = image ? 2000 : 1000) => {
    v = text(v, path, max, true);
    if (placeholder(v)) error(path, 'replace the draft placeholder with a real URL');
    const hasLiquid = liquid(v, path);
    if (allowLiquid && hasLiquid) warn(path, 'URL after Liquid expansion is unverified; ensure the resolved URL satisfies LINE requirements');
    if (allowLiquid && /^\{\{[\s\S]*\}\}$/.test(v)) return v;
    const candidate = allowLiquid ? v.replace(/\{\{[\s\S]*?\}\}/g, 'profile-value').replace(/\{%[\s\S]*?%\}/g, '') : v;
    try {
      const parsed = new URL(candidate);
      if (/[\u0000- \u007f]/.test(candidate) || !(image ? parsed.protocol === 'https:' : ['https:', 'line:', 'tel:'].includes(parsed.protocol)) || (parsed.protocol === 'https:' ? !parsed.hostname : !parsed.pathname && !parsed.hostname) || parsed.username || parsed.password) throw new Error();
    } catch { error(path, image ? 'requires an absolute HTTPS URL without credentials' : 'requires an absolute HTTPS, line, or tel URL without credentials'); }
    return v;
  };
  const action = (a, path, labelLimit = 20, switchAliases = null) => {
    if (!object(a)) { error(path, 'action must be an object'); return { type: 'message', text: '未設定' }; }
    const label = text(a.label, path + '.label', labelLimit, labelLimit === 40);
    if ((label || labelLimit === 40) && placeholder(label)) error(path + '.label', 'replace the draft placeholder');
    const labelPart = label ? { label } : {};
    if (a.type === 'uri') return { type: 'uri', ...labelPart, uri: url(a.uri, path + '.uri') };
    if (a.type === 'message') return { type: 'message', ...labelPart, text: text(a.text, path + '.text', 300, true) };
    if (a.type === 'postback') {
      const out = { type: 'postback', ...labelPart, data: text(a.data, path + '.data', 300, true) };
      if (a.displayText) out.displayText = text(a.displayText, path + '.displayText', 300);
      return out;
    }
    if (a.type === 'richmenuswitch' && switchAliases) {
      const alias = text(a.richMenuAliasId, path + '.richMenuAliasId', 32, true);
      if (!/^[a-z0-9_-]{1,32}$/.test(alias) || !switchAliases.has(alias)) error(path + '.richMenuAliasId', 'must reference an existing rich menu tab alias');
      return { type: 'richmenuswitch', ...labelPart, richMenuAliasId: alias, data: text(a.data, path + '.data', 300, true) };
    }
    error(path, switchAliases ? 'supported action types are uri, message, postback, richmenuswitch' : 'supported Flex action types are uri, message, postback; richmenuswitch is richmenu-only');
    return { type: 'message', label, text: '未設定' };
  };
  const aspectOf = (card, cp) => {
    const aspectRatio = card.aspectRatio || '20:13', aspectMode = card.aspectMode || 'cover';
    if (!aspectRatioOK(aspectRatio, 10)) error(cp + '.aspectRatio', 'requires width:height from 1:3 to 10:1 (height at most 3 times width, each value at least 1)');
    if (!['cover', 'fit'].includes(aspectMode)) error(cp + '.aspectMode', 'must be cover or fit');
    return { aspectRatio, aspectMode };
  };
  // LINE basic carousel shape: each bubble is a mega bubble whose only content is a hero image tapping linkUrl.
  // Title, body, brand, and button fields are ignored for this preset, so they never block export.
  const imageCarouselBubble = (card, cp) => {
    const { aspectRatio, aspectMode } = aspectOf(card, cp);
    const imageUrl = url(card.imageUrl, cp + '.imageUrl', true);
    const linkUrl = url(card.linkUrl, cp + '.linkUrl', true, 1000);
    return { type: 'bubble', size: 'mega', hero: { type: 'image', url: imageUrl, size: 'full', aspectRatio, aspectMode, action: { type: 'uri', uri: linkUrl } } };
  };
  // Carousel-card helpers: gravity, layout, and colors follow the generic Flex card rules.
  const cardBox = (card, cp) => {
    const gravity = card.gravity || 'top', layout = card.layout || 'vertical';
    if (!['top', 'center', 'bottom'].includes(gravity)) error(cp + '.gravity', 'must be top, center, or bottom');
    if (!['vertical', 'horizontal', 'baseline'].includes(layout)) error(cp + '.layout', 'must be vertical, horizontal, or baseline');
    if (card.backgroundColor && !colorOK(card.backgroundColor)) error(cp + '.backgroundColor', 'requires #RRGGBB or #RRGGBBAA');
    if (card.color && !colorOK(card.color)) error(cp + '.color', 'requires #RRGGBB or #RRGGBBAA');
    const box = { type: 'box', layout, contents: [], spacing: 'md' };
    if (layout === 'vertical') box.justifyContent = ({ top: 'flex-start', center: 'center', bottom: 'flex-end' })[gravity] || 'flex-start';
    else if (layout === 'baseline') warn(cp, 'baseline layout ignores gravity; text follows the common baseline');
    if (card.backgroundColor) box.backgroundColor = card.backgroundColor;
    const line = (value, { bold = false, small = false } = {}) => {
      if (!value) return;
      box.contents.push({ type: 'text', text: value, wrap: true, flex: 0, ...(layout !== 'baseline' ? { gravity: ['top', 'center', 'bottom'].includes(gravity) ? gravity : 'top' } : {}), ...(small ? { size: 'sm' } : {}), ...(bold ? { weight: 'bold', size: 'lg' } : {}), ...(card.color ? { color: card.color } : {}) });
    };
    return { box, line };
  };
  const noCardActions = (card, cp) => { if (card.actions !== undefined && (!Array.isArray(card.actions) || card.actions.length)) error(cp + '.actions', 'carousel presets use buttonLabel and linkUrl; card.actions is not supported here'); };
  // 商品カルーセル: the hero image has no tap action. Brand (optional) → title (required) → body (optional) text, and one footer button opens linkUrl.
  const productBubble = (card, cp) => {
    noCardActions(card, cp);
    const { aspectRatio, aspectMode } = aspectOf(card, cp);
    const imageUrl = url(card.imageUrl, cp + '.imageUrl', true);
    const brand = text(card.brand, cp + '.brand', 200);
    const title = text(card.title, cp + '.title', 200, true);
    const body = text(card.body, cp + '.body', 2000);
    if (title && visiblePlaceholder(title)) error(cp + '.title', 'replace the visible draft placeholder');
    if (body && visiblePlaceholder(body)) error(cp + '.body', 'replace the visible draft placeholder');
    const buttonLabel = text(card.buttonLabel, cp + '.buttonLabel', 40, true);
    if (buttonLabel && placeholder(buttonLabel)) error(cp + '.buttonLabel', 'replace the draft placeholder');
    const linkUrl = url(card.linkUrl, cp + '.linkUrl', true, 1000);
    const { box, line } = cardBox(card, cp);
    line(brand, { small: true }); line(title, { bold: true }); line(body);
    if (!box.contents.length) box.contents.push({ type: 'text', text: '未設定' });
    return { type: 'bubble', size: 'mega', hero: { type: 'image', url: imageUrl, size: 'full', aspectRatio, aspectMode }, body: box, footer: { type: 'box', layout: 'vertical', contents: [{ type: 'button', action: { type: 'uri', label: buttonLabel, uri: linkUrl } }] } };
  };
  // コーディネートカルーセル: the hero image itself opens linkUrl. The only text is the required 紹介文 body. Title, brand, and buttonLabel are ignored.
  const coordinateBubble = (card, cp) => {
    noCardActions(card, cp);
    const { aspectRatio, aspectMode } = aspectOf(card, cp);
    const imageUrl = url(card.imageUrl, cp + '.imageUrl', true);
    const linkUrl = url(card.linkUrl, cp + '.linkUrl', true, 1000);
    const body = text(card.body, cp + '.body', 2000, true);
    if (body && visiblePlaceholder(body)) error(cp + '.body', 'replace the visible draft placeholder');
    const { box, line } = cardBox(card, cp);
    line(body);
    if (!box.contents.length) box.contents.push({ type: 'text', text: '未設定' });
    return { type: 'bubble', size: 'mega', hero: { type: 'image', url: imageUrl, size: 'full', aspectRatio, aspectMode, action: { type: 'uri', uri: linkUrl } }, body: box };
  };
  if (!object(design)) { error('design', 'must be an object'); return result; }
  if (design.schemaVersion !== 1) error('schemaVersion', 'must be 1');
  if (!['message', 'richmenu'].includes(design.kind)) { error('kind', 'must be message or richmenu'); return result; }
  const name = text(design.name, 'name', 300, true);

  if (design.kind === 'message') {
    const rawCampaignName = text(design.campaignName, 'campaignName', 300, true);
    const campaignName = rawCampaignName.trim();
    if (/[\u0000-\u001f\u007f]/.test(rawCampaignName)) error('campaignName', 'must not contain control characters');
    if (placeholder(campaignName)) error('campaignName', 'replace the draft placeholder');
    const sender = text(design.lineSenderAccountId, 'lineSenderAccountId', 100, true);
    if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(sender) || /^0{8}-0{4}-0{4}-0{4}-0{12}$/.test(sender) || placeholder(sender)) error('lineSenderAccountId', 'requires the actual LINE sender account UUID, not a placeholder');
    result.engage.campaign.name = campaignName;
    result.engage.campaign.line.line_sender_account_id = sender;
    if (!Array.isArray(design.messages) || design.messages.length < 1 || design.messages.length > 5) error('messages', 'requires 1 to 5 messages');
    for (const [i, msg] of (Array.isArray(design.messages) ? design.messages.slice(0, 6) : []).entries()) {
      const p = 'messages[' + i + ']';
      if (!object(msg) || !PRESETS.some(x => x.id === msg.preset)) { error(p, 'unknown preset'); continue; }
      const route = PRESETS.find(x => x.id === msg.preset).route;
      const engageType = route === 'native-textv2' ? 'textV2' : route === 'native-imagemap' ? 'imagemap' : 'flex';
      result.routes.push({ index: i, preset: msg.preset, route, engageType });
      allowLiquid = route !== 'native-imagemap';
      if (route !== 'flex' && (!Array.isArray(msg.cards) || msg.cards.length !== 1 || !object(msg.cards[0]))) error(p + '.cards', 'native presets require exactly one card object');
      if (route !== 'flex' && msg.flexOverride != null) error(p + '.flexOverride', 'native presets do not use Flex overrides; select the flex preset instead');
      if (route === 'native-textv2') {
        const body = text(Array.isArray(msg.cards) && object(msg.cards[0]) ? msg.cards[0].body : '', p + '.cards[0].body', 5000, true, utf16);
        if (placeholder(body)) error(p + '.cards[0].body', 'replace the visible draft placeholder');
        if (liquid(body, p + '.cards[0].body')) warn(p, 'textV2 length after Liquid expansion is unverified; resolved text must not exceed 5000 characters');
        if (/[{}]/.test(body.replace(/\{\{[\s\S]*?\}\}|\{%[\s\S]*?%\}/g, ''))) warn(p + '.cards[0].body', 'LINE textV2 reads {...} as a substitution key; Engage handling of literal braces is unverified. Use full-width ｛ ｝ or confirm with a test send ({{ }} is reserved for Liquid here)');
        messages.push({ type: 'textV2', text: body });
        continue;
      }
      const altText = text(msg.altText || design.altText, p + '.altText', 1500, true, utf16);
      if (placeholder(altText)) error(p + '.altText', 'replace the visible draft placeholder');
      liquid(altText, p + '.altText');
      if (route === 'native-imagemap') {
        const map = object(msg.imagemap) ? msg.imagemap : {};
        if (!object(msg.imagemap)) error(p + '.imagemap', 'requires imagemap configuration');
        const baseUrl = url(map.baseUrl, p + '.imagemap.baseUrl', true);
        if (!map.baseUrl || placeholder(map.baseUrl)) error(p + '.imagemap.baseUrl', 'run line-imagemap-image upload and record the returned baseUrl');
        if (!Number.isInteger(map.baseHeight) || map.baseHeight < 1 || map.baseHeight > 10000) error(p + '.imagemap.baseHeight', 'requires an integer from 1 to 10000');
        if (!Array.isArray(map.areas) || map.areas.length < 1 || map.areas.length > 20) error(p + '.imagemap.areas', 'requires 1 to 20 tappable URI areas');
        const actions = (Array.isArray(map.areas) ? map.areas.slice(0, 21) : []).map((entry, j) => {
          const ap = p + '.imagemap.areas[' + j + ']';
          if (!object(entry)) { error(ap, 'must be an object'); entry = {}; }
          if (entry.type !== undefined && entry.type !== 'uri') error(ap + '.type', 'imagemap supports uri actions only');
          const bounds = object(entry.area) ? entry.area : entry;
          const area = { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
          if (!Object.values(area).every(Number.isInteger) || area.x < 0 || area.y < 0 || area.width < 1 || area.height < 1 || area.x + area.width > 1040 || area.y + area.height > map.baseHeight) error(ap + '.area', 'integer bounds must be positive-sized and remain inside 1040 x baseHeight');
          const action = { type: 'uri', link_uri: url(entry.linkUri, ap + '.linkUri', true, 1000) };
          if (entry.label !== undefined && entry.label !== '') {
            action.label = text(entry.label, ap + '.label', 40);
            if (placeholder(action.label)) error(ap + '.label', 'replace the draft placeholder');
            warn(ap + '.label', 'Imagemap label limit is undocumented; confirm acceptance with the installed CLI');
          }
          return { ...action, area };
        });
        if (chars(altText) >= 400) warn(p + '.altText', 'Engage guidance is under 400 characters; longer imagemap alt_text acceptance is unverified');
        warn(p + '.imagemap', 'baseUrl must be returned by line-imagemap-image upload (JPEG/PNG, source width >= 1040 px, <= 10 MB); verify baseHeight = round(1040 * sourceHeight / sourceWidth). Asset upload and dimensions are not verified offline');
        messages.push({ type: 'imagemap', alt_text: altText, base_url: baseUrl, base_size: { width: 1040, height: map.baseHeight }, actions });
        continue;
      }
      warn(p, 'Flex support is CLI-version dependent: tdx 2026.10.5 accepts only textV2 and imagemap in LINE campaigns; validate with the installed version or use the manual Flex handoff');
      if (chars(altText) >= 400) warn(p + '.altText', 'Engage gallery guidance is under 400 characters; acceptance of longer native Flex altText is unverified');
      let contents;
      if (msg.flexOverride !== null && msg.flexOverride !== undefined) {
        try {
          contents = JSON.parse(JSON.stringify(msg.flexOverride));
          validateFlex(contents, p + '.flexOverride', error, text, url);
        } catch { error(p + '.flexOverride', 'must be JSON-serializable Flex contents'); }
      } else {
        const carousel = ['carousel', 'image_carousel', 'outfit_carousel', 'image_button_carousel'].includes(msg.preset);
        if (!Array.isArray(msg.cards) || msg.cards.length < 1 || msg.cards.length > (carousel ? 12 : 1)) error(p + '.cards', carousel ? 'requires 1 to 12 cards' : 'requires exactly one card');
        if (carousel && Array.isArray(msg.cards) && msg.cards.length > 10) warn(p + '.cards', 'Engage gallery guidance is at most 10 cards; acceptance of native 11–12 bubble carousels is unverified');
        const bubbles = (Array.isArray(msg.cards) ? msg.cards.slice(0, 13) : []).map((card, j) => {
          const cp = p + '.cards[' + j + ']';
          if (!object(card)) { error(cp, 'must be an object'); card = {}; }
          if (msg.preset === 'image_carousel') return imageCarouselBubble(card, cp);
          if (msg.preset === 'carousel') return productBubble(card, cp);
          if (msg.preset === 'outfit_carousel') return coordinateBubble(card, cp);
          const title = text(card.title, cp + '.title', 200);
          const body = text(card.body, cp + '.body', 2000);
          if (visiblePlaceholder(title)) error(cp + '.title', 'replace the visible draft placeholder');
          if (visiblePlaceholder(body)) error(cp + '.body', 'replace the visible draft placeholder');
          const gravity = card.gravity || 'top';
          if (!['top', 'center', 'bottom'].includes(gravity)) error(cp + '.gravity', 'must be top, center, or bottom');
          const layout = card.layout || 'vertical';
          if (!['vertical', 'horizontal', 'baseline'].includes(layout)) error(cp + '.layout', 'must be vertical, horizontal, or baseline');
          if (card.backgroundColor && !colorOK(card.backgroundColor)) error(cp + '.backgroundColor', 'requires #RRGGBB or #RRGGBBAA');
          if (card.color && !colorOK(card.color)) error(cp + '.color', 'requires #RRGGBB or #RRGGBBAA');
          const box = { type: 'box', layout, contents: [], spacing: 'md' };
          if (layout === 'vertical') box.justifyContent = ({ top: 'flex-start', center: 'center', bottom: 'flex-end' })[gravity] || 'flex-start';
          else if (layout === 'baseline') warn(cp, 'baseline layout ignores gravity; text follows the common baseline');
          if (card.backgroundColor) box.backgroundColor = card.backgroundColor;
          const addText = (value, bold = false) => { if (value) box.contents.push({ type: 'text', text: value, wrap: true, flex: 0, ...(layout !== 'baseline' ? { gravity: ['top', 'center', 'bottom'].includes(gravity) ? gravity : 'top' } : {}), ...(bold ? { weight: 'bold', size: 'lg' } : {}), ...(card.color ? { color: card.color } : {}) }); };
          if (card.brand) addText(text(card.brand, cp + '.brand', 200));
          addText(title, true); addText(body);
          if (msg.preset === 'coupon' && card.couponCode) addText('コード: ' + text(card.couponCode, cp + '.couponCode', 200));
          if (msg.preset === 'coupon') warn(cp, 'coupon is a visual code card only; no native coupon issuance, redemption, validity, or lifecycle management');
          const bubble = { type: 'bubble', size: 'mega', body: box };
          const imageRequired = ['image', 'sticker', 'image_button_carousel', 'video'].includes(msg.preset);
          const videoHero = msg.preset === 'video' && card.videoMode === 'hero';
          if (msg.preset === 'video' && !['link', 'hero'].includes(card.videoMode || 'link')) error(cp + '.videoMode', 'must be link or hero');
          const imageUrl = msg.preset === 'video' ? (videoHero ? card.previewUrl : card.previewUrl || card.imageUrl) : card.imageUrl;
          const { aspectRatio, aspectMode } = aspectOf(card, cp);
          if (imageUrl || imageRequired) bubble.hero = { type: 'image', url: url(imageUrl, cp + (msg.preset === 'video' ? '.previewUrl' : '.imageUrl'), true), size: 'full', aspectRatio, aspectMode };
          let link = card.linkUrl;
          if (videoHero) {
            const previewUrl = url(card.previewUrl, cp + '.previewUrl', true);
            bubble.hero = { type: 'video', url: url(card.videoUrl, cp + '.videoUrl', true), previewUrl, aspectRatio, altContent: { type: 'image', url: previewUrl, size: 'full', aspectRatio, aspectMode: 'cover' } };
            warn(cp, 'native hero video: remote MP4 <= 200 MB and JPEG/PNG preview <= 1 MB, aspect ratio and actual device playback are unverified; validate assets and preview on LINE before handoff');
          } else if (msg.preset === 'video') { link = card.videoUrl || link; warn(cp, 'video uses a poster and external link, not a native or automatically playable video'); }
          if (msg.preset === 'audio') { warn(cp, 'audio is a text/link substitute; no audio player or native-audio parity'); addText('音声ページへのリンク'); }
          if (msg.preset === 'sticker') warn(cp, 'sticker is a static image substitute, not a native LINE sticker');
          if (msg.preset === 'confirm') warn(cp, 'confirm is a Flex card/link substitute, not a native confirmation template');
          if (msg.preset === 'location') {
            warn(cp, 'location is an address/map-link substitute, not a native location message');
            addText(text(card.address, cp + '.address', 1000, true));
            const lat = Number(card.latitude), lng = Number(card.longitude);
            const coordinate = v => (typeof v === 'number' || (typeof v === 'string' && v.trim() !== '')) && Number.isFinite(Number(v));
            if (!coordinate(card.latitude) || !coordinate(card.longitude) || !Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) error(cp, 'latitude/longitude must be valid coordinates');
            else link = link || 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(lat + ',' + lng);
          }
          if (card.actions !== undefined && !Array.isArray(card.actions)) error(cp + '.actions', 'must be an array');
          const cardActions = Array.isArray(card.actions) ? card.actions : [];
          if (cardActions.length > 10) error(cp + '.actions', 'supports at most 10 buttons');
          if (msg.preset === 'confirm' && (cardActions.length !== 2 || link)) error(cp + '.actions', 'confirm requires exactly 2 actions and no additional generic linkUrl');
          const buttons = cardActions.slice(0, 11).map((a, k) => ({ type: 'button', action: action(a, cp + '.actions[' + k + ']', 40) }));
          const actionable = carousel || ['image', 'sticker', 'coupon', 'buttons', 'confirm'].includes(msg.preset);
          const plannedCTA = actionable && typeof card.buttonLabel === 'string' && card.buttonLabel.trim() !== '';
          const linkRequired = (msg.preset === 'video' && !videoHero) || ['audio', 'location'].includes(msg.preset) || plannedCTA || (['buttons', 'image_button_carousel'].includes(msg.preset) && !buttons.length);
          const heroTap = ['image', 'sticker'].includes(msg.preset) && link && !card.buttonLabel && bubble.hero;
          if (heroTap) bubble.hero.action = { type: 'uri', uri: url(link, cp + '.linkUrl') };
          else if (link || linkRequired) {
            const label = text(card.buttonLabel, cp + '.buttonLabel', 40, true);
            if (placeholder(label)) error(cp + '.buttonLabel', 'replace the draft placeholder');
            buttons.unshift({ type: 'button', action: { type: 'uri', label, uri: url(link, cp + '.linkUrl') } });
          }
          if (buttons.length) bubble.footer = { type: 'box', layout: 'vertical', contents: buttons };
          if (!box.contents.length) {
            if (bubble.hero || buttons.length) delete bubble.body;
            else { error(cp, 'requires meaningful text, image, or link content'); box.contents.push({ type: 'text', text: '未設定' }); }
          }
          return bubble;
        });
        contents = carousel ? { type: 'carousel', contents: bubbles } : bubbles[0];
      }
      if (contents) {
        if (msg.flexOverride && contents.type === 'carousel' && Array.isArray(contents.contents) && contents.contents.length > 10) warn(p + '.flexOverride', 'Engage gallery guidance is at most 10 cards; acceptance of native 11–12 bubble carousels is unverified');
        try { if (bytes(contents) > (contents.type === 'carousel' ? 50000 : 30000)) error(p, 'Flex contents exceed the LINE JSON byte limit'); } catch { error(p, 'invalid Unicode or JSON'); }
        scanStrings(contents, p + '.contents');
        messages.push({ type: 'flex', alt_text: altText, contents });
        result.flexMessages.push({ index: i, type: 'flex', altText, contents });
      }
    }
    allowLiquid = false;
    result.engage.liquidColumns = [...columns].sort();
    if (columns.size) warn('liquidColumns', 'profile columns ' + result.engage.liquidColumns.join(', ') + ' must be included in the campaign output mapping');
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
          areas.push({ bounds: box(b), action: action(tab.actions && tab.actions[k], p + '.actions[' + k + ']', 20, aliases) });
        });
        const symbolicId = 'richmenu-' + (i + 1);
        result.richMenus.push({ symbolicId, alias: tab.alias, imageUrl, create: { size: { width, height }, selected: false, name: name + ' / ' + tabName, chatBarText, areas } });
        if (chars(name + ' / ' + tabName) > 300) error(p + '.name', 'combined rich menu name exceeds 300 characters');
        result.aliases.push({ richMenuAliasId: tab.alias, richMenuId: '__REQUIRED_RICH_MENU_ID__:' + symbolicId });
      }
    }
    result.connector = { status: 'requires-real-initial-menu-id', outputColumns: ['line_uid'], csvHeader: 'line_uid\n', connector_config: { target: 'rich_menu', rich_menu_action: 'link', use_rich_menu_id: true, rich_menu_id: '__REQUIRED_INITIAL_MENU_ID__', rich_menu_skip_invalid_users: true }, requiredIds: result.aliases.map(a => ({ alias: a.richMenuAliasId, richMenuId: a.richMenuId })), note: 'Only line_uid is a user output column; rich_menu_id belongs in connector_config. Resolve the actual initial rich menu ID after separate approved LINE registration. No user rows are generated.' };
    warn('richMenu.images', 'image URLs are sidecars, not create-API properties; download, verify dimensions and JPEG/PNG size <= 1 MB before a separately approved image upload');
    warn('connector', 'real initial rich menu ID is unresolved; connector configuration and CSV are local handoff artifacts, not remote registration or execution');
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
      if (!aspectRatioOK(node.aspectRatio)) error(p + '.aspectRatio', 'native video requires width:height with each value 1..100000 and height at most 3 times width');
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
