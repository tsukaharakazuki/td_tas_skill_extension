// プレビュー直接編集の小さな回帰テスト。DOM アダプタで入力・キー・変換を検査し、実ブラウザ検証は別途行う。
// ブラウザ依存パッケージや TD 接続は不要。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as blocks from '../../scripts/lib/blocks.mjs';

const source = fs.readFileSync(new URL('../../assets/block-editor.js', import.meta.url), 'utf8');
function functionsBetween(start, end, sandbox = {}) {
  const first = source.indexOf(`  function ${start}(`);
  const last = source.indexOf(`  function ${end}(`, first);
  assert.ok(first >= 0 && last > first, 'テスト対象の関数が見つかる');
  // エディタでは blocks.mjs の関数が同じ場所に埋め込まれているので、テストでも渡す
  const ctx = Object.assign(sandbox, { ...blocks, ...sandbox });
  vm.runInNewContext(source.slice(first, last), ctx);
  return ctx;
}
test('保存ファイル: ブロック型は intent・エディタ ID・描画版を含み、下書き保存の依頼文を分ける', () => {
  const ctx = functionsBetween('packageText', 'isDirty', {
    DATA: { slug: 'draft', workspace: 'WS', templateName: 'draft', editorId: 'E-ABCDEF', baseSha: 'base' },
    S: { design: { version: 1, blocks: [] } }, RENDERER: 2,
    content: () => ({ html: '<p>本文</p>', plaintext: '本文', subject: '件名', preheader: null }),
    contentSum: () => 'checksum',
  });
  assert.equal(JSON.parse(ctx.packageText('save')).intent, 'save');
  assert.equal(JSON.parse(ctx.packageText()).intent, 'push');
  assert.equal(JSON.parse(ctx.packageText()).renderer, 2);
  assert.equal(JSON.parse(ctx.packageText()).editorId, 'E-ABCDEF');
  assert.match(ctx.pasteText('save'), /^この内容を下書きに保存して（plan・push はしない）/);
  assert.match(ctx.pasteText('push'), /^この内容を取り込んで、反映計画の表を出して/);
});

test('保存ファイル: HTML 型にも下書き保存の intent とエディタ ID を含む', () => {
  const html = fs.readFileSync(new URL('../../assets/editor.html', import.meta.url), 'utf8');
  const ctx = {
    DATA: { slug: 'draft', workspace: 'WS', templateName: 'draft', editorId: 'E-ABCDEF', baseSha: 'base' },
    current: () => ({ html: '<p>本文</p>', plaintext: '本文', subject: '件名', preheader: null }),
    contentSum: () => 'checksum',
  };
  vm.runInNewContext(html.slice(html.indexOf('function packageText('), html.indexOf('function fileName(')), ctx);
  assert.equal(JSON.parse(ctx.packageText('save')).intent, 'save');
  assert.equal(JSON.parse(ctx.packageText()).intent, 'push');
  assert.equal(JSON.parse(ctx.packageText('save')).editorId, 'E-ABCDEF');
});

const text = (value) => ({ nodeType: 3, nodeValue: value });
const el = (tag, children = [], attrs = {}) => ({
  nodeType: 1, tagName: tag.toUpperCase(), childNodes: children,
  getAttribute: (name) => attrs[name] || null,
});

test('直接編集: 文章は段落・改行・太字・リンク・Liquid を記法に戻す', () => {
  const { toMarkup } = functionsBetween('toMarkup', 'startEdit');
  const node = el('td', [el('p', [text('一段落'), el('br'), text('改行')]),
    el('p', [el('strong', [text('太字')]), text(' '), el('a', [text('リンク')], { href: 'https://mail.test/a' }), text(' {{ profile.name }}')])]);
  assert.equal(toMarkup(node, 'para'), '一段落\n改行\n\n**太字** [リンク](https://mail.test/a) {{ profile.name }}');
});

test('直接編集: ボタン・商品名など単行の項目は太字・リンクの記法を混入しない', () => {
  const { toMarkup } = functionsBetween('toMarkup', 'startEdit');
  const node = el('div', [el('strong', [text('商品')]), el('a', [text('名')], { href: 'https://mail.test/a' }), el('br'), text('新商品')]);
  assert.equal(toMarkup(node, 'line'), '商品名\n新商品');
});

test('直接編集: 商品の対象を描画の順（商品名・価格・リンク）に対応させる', () => {
  const nodes = [el('div'), el('div'), { ...el('div'), querySelector: () => el('a') }];
  const cell = { children: nodes };
  const host = { querySelector: () => null, querySelectorAll: () => [cell] };
  const { editTargets } = functionsBetween('editTargets', 'markEditable');
  const targets = editTargets({ type: 'products', items: [{ title: '商品', price: '100円', href: 'https://mail.test/a', label: '詳しく' }] }, host);
  assert.equal(targets.map((t) => t.key).join(','), 'title,price,label');
});

test('直接編集: 差し込みの中だけを太字にしても、** は差し込みの外側に付ける', () => {
  const { toMarkup } = functionsBetween('toMarkup', 'startEdit');
  const inner = el('p', [text('こんにちは {{ '), el('b', [text('profile.name')]), text(' }} 様')]);
  assert.equal(toMarkup(el('td', [inner]), 'para'), 'こんにちは **{{ profile.name }}** 様');
  const tag = el('h1', [text('{% if a '), el('strong', [text('%}特別')]), text('{% endif %}')]);
  assert.equal(toMarkup(tag, 'inline'), '**{% if a %}特別**{% endif %}');
});

test('直接編集: 太字の途中の改行は 1 行ずつ太字にし、差し込みの中の改行では分けない', () => {
  const { toMarkup } = functionsBetween('toMarkup', 'startEdit');
  const bold = (...children) => el('td', [el('p', [el('strong', children)])]);
  assert.equal(toMarkup(bold(text('重要'), el('br'), text('なお知らせ')), 'para'), '**重要**\n**なお知らせ**');
  assert.equal(toMarkup(bold(text('{{ a\n | b }} 様')), 'para'), '**{{ a\n | b }} 様**');
  // 太字の記法の中に * は書けないので、文字だけを残す
  assert.equal(toMarkup(bold(text('太*字')), 'para'), '太*字');
});

test('直接編集: リンクの文言に改行や ] が入っても、リンクの記法を壊さない', () => {
  const { toMarkup } = functionsBetween('toMarkup', 'startEdit');
  const link = (...children) => el('p', [el('a', children, { href: 'https://mail.test/a' }), text(' です')]);
  assert.equal(toMarkup(link(text('商品'), el('br'), text('一覧')), 'inline'), '[商品 一覧](https://mail.test/a) です');
  assert.equal(toMarkup(link(text('商]品')), 'inline'), '[商］品](https://mail.test/a) です');
  assert.equal(toMarkup(link(el('b', [text('商')]), text('品')), 'inline'), '[商品](https://mail.test/a) です');
});

// 書き戻しの前後を確かめる。before: 設計データの文字、children: その時の DOM
function committed(kind, before, children, changed) {
  const f = editingFixture(kind, before, children);
  if (changed) { f.target.el.childNodes = changed; f.listeners.get('input')(); }
  f.target.el.blur();
  return { value: f.target.obj.value, hist: f.sandbox.S.hist.length, raw: f.target.raw, el: f.target.el };
}

test('直接編集: 開いて閉じただけなら、設計データも「元に戻す」の履歴も変えない', () => {
  const cases = [
    ['para', 'a\n\n\n\nb', [el('p', [text('a')]), el('p', [text('b')])]],
    ['inline', '見出し\n', [text('見出し'), el('br')]],
    ['line', ' 商品  ', [text(' 商品  ')]],
    ['line', null, []],
  ];
  for (const [kind, before, children] of cases) {
    const r = committed(kind, before, children);
    assert.equal(r.value, before);
    assert.equal(r.hist, 0);
    assert.ok(!r.raw);
  }
});

test('直接編集: 記法に戻すと中身が変わる文字は、記法のまま直す', () => {
  const cases = [
    ['para', '[商品](www.mail.test/a) です', [el('p', [text('商品 です')])]],
    ['para', '{{ a | default: "<b>お客様</b>" }} 様', [el('p', [text('{{ a | default: "'), el('b', [text('お客様')]), text('" }} 様')])]],
    ['inline', '{{ a | append: "&amp;" }}', [text('{{ a | append: "&" }}')]],
  ];
  for (const [kind, before, children] of cases) {
    const kept = committed(kind, before, children);
    assert.equal(kept.raw, true);
    assert.equal(kept.el.textContent, before);
    assert.equal(kept.value, before);
    const edited = committed(kind, before, children, [text(`${before}。`)]);
    assert.equal(edited.value, `${before}。`);
  }
});

test('直接編集: 単行の項目は設計データの文字を出して直す（差し込みの中の &amp; を変えない）', () => {
  const before = '{{ a | append: "&amp;" }}';
  const r = committed('line', before, [text('{{ a | append: "&" }}')]);
  assert.equal(r.el.textContent, before);
  assert.equal(r.value, before);
});

test('直接編集: 確定で描き直すのは直したブロックだけ（押したボタンや別のブロックを入れ替えない）', () => {
  const f = editingFixture();
  f.target.el.childNodes = [text('変更')];
  f.listeners.get('input')();
  f.target.el.blur();
  assert.deepEqual(f.calls, { canvas: 0, panel: 0, block: 1, sync: 2 });
  assert.equal(f.target.blk.draggable, true);
});

test('直接編集: Shift+Enter は改行、Enter は文章で段落・1 行の項目で確定', () => {
  const para = editingFixture('para');
  assert.ok(para.fire('Enter', { shiftKey: true }).defaultPrevented);
  assert.ok(!para.fire('Enter').defaultPrevented);
  assert.equal(JSON.stringify(para.sandbox.commands), JSON.stringify([['insertLineBreak']]));
  const line = editingFixture('line');
  line.fire('Enter', { shiftKey: true });
  assert.equal(line.sandbox.S.editing, null);
});

function editingFixture(kind = 'inline', before = '元の文', children = [text('元の文')], fut = []) {
  const listeners = new Map();
  const attrs = {};
  const node = {
    ...el('div', children),
    // 実際の DOM と同じく、textContent を入れると中身が文字 1 つになる
    set textContent(v) { this.childNodes = [text(v)]; },
    get textContent() { return this.childNodes.map((n) => n.nodeValue).join(''); },
    setAttribute: (k, v) => { attrs[k] = v; },
    addEventListener: (k, fn) => listeners.set(k, fn),
    removeEventListener: (k) => listeners.delete(k),
    focus: () => {}, blur: () => listeners.get('blur')?.(),
  };
  const calls = { canvas: 0, panel: 0, block: 0, sync: 0 };
  const count = (key) => () => { calls[key] += 1; };
  const sandbox = {
    S: { editing: null, hist: [], fut },
    endTyping: () => {},
    remember: () => { sandbox.S.hist.push('before'); sandbox.S.fut = []; },
    renderCanvas: count('canvas'), renderPanel: count('panel'), refreshStatus: () => {},
    redrawBlock: count('block'), syncPanel: count('sync'), toast: () => {},
    document: { execCommand: (...args) => sandbox.commands.push(args) },
    commands: [],
  };
  functionsBetween('toMarkup', 'sanitize', sandbox);
  const target = { el: node, blk: { draggable: true, dataset: { id: 'b1' } }, obj: { value: before }, key: 'value', kind };
  sandbox.startEdit(target);
  const fire = (key, extra = {}) => {
    const event = { key, preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...extra };
    listeners.get('keydown')?.(event);
    return event;
  };
  return { sandbox, target, listeners, fire, attrs, calls };
}

test('直接編集: IME 変換中の Enter・Esc・keyCode229 では確定・取消しない', () => {
  const f = editingFixture();
  assert.equal(f.attrs.contenteditable, 'true');
  for (const [key, extra] of [['Enter', { isComposing: true }], ['Escape', { isComposing: true }], ['Enter', { keyCode: 229 }]]) {
    const event = f.fire(key, extra);
    assert.ok(f.sandbox.S.editing);
    assert.ok(!event.defaultPrevented);
  }
  f.fire('Enter');
  assert.equal(f.sandbox.S.editing, null);
});

test('直接編集: Esc で元に戻し、Backspace はブロックを削除する操作にしない', () => {
  const f = editingFixture();
  f.target.el.childNodes = [text('変更中')];
  f.listeners.get('input')();
  assert.equal(f.target.obj.value, '変更中');
  const event = f.fire('Backspace');
  assert.ok(f.sandbox.S.editing);
  assert.ok(!event.defaultPrevented);
  f.fire('Escape');
  assert.equal(f.target.obj.value, '元の文');
  assert.equal(f.sandbox.S.editing, null);
});

test('直接編集: 貼り付けは文字だけ、単行の項目では改行を空白にする', () => {
  const f = editingFixture('line');
  let prevented = false;
  f.listeners.get('paste')({ preventDefault: () => { prevented = true; }, clipboardData: { getData: () => '商品\n 新着' } });
  assert.equal(prevented, true);
  assert.equal(JSON.stringify(f.sandbox.commands), JSON.stringify([['insertText', false, '商品 新着']]));
});

test('直接編集: 複数行の貼り付けは 1 行ずつ入れ、Ctrl/Cmd+B は太字を使える文字だけに効かせる', () => {
  const para = editingFixture('para');
  para.listeners.get('paste')({ preventDefault: () => {}, clipboardData: { getData: () => '一\r\n\n二' } });
  assert.equal(JSON.stringify(para.sandbox.commands), JSON.stringify([['insertText', false, '一'], ['insertLineBreak'], ['insertLineBreak'], ['insertText', false, '二']]));
  const inline = editingFixture('inline');
  assert.ok(inline.fire('b', { metaKey: true }).defaultPrevented);
  assert.equal(JSON.stringify(inline.sandbox.commands), JSON.stringify([['styleWithCSS', false, false], ['bold']]));
  const line = editingFixture('line');
  assert.ok(line.fire('b', { ctrlKey: true }).defaultPrevented);
  assert.equal(line.sandbox.commands.length, 0);
});

test('直接編集: 余分な空白と改行は整え、差し込みの中は変えない', () => {
  const para = committed('para', '元の文', [text('元の文')], [text('一 \n\n\n\n{{ a \n\n\n | b }}')]);
  assert.equal(para.value, '一\n\n{{ a \n\n\n | b }}');
  const line = committed('line', '元の文', [text('元の文')], [text(' 商品\n{{ a\n | b }} ')]);
  assert.equal(line.value, '商品 {{ a\n | b }}');
  // ブラウザが入れた特殊な空白は戻し、もとから入っていたものは残す
  assert.equal(committed('line', '元の文', [text('元の文')], [text('a b')]).value, 'a b');
  assert.equal(committed('line', 'a b', [text('a b')], [text('a bc')]).value, 'a bc');
});

test('直接編集: 編集中だけブロックのドラッグを止め、変えなければ「やり直す」も残す', () => {
  const f = editingFixture();
  assert.equal(f.target.blk.draggable, false);
  const g = editingFixture('inline', '元の文', [text('元の文')], ['やり直せる変更']);
  assert.equal(g.sandbox.S.fut.length, 0);
  g.fire('Escape');
  assert.deepEqual([...g.sandbox.S.fut], ['やり直せる変更']);
});

// プレビューの押す・離すだけを試す。at はブロックの id（null はブロックの外）
function canvasFixture({ sel = 'b1', editing = null } = {}) {
  const on = { root: new Map(), document: new Map() };
  const listen = (map) => ({ addEventListener: (k, fn) => map.set(k, fn) });
  const block = (id) => ({ dataset: { id } });
  const sandbox = {
    S: { sel, editing }, root: listen(on.root), document: listen(on.document), $: () => ({}),
    finishEdit: () => { sandbox.S.editing = null; },
    startEdit: (t) => { sandbox.S.editing = { t }; }, blockEl: block,
    renderCanvas: () => { sandbox.S.editing = null; }, renderPanel: () => {}, showPanel: () => {}, clearDrop: () => {}, press: null,
  };
  functionsBetween('pressCanvas', 'buildPalette', sandbox);
  sandbox.placeCaret = () => {};
  sandbox.bindCanvas();
  const event = (at, ed) => ({ button: 0, preventDefault: () => {}, target: { closest: (c) => (c === '.blk' ? at && block(at) : ed || null) } });
  return {
    S: sandbox.S,
    sandbox,
    // 実際と同じく、document の mousedown（capture）→ プレビューの mousedown の順に流す
    press: (at, ed) => { on.document.get('mousedown')(event(at, ed)); on.root.get('mousedown')(event(at, ed)); },
    drag: (at) => on.root.get('dragstart')({ ...event(at), dataTransfer: { setData: () => {} } }),
    pressOutside: () => on.document.get('mousedown')(event(null)),
    release: (at, ed) => { on.root.get('click')(event(at, ed)); on.document.get('click')(event(at, ed)); },
    releaseOutside: () => on.document.get('click')(event(null)),
  };
}

test('直接編集: 選んだブロックの文字は、離したときに編集を始める（押しただけでは始めず、ドラッグで動かせる）', () => {
  const f = canvasFixture();
  const ed = { _target: { key: 'text' } };
  f.press('b1', ed);
  assert.equal(f.S.editing, null);
  f.release('b1', ed);
  assert.equal(f.S.editing.t, ed._target);
});

test('直接編集: 文字を選んで枠の外で離しても、編集を続ける', () => {
  for (const release of ['release', 'releaseOutside']) {
    const editing = { t: { el: { contains: () => true } } };
    const f = canvasFixture({ editing });
    f.press('b1');
    f[release](null);
    assert.equal(f.S.editing, editing);
    assert.equal(f.S.sel, 'b1');
  }
});

test('直接編集: 確定で高さが変わり別の場所で離れても、押したブロックを選ぶ', () => {
  for (const [release, at] of [['release', 'b3'], ['release', null], ['releaseOutside', null]]) {
    const f = canvasFixture({ editing: { t: { el: { contains: () => false } } } });
    f.press('b2');
    assert.equal(f.S.editing, null);
    f[release](at);
    assert.equal(f.S.sel, 'b2');
  }
});

test('直接編集: 並べ替えの後など click が来なかった操作を、次のクリックに持ち越さない', () => {
  const f = canvasFixture({ sel: 'b1' });
  f.press('b2');
  f.pressOutside();
  f.releaseOutside();
  assert.equal(f.S.sel, 'b1');
  // 並べ替えの後に、キーボードでボタンを押したとき（押す操作は来ない）
  f.press('b2');
  f.drag('b2');
  f.releaseOutside();
  assert.equal(f.S.sel, 'b1');
});

test('直接編集: 編集中に同じブロックの別の文字を押すと、確定してその文字の編集を続ける', () => {
  const obj = {};
  const f = canvasFixture({ editing: { t: { el: { contains: () => false } } } });
  const fresh = { _target: { obj, key: 'code' } };
  f.sandbox.root.querySelectorAll = () => [{ _target: { obj, key: 'title' } }, fresh];
  f.press('b1', { _target: { obj, key: 'code' } });
  assert.equal(f.S.editing.t, fresh._target);
  f.release('b1');
  assert.equal(f.S.editing.t, fresh._target);
});

test('直接編集: 押した位置にカーソルを入れ、中身を入れ替えたときは末尾に入れる', () => {
  const calls = [];
  const node = {};
  const sel = { collapse: (n, i) => calls.push(['at', n === node, i]), selectAllChildren: () => {}, collapseToEnd: () => calls.push(['end']) };
  const ctx = functionsBetween('placeCaret', 'selectBlock', {
    root: { getSelection: () => sel }, document: { caretPositionFromPoint: () => ({ offsetNode: node, offset: 3 }) },
  });
  const target = { contains: (n) => n === node };
  ctx.placeCaret({ el: target }, { clientX: 1, clientY: 2 });
  ctx.placeCaret({ el: target, swapped: true }, { clientX: 1, clientY: 2 });
  assert.deepEqual(calls, [['at', true, 3], ['end']]);
});

test('直接編集: 履歴を残す前と描き直す前に、直している途中の文字を確定する', () => {
  const order = [];
  const base = { finishEdit: () => order.push('確定'), S: { hist: [], fut: [], sel: null, design: { blocks: [] } } };
  functionsBetween('remember', 'endTyping', { ...base, typingTimer: null, endTyping: () => {}, setTimeout: () => 1, clearTimeout: () => {}, snapshotKey: () => order.push('履歴') }).remember(true);
  const root = { set innerHTML(v) { order.push('描画'); } };
  functionsBetween('renderCanvas', 'editTargets', { ...base, root, CANVAS_CSS: '', sanitize: (v) => v, $: () => ({ style: {} }), markEditable: () => order.push('印') }).renderCanvas();
  assert.deepEqual(order, ['確定', '履歴', '確定', '描画', '印']);
});

test('直接編集: 1 ブロックを描き直した後も、続けて直せる印を付ける', () => {
  const calls = [];
  const el = {};
  const ctx = functionsBetween('redrawBlock', 'renderCanvas', {
    blockEl: () => el, blockById: () => ({}), S: { design: {} }, blockInner: () => '中身', sanitize: (v) => v, markEditable: () => calls.push(el.innerHTML),
  });
  ctx.redrawBlock('b1');
  assert.deepEqual(calls, ['中身']);
});

test('直接編集: 右の欄は、つながった項目の値だけを入れ替える', () => {
  const it = { title: '新しい名前', price: null };
  const input = (target, key, value) => ({ value, _bound: { target, key } });
  const inputs = [input(it, 'title', '古い名前'), input(it, 'price', '100円'), { value: '色' }];
  const ctx = functionsBetween('boundInput', 'renderPanel', { $: () => ({ querySelectorAll: () => inputs }) });
  ctx.syncPanel();
  assert.deepEqual(inputs.map((i) => i.value), ['新しい名前', '', '色']);
});
