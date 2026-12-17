// ブロック型（design.json が正本）の一連の流れと、設計データから HTML を作る部分のテスト。
// 実行: node --test scripts/test/
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { sha, readWork, readJson } from '../../scripts/lib/draft.mjs';
import { contentSum, lintMail } from '../../scripts/lib/checks.mjs';
import { renderDesign, contentFromDesign, lintDesign, defaultDesign, escText, safeUrl, newBlock, inlineMarkup, BLOCKS } from '../../scripts/lib/blocks.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ME = path.join(here, '..', '..', 'scripts', 'me.mjs');
const FAKE = path.join(here, 'fake-tdx.mjs');
const WS = 'WS_テスト';
const NAME = '冬のセール';
const HTML_TPL = { id: 'id-1', name: '秋のお知らせ', workspace: WS, editorType: 'grapesjs', subject: '秋', preheader: null, html: '<p>配信停止</p>', plaintext: 't', updatedAt: 'x' };

let tmp; let state; let env;
beforeEach(() => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-blocks-'));
  state = path.join(tmp, 'state.json');
  fs.writeFileSync(state, JSON.stringify({ templates: [{ ...HTML_TPL }] }));
  env = { ...process.env, TDX_BIN: FAKE, FAKE_STATE: state, FAKE_SANITIZE: '1' };
});

const me = (args) => execFileSync(process.execPath, [ME, ...args, '--base', tmp], { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const meFail = (args) => { try { me(args); } catch (e) { return e.stderr; } return assert.fail('失敗するはずが成功した'); };
const dir = (name = NAME) => path.join(tmp, 'mail-edit', name);
const remoteOf = (name) => JSON.parse(fs.readFileSync(state, 'utf8')).templates.find((t) => t.name === name);
const editorData = (name = NAME) => JSON.parse(/var DATA = (.*);\n/.exec(fs.readFileSync(path.join(dir(name), 'editor.html'), 'utf8'))[1]);
const runOf = (out) => /push --run "([^"]+)"/.exec(out)[1];

// エディタの保存ファイルと同じ形を作る（design を直して、本文は設計データから作る）
function savePackage(edit, extra = {}) {
  const d = editorData();
  const design = edit(JSON.parse(JSON.stringify(d.design)));
  const subject = extra.subject ?? d.content.subject;
  const c = { subject, preheader: extra.preheader ?? d.content.preheader, ...contentFromDesign(design, subject), ...(extra.content || {}) };
  const file = path.join(tmp, 'uploads', `${d.slug}.mail.json`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, JSON.stringify({ format: 'engage-mail-edit/1', mode: 'mode' in extra ? extra.mode : 'blocks', slug: d.slug, workspace: d.workspace, templateName: d.templateName, baseSha: d.baseSha, contentSum: contentSum(c), design, content: c }));
  return file;
}
const fillUrls = (heading) => (design) => {
  design.blocks.forEach((b) => {
    if (b.type === 'button') b.href = 'https://shop.example/sale';
    if (b.type === 'footer') b.unsubscribeUrl = 'https://shop.example/unsubscribe';
    if (b.type === 'heading') b.text = heading;
  });
  return design;
};

test('ブロック: 雛形のままでは URL が空で push できない', () => {
  assert.match(me(['new', '--workspace', WS, '--name', NAME]), /ブロック型/);
  const html = fs.readFileSync(path.join(dir(), 'editor.html'), 'utf8');
  assert.ok(!html.includes('/*__BLOCKS__*/') && !html.includes('/*__APP__*/') && html.includes('function renderDesign'));
  assert.ok(editorData().design.blocks.length > 0);
  const out = me(['plan', '--draft', NAME]);
  assert.match(out, /リンク先が入っていません/);
  assert.match(out, /配信停止の URL が入っていません/);
});

test('ブロック: 取り込み → push → 整えられても「未編集」→ 開き直すとブロック型 → 切り戻しで設計データも戻る', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  me(['import', '--file', savePackage(fillUrls('第 1 版'))]);
  let run = runOf(me(['plan', '--draft', NAME]));
  assert.match(me(['push', '--run', run, '--yes']), /pushed-modified/);
  assert.ok(!remoteOf(NAME).html.startsWith('<!DOCTYPE'));
  assert.ok(readWork(path.join(dir(), 'work')).content.html.startsWith('<!DOCTYPE'), 'work/ は設計データから作ったまま');
  assert.match(me(['list']), /未編集/);
  assert.match(me(['plan', '--draft', NAME]), /変更なし|no-change/);

  assert.match(me(['open', '--workspace', WS, '--name', NAME, '--force']), /ブロック型/);
  assert.equal(editorData().design.blocks.find((b) => b.type === 'heading').text, '第 1 版');
  me(['import', '--file', savePackage(fillUrls('第 2 版'))]);
  run = runOf(me(['plan', '--draft', NAME]));
  me(['push', '--run', run, '--yes']);
  assert.match(remoteOf(NAME).html, /第 2 版/);

  me(['rollback', '--run', run, '--yes']);
  assert.match(remoteOf(NAME).html, /第 1 版/);
  const draft = readJson(path.join(dir(), 'draft.json'));
  assert.equal(draft.mode, 'blocks');
  assert.equal(readJson(path.join(dir(), 'design.json')).blocks.find((b) => b.type === 'heading').text, '第 1 版');
  assert.match(me(['list']), /未編集/);
});

test('ブロック: 設計データと合わない保存ファイル・HTML 型の保存ファイルは取り込まない', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  assert.match(meFail(['import', '--file', savePackage(fillUrls('x'), { content: { html: '<p>手で直した</p>' } })]), /一致しません/);
  assert.match(meFail(['import', '--file', savePackage(fillUrls('x'), { mode: null })]), /ブロック型です/);
});

test('ブロック: AI が design.json を直したら editor で作り直す・work/ の直接編集は止める・HTML 型へ切り替え', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  const designFile = path.join(dir(), 'design.json');
  const design = fillUrls('AI が直した見出し')(readJson(designFile));
  fs.writeFileSync(designFile, JSON.stringify(design));
  assert.match(me(['plan', '--draft', NAME]), /一致しません/);
  assert.match(meFail(['import', '--file', savePackage(fillUrls('x'))]), /design\.json が直されています/);
  assert.match(me(['editor', '--draft', NAME]), /作り直しました/);
  assert.match(readWork(path.join(dir(), 'work')).content.html, /AI が直した見出し/);
  assert.match(me(['plan', '--draft', NAME]), /push できます/);

  const htmlFile = path.join(dir(), 'work', 'template.html');
  fs.writeFileSync(htmlFile, fs.readFileSync(htmlFile, 'utf8').replace('AI が直した見出し', '直接直した'));
  assert.match(meFail(['editor', '--draft', NAME]), /直接直されています/);
  me(['mode', '--draft', NAME, '--to', 'html']);
  assert.ok(!fs.existsSync(designFile));
  assert.equal(editorData().design, undefined);
  assert.match(readWork(path.join(dir(), 'work')).content.html, /直接直した/);
  assert.match(meFail(['mode', '--draft', NAME, '--to', 'blocks']), /--force/);
});

test('ブロック: HTML のテンプレートを open すると HTML 型', () => {
  assert.match(me(['open', '--workspace', WS, '--name', '秋のお知らせ']), /HTML 型/);
  assert.equal(editorData('秋のお知らせ').design, undefined);
});

test('描画: 差し込みは残し、文字は逃がし、危ない URL は使わない', () => {
  assert.equal(escText('<b>{{ profile.name | default: "<様>" }}</b> & {% if a %}x{% endif %}'), '&lt;b&gt;{{ profile.name | default: "<様>" }}&lt;/b&gt; &amp; {% if a %}x{% endif %}');
  assert.equal(safeUrl('javascript:alert(1)'), '');
  assert.equal(safeUrl('{{ url }}'), '{{ url }}');
  const d = defaultDesign();
  d.blocks.push({ ...newBlock('text', 'z1'), text: '<script>x</script> **太字** [リンク](javascript:alert(1))' });
  const html = renderDesign(d, '件名');
  assert.ok(!/<script>/.test(html) && /<strong[^>]*>太字<\/strong>/.test(html) && !/javascript:/.test(html));
  // <head> の <style> はスマホ用の指定として意図して入れる。本文（body）には <style>・コメント・data-* を入れない
  assert.ok(!/<style|<!--|data-/.test(html.slice(html.indexOf('</head>'))), '本文に Engage が消すものを使わない');
  assert.deepEqual(lintDesign({ version: 1, blocks: [{ id: 'a', type: 'nope' }, { id: 'a', type: 'text' }] }).map((c) => c.code), ['block-type', 'block-id']);
  const filled = fillUrls('見出し')(defaultDesign());
  assert.deepEqual(lintDesign(filled), []);
  assert.deepEqual(lintMail({ subject: 's', preheader: 'p', ...contentFromDesign(filled, 's') }).filter((c) => c.level === 'error'), []);
  assert.notEqual(sha({ html: renderDesign(filled, 'a') }), sha({ html: renderDesign(filled, 'b') }));
});

test('Round B1: plan の後に design.json だけ直して push しても、その編集は消えない', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  me(['import', '--file', savePackage(fillUrls('承認した見出し'))]);
  const run = runOf(me(['plan', '--draft', NAME]));
  const designFile = path.join(dir(), 'design.json');
  fs.writeFileSync(designFile, JSON.stringify(fillUrls('後から直した見出し')(readJson(designFile))));
  assert.match(me(['push', '--run', run, '--yes']), /下書きはその内容のまま/);
  assert.match(remoteOf(NAME).html, /承認した見出し/);
  assert.match(fs.readFileSync(designFile, 'utf8'), /後から直した見出し/);
  me(['editor', '--draft', NAME]);
  assert.match(me(['plan', '--draft', NAME]), /push できます/);
});

test('Round B1: design.json を直した後の HTML 型への切り替えは、その編集を反映する・両方直していたら止める', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  const designFile = path.join(dir(), 'design.json');
  fs.writeFileSync(designFile, JSON.stringify(fillUrls('切り替え前に直した')(readJson(designFile))));
  me(['mode', '--draft', NAME, '--to', 'html']);
  assert.match(readWork(path.join(dir(), 'work')).content.html, /切り替え前に直した/);

  me(['new', '--workspace', WS, '--name', '別の下書き']);
  const d2 = dir('別の下書き');
  fs.writeFileSync(path.join(d2, 'design.json'), JSON.stringify(fillUrls('A')(readJson(path.join(d2, 'design.json')))));
  fs.appendFileSync(path.join(d2, 'work', 'template.html'), '<p>B</p>');
  assert.match(meFail(['mode', '--draft', '別の下書き', '--to', 'html']), /両方が直されています/);
});

test('Round B1: 差し込みの中は記法・改行・引用符を変えない・差し込みで隠した javascript: は使わない・商品は 9 個まで', () => {
  const md = inlineMarkup('{{ name | default: "**guest**" }} **太字** [見る]({{ url }})\n{{ a |\n b }}', '#00f');
  assert.match(md, /{{ name \| default: "\*\*guest\*\*" }}/);
  assert.match(md, /<strong>太字<\/strong>/);
  assert.match(md, /<a href="{{ url }}"/);
  assert.match(md, /{{ a \|\n b }}/);
  const d = defaultDesign();
  d.blocks.push({ ...newBlock('button', 'z1'), href: `{{ url | default: "https://x.example/?q=it's" }}` });
  assert.ok(lintDesign(d).some((c) => c.code === 'liquid-quotes'));
  const one = { ...newBlock('button', 'z2'), href: '{{ url | default: "https://x.example/" }}' };
  assert.match(renderDesign({ ...d, blocks: [one] }, 's'), /href='{{ url \| default: "https:\/\/x.example\/" }}'/);
  assert.equal(safeUrl('{% assign x = 1 %}javascript:alert(1)'), '');
  assert.equal(safeUrl('{{ base }}/sale?id={{ id }}'), '{{ base }}/sale?id={{ id }}');
  assert.equal(safeUrl('{% if a %}https://a.example{% else %}https://b.example{% endif %}'), '{% if a %}https://a.example{% else %}https://b.example{% endif %}');
  const p = { ...newBlock('products', 'z3') };
  p.items = Array.from({ length: 10 }, () => ({ ...p.items[0], href: 'https://x.example/' }));
  assert.ok(lintDesign({ ...d, blocks: [p] }).some((c) => c.code === 'items-max'));
});

test('商品: 列数は 1〜6 列で描画し、範囲外・未設定は従来どおり 2 列', () => {
  const items = Array.from({ length: 7 }, (_, i) => ({ image: '', title: `商品${i + 1}`, price: '', href: '', label: '' }));
  // 行の先頭は必ず商品なので、<tr><td width=…> の数が行数になる。商品の列には valign=top がある（余白の列にはない）
  const shape = (columns) => {
    const html = renderDesign({ ...defaultDesign(), blocks: [{ id: 'p', type: 'products', columns, items }] }, 's');
    const widths = [...html.matchAll(/<td width="(\d+)%" valign="top"/g)].map((m) => m[1]);
    return { rows: (html.match(/<tr><td width="/g) || []).length, widths: [...new Set(widths)], products: widths.length };
  };
  for (const cols of ['1', '2', '3', '4', '5', '6']) {
    const n = Number(cols);
    assert.deepEqual(shape(cols), { rows: Math.ceil(7 / n), widths: [String(Math.floor(100 / n))], products: 7 }, `${cols} 列`);
  }
  for (const bad of ['0', '7', '', 'abc', undefined]) {
    assert.deepEqual(shape(bad), { rows: 4, widths: ['50'], products: 7 }, `範囲外「${bad}」は 2 列`);
  }
  // 入力欄の選択肢は 1〜6
  const field = BLOCKS.products.fields.find((f) => f[0] === 'columns');
  assert.deepEqual(field[3].map((o) => o[0]), ['1', '2', '3', '4', '5', '6']);
  assert.equal(BLOCKS.products.defaults.columns, '2');
});

test('Round B1: ブロックの形をしていない要素・未知の種類はチェックで止める', () => {
  assert.deepEqual(lintDesign({ version: 1, blocks: [null] }).map((c) => c.code), ['design-format']);
  assert.ok(lintDesign({ version: 1, blocks: [{ id: 'x', type: 'nope' }] }).some((c) => c.code === 'block-type'));
});

test('Round B2: plan 後の設計データの変更は本文が同じでも残す・壊れた design.json でも push の記録は残り切り戻せる', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  me(['import', '--file', savePackage(fillUrls('v1'))]);
  let run = runOf(me(['plan', '--draft', NAME]));
  const designFile = path.join(dir(), 'design.json');
  const d = readJson(designFile);
  d.settings.plaintext = readWork(path.join(dir(), 'work')).content.plaintext; // 自動と同じ文字列で手動に切り替え
  fs.writeFileSync(designFile, JSON.stringify(d));
  assert.match(me(['push', '--run', run, '--yes']), /下書きはその内容のまま/);
  assert.equal(typeof readJson(designFile).settings.plaintext, 'string');

  me(['import', '--file', savePackage(fillUrls('v2')), '--force']);
  run = runOf(me(['plan', '--draft', NAME]));
  fs.writeFileSync(designFile, '{ broken');
  const out = me(['push', '--run', run, '--yes']);
  assert.match(out, /pushed/);
  assert.ok(readJson(path.join(run, 'result.json')).saved, 'Engage の状態を記録している');
  fs.writeFileSync(designFile, JSON.stringify(d));
  me(['rollback', '--run', run, '--yes']);
  assert.match(remoteOf(NAME).html, /v1/);
});

test('Round B2: 属性内の複数の差し込みの引用符・リンク先の差し込みの改行・商品の形', () => {
  const d = defaultDesign();
  d.blocks.push({ ...newBlock('button', 'z1'), href: `{{ base | default: "https://x.example" }}/{{ id | default: 'sale' }}` });
  assert.ok(lintDesign(d).some((c) => c.code === 'liquid-quotes'));
  const md = inlineMarkup('[見る]({{ url |\n default: "https://x.example" }})', '#00f');
  assert.match(md, /href='{{ url \|\n default: "https:\/\/x.example" }}'/);
  assert.ok(!md.includes('<br>'));
  assert.ok(lintDesign({ version: 1, blocks: [{ id: 'p', type: 'products', items: {} }] }).some((c) => c.code === 'design-format'));
  assert.ok(lintDesign({ version: 1, blocks: [{ id: 'p', type: 'products', items: [null] }] }).some((c) => c.code === 'design-format'));
});

test('Round B3: Object の組み込みの名前の種類は使えない', () => {
  assert.ok(lintDesign({ version: 1, blocks: [{ id: 'c', type: 'constructor' }] }).some((c) => c.code === 'block-type'));
  assert.ok(!renderDesign({ version: 1, blocks: [{ id: 'c', type: 'toString' }] }, 's').includes('[object'));
});

test('実機 12/4: 同じエディタ画面で直して保存し直した保存ファイルは続けて取り込める・その間に下書きが変わったら止める', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  const first = savePackage((d) => d); // URL 未入力のまま（plan で止まる）
  const keep = fs.readFileSync(first, 'utf8');
  me(['import', '--file', first]);
  assert.match(me(['plan', '--draft', NAME]), /push できません/);
  // 同じ画面（同じ baseSha）で URL を入れて保存し直す
  const pkg = JSON.parse(keep);
  const design = fillUrls('直した')(pkg.design);
  const c = { ...pkg.content, ...contentFromDesign(design, pkg.content.subject) };
  fs.writeFileSync(first, JSON.stringify({ ...pkg, design, content: c, contentSum: contentSum(c) }));
  me(['import', '--file', first]);
  assert.match(me(['plan', '--draft', NAME]), /push できます/);
  // その後に AI が design.json を直して反映したら、古い画面の保存ファイルは止める
  const designFile = path.join(dir(), 'design.json');
  fs.writeFileSync(designFile, JSON.stringify(fillUrls('AI が直した')(readJson(designFile))));
  me(['editor', '--draft', NAME]);
  assert.match(meFail(['import', '--file', first]), /自分の判断で --force を付けず/);
});
