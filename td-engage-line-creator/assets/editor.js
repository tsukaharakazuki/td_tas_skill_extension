'use strict';
// Standalone sandbox UI. No fetch, storage, parent messaging, secrets, or remote mutations.
let design = structuredClone(INITIAL.design);
let selectedMessage = 0, selectedCard = 0, selectedTab = 0, selectedArea = 0;
let dirty = false, jsonApply = null, lastFocus = null;
let pendingChange = null, confirmFocus = null;
const $ = id => document.getElementById(id);
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = text; if (cls) n.className = cls; return n; };
const clear = n => n.replaceChildren();
const button = (text, fn, cls) => { const n = el('button', text, cls); n.type = 'button'; n.onclick = fn; return n; };
const clone = x => structuredClone(x);
const safeImage = value => { try { const u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password; } catch { return false; } };
const routeOf = m => (m && m.preset === 'text' ? 'native-textv2' : m && m.preset === 'imagemap' ? 'native-imagemap' : 'flex');
const ROUTE_NAME = { 'native-textv2': 'テキスト（ネイティブ）', 'native-imagemap': 'イメージマップ（ネイティブ）', flex: 'Flex代替' };
function toast(text) { $('toast').textContent = text; $('toast').hidden = false; window.setTimeout(() => { $('toast').hidden = true; }, 5000); }
function mark() { dirty = true; $('dirty').textContent = '未保存 · チャットへコピーしてください'; updatePreview(); }
function field(parent, label, value, change, options = {}) {
  const wrap = el('label', undefined, 'field'); wrap.append(el('span', label));
  const input = el(options.multiline ? 'textarea' : options.choices ? 'select' : 'input');
  if (options.choices) options.choices.forEach(v => { const [key, name] = Array.isArray(v) ? v : [v, v]; const opt = el('option', name); opt.value = key; input.append(opt); });
  if (options.type) input.type = options.type;
  for (const key of ['min', 'max', 'step']) if (options[key] !== undefined) input[key] = String(options[key]);
  input.value = value ?? ''; if (options.placeholder) input.placeholder = options.placeholder;
  input.addEventListener(options.choices ? 'change' : 'input', () => { if (options.type === 'number' && (String(input.value).trim() === '' || !Number.isFinite(Number(input.value)))) return; if (change(options.type === 'number' ? Number(input.value) : input.value) === false) return; mark(); if (options.redraw) render(); });
  wrap.append(input); parent.append(wrap); return input;
}
function assetHelp(parent) {
  const box = el('div', undefined, 'asset-help');
  box.append(el('div', '画像URL、またはチャットへの画像添付からDAMに登録します。URLの公開範囲・配置先・名前を確認し、承認後に1枚ずつアップロードします。'));
  box.append(button('画像のDAM登録をチャットへ依頼', () => openTransfer('DAM登録の依頼', 'この依頼文と画像をチャットに貼り付けてください。アップロード前に配置先・名前・衝突時の動作を確認します。', 'LINEクリエイティブ用の画像をEngage DAMに登録したいです。添付画像または指定URLの形式・サイズを確認し、配置先・名前・公開範囲を提示して、承認を待ってください。既存画像の上書きはしないでください。\n対象エディタID: ' + INITIAL.editorId), 'small'));
  parent.append(box);
}
function renderMenu() {
  const menu = $('menu'); clear(menu);
  menu.append(el('h2', design.kind === 'richmenu' ? 'リッチメニュー' : 'メッセージを追加'));
  if (design.kind === 'message') {
    const presets = el('div', undefined, 'presets');
    PRESETS.forEach(p => { const b = button(p.label, () => { if (design.messages.length >= 5) return toast('1つのキャンペーンは5メッセージまでです'); design.messages.push(newMessage(p.id)); selectedMessage = design.messages.length - 1; selectedCard = 0; mark(); render(); }, 'preset'); b.append(el('small', p.note || 'Flex代替')); presets.append(b); });
    menu.append(presets, el('h3', '編集中のメッセージ'));
    const list = el('div', undefined, 'stack block-list');
    design.messages.forEach((m, i) => list.append(button(`${i + 1}. ${PRESETS.find(p => p.id === m.preset)?.label || m.preset}（${ROUTE_NAME[routeOf(m)]}）`, () => { selectedMessage = i; selectedCard = 0; render(); }, selectedMessage === i ? 'active' : '')));
    menu.append(list);
  } else {
    menu.append(el('p', '画像とタップ領域は別管理です。生成したメニューをLINE側に登録した後、コネクタでユーザーとの紐付けを更新します。', 'muted'));
    const rm = design.richMenu;
    field(menu, '領域の構成', rm.layout, v => setRichLayout(v), { choices: [['grid', 'グリッド'], ['grid-tabs', 'グリッド＋タブ']], redraw: true });
    field(menu, '横のマス数', rm.columns, v => resizeGrid('columns', v), { type: 'number', min: 1, max: 6, step: 1 });
    field(menu, '縦のマス数', rm.rows, v => resizeGrid('rows', v), { type: 'number', min: 1, max: 6, step: 1 });
    numberOnChange(menu, '画像の幅 (px)', rm.width, v => resizeCanvas('width', v));
    numberOnChange(menu, '画像の高さ (px)', rm.height, v => resizeCanvas('height', v));
    field(menu, 'メニューバーの表示名（14文字まで）', rm.chatBarText || 'メニュー', v => { rm.chatBarText = v; });
    if (rm.layout === 'grid-tabs') numberOnChange(menu, 'タブ領域の高さ (px)', rm.tabHeight, v => setStripHeight(v));
    numberOnChange(menu, '隙間（間隔・px、0〜60）', rm.gap || 0, v => { rm.gap = clamp(Math.round(v) || 0, 0, 60); });
    menu.append(button('プレビューで線を動かして大きさを調整', openRichModal, 'wide'));
    menu.append(el('h3', 'タブ / メニュー'));
    rm.tabs.forEach((t, i) => menu.append(button(`${i + 1}. ${t.name}`, () => { selectedTab = i; selectedArea = 0; render(); }, selectedTab === i ? 'active wide' : 'wide')));
    if (rm.layout === 'grid-tabs') menu.append(button('＋ タブを追加', () => { if (rm.tabs.length >= 10) return toast('タブはこのエディタでは10個までです'); const n = rm.tabs.length + 1; rm.tabs.push({name:'メニュー' + n, alias:'menu-' + n, imageUrl:'',actions:Array.from({length:rm.rows * rm.columns}, () => ({type:'uri',label:'リンク',uri:''}))}); delete rm.tabWidths; selectedTab = rm.tabs.length - 1; mark(); render(); }, 'wide'));
  }
  menu.append(el('p', 'テキストはLINEのtextV2、イメージマップはLINEのimagemapとして出力します。それ以外はFlex代替で、ネイティブ型と同じ動作にはなりません。', 'muted'), el('div', 'Treasure Work · LINE Creator v2', 'version'));
}
// The body height depends on the layout (tab strip or not), so explicit row heights are refit to it.
function fitRowHeights() {
  const rm = design.richMenu; if (!rm.rowHeights) return;
  const total = rm.height - (rm.layout === 'grid-tabs' ? rm.tabHeight : 0);
  // Keep every row at least RICH_MIN after the gap inset; otherwise fall back to an equal split.
  const floor = RICH_MIN + (rm.gap || 0);
  const next = Number.isInteger(total) && total >= floor * rm.rowHeights.length ? rescaleSizes(rm.rowHeights, total) : null;
  if (next && next.every(h => h >= floor)) rm.rowHeights = next; else delete rm.rowHeights;
}
function setRichLayout(value) { design.richMenu.layout = value; fitRowHeights(); }
function resizeGrid(key, value) {
  const rm = design.richMenu;
  const next = Math.max(1, Math.min(6, Number.isFinite(value) ? Math.floor(value) : 1));
  const apply = () => {
    rm[key] = next;
    const count = rm.rows * rm.columns;
    rm.tabs.forEach(t => { t.actions = Array.from({length: count}, (_, i) => t.actions[i] || {type:'uri',label:'リンク' + (i + 1),uri:''}); });
    // Changing the number of rows or columns resets the custom line positions to equal sizes.
    if (key === 'columns') delete rm.colWidths;
    if (key === 'rows') delete rm.rowHeights;
    selectedArea = 0;
    mark(); render();
  };
  if (next < rm[key]) {
    // Restore the committed value while the in-editor confirmation is pending.
    render();
    confirmChange('グリッドを小さくすると末尾のタップ領域設定を削除します。必要ならキャンセルして先に下書き保存してください。変更しますか？', apply);
  } else if (next !== rm[key]) apply();
  else render();
  return false; // This handler owns rendering/dirty state, including cancellation.
}
function renderSettings() {
  const panel = $('settings'); clear(panel); panel.append(el('h2', 'コンテンツ設定'));
  field(panel, '下書き名（表示・出力名）', design.name, v => { design.name = v; });
  if (design.kind === 'richmenu') return richSettings(panel);
  field(panel, 'キャンペーン名（Engage上の名前。同名の既存があると更新されるため要確認）', design.campaignName, v => { design.campaignName = v; });
  field(panel, 'LINE送信元アカウントID（UUID）', design.lineSenderAccountId, v => { design.lineSenderAccountId = v; });
  panel.append(el('p', '送信元IDは tdx engage line-sender-account list で確認します。', 'muted'));
  field(panel, '通知・非対応端末向けの代替テキスト（Flex代替のみ）', design.altText, v => { design.altText = v; }, {multiline:true});
  const m = design.messages[selectedMessage]; if (!m) { panel.append(el('p', '左のメニューからメッセージを追加してください', 'muted')); return; }
  const tools = el('div', undefined, 'row');
  tools.append(button('↑', () => moveMessage(-1), 'small'), button('↓', () => moveMessage(1), 'small'), button('複製', () => { if (design.messages.length >= 5) return toast('5メッセージまでです'); design.messages.splice(selectedMessage + 1, 0, clone(m)); selectedMessage++; mark(); render(); }, 'small'), button('削除', () => { design.messages.splice(selectedMessage, 1); selectedMessage = Math.max(0, selectedMessage - 1); selectedCard = 0; mark(); render(); }, 'small'));
  panel.append(tools, el('h3', (PRESETS.find(p => p.id === m.preset)?.label || m.preset) + '・' + ROUTE_NAME[routeOf(m)]));
  if (m.preset === 'imagemap') return imagemapSettings(panel, m);
  if (m.preset !== 'text') field(panel, 'このメッセージ専用の代替テキスト（任意）', m.altText, v => { m.altText = v; });
  const carousel = ['carousel','image_carousel','outfit_carousel','image_button_carousel'].includes(m.preset);
  if (carousel || m.cards.length > 1) {
    const nav = el('div', undefined, 'cardnav');
    m.cards.forEach((c, i) => nav.append(button('カード' + (i + 1), () => { selectedCard = i; renderSettings(); }, i === selectedCard ? 'active' : '')));
    nav.append(button('＋', () => { if(m.cards.length >= 12) return toast('カルーセルは12枚までです'); m.cards.push(clone(newMessage(m.preset).cards[0])); selectedCard = m.cards.length - 1; mark(); renderSettings(); }, 'small'));
    panel.append(nav);
    if (m.cards.length > 1) panel.append(button('このカードを削除', () => { m.cards.splice(selectedCard, 1); selectedCard = Math.max(0,selectedCard - 1); mark(); renderSettings(); }, 'small'));
  }
  selectedCard = Math.min(selectedCard, m.cards.length - 1);
  const c = m.cards[selectedCard];
  if (!c) return;
  if (m.preset === 'image_carousel') {
    // LINE basic carousel: each card is an image; tapping it opens the link. Text fields are not used.
    field(panel, '画像URL（公開HTTPS / DAM）', c.imageUrl, v => { c.imageUrl = v; }, {placeholder:'https://…'});
    field(panel, '画像の縦横比（例 20:13 / 1:1）', c.aspectRatio || '20:13', v => { c.aspectRatio = v; });
    field(panel, '画像の表示', c.aspectMode || 'cover', v => { c.aspectMode = v; }, {choices:[['cover','領域いっぱい（トリミング）'],['fit','画像全体を表示']]});
    field(panel, 'タップ時のリンク先URL（https・必須）', c.linkUrl, v => { c.linkUrl = v; }, {placeholder:'https://…'});
    assetHelp(panel);
    panel.append(el('p', '基本カルーセル：各カードは画像だけで、タップするとリンク先に移動します。見出し・本文・ボタンは使いません。', 'muted'));
    return;
  }
  if (m.preset === 'text') {
    field(panel, 'テキスト（Liquid可: {{ profile.列名 }}、{% if %}）', c.body, v => { c.body = v; }, {multiline:true});
    panel.append(el('p', 'LINEのtextV2として出力します。展開後5,000文字まで。差し込みに使う列は、キャンペーンの出力マッピングに含めてください。', 'muted'));
    return;
  }
  const product = m.preset === 'carousel', outfit = m.preset === 'outfit_carousel';
  if (!outfit) field(panel, product ? '商品名（必須）' : '見出し', c.title, v => { c.title = v; });
  if (carousel && !outfit) field(panel, product ? 'ブランド（任意）' : 'ブランド / サブタイトル', c.brand, v => { c.brand = v; });
  if (m.preset === 'coupon') field(panel, 'クーポンコード（見た目のみ）', c.couponCode, v => { c.couponCode = v; });
  field(panel, outfit ? '紹介文（必須）' : product ? '説明（任意）' : '本文 / 補足', c.body, v => { c.body = v; }, {multiline:true});
  {
    field(panel, '画像URL（公開HTTPS / DAM）', c.imageUrl, v => { c.imageUrl = v; }, {placeholder:'https://…'});
    field(panel, '画像の縦横比（例 20:13 / 1:1）', c.aspectRatio || '20:13', v => { c.aspectRatio = v; });
    field(panel, '画像の表示', c.aspectMode || 'cover', v => { c.aspectMode = v; }, {choices:[['cover','領域いっぱい（トリミング）'],['fit','画像全体を表示']]});
    assetHelp(panel);
  }
  if (m.preset === 'video') {
    field(panel, '動画の表示方式', c.videoMode || 'link', v => { c.videoMode = v; }, {choices:[['link','サムネイル＋動画リンク'],['hero','Flex動画（hero / 実機確認が必要）']]});
    field(panel, '動画URL（MP4 / HTTPS）', c.videoUrl, v => { c.videoUrl = v; });
    field(panel, '動画サムネイルURL', c.previewUrl, v => { c.previewUrl = v; });
    panel.append(el('p', '動画はFlex動画の仕様・アプリ版で制約があります。生成方式とフォールバックをJSON・警告で確認してください。', 'muted'));
  }
  if (m.preset === 'audio') panel.append(el('p', '音声プレーヤーではなく、音声のあるWebページへ誘導するカードです。', 'warn muted'));
  if (m.preset === 'sticker') panel.append(el('p', '静止画像カードです。LINEスタンプそのものやアニメーション・サウンド効果は再現しません。利用権のある画像を使ってください。', 'warn muted'));
  if (m.preset === 'location') {
    field(panel, '住所', c.address, v => { c.address = v; });
    const row = el('div', undefined, 'row');
    field(row, '緯度', c.latitude, v => { c.latitude = v; }, {type:'number'}); field(row, '経度', c.longitude, v => { c.longitude = v; }, {type:'number'}); panel.append(row);
    panel.append(el('p', '地図画像や緯度経度だけではネイティブの位置情報メッセージにはなりません。地図を開くHTTPS URLを指定してください。', 'muted'));
  }
  if (!outfit) field(panel, product ? 'ボタン名（CTA・必須）' : 'ボタン名', c.buttonLabel, v => { c.buttonLabel = v; });
  field(panel, outfit ? '画像をタップした時のリンク先URL（https・必須）' : product ? 'ボタンのリンク先URL（https・必須）' : 'リンク先URL（CTAを使う場合は必須）', c.linkUrl, v => { c.linkUrl = v; }, {placeholder:'https://…'});
  if (product) panel.append(el('p', '商品カルーセル：ブランド・商品名・説明と、下のボタン（CTA）で構成します。画像はタップしても移動しません。', 'muted'));
  if (outfit) panel.append(el('p', 'コーディネートカルーセル：画像と紹介文で構成します。画像をタップするとリンク先に移動します。ボタンは使いません。', 'muted'));
  if (['buttons','confirm'].includes(m.preset)) {
    const actions = c.actions || [];
    actions.forEach((a, i) => { panel.append(el('h3', `アクション ${i + 1}`)); field(panel, 'ラベル', a.label, v => { a.label = v; }); field(panel, 'URL', a.uri, v => { a.uri = v; }); panel.append(button('アクションを削除', () => { actions.splice(i,1); mark(); renderSettings(); }, 'small')); });
    panel.append(button('＋ ボタン / 画像リンクを追加', () => { c.actions ||= []; c.actions.push({type:'uri',label:'ボタン',uri:''}); mark(); renderSettings(); }, 'small'));
  }
  panel.append(el('hr', undefined, 'section-line'));
  const colors = el('div', undefined, 'row'); field(colors, '背景色', c.backgroundColor || '#ffffff', v => { c.backgroundColor = v; }, {type:'color'}); field(colors, '文字色', c.color || '#202735', v => { c.color = v; }, {type:'color'}); panel.append(colors);
  field(panel, '縦位置（gravity）', c.gravity || 'top', v => { c.gravity = v; }, {choices:[['top','上'],['center','中央'],['bottom','下']]});
  panel.append(el('p', 'gravityは親ボックスの方向・高さ等に依存します。LINE実機で確認してください。', 'muted'));
  panel.append(el('h3', '高度な編集'), button('Flex contents JSONを編集', () => { const entry = compile(design).flexMessages?.find(x => x.index === selectedMessage); const contents = m.flexOverride || entry?.contents || {type:'bubble',body:{type:'box',layout:'vertical',contents:[]}}; openTransfer('Flex contents JSON', 'bubble / carouselのcontentsだけを編集します。適用後はこのメッセージのフォーム編集よりJSONが優先されます。', JSON.stringify(contents,null,2), text => { const obj = JSON.parse(text); if (!['bubble','carousel'].includes(obj?.type)) throw Error('bubbleまたはcarouselを指定してください'); m.flexOverride = obj; mark(); render(); }); }, 'wide'));
  if (m.flexOverride) panel.append(el('p', 'このメッセージは高度なJSONが優先されています。フォームの変更は出力に反映されません。', 'warn muted'), button('フォーム生成に戻す', () => confirmChange('高度なJSONを解除します。必要なら先に下書き保存してください。', () => { m.flexOverride = null; mark(); render(); }), 'small'));
}
function imagemapSettings(panel, m) {
  m.imagemap ||= { baseUrl: '', baseHeight: 1040, areas: [] };
  const im = m.imagemap; im.areas ||= [];
  field(panel, '代替テキスト（必須・通知や非対応端末で表示）', m.altText, v => { m.altText = v; }, {multiline:true});
  const box = el('div', undefined, 'asset-help');
  box.append(el('div', 'イメージマップ画像は、チャットで承認を取ってから tdx engage line-imagemap-image upload で1枚だけアップロードします。返された baseUrl を design.json に記録してから、このエディタを再生成してください。'));
  box.append(el('div', 'baseUrl: ' + (im.baseUrl || '未設定（未アップロード）')));
  box.append(button('イメージマップ画像の登録をチャットへ依頼', () => openTransfer('イメージマップ画像の依頼', 'この依頼文と画像をチャットに貼り付けてください。承認後に1枚だけアップロードします。', 'LINEのイメージマップ用の画像を登録したいです。添付画像（JPEG/PNG、幅1040px以上、10MB以下）を check_image.py --purpose imagemap で検査し、保存先・名前・公開範囲を提示して承認を待ってください。承認後、tdx engage line-imagemap-image upload で1枚だけアップロードし、返された baseUrl を教えてください。配信はしないでください。\n対象エディタID: ' + INITIAL.editorId), 'small'));
  panel.append(box);
  field(panel, '基準の高さ（px・幅は1040固定。画像の縦横比から求める）', im.baseHeight, v => { im.baseHeight = v; }, {type:'number'});
  panel.append(el('h3', 'タップ領域（1040の座標系・最大20）'));
  im.areas.forEach((a, i) => {
    panel.append(el('h3', '領域 ' + (i + 1)));
    const row = el('div', undefined, 'row');
    field(row, 'x', a.x, v => { a.x = v; }, {type:'number'}); field(row, 'y', a.y, v => { a.y = v; }, {type:'number'});
    panel.append(row);
    const row2 = el('div', undefined, 'row');
    field(row2, '幅', a.width, v => { a.width = v; }, {type:'number'}); field(row2, '高さ', a.height, v => { a.height = v; }, {type:'number'});
    panel.append(row2);
    field(panel, 'ラベル（任意）', a.label, v => { a.label = v; });
    field(panel, 'リンク先URL（https・必須）', a.linkUri, v => { a.linkUri = v; }, {placeholder:'https://…'});
    panel.append(button('この領域を削除', () => { im.areas.splice(i, 1); mark(); renderSettings(); }, 'small'));
  });
  panel.append(button('＋ 領域を追加', () => { if (im.areas.length >= 20) return toast('領域は20個までです'); im.areas.push({x:0, y:0, width:520, height:520, label:'', linkUri:''}); mark(); renderSettings(); }, 'small'));
  panel.append(el('p', 'アクションはURLのみ。メッセージ送信・クリップボードは未対応のため選べません。領域は重なっても構いませんが、先に並んだ領域が優先されます。', 'muted'));
}
function moveMessage(delta) { const next = selectedMessage + delta; if(next < 0 || next >= design.messages.length) return; [design.messages[next],design.messages[selectedMessage]] = [design.messages[selectedMessage],design.messages[next]]; selectedMessage = next; mark(); render(); }
function richSettings(panel) {
  const rm = design.richMenu, tab = rm.tabs[selectedTab]; if (!tab) return;
  field(panel, 'このタブのメニュー名', tab.name, v => { tab.name = v; });
  field(panel, 'エイリアスID（半角英数・_・-）', tab.alias, v => { tab.alias = v; });
  field(panel, 'メニュー画像URL（DAM / HTTPS）', tab.imageUrl, v => { tab.imageUrl = v; }); assetHelp(panel);
  panel.append(el('p', '画像内にタブの見た目も含めてください。点線や番号はプレビュー専用で、画像や配信内容には追加されません。', 'muted'));
  if (rm.tabs.length > 1) panel.append(button('このメニューを削除', () => confirmChange('このタブの設定を削除します。必要なら先に下書き保存してください。', () => { rm.tabs.splice(selectedTab,1); delete rm.tabWidths; selectedTab = 0; selectedArea = 0; mark(); render(); }), 'small'));
  panel.append(el('h3', 'タップ領域 ' + (selectedArea + 1)));
  const action = tab.actions[selectedArea]; if (!action) return;
  field(panel, '動作', action.type, v => { tab.actions[selectedArea] = {type:v,label:action.label || '',uri:'',text:'',data:'',richMenuAliasId:''}; }, {choices:[['uri','URLを開く'],['message','テキスト送信'],['postback','Postback'],['richmenuswitch','タブ切り替え']],redraw:true});
  field(panel, 'ラベル', action.label, v => { action.label = v; });
  if (action.type === 'uri') field(panel, 'URL', action.uri, v => { action.uri = v; });
  if (action.type === 'message') field(panel, '送信テキスト', action.text, v => { action.text = v; }, {multiline:true});
  if (action.type === 'postback' || action.type === 'richmenuswitch') field(panel, 'Postback data', action.data, v => { action.data = v; });
  if (action.type === 'richmenuswitch') field(panel, '切替先エイリアス', action.richMenuAliasId, v => { action.richMenuAliasId = v; }, {choices:[['','選択してください'],...rm.tabs.map(t => [t.alias,t.name + ' (' + t.alias + ')'])]});
  panel.append(el('p', '下書き保存やJSON出力では、LINEへの登録・エイリアス作成・ユーザー紐付け・既存メニューの変更は行いません。', 'muted'));
}
function flexNode(value, depth = 0) {
  if (!value || depth > 20) return el('div');
  if (value.type === 'image' || value.type === 'video') {
    const url = value.type === 'video' ? value.previewUrl : value.url;
    if (!safeImage(url)) return el('div', value.type === 'video' ? '動画プレビュー画像' : '画像URLを設定', 'placeholder');
    const n = el('img'); n.src = url; n.alt = value.type === 'video' ? '動画（実機で確認）' : 'クリエイティブ画像'; n.referrerPolicy = 'no-referrer'; n.style.width = '100%'; n.style.objectFit = value.aspectMode === 'fit' ? 'contain' : 'cover';
    if (/^\d+(\.\d+)?:\d+(\.\d+)?$/.test(value.aspectRatio || '')) n.style.aspectRatio = value.aspectRatio.replace(':','/');
    n.onerror = () => n.replaceWith(el('div','画像を取得できません（URL / 公開範囲を確認）','placeholder'));
    return n;
  }
  if (value.type === 'text') { const n = el('div', value.text || (value.contents || []).map(c => c.text || '').join(''), 'flex-text'); const sizes = {xxs:10,xs:11,sm:13,md:15,lg:18,xl:21,xxl:25,'3xl':28,'4xl':32,'5xl':36}; n.style.fontSize = (sizes[value.size] || 14) + 'px'; if (/^#[0-9a-f]{6,8}$/i.test(value.color || '')) n.style.color = value.color; if(value.weight === 'bold') n.style.fontWeight = '700'; if(['start','center','end'].includes(value.align)) n.style.textAlign = value.align; return n; }
  if (value.type === 'button') return button(value.action?.label || 'ボタン', () => toast('プレビューではリンクやPostbackを実行しません'));
  if (value.type === 'separator') return el('hr',undefined,'section-line');
  if (value.type === 'spacer' || value.type === 'filler') { const n = el('div'); n.style.minHeight = '12px'; n.style.flex = '1'; return n; }
  if (value.type === 'box') { const n = el('div', undefined, 'flex-box'); n.style.display = 'flex'; n.style.flexDirection = value.layout === 'horizontal' || value.layout === 'baseline' ? 'row' : 'column'; n.style.gap = '8px'; n.style.padding = value.paddingAll === 'none' ? '0' : '12px'; if(/^#[0-9a-f]{6,8}$/i.test(value.backgroundColor || '')) n.style.backgroundColor = value.backgroundColor; if(['center','flex-start','flex-end','space-between','space-around','space-evenly'].includes(value.justifyContent)) n.style.justifyContent = value.justifyContent; if(typeof value.height === 'string' && /^\d+(\.\d+)?px$/.test(value.height)) n.style.minHeight = value.height; (value.contents || []).forEach(c => n.append(flexNode(c,depth + 1))); return n; }
  return el('div', 'プレビュー未対応の要素: ' + value.type, 'muted');
}
function updatePreview() {
  const preview = $('preview'); clear(preview); let result;
  try { result = compile(design); } catch (error) { result = {messages:[],richMenus:[],routes:[],flexMessages:[],errors:['入力の構造を確認してください: ' + error.message],warnings:[]}; }
  if (design.kind === 'richmenu') {
    const rm = design.richMenu, tab = rm.tabs[selectedTab];
    if (tab) {
      const tabs = el('div',undefined,'tabbar'); rm.tabs.forEach((t,i) => tabs.append(button(t.name,()=>{selectedTab=i;render();},i===selectedTab?'active small':'small'))); preview.append(tabs);
      const canvas = el('div',undefined,'rich-preview'); canvas.style.aspectRatio = `${rm.width}/${rm.height}`;
      if(safeImage(tab.imageUrl)) { const img = el('img'); img.src = tab.imageUrl; img.alt = tab.name; img.referrerPolicy = 'no-referrer'; canvas.append(img); }
      // Cell boxes come from the same function compile uses, so the preview matches the exported areas.
      let boxes = { tabs: [], cells: [] };
      try { boxes = richCellBounds(rm); } catch { /* invalid sizes are reported in the checks panel */ }
      const pct = b => ({ left: (b.x / rm.width * 100) + '%', top: (b.y / rm.height * 100) + '%', width: (b.width / rm.width * 100) + '%', height: (b.height / rm.height * 100) + '%' });
      boxes.tabs.forEach((b, i) => { const area = button(rm.tabs[i]?.name || String(i + 1), ev => { ev.stopPropagation(); selectedTab = i; render(); }, 'rich-area'); Object.assign(area.style, pct(b)); canvas.append(area); });
      boxes.cells.slice(0, 100).forEach((b, i) => { const area = button(String(i + 1), ev => { ev.stopPropagation(); selectedArea = i; updatePreview(); renderSettings(); }, 'rich-area' + (selectedArea === i ? ' selected' : '')); Object.assign(area.style, pct(b)); canvas.append(area); });
      preview.append(button('線を動かして大きさを調整（モーダル）', () => openRichModal(), 'small'), canvas);
    }
  } else {
    if (!design.messages.length) preview.append(el('div','左のメニューからメッセージを追加してください','empty'));
    const flexById = new Map((result.flexMessages || []).map(x => [x.index, x]));
    design.messages.forEach((m, i) => {
      const route = routeOf(m);
      const row = el('div',undefined,'message-row'+(i===selectedMessage?' selected':'')); row.tabIndex = 0; row.setAttribute('role','button'); row.setAttribute('aria-label','メッセージ'+(i+1)+'を編集（モーダルで開く）'); const choose=()=>openMessageModal(i); row.onclick = choose; row.onkeydown=e=>{if(e.target===row && ['Enter',' '].includes(e.key)){e.preventDefault();choose();}};
      row.append(el('div', '公式アカウント · ' + (i + 1) + ' · ' + ROUTE_NAME[route] + '（クリックで編集）', 'message-title'));
      const bubbles = el('div',undefined,'bubbles');
      if (route === 'native-textv2') {
        const b = el('div', undefined, 'bubble'); const t = el('div', m.cards?.[0]?.body || '（本文未入力）', 'flex-text'); t.style.padding = '12px'; b.append(t); bubbles.append(b);
      } else if (route === 'native-imagemap') {
        const im = m.imagemap || { baseHeight: 1040, areas: [] }; const h = im.baseHeight || 1040;
        const b = el('div', undefined, 'bubble'); b.style.minWidth = '260px';
        const canvas = el('div', undefined, 'rich-preview'); canvas.style.aspectRatio = `1040/${h}`;
        if (safeImage(im.baseUrl)) { const img = el('img'); img.src = im.baseUrl; img.alt = m.altText || 'イメージマップ'; img.referrerPolicy = 'no-referrer'; canvas.append(img); }
        (im.areas || []).forEach((a, k) => { const area = el('div', String(k + 1), 'rich-area'); Object.assign(area.style, { left: (a.x / 1040 * 100) + '%', top: (a.y / h * 100) + '%', width: (a.width / 1040 * 100) + '%', height: (a.height / h * 100) + '%' }); canvas.append(area); });
        b.append(canvas); bubbles.append(b);
      } else {
        const entry = flexById.get(i);
        const contents = entry ? entry.contents : (m.flexOverride || null);
        const cards = contents?.type === 'carousel' ? contents.contents : contents ? [contents] : [];
        cards.forEach(c => { const b = el('div',undefined,'bubble'+(cards.length>1?' carousel':'')); ['header','hero','body','footer'].forEach(k=>{if(c?.[k])b.append(flexNode(c[k]));}); bubbles.append(b); });
        if (!cards.length) bubbles.append(el('div','プレビューできません（入力を確認してください）','placeholder'));
      }
      row.append(bubbles); preview.append(row);
    });
  }
  const checks = $('checks'); clear(checks); checks.append(el('h2', '出力前チェック'));
  if (!result.errors.length) checks.append(el('p','✓ ローカルの検査を通過（LINE API・Engage側の検証ではありません）','ok'));
  result.errors.slice(0,30).forEach(s=>checks.append(el('p','要修正 · '+s,'error'))); result.warnings.slice(0,20).forEach(s=>checks.append(el('p','注意 · '+s,'warn')));
  checks.append(el('p','表示・差し込み・動画・リンク・タップ動作は、Engageのプレビューと許可されたLINE実機テストで最終確認してください。','muted'));
}
// ---- Message preview modal: edit text, image map areas, registered assets and delete, all in place ----
const IMAGEMAP_W = 1040;
let modalIndex = null, modalArea = 0, areaDrag = null, modalRefs = {};
const naturalSizes = new Map();
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const markSoft = () => { dirty = true; $('dirty').textContent = '未保存 · チャットへコピーしてください'; };
const currentImagemap = () => { const m = design.messages[modalIndex]; m.imagemap ||= { baseUrl: '', baseHeight: IMAGEMAP_W, areas: [] }; m.imagemap.areas ||= []; return m.imagemap; };
const imagemapHeight = im => (Number.isInteger(im.baseHeight) && im.baseHeight > 0 ? im.baseHeight : IMAGEMAP_W);
const drawRect = d => ({ x: Math.min(d.start.x, d.current.x), y: Math.min(d.start.y, d.current.y), width: Math.abs(d.current.x - d.start.x), height: Math.abs(d.current.y - d.start.y) });
function positionBox(node, a, H) { node.style.left = (a.x / IMAGEMAP_W * 100) + '%'; node.style.top = (a.y / H * 100) + '%'; node.style.width = (a.width / IMAGEMAP_W * 100) + '%'; node.style.height = (a.height / H * 100) + '%'; }
function openMessageModal(index) {
  if (design.kind !== 'message' || !design.messages[index]) return;
  modalIndex = index; selectedMessage = index; selectedCard = 0; modalArea = 0; areaDrag = null;
  $('modal-title').textContent = `メッセージ ${index + 1}（${ROUTE_NAME[routeOf(design.messages[index])]}）`;
  $('message-modal').hidden = false;
  buildModal();
  $('modal-close').focus();
}
function closeMessageModal() {
  if (modalIndex === null) return;
  modalIndex = null; areaDrag = null; modalRefs = {};
  $('message-modal').hidden = true;
  render();
}
function buildModal() {
  const m = design.messages[modalIndex];
  if (!m) return closeMessageModal();
  const body = $('modal-body'); clear(body);
  const grid = el('div', undefined, 'modal-grid');
  const stage = el('div', undefined, 'modal-stage'), form = el('div', undefined, 'modal-form');
  const route = routeOf(m);
  modalRefs = {};
  if (route === 'native-textv2') buildTextModal(stage, form, m);
  else if (route === 'native-imagemap') buildImagemapModal(stage, form, m);
  else buildFlexModal(stage, form, m);
  grid.append(stage, form); body.append(grid);
}
function buildTextModal(stage, form, m) {
  const card = m.cards[0];
  const bubble = el('div', undefined, 'bubble modal-bubble');
  const ta = el('textarea', undefined, 'bubble-edit bubble-text');
  ta.value = card.body ?? ''; ta.setAttribute('aria-label', 'テキスト本文');
  const count = el('p', undefined, 'muted');
  const showCount = () => { count.textContent = `${[...ta.value].length} 文字（Liquid展開前。展開後は5,000文字まで）`; };
  ta.addEventListener('input', () => { card.body = ta.value; markSoft(); showCount(); });
  ta.addEventListener('change', () => mark());
  bubble.append(ta); stage.append(bubble);
  showCount();
  form.append(el('h3', 'テキスト'), count, el('p', 'Liquid: {{ profile.列名 }} / {% if … %}。差し込みに使う列は、キャンペーンの出力マッピングに含めてください。', 'muted'));
}
function buildImagemapModal(stage, form, m) {
  const im = currentImagemap();
  const canvas = el('div', undefined, 'edit-canvas');
  canvas.tabIndex = 0; canvas.setAttribute('role', 'application');
  canvas.setAttribute('aria-label', 'タップ領域の編集。クリックで選択、ドラッグで移動、角のドラッグで大きさ変更、空いた場所のドラッグで新規作成、矢印キーで1px移動（Shiftで10px）、Deleteで削除');
  const img = el('img'); img.alt = m.altText || 'イメージマップ画像'; img.referrerPolicy = 'no-referrer';
  const overlay = el('div', undefined, 'edit-overlay');
  canvas.append(img, overlay); stage.append(canvas);
  modalRefs = { canvas, img, overlay, areaForm: el('div'), candidates: el('div', undefined, 'candidates'), natural: el('p', undefined, 'muted'), fixHeight: null, areaInputs: null };
  attachCanvasHandlers(canvas);
  const syncImage = () => { const ok = safeImage(im.baseUrl); img.hidden = !ok; img.src = ok ? im.baseUrl : ''; renderCanvasOverlay(); };
  // Text fields
  const altWrap = el('label', undefined, 'field'); altWrap.append(el('span', '代替テキスト（必須・通知や非対応端末で表示）'));
  const alt = el('textarea'); alt.value = m.altText || ''; alt.addEventListener('input', () => { m.altText = alt.value; img.alt = alt.value; markSoft(); }); alt.addEventListener('change', () => mark());
  altWrap.append(alt);
  const urlWrap = el('label', undefined, 'field'); urlWrap.append(el('span', '画像URL（承認済みのbaseUrl）'));
  const urlInput = el('input'); urlInput.type = 'text'; urlInput.value = im.baseUrl || ''; urlInput.placeholder = 'https://…';
  urlInput.addEventListener('input', () => { im.baseUrl = urlInput.value.trim(); syncImage(); markSoft(); });
  urlInput.addEventListener('change', () => { mark(); refreshNatural(); renderCandidates(); });
  urlWrap.append(urlInput);
  const hWrap = el('label', undefined, 'field'); hWrap.append(el('span', '基準の高さ（px・幅は1040固定）'));
  const hInput = el('input'); hInput.type = 'number'; hInput.min = '1'; hInput.max = '10000'; hInput.step = '1'; hInput.value = String(imagemapHeight(im));
  hInput.addEventListener('input', () => { const v = Math.round(Number(hInput.value)); if (Number.isInteger(v) && v > 0) { im.baseHeight = v; renderCanvasOverlay(); markSoft(); } });
  hInput.addEventListener('change', () => { im.baseHeight = clamp(Math.round(Number(hInput.value) || IMAGEMAP_W), 1, 10000); hInput.value = String(im.baseHeight); mark(); renderCanvasOverlay(); });
  hWrap.append(hInput);
  const fix = button('画像の実寸から基準の高さを設定', () => { const s = naturalSizes.get(im.baseUrl); if (!s) return; im.baseHeight = Math.round(IMAGEMAP_W * s.h / s.w); hInput.value = String(im.baseHeight); mark(); renderCanvasOverlay(); }, 'small');
  fix.disabled = true; modalRefs.fixHeight = fix;
  form.append(altWrap, urlWrap, modalRefs.natural, hWrap, fix);
  // Registered assets, newest first
  form.append(el('h3', '登録済みの素材（新しい順）'), modalRefs.candidates);
  // Areas
  form.append(el('h3', 'タップ領域（1040の座標系・最大20）'), modalRefs.areaForm);
  form.append(el('p', '画像上で：クリックで選択、ドラッグで移動、角で大きさ変更、空いた場所のドラッグで新規作成。矢印キーで1px移動（Shiftで10px）、Deleteで削除。アクションはURLのみです。', 'muted'));
  renderCanvasOverlay(); renderCandidates(); renderAreaForm(); refreshNatural();
}
function probeNatural(url) {
  if (!safeImage(url)) return Promise.resolve(null);
  if (naturalSizes.has(url)) return Promise.resolve(naturalSizes.get(url));
  return new Promise(resolve => {
    const probe = new Image(); probe.referrerPolicy = 'no-referrer';
    probe.onload = () => { if (probe.naturalWidth > 0 && probe.naturalHeight > 0) naturalSizes.set(url, { w: probe.naturalWidth, h: probe.naturalHeight }); resolve(naturalSizes.get(url) || null); };
    probe.onerror = () => resolve(null);
    probe.src = url;
  });
}
async function refreshNatural() {
  const { natural, fixHeight } = modalRefs; if (!natural) return;
  const im = currentImagemap();
  const s = await probeNatural(im.baseUrl);
  if (modalRefs.natural !== natural) return; // the modal was rebuilt while probing
  if (!s) { natural.textContent = safeImage(im.baseUrl) ? '画像の実寸を取得できません（URLと公開範囲を確認してください）' : 'https のURLを入力すると、画像の実寸を確認できます'; fixHeight.disabled = true; return; }
  natural.textContent = `画像の実寸: ${s.w} × ${s.h} px ／ 比率から求める基準の高さ: ${Math.round(IMAGEMAP_W * s.h / s.w)} px`;
  fixHeight.disabled = false;
}
function renderCandidates() {
  const { candidates } = modalRefs; if (!candidates) return;
  const im = currentImagemap(); clear(candidates);
  const list = Array.isArray(INITIAL.imagemapCandidates) ? INITIAL.imagemapCandidates : [];
  if (!list.length) candidates.append(el('p', 'まだ登録済みの素材がありません。画像を承認して登録すると、ここに新しい順で表示されます。', 'muted'));
  list.forEach(c => {
    if (!c || !safeImage(c.baseUrl)) return;
    const active = c.baseUrl === im.baseUrl;
    const b = button('', () => pickCandidate(c), 'candidate' + (active ? ' active' : ''));
    b.setAttribute('aria-pressed', String(active));
    const img = el('img'); img.src = c.baseUrl; img.alt = c.name || '登録済みの素材'; img.referrerPolicy = 'no-referrer'; img.loading = 'lazy';
    b.append(img, el('small', (c.name || '名称未設定') + (c.uploadedAt ? ' · ' + String(c.uploadedAt).slice(0, 10) : '')));
    candidates.append(b);
  });
  candidates.append(button('新しい画像を登録（チャットへ依頼）', () => openTransfer('イメージマップ画像の依頼', 'この依頼文と画像をチャットに貼り付けてください。承認後に1枚だけアップロードし、登録すると候補に並びます。', 'LINEのイメージマップ用の画像を登録したいです。添付画像（JPEG/PNG、幅1040px以上、10MB以下）を check_image.py --purpose imagemap で検査し、保存先・名前・公開範囲を提示して承認を待ってください。承認後、tdx engage line-imagemap-image upload で1枚だけアップロードし、返された baseUrl と幅・高さを教えてください。配信はしないでください。\n対象エディタID: ' + INITIAL.editorId), 'small'));
}
function pickCandidate(c) {
  const im = currentImagemap();
  im.baseUrl = c.baseUrl;
  const h = Number.isInteger(c.baseHeight) && c.baseHeight > 0 ? c.baseHeight : (Number(c.sourceWidth) > 0 && Number(c.sourceHeight) > 0 ? Math.round(IMAGEMAP_W * c.sourceHeight / c.sourceWidth) : 0);
  if (h > 0) im.baseHeight = h;
  mark(); buildModal();
}
function canvasPoint(e) {
  const r = modalRefs.canvas.getBoundingClientRect(), H = imagemapHeight(currentImagemap());
  if (!r.width || !r.height) return { x: 0, y: 0 };
  return { x: clamp(Math.round((e.clientX - r.left) / r.width * IMAGEMAP_W), 0, IMAGEMAP_W), y: clamp(Math.round((e.clientY - r.top) / r.height * H), 0, H) };
}
function attachCanvasHandlers(canvas) {
  canvas.addEventListener('pointerdown', e => {
    if (e.button !== 0 || modalIndex === null) return;
    const im = currentImagemap(), p = canvasPoint(e), target = e.target;
    try { canvas.setPointerCapture(e.pointerId); } catch { /* synthetic or unsupported pointer: dragging still works through mouse events */ }
    const handle = target?.dataset?.handle, areaNode = target?.closest?.('.edit-area:not(.ghost)');
    if (handle && im.areas[modalArea]) areaDrag = { mode: 'resize', handle, orig: { ...im.areas[modalArea] }, start: p, moved: false };
    else if (areaNode) { modalArea = Number(areaNode.dataset.area); areaDrag = { mode: 'move', orig: { ...im.areas[modalArea] }, start: p, moved: false }; }
    else { if (im.areas.length >= 20) return toast('領域は20個までです'); areaDrag = { mode: 'draw', start: p, current: p }; }
    e.preventDefault(); canvas.focus(); renderCanvasOverlay(); renderAreaForm();
  });
  canvas.addEventListener('pointermove', e => {
    const d = areaDrag; if (!d || modalIndex === null) return;
    const im = currentImagemap(), H = imagemapHeight(im), p = canvasPoint(e);
    if (d.mode === 'draw') { d.current = p; renderCanvasOverlay(); return; }
    const a = im.areas[modalArea]; if (!a) return;
    if (d.mode === 'move') {
      a.x = clamp(Math.round(d.orig.x + p.x - d.start.x), 0, IMAGEMAP_W - d.orig.width);
      a.y = clamp(Math.round(d.orig.y + p.y - d.start.y), 0, H - d.orig.height);
    } else {
      const o = d.orig; let left = o.x, right = o.x + o.width, top = o.y, bottom = o.y + o.height;
      if (d.handle.includes('w')) left = clamp(p.x, 0, Math.max(0, right - 4));
      if (d.handle.includes('e')) right = clamp(p.x, left + 4, IMAGEMAP_W);
      if (d.handle.includes('n')) top = clamp(p.y, 0, Math.max(0, bottom - 4));
      if (d.handle.includes('s')) bottom = clamp(p.y, top + 4, H);
      Object.assign(a, { x: left, y: top, width: right - left, height: bottom - top });
    }
    d.moved = true; renderCanvasOverlay(); syncAreaFields();
  });
  const finish = e => {
    const d = areaDrag; if (!d) return; areaDrag = null;
    try { canvas.releasePointerCapture(e.pointerId); } catch { /* not captured */ }
    const im = currentImagemap();
    if (d.mode === 'draw') {
      const r = drawRect(d);
      if (r.width >= 4 && r.height >= 4) { im.areas.push({ x: r.x, y: r.y, width: r.width, height: r.height, label: '', linkUri: '' }); modalArea = im.areas.length - 1; mark(); }
    } else if (d.moved) mark();
    renderCanvasOverlay(); renderAreaForm();
  };
  canvas.addEventListener('pointerup', finish);
  canvas.addEventListener('pointercancel', finish);
  canvas.addEventListener('keydown', e => {
    const im = currentImagemap(), H = imagemapHeight(im), a = im.areas[modalArea]; if (!a) return;
    const step = e.shiftKey ? 10 : 1, moves = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (moves[e.key]) { e.preventDefault(); const [dx, dy] = moves[e.key]; a.x = clamp(a.x + dx, 0, IMAGEMAP_W - a.width); a.y = clamp(a.y + dy, 0, H - a.height); mark(); renderCanvasOverlay(); renderAreaForm(); }
    else if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); im.areas.splice(modalArea, 1); modalArea = Math.max(0, Math.min(modalArea, im.areas.length - 1)); mark(); renderCanvasOverlay(); renderAreaForm(); }
  });
}
function renderCanvasOverlay() {
  const { canvas, overlay } = modalRefs; if (!canvas || modalIndex === null) return;
  const im = currentImagemap(), H = imagemapHeight(im);
  canvas.style.aspectRatio = `${IMAGEMAP_W} / ${H}`;
  clear(overlay);
  im.areas.forEach((a, k) => {
    const d = el('div', String(k + 1), 'edit-area' + (k === modalArea ? ' selected' : ''));
    d.dataset.area = String(k); positionBox(d, a, H);
    if (k === modalArea) ['nw', 'ne', 'sw', 'se'].forEach(h => { const hd = el('div', undefined, 'edit-handle ' + h); hd.dataset.handle = h; d.append(hd); });
    overlay.append(d);
  });
  if (areaDrag?.mode === 'draw' && areaDrag.current) { const g = el('div', undefined, 'edit-area ghost'); positionBox(g, drawRect(areaDrag), H); overlay.append(g); }
}
function renderAreaForm() {
  const { areaForm } = modalRefs; if (!areaForm) return;
  const im = currentImagemap(), H = imagemapHeight(im);
  clear(areaForm);
  if (modalArea >= im.areas.length) modalArea = Math.max(0, im.areas.length - 1);
  areaForm.append(button('＋ 領域を追加（中央に作成）', () => {
    if (im.areas.length >= 20) return toast('領域は20個までです');
    const w = Math.min(520, IMAGEMAP_W), h = Math.min(520, H);
    im.areas.push({ x: Math.round((IMAGEMAP_W - w) / 2), y: Math.round((H - h) / 2), width: w, height: h, label: '', linkUri: '' });
    modalArea = im.areas.length - 1; mark(); renderCanvasOverlay(); renderAreaForm();
  }, 'small'));
  modalRefs.areaInputs = null;
  const a = im.areas[modalArea];
  if (!a) { areaForm.append(el('p', '領域がありません。上のボタンで追加するか、画像上の空いた場所をドラッグして作成してください。', 'muted')); return; }
  areaForm.append(el('p', `選択中: 領域 ${modalArea + 1} / ${im.areas.length}`, 'muted'));
  const inputs = {};
  const limit = key => ({ x: [0, IMAGEMAP_W - a.width], y: [0, H - a.height], width: [1, IMAGEMAP_W - a.x], height: [1, H - a.y] })[key];
  const numeric = (parent, label, key) => {
    const wrap = el('label', undefined, 'field'); wrap.append(el('span', label));
    const input = el('input'); input.type = 'number'; input.step = '1'; input.value = String(a[key]);
    input.addEventListener('input', () => { const v = Math.round(Number(input.value)); if (Number.isFinite(v) && input.value !== '') { a[key] = v; renderCanvasOverlay(); markSoft(); } });
    input.addEventListener('change', () => { const [lo, hi] = limit(key); a[key] = clamp(Math.round(Number(input.value) || lo), lo, Math.max(lo, hi)); input.value = String(a[key]); renderCanvasOverlay(); mark(); });
    wrap.append(input); parent.append(wrap); inputs[key] = input;
  };
  const text = (label, key) => {
    const wrap = el('label', undefined, 'field'); wrap.append(el('span', label));
    const input = el('input'); input.value = a[key] || '';
    input.addEventListener('input', () => { a[key] = input.value; markSoft(); });
    input.addEventListener('change', () => mark());
    wrap.append(input); areaForm.append(wrap); inputs[key] = input;
  };
  const r1 = el('div', undefined, 'row'); numeric(r1, 'x', 'x'); numeric(r1, 'y', 'y'); areaForm.append(r1);
  const r2 = el('div', undefined, 'row'); numeric(r2, '幅', 'width'); numeric(r2, '高さ', 'height'); areaForm.append(r2);
  text('ラベル（任意・LINEでは表示されません）', 'label');
  text('リンク先URL（https・必須）', 'linkUri');
  modalRefs.areaInputs = inputs;
  areaForm.append(button('この領域を削除', () => { im.areas.splice(modalArea, 1); modalArea = Math.max(0, modalArea - 1); mark(); renderCanvasOverlay(); renderAreaForm(); }, 'small'));
}
function syncAreaFields() {
  const inputs = modalRefs.areaInputs, a = currentImagemap().areas[modalArea];
  if (!inputs || !a) return;
  ['x', 'y', 'width', 'height'].forEach(k => { if (inputs[k]) inputs[k].value = String(a[k]); });
}
function buildFlexModal(stage, form, m) {
  if (m.flexOverride) {
    form.append(el('p', 'このメッセージは高度なJSONが優先されています。ここではプレビューのみ表示します。フォームの変更は出力に反映されません。', 'warn muted'));
    form.append(button('フォーム生成に戻す', () => confirmChange('高度なJSONを解除します。必要なら先に下書き保存してください。', () => { m.flexOverride = null; mark(); buildModal(); }), 'small'));
    const list = m.flexOverride.type === 'carousel' ? m.flexOverride.contents : [m.flexOverride];
    list.forEach(c => { const b = el('div', undefined, 'bubble modal-bubble'); ['header', 'hero', 'body', 'footer'].forEach(k => { if (c?.[k]) b.append(flexNode(c[k])); }); stage.append(b); });
    return;
  }
  const carousel = ['carousel', 'image_carousel', 'outfit_carousel', 'image_button_carousel'].includes(m.preset);
  const imageOnly = m.preset === 'image_carousel';
  const product = m.preset === 'carousel', outfit = m.preset === 'outfit_carousel';
  m.cards.forEach((c, i) => stage.append(buildFlexCard(m, c, i, carousel, imageOnly)));
  if (carousel) form.append(button('＋ カードを追加', () => { if (m.cards.length >= 12) return toast('カルーセルは12枚までです'); m.cards.push(clone(newMessage(m.preset).cards[0])); mark(); buildModal(); }, 'small'));
  form.append(el('p', imageOnly ? '基本カルーセル：画像をタップすると、そのカードのリンク先に移動します。' : m.preset === 'outfit_carousel' ? 'コーディネートカルーセル：画像と紹介文で構成し、画像をタップするとリンク先に移動します。ボタンは使いません。' : m.preset === 'carousel' ? '商品カルーセル：ブランド・商品名・説明と、ボタン（CTA）で構成します。' : '枠の中の文字・画像・ボタン名は、クリックして直接編集できます。', 'muted'));
  form.append(el('p', '動画URL・住所・座標・縦位置などの追加項目は、左のコンテンツ設定で編集してください。', 'muted'));
}
function buildFlexCard(m, c, i, carousel, imageOnly) {
  const product = m.preset === 'carousel', outfit = m.preset === 'outfit_carousel';
  const wrap = el('div', undefined, 'modal-card-wrap');
  const b = el('div', undefined, 'bubble modal-bubble' + (carousel ? ' carousel' : ''));
  const head = el('div', undefined, 'bubble-foot');
  head.append(el('small', `カード ${i + 1}`, 'muted'));
  if (m.cards.length > 1) head.append(button('このカードを削除', () => confirmChange(`カード ${i + 1} を削除します。`, () => { m.cards.splice(i, 1); mark(); buildModal(); }), 'small bubble-del'));
  const edit = (tag, key, value, cls, label) => {
    const n = el(tag, undefined, 'bubble-edit ' + cls);
    n.value = value ?? ''; n.placeholder = label; n.setAttribute('aria-label', label);
    if (tag === 'textarea') n.rows = 3;
    n.addEventListener('input', () => { c[key] = n.value; markSoft(); });
    n.addEventListener('change', () => { mark(); if (key === 'imageUrl') showImage(); });
    return n;
  };
  const imgBox = el('div');
  const showImage = () => {
    clear(imgBox);
    if (!safeImage(c.imageUrl)) { imgBox.append(el('div', '画像URLを入力してください（下の欄）', 'placeholder')); return; }
    const img = el('img', undefined, 'bubble-image'); img.src = c.imageUrl; img.alt = c.title || 'カード画像'; img.referrerPolicy = 'no-referrer';
    img.style.width = '100%';
    img.style.aspectRatio = /^\d+(\.\d+)?:\d+(\.\d+)?$/.test(c.aspectRatio || '') ? c.aspectRatio.replace(':', '/') : '20/13';
    img.style.objectFit = c.aspectMode === 'fit' ? 'contain' : 'cover';
    img.onerror = () => { clear(imgBox); imgBox.append(el('div', '画像を取得できません（URLと公開範囲を確認）', 'placeholder')); };
    imgBox.append(img);
  };
  showImage();
  const inner = el('div', undefined, 'bubble-inline');
  inner.append(edit('input', 'imageUrl', c.imageUrl, 'bubble-link', '画像URL（https）'));
  inner.append(imgBox);
  if (!imageOnly) {
    if (!outfit) inner.append(edit('input', 'title', c.title, 'bubble-title', product ? '商品名（必須）' : '見出し'));
    if (carousel && !outfit) inner.append(edit('input', 'brand', c.brand, 'bubble-sub', product ? 'ブランド（任意）' : 'ブランド / サブタイトル'));
    inner.append(edit('textarea', 'body', c.body, 'bubble-body', outfit ? '紹介文（必須）' : product ? '説明（任意）' : '本文'));
    if (m.preset === 'coupon') inner.append(edit('input', 'couponCode', c.couponCode, 'bubble-sub', 'クーポンコード（見た目のみ）'));
    if (!outfit) inner.append(edit('input', 'buttonLabel', c.buttonLabel, 'bubble-cta', product ? 'ボタン名（CTA・必須）' : 'ボタン名'));
  }
  inner.append(edit('input', 'linkUrl', c.linkUrl, 'bubble-link', imageOnly ? 'タップ時のリンク先URL（https・必須）' : outfit ? '画像をタップした時のリンク先URL（https・必須）' : product ? 'ボタンのリンク先URL（https・必須）' : 'リンク先URL（https）'));
  b.append(head, inner);
  wrap.append(b);
  return wrap;
}
document.addEventListener('keydown', e => {
  const confirming = !$('confirm-dialog').hidden;
  const dialog = confirming ? $('confirm-dialog') : !$('dialog').hidden ? $('dialog') : !$('rich-modal').hidden ? $('rich-modal') : modalIndex !== null ? $('message-modal') : null;
  if (!dialog) return;
  if (e.key === 'Escape') { e.preventDefault(); if (confirming) finishConfirmation(false); else if (dialog === $('dialog')) closeDialog(); else if (dialog === $('rich-modal')) closeRichModal(); else closeMessageModal(); return; }
  if (e.key === 'Tab') {
    const targets = [...dialog.querySelectorAll('button,textarea,input,select,[tabindex]')].filter(n => !n.hidden && !n.disabled && n.tabIndex !== -1);
    const first = targets[0], last = targets.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});
$('modal-close').onclick = closeMessageModal;
$('rich-close').onclick = closeRichModal;
$('modal-delete').onclick = () => {
  if (modalIndex === null) return;
  const index = modalIndex;
  confirmChange(`メッセージ ${index + 1} を削除します。`, () => {
    design.messages.splice(index, 1);
    selectedMessage = Math.max(0, Math.min(selectedMessage, design.messages.length - 1));
    selectedCard = 0; modalIndex = null; areaDrag = null; modalRefs = {};
    $('message-modal').hidden = true;
    mark(); render();
  });
};
// ---- Rich menu: number fields that commit on change, canvas size and strip height ----
function numberOnChange(parent, label, value, onChange) {
  const wrap = el('label', undefined, 'field'); wrap.append(el('span', label));
  const input = el('input'); input.type = 'number'; input.step = '1'; input.value = String(value ?? '');
  input.addEventListener('change', () => { onChange(Number(input.value)); mark(); render(); });
  wrap.append(input); parent.append(wrap); return input;
}
function resizeCanvas(key, value) {
  const rm = design.richMenu, v = Math.round(value);
  if (!Number.isFinite(v) || v < 1) return;
  rm[key] = v;
  const stripH = rm.layout === 'grid-tabs' ? rm.tabHeight : 0;
  // Keep the proportions of explicit line positions when the canvas size changes.
  if (key === 'width') {
    if (rm.colWidths) { if (v >= RICH_MIN * rm.colWidths.length) rm.colWidths = rescaleSizes(rm.colWidths, v); else delete rm.colWidths; }
    if (rm.tabWidths) { if (v >= RICH_MIN * rm.tabWidths.length) rm.tabWidths = rescaleSizes(rm.tabWidths, v); else delete rm.tabWidths; }
  } else fitRowHeights();
}
function setStripHeight(value) {
  const rm = design.richMenu; ensureLayout();
  const r = moveStrip(rm.tabHeight, rm.rowHeights, Math.round(value), RICH_MIN);
  rm.tabHeight = r.tabHeight; rm.rowHeights = r.rowHeights;
}
// ---- Rich menu preview modal: drag dividers; neighbouring cells change together ----
let richDrag = null, richSelected = null, richFocusKey = null, richRefs = {};
const pxOf = (e, canvas, W, H) => { const r = canvas.getBoundingClientRect(); if (!r.width || !r.height) return { x: 0, y: 0 }; return { x: clamp(Math.round((e.clientX - r.left) / r.width * W), 0, W), y: clamp(Math.round((e.clientY - r.top) / r.height * H), 0, H) }; };
// Materialise explicit sizes from the effective layout so that a divider can be moved.
function ensureLayout() {
  const rm = design.richMenu;
  if (rm.colWidths && rm.rowHeights && (rm.layout !== 'grid-tabs' || rm.tabWidths)) return;
  const L = richLayout(rm);
  rm.colWidths = L.colWidths.slice(); rm.rowHeights = L.rowHeights.slice();
  if (rm.layout === 'grid-tabs') rm.tabWidths = L.tabWidths.slice();
}
function richLinesOf(rm) {
  const L = richLayout(rm), bodyTop = rm.layout === 'grid-tabs' ? L.tabHeight : 0, lines = [];
  if (rm.layout === 'grid-tabs') {
    let x = 0; L.tabWidths.slice(0, -1).forEach((w, k) => { x += w; lines.push({ key: `tab:${k}`, axis: 'x', pos: x, top: 0, bottom: L.tabHeight, label: `タブの境界 ${k + 1}` }); });
    lines.push({ key: 'strip', axis: 'y', pos: L.tabHeight, left: 0, right: rm.width, label: 'タブ領域の下端' });
  }
  let x = 0; L.colWidths.slice(0, -1).forEach((w, k) => { x += w; lines.push({ key: `col:${k}`, axis: 'x', pos: x, top: bodyTop, bottom: rm.height, label: `列の境界 ${k + 1}` }); });
  let y = bodyTop; L.rowHeights.slice(0, -1).forEach((h, k) => { y += h; lines.push({ key: `row:${k}`, axis: 'y', pos: y, left: 0, right: rm.width, label: `行の境界 ${k + 1}` }); });
  return lines;
}
// Absolute position of a line in canvas pixels, plus the sizes on each side.
function lineInfo(key) {
  const rm = design.richMenu, bodyTop = rm.layout === 'grid-tabs' ? rm.tabHeight : 0;
  const [kind, idx] = key.split(':'), k = Number(idx);
  if (kind === 'strip') return { pos: rm.tabHeight, before: rm.tabHeight, after: rm.rowHeights[0] };
  const sizes = kind === 'col' ? rm.colWidths : kind === 'tab' ? rm.tabWidths : rm.rowHeights;
  const base = kind === 'row' ? bodyTop : 0;
  return { pos: base + sizes.slice(0, k + 1).reduce((a, b) => a + b, 0), before: sizes[k], after: sizes[k + 1] };
}
// Move one divider. Only its two neighbours change, so the total size stays fixed.
function setLinePos(key, pos) {
  const rm = design.richMenu; ensureLayout();
  const [kind, idx] = key.split(':'), k = Number(idx), p = Math.round(pos);
  // Cells lose half the gap on each internal side, so the raw minimum must include that inset.
  const min = RICH_MIN + 2 * Math.floor((rm.gap || 0) / 2);
  if (kind === 'col') rm.colWidths = moveBoundary(rm.colWidths, k, p, min);
  else if (kind === 'tab') rm.tabWidths = moveBoundary(rm.tabWidths, k, p, min);
  else if (kind === 'row') rm.rowHeights = moveBoundary(rm.rowHeights, k, p - (rm.layout === 'grid-tabs' ? rm.tabHeight : 0), min);
  else { const r = moveStrip(rm.tabHeight, rm.rowHeights, p, min); rm.tabHeight = r.tabHeight; rm.rowHeights = r.rowHeights; }
}
function openRichModal() {
  if (design.kind !== 'richmenu') return;
  $('rich-modal').hidden = false;
  buildRichModal();
  $('rich-close').focus();
}
function closeRichModal() {
  if ($('rich-modal').hidden) return;
  richDrag = null; richRefs = {};
  $('rich-modal').hidden = true;
  render();
}
function buildRichModal() {
  const rm = design.richMenu, tab = rm.tabs[selectedTab] || rm.tabs[0];
  const body = $('rich-body'); clear(body);
  const grid = el('div', undefined, 'modal-grid');
  const stage = el('div', undefined, 'modal-stage'), form = el('div', undefined, 'modal-form');
  const tabs = el('div', undefined, 'tabbar');
  rm.tabs.forEach((t, i) => tabs.append(button(t.name, () => { selectedTab = i; buildRichModal(); }, i === selectedTab ? 'active small' : 'small')));
  const canvas = el('div', undefined, 'rich-edit-canvas');
  const img = el('img'); img.alt = tab?.name || ''; img.referrerPolicy = 'no-referrer';
  img.hidden = !safeImage(tab?.imageUrl); img.src = safeImage(tab?.imageUrl) ? tab.imageUrl : '';
  const cells = el('div', undefined, 'rich-edit-cells'), lines = el('div', undefined, 'rich-edit-lines');
  canvas.append(img, cells, lines);
  stage.append(tabs, canvas);
  richRefs = { canvas, cells, lines, form, posInput: null };
  attachRichCanvas(canvas);
  grid.append(stage, form); body.append(grid);
  renderRichOverlay(); renderRichForm();
}
function renderRichOverlay() {
  const rm = design.richMenu, { canvas, cells, lines } = richRefs; if (!canvas) return;
  const W = rm.width, H = rm.height;
  canvas.style.aspectRatio = `${W} / ${H}`;
  let boxes = { tabs: [], cells: [] };
  try { boxes = richCellBounds(rm); } catch { /* invalid sizes are reported in the checks panel */ }
  clear(cells); clear(lines);
  const place = (node, b) => { node.style.left = (b.x / W * 100) + '%'; node.style.top = (b.y / H * 100) + '%'; node.style.width = (b.width / W * 100) + '%'; node.style.height = (b.height / H * 100) + '%'; };
  boxes.tabs.forEach((b, i) => { const n = el('div', rm.tabs[i]?.name || String(i + 1), 'rich-edit-cell tabcell'); place(n, b); cells.append(n); });
  boxes.cells.forEach((b, i) => { const n = el('div', String(i + 1), 'rich-edit-cell'); place(n, b); cells.append(n); });
  richLinesOf(rm).forEach(line => {
    const n = el('div', undefined, 'rich-line ' + (line.axis === 'x' ? 'v' : 'h') + (richSelected === line.key ? ' selected' : ''));
    n.dataset.line = line.key; n.tabIndex = 0; n.setAttribute('role', 'separator'); n.setAttribute('aria-label', line.label + '（矢印キーで動かせます）');
    n.setAttribute('aria-orientation', line.axis === 'x' ? 'vertical' : 'horizontal');
    if (line.axis === 'x') { n.style.left = (line.pos / W * 100) + '%'; n.style.top = (line.top / H * 100) + '%'; n.style.height = ((line.bottom - line.top) / H * 100) + '%'; }
    else { n.style.top = (line.pos / H * 100) + '%'; n.style.left = (line.left / W * 100) + '%'; n.style.width = ((line.right - line.left) / W * 100) + '%'; }
    lines.append(n);
  });
  if (richFocusKey) { const node = lines.querySelector(`[data-line="${richFocusKey}"]`); if (node) node.focus({ preventScroll: true }); }
}
function renderRichForm() {
  const rm = design.richMenu, form = richRefs.form; if (!form) return;
  clear(form);
  let L; try { L = richLayout(rm); } catch { L = null; }
  form.append(el('p', '白い線（縦・横）をクリックして選び、ドラッグで動かします。線の両側の領域は連動して大きさが変わり、全体の大きさは変わりません。矢印キーで1px（Shiftで10px）動かせます。', 'muted'));
  const sel = richSelected && richLinesOf(rm).find(l => l.key === richSelected);
  if (sel) {
    ensureLayout();
    const info = lineInfo(sel.key);
    form.append(el('h3', sel.label));
    const wrap = el('label', undefined, 'field'); wrap.append(el('span', '位置（px・画像の左・上基準）'));
    const input = el('input'); input.type = 'number'; input.step = '1'; input.value = String(info.pos);
    input.addEventListener('change', () => { ensureLayout(); setLinePos(sel.key, Number(input.value)); mark(); renderRichOverlay(); renderRichForm(); });
    wrap.append(input); form.append(wrap);
    richRefs.posInput = input;
    form.append(el('p', `両隣の大きさ: ${info.before} px / ${info.after} px（合計は変わりません）`, 'muted'));
  } else {
    richRefs.posInput = null;
    form.append(el('p', '線を選択してください（画像上の白い線）。', 'muted'));
  }
  if (L) {
    form.append(el('h3', '現在の大きさ'));
    form.append(el('p', `列: ${L.colWidths.join(' / ')} px`, 'muted'));
    form.append(el('p', `行: ${L.rowHeights.join(' / ')} px`, 'muted'));
    if (rm.layout === 'grid-tabs') { form.append(el('p', `タブ: ${L.tabWidths.join(' / ')} px ／ タブ領域の高さ: ${L.tabHeight} px`, 'muted')); }
    form.append(el('p', `隙間: ${L.gap} px`, 'muted'));
  }
  const gapInput = numberOnChange(form, '隙間（間隔・px、0〜60）', rm.gap || 0, v => { rm.gap = clamp(Math.round(v) || 0, 0, 60); });
  gapInput.addEventListener('change', () => { renderRichOverlay(); renderRichForm(); });
  form.append(button('線の位置を初期値（等分）に戻す', () => confirmChange('線の位置を初期値（等分）に戻します。隙間とタブ領域の高さは変わりません。', () => { delete rm.colWidths; delete rm.rowHeights; delete rm.tabWidths; mark(); renderRichOverlay(); renderRichForm(); }), 'small'));
}
function attachRichCanvas(canvas) {
  canvas.addEventListener('pointerdown', e => {
    const node = e.target.closest?.('.rich-line'); if (!node || e.button !== 0) return;
    const rm = design.richMenu; ensureLayout();
    richSelected = node.dataset.line; richFocusKey = richSelected;
    richDrag = { key: richSelected, axis: node.classList.contains('v') ? 'x' : 'y', moved: false };
    try { canvas.setPointerCapture(e.pointerId); } catch { /* synthetic or unsupported pointer */ }
    e.preventDefault(); renderRichOverlay(); renderRichForm();
    // The form re-render can move the centred dialog, so measure the grab point after it.
    const p = pxOf(e, canvas, rm.width, rm.height);
    richDrag.offset = lineInfo(richDrag.key).pos - (richDrag.axis === 'x' ? p.x : p.y);
  });
  canvas.addEventListener('pointermove', e => {
    if (!richDrag) return;
    const rm = design.richMenu, p = pxOf(e, canvas, rm.width, rm.height);
    setLinePos(richDrag.key, (richDrag.axis === 'x' ? p.x : p.y) + richDrag.offset);
    richDrag.moved = true; markSoft(); renderRichOverlay();
    if (richRefs.posInput) richRefs.posInput.value = String(lineInfo(richDrag.key).pos);
  });
  const finish = e => {
    if (!richDrag) return; const moved = richDrag.moved; richDrag = null;
    try { canvas.releasePointerCapture(e.pointerId); } catch { /* not captured */ }
    if (moved) { mark(); renderRichForm(); }
  };
  canvas.addEventListener('pointerup', finish);
  canvas.addEventListener('pointercancel', finish);
  canvas.addEventListener('keydown', e => {
    const node = e.target.closest?.('.rich-line'); if (!node) return;
    const dir = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (!dir) return;
    const vertical = node.classList.contains('v');
    if ((vertical && !dir[0]) || (!vertical && !dir[1])) return;
    e.preventDefault();
    const key = node.dataset.line, step = (dir[0] || dir[1]) * (e.shiftKey ? 10 : 1);
    richSelected = key; richFocusKey = key; ensureLayout();
    setLinePos(key, lineInfo(key).pos + step);
    mark(); renderRichOverlay(); renderRichForm();
  });
}
function render() { $('identity').textContent = 'エディタID ' + INITIAL.editorId; $('view-title').textContent = design.kind === 'richmenu' ? 'リッチメニュー / タップ領域' : 'トーク画面 / メッセージ'; renderMenu(); renderSettings(); updatePreview(); }
function openTransfer(title, help, text, apply = null) {
  lastFocus = document.activeElement; jsonApply=apply; $('dialog-title').textContent=title; $('dialog-help').textContent=help; $('transfer').value=text; $('apply-json').hidden=!apply; $('copy-status').textContent=''; $('dialog').hidden=false; $('transfer').focus(); $('transfer').select();
}
async function copyCurrent() {
  const textarea=$('transfer'); let done=false;
  try { if(navigator.clipboard?.writeText) { await navigator.clipboard.writeText(textarea.value); done=true; } } catch { /* Opaque sandbox origins reject clipboard API. */ }
  if(!done) { textarea.focus(); textarea.select(); try { done=document.execCommand('copy'); } catch { /* Manual select remains available. */ } }
  $('copy-status').textContent=done?'コピーしました。チャットに貼り付けて送信してください。まだ下書きファイルには保存されていません。':'自動コピーが制限されています。「すべて選択」→ Ctrl+C / ⌘C でコピーし、チャットに貼り付けてください。';
}
function transfer(intent) {
  const envelope={format:'td-engage-line-draft',version:1,editorId:INITIAL.editorId,baseSha:INITIAL.baseSha,revision:INITIAL.revision || 0,intent,design};
  const request=intent==='save'?'この内容をLINE下書きに保存してください。importのみ行い、plan・export・登録・配信はしないでください。':'この内容をLINE下書きに取り込み、反映計画の表を提示して止まってください。登録・配信の承認ではありません。';
  openTransfer(intent==='save'?'下書き保存用テキスト':'push用テキスト','この画面だけでは保存されません。以下の全文をチャットに貼り付け、取り込み完了後に開き直してください。\nID: '+INITIAL.editorId,request+'\n\n'+JSON.stringify(envelope,null,2)); copyCurrent();
}
$('save').onclick=()=>transfer('save'); $('plan').onclick=()=>transfer('plan');
$('json').onclick=()=>{const r=compile(design);openTransfer('生成JSON（登録・配信はしません）','下書きエラーがある場合は未完成です。キャンペーン登録には、export後のYAMLをtdx engage campaign validate・dry-run・承認を経てpushします。',JSON.stringify(design.kind==='message'?{engage:r.engage,routes:r.routes,flexMessages:r.flexMessages,errors:r.errors,warnings:r.warnings}:{richMenus:r.richMenus,aliases:r.aliases,connector:r.connector,errors:r.errors,warnings:r.warnings},null,2));};
$('copy-dialog').onclick=copyCurrent; $('select-dialog').onclick=()=>{$('transfer').focus();$('transfer').select();};
function closeDialog(){$('dialog').hidden=true;jsonApply=null;lastFocus?.focus();}
$('close-dialog').onclick=closeDialog;
$('apply-json').onclick=()=>{try{jsonApply?.($('transfer').value);closeDialog();}catch(error){$('copy-status').textContent='適用できません: '+error.message;}};
function confirmChange(message, action) {
  confirmFocus = document.activeElement;
  pendingChange = action;
  $('confirm-message').textContent = message;
  $('confirm-dialog').hidden = false;
  $('confirm-cancel').focus();
}
function finishConfirmation(accepted) {
  const action = pendingChange;
  pendingChange = null;
  $('confirm-dialog').hidden = true;
  const previous = confirmFocus;
  confirmFocus = null;
  if (accepted && action) action();
  if (previous?.isConnected) previous.focus();
}
$('confirm-cancel').onclick = () => finishConfirmation(false);
$('confirm-accept').onclick = () => finishConfirmation(true);
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
render();
