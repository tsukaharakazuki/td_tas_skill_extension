// プレビュー直接編集の小さな回帰テスト。DOM アダプタで入力・キー・変換を検査し、実ブラウザ検証は別途行う。
// ブラウザ依存パッケージや TD 接続は不要。
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = fs.readFileSync(new URL('../../assets/block-editor.js', import.meta.url), 'utf8');
function functionsBetween(start, end, sandbox = {}) {
  const first = source.indexOf(`  function ${start}(`);
  const last = source.indexOf(`  function ${end}(`, first);
  assert.ok(first >= 0 && last > first, 'テスト対象の関数が見つかる');
  vm.runInNewContext(source.slice(first, last), sandbox);
  return sandbox;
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

function editingFixture(kind = 'inline') {
  const listeners = new Map();
  const attrs = {};
  const node = {
    ...el('div', [text('元の文')]),
    setAttribute: (k, v) => { attrs[k] = v; },
    addEventListener: (k, fn) => listeners.set(k, fn),
    removeEventListener: (k) => listeners.delete(k),
    focus: () => {}, blur: () => listeners.get('blur')?.(),
  };
  const sandbox = {
    S: { editing: null, hist: [] },
    endTyping: () => {},
    remember: () => sandbox.S.hist.push('before'),
    renderCanvas: () => {}, renderPanel: () => {}, refreshStatus: () => {},
    document: { execCommand: (...args) => sandbox.commands.push(args) },
    commands: [],
  };
  functionsBetween('toMarkup', 'sanitize', sandbox);
  const target = { el: node, obj: { value: '元の文' }, key: 'value', kind };
  sandbox.startEdit(target);
  const fire = (key, extra = {}) => {
    const event = { key, preventDefault() { this.defaultPrevented = true; }, stopPropagation() {}, ...extra };
    listeners.get('keydown')?.(event);
    return event;
  };
  return { sandbox, target, listeners, fire, attrs };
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
