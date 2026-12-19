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
  input.addEventListener(options.choices ? 'change' : 'input', () => { if (change(options.type === 'number' ? Number(input.value) : input.value) === false) return; mark(); if (options.redraw) render(); });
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
    field(menu, '領域の構成', rm.layout, v => { rm.layout = v; }, { choices: [['grid', 'グリッド'], ['grid-tabs', 'グリッド＋タブ']], redraw: true });
    field(menu, '横のマス数', rm.columns, v => resizeGrid('columns', v), { type: 'number', min: 1, max: 6, step: 1 });
    field(menu, '縦のマス数', rm.rows, v => resizeGrid('rows', v), { type: 'number', min: 1, max: 6, step: 1 });
    field(menu, '画像の幅 (px)', rm.width, v => { rm.width = v; }, { type: 'number' });
    field(menu, '画像の高さ (px)', rm.height, v => { rm.height = v; }, { type: 'number' });
    field(menu, 'メニューバーの表示名（14文字まで）', rm.chatBarText || 'メニュー', v => { rm.chatBarText = v; });
    if (rm.layout === 'grid-tabs') field(menu, 'タブ領域の高さ (px)', rm.tabHeight, v => { rm.tabHeight = v; }, { type: 'number' });
    menu.append(el('h3', 'タブ / メニュー'));
    rm.tabs.forEach((t, i) => menu.append(button(`${i + 1}. ${t.name}`, () => { selectedTab = i; selectedArea = 0; render(); }, selectedTab === i ? 'active wide' : 'wide')));
    if (rm.layout === 'grid-tabs') menu.append(button('＋ タブを追加', () => { if (rm.tabs.length >= 10) return toast('タブはこのエディタでは10個までです'); const n = rm.tabs.length + 1; rm.tabs.push({name:'メニュー' + n, alias:'menu-' + n, imageUrl:'',actions:Array.from({length:rm.rows * rm.columns}, () => ({type:'uri',label:'リンク',uri:''}))}); selectedTab = rm.tabs.length - 1; mark(); render(); }, 'wide'));
  }
  menu.append(el('p', 'テキストはLINEのtextV2、イメージマップはLINEのimagemapとして出力します。それ以外はFlex代替で、ネイティブ型と同じ動作にはなりません。', 'muted'), el('div', 'Treasure Work · LINE Creator v2', 'version'));
}
function resizeGrid(key, value) {
  const rm = design.richMenu;
  const next = Math.max(1, Math.min(6, Number.isFinite(value) ? Math.floor(value) : 1));
  const apply = () => {
    rm[key] = next;
    const count = rm.rows * rm.columns;
    rm.tabs.forEach(t => { t.actions = Array.from({length: count}, (_, i) => t.actions[i] || {type:'uri',label:'リンク' + (i + 1),uri:''}); });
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
  if (m.preset === 'text') {
    field(panel, 'テキスト（Liquid可: {{ profile.列名 }}、{% if %}）', c.body, v => { c.body = v; }, {multiline:true});
    panel.append(el('p', 'LINEのtextV2として出力します。展開後5,000文字まで。差し込みに使う列は、キャンペーンの出力マッピングに含めてください。', 'muted'));
    return;
  }
  field(panel, '見出し', c.title, v => { c.title = v; });
  if (carousel) field(panel, 'ブランド / サブタイトル', c.brand, v => { c.brand = v; });
  if (m.preset === 'coupon') field(panel, 'クーポンコード（見た目のみ）', c.couponCode, v => { c.couponCode = v; });
  field(panel, '本文 / 補足', c.body, v => { c.body = v; }, {multiline:true});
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
  field(panel, 'ボタン名', c.buttonLabel, v => { c.buttonLabel = v; });
  field(panel, 'リンク先URL（CTAを使う場合は必須）', c.linkUrl, v => { c.linkUrl = v; }, {placeholder:'https://…'});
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
  if (rm.tabs.length > 1) panel.append(button('このメニューを削除', () => confirmChange('このタブの設定を削除します。必要なら先に下書き保存してください。', () => { rm.tabs.splice(selectedTab,1); selectedTab = 0; selectedArea = 0; mark(); render(); }), 'small'));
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
      const top = rm.layout === 'grid-tabs' ? rm.tabHeight / rm.height * 100 : 0;
      if (top) rm.tabs.forEach((t,i) => { const area = button(t.name, () => {selectedTab=i;render();},'rich-area'); Object.assign(area.style,{left:(100 / rm.tabs.length * i)+'%',top:'0',width:(100 / rm.tabs.length)+'%',height:top+'%'}); canvas.append(area); });
      const count = Math.min(100, rm.rows * rm.columns);
      for(let i=0;i<count;i++) { const area = button(String(i+1),()=>{selectedArea=i;updatePreview();renderSettings();},'rich-area' + (selectedArea===i?' selected':'')); Object.assign(area.style,{left:(i%rm.columns *100/rm.columns)+'%',top:(top+Math.floor(i/rm.columns)*(100-top)/rm.rows)+'%',width:(100/rm.columns)+'%',height:((100-top)/rm.rows)+'%'}); canvas.append(area); }
      preview.append(canvas);
    }
  } else {
    if (!design.messages.length) preview.append(el('div','左のメニューからメッセージを追加してください','empty'));
    const flexById = new Map((result.flexMessages || []).map(x => [x.index, x]));
    design.messages.forEach((m, i) => {
      const route = routeOf(m);
      const row = el('div',undefined,'message-row'+(i===selectedMessage?' selected':'')); row.tabIndex = 0; row.setAttribute('role','button'); row.setAttribute('aria-label','メッセージ'+(i+1)+'を編集'); const choose=()=>{selectedMessage=i;selectedCard=0;render();}; row.onclick = choose; row.onkeydown=e=>{if(e.target===row && ['Enter',' '].includes(e.key)){e.preventDefault();choose();}};
      row.append(el('div', '公式アカウント · ' + (i + 1) + ' · ' + ROUTE_NAME[route], 'message-title'));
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
  openTransfer(intent==='save'?'下書き保存用テキスト':'反映計画用テキスト','この画面だけでは保存されません。以下の全文をチャットに貼り付け、取り込み完了後に開き直してください。\nID: '+INITIAL.editorId,request+'\n\n'+JSON.stringify(envelope,null,2)); copyCurrent();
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
document.addEventListener('keydown', e => {
  const confirming = !$('confirm-dialog').hidden;
  const dialog = confirming ? $('confirm-dialog') : !$('dialog').hidden ? $('dialog') : null;
  if (!dialog) return;
  if (e.key === 'Escape') { e.preventDefault(); if (confirming) finishConfirmation(false); else closeDialog(); return; }
  if (e.key === 'Tab') {
    const targets = [...dialog.querySelectorAll('button,textarea')].filter(n => !n.hidden && !n.disabled);
    const first = targets[0], last = targets.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
render();
