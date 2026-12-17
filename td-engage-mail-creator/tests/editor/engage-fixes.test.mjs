// エディタ ID・保存履歴・既知の旧版からの移行と競合保護。TD 接続なし（CLI は fake tdx のみ）。
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { editorIdOf, newEditorId, createWork, readWork, writeWork, sha, ROOT } from '../../scripts/lib/draft.mjs';
import { RENDERER, MOBILE_CSS, defaultDesign, renderDesign } from '../../scripts/lib/blocks.mjs';
import { contentFromDesign as legacyContentFromDesign } from '../../scripts/lib/blocks-v1.mjs';
import { bodySha, renderedContent, renderInto, rendererOutdated, upgradeRender, legacyRenderMatches, syncProblem } from '../../scripts/lib/design.mjs';
import { buildEditor } from '../../scripts/lib/editor.mjs';
import { findDraftById, importPackage, listDrafts, rebuildEditor } from '../../scripts/lib/drafts.mjs';
import { contentSum } from '../../scripts/lib/checks.mjs';

const roots = [];
const tmp = () => { const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'engage-fixes-')); roots.push(dir); return dir; };
afterEach(() => { roots.splice(0).forEach((dir) => fs.rmSync(dir, { recursive: true, force: true })); });
const writeJson = (p, v) => fs.writeFileSync(p, `${JSON.stringify(v, null, 2)}\n`);
const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));
const ALLOWED = /^E-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{6}$/;
const ME = fileURLToPath(new URL('../../scripts/me.mjs', import.meta.url));
const FAKE = fileURLToPath(new URL('./fake-tdx.mjs', import.meta.url));
const cli = (base, args) => execFileSync(process.execPath, [ME, ...args, '--base', base], {
  env: { ...process.env, TDX_BIN: FAKE, FAKE_STATE: path.join(base, 'state.json') }, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'],
});
// 失敗時は work・設計・メタデータ・エディタ・history/runs の全ファイルとディレクトリを比べる。
const tree = (dir) => fs.readdirSync(dir, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name)).map((e) =>
  [e.name, e.isDirectory() ? tree(path.join(dir, e.name)) : fs.readFileSync(path.join(dir, e.name)).toString('base64')]);
const rejectsWithoutWrites = (dir, action, error) => {
  const before = tree(dir);
  assert.throws(action, error);
  assert.deepEqual(tree(dir), before, '拒否した取り込みは下書きのどこにも書かない');
};
const fixtureDesign = () => {
  const d = defaultDesign();
  d.blocks.find((b) => b.type === 'button').href = 'https://shop.example.test/item';
  d.blocks.find((b) => b.type === 'footer').unsubscribeUrl = 'https://shop.example.test/unsubscribe';
  d.blocks.push({ id: 'image-1', type: 'image', src: 'https://images.example.test/one.png', alt: '画像の説明', href: '', width: 80, align: 'left', bleed: false });
  return d;
};
const blockDraft = ({ legacy = false, design = fixtureDesign() } = {}) => {
  const base = tmp();
  const dir = path.join(base, ROOT, 'draft');
  const header = { subject: '件名', preheader: '導入文' };
  createWork(path.join(dir, 'work'), { workspace: 'WS', name: 'draft', ...header, html: '', plaintext: '' });
  let content = renderInto(dir, design, header);
  const designSha = readJson(path.join(dir, 'rendered.json')).designSha;
  if (legacy) {
    content = { ...header, ...legacyContentFromDesign(design, header.subject) };
    writeWork(path.join(dir, 'work'), content);
    writeJson(path.join(dir, 'rendered.json'), { bodySha: bodySha(content), at: '2026-12-01T00:00:00Z' });
  }
  writeJson(path.join(dir, 'draft.json'), { slug: 'draft', workspace: 'WS', templateName: 'draft', mode: 'blocks', remote: null, editorId: 'E-ABCDEF' });
  buildEditor(dir);
  return { base, dir, design, content, designSha, legacy };
};
const packageFile = (f, extra = {}) => {
  const pkg = {
    format: 'engage-mail-edit/1', mode: 'blocks', renderer: f.legacy ? undefined : RENDERER,
    slug: path.basename(f.dir), workspace: 'WS', templateName: path.basename(f.dir), editorId: editorIdOf(f.dir),
    baseSha: sha(f.content), design: f.design, content: f.content, ...extra,
  };
  pkg.contentSum = contentSum(pkg.content);
  const file = path.join(f.base, 'package.json');
  writeJson(file, pkg);
  return file;
};
const htmlEdits = [
  ['背景色', (h) => h.replace('background-color:#f4f5f7;', 'background-color:#ff0000;')],
  ['配置', (h) => h.replace('text-align:left;', 'text-align:right;')],
  ['リンク', (h) => h.replace('https://shop.example.test/item', 'https://other.example.test/item')],
  ['画像 URL', (h) => h.replace('https://images.example.test/one.png', 'https://images.example.test/two.png')],
  ['画像の代替文', (h) => h.replace('alt="画像の説明"', 'alt="別の説明"')],
  ['画像の幅', (h) => h.replace(/(<img[^>]* width=")\d+/, (_, prefix) => `${prefix}100`)],
  ['head', (h) => h.replace('</head>', '<meta name="changed" content="yes"></head>')],
];
const designEdits = [
  ['背景色', (d) => { d.settings.bg = '#ff0000'; }],
  ['配置', (d) => { d.blocks.find((b) => b.type === 'heading').align = 'right'; }],
  ['画像 URL', (d) => { d.blocks.find((b) => b.type === 'image').src = 'https://images.example.test/two.png'; }],
  ['画像の代替文', (d) => { d.blocks.find((b) => b.type === 'image').alt = '別の説明'; }],
];

test('エディタ ID: E- と見間違えない 6 文字・毎回変わる', () => {
  const ids = new Set();
  for (let i = 0; i < 200; i += 1) {
    const id = newEditorId();
    assert.match(id, ALLOWED);
    ids.add(id);
  }
  assert.ok(ids.size > 190);
});

test('エディタ ID: 古い下書きには buildEditor で付き、2 回目以降は変わらない', () => {
  const dir = path.join(tmp(), 'draft');
  createWork(path.join(dir, 'work'), { workspace: 'WS', name: '旧い下書き', subject: '件名', html: '<p>本文</p>', plaintext: 'TXT' });
  writeJson(path.join(dir, 'draft.json'), { slug: 'old', workspace: 'WS', templateName: '旧い下書き', mode: 'html', remote: null });
  const first = buildEditor(dir).editorId;
  assert.match(first, ALLOWED);
  assert.equal(readJson(path.join(dir, 'draft.json')).editorId, first);
  assert.equal(buildEditor(dir).editorId, first);
  assert.equal(editorIdOf(dir), first);
});

test('findDraftById: 担当者/案件/mail-edit/下書き の中から ID で探し、形と件数を確かめる', () => {
  const root = tmp();
  const make = (owner, slug, id) => {
    const dir = path.join(root, owner, 'case', ROOT, slug);
    createWork(path.join(dir, 'work'), { workspace: 'WS', name: slug, subject: '件名', html: '<p>x</p>', plaintext: 'x' });
    writeJson(path.join(dir, 'draft.json'), { slug, workspace: 'WS', templateName: slug, mode: 'html', remote: null, editorId: id, saves: [{ at: '2026-12-16T00:00:00Z' }] });
  };
  make('担当A', 'draft-a', 'E-7K3Q9P');
  make('担当B', 'draft-b', 'E-7K3Q9P');
  make('担当C', 'draft-c', 'E-ABCDEF');
  assert.equal(findDraftById(root, 'E-ABCDEF').length, 1);
  assert.equal(findDraftById(root, 'e-abcdef').length, 1, '小文字も同じ ID として探す');
  assert.equal(findDraftById(root, 'EABCDEF').length, 1);
  assert.equal(findDraftById(root, 'E-7K3Q9P').length, 2, '同じ ID が複数ならすべて返す');
  assert.equal(findDraftById(root, 'E-ZZZZZZ').length, 0);
  assert.throws(() => findDraftById(root, 'E-7K3Q9'), /エディタ ID の形が違います/);
  assert.throws(() => findDraftById(root, 'E-7K3Q9O'), /エディタ ID の形が違います/);
});

test('findDraftById: 深さ 6 段を超えるフォルダと node_modules は見ない', () => {
  const root = tmp();
  for (const dir of [path.join(root, 'a', 'b', 'c', 'd', 'e', 'f', 'g', ROOT, 'too-deep'), path.join(root, 'node_modules', 'case', ROOT, 'nm')]) {
    createWork(path.join(dir, 'work'), { workspace: 'WS', name: 'deep', subject: '件名', html: '<p>x</p>', plaintext: 'x' });
    writeJson(path.join(dir, 'draft.json'), { slug: path.basename(dir), workspace: 'WS', templateName: 'deep', mode: 'html', remote: null, editorId: 'E-HDDNQR' });
  }
  assert.equal(findDraftById(root, 'E-HDDNQR').length, 0);
});

test('描画: スマホ用 CSS・iOS 対策は head のみ、背景色は bgcolor とインライン指定', () => {
  assert.equal(RENDERER, 2);
  const design = defaultDesign();
  design.blocks.push({ id: 'h1', type: 'heading', text: '帯', level: '2', align: 'left', color: '', bg: '#9b9b9b' });
  design.blocks.push({ id: 't1', type: 'text', text: '本文', align: 'left', color: '', bg: '#e0e344' });
  const html = renderDesign(design, '件名');
  const head = html.slice(0, html.indexOf('</head>'));
  assert.match(head, /name="format-detection"/);
  assert.match(head, /@media only screen and \(max-width:620px\)/);
  assert.ok(head.includes(MOBILE_CSS));
  assert.match(html, /<body style="[^"]*-webkit-text-size-adjust:none/);
  assert.doesNotMatch(html.slice(html.indexOf('</head>')), /<style|<!--|data-/);
  assert.match(html, /<td class="m-pad" bgcolor="#9b9b9b" style="padding:16px 32px;background-color:#9b9b9b;">/);
  assert.match(html, /bgcolor="#e0e344"/);
  assert.match(html, /background-color:#e0e344;/);
});

test('legacyRenderMatches: 版なし/1 の実際の旧版出力だけ一致し、現行・未知の版は移行しない', () => {
  const f = blockDraft({ legacy: true });
  assert.notEqual(f.content.html, renderedContent(f.design, f.content).html, '旧版と現行版の HTML は実際に異なる');
  assert.equal(legacyRenderMatches(f.design, f.content), true);
  assert.equal(legacyRenderMatches(f.design, f.content, 1), true);
  for (const version of [RENDERER, RENDERER + 1, 0, null, '1']) assert.equal(legacyRenderMatches(f.design, f.content, version), false);
  for (const [name, edit] of htmlEdits) {
    const content = { ...f.content, html: edit(f.content.html) };
    assert.notEqual(content.html, f.content.html, `${name} の検査が実際に本文を変える`);
    assert.equal(legacyRenderMatches(f.design, content), false, name);
  }
  assert.equal(legacyRenderMatches(f.design, { ...f.content, plaintext: '別の TXT' }), false);
  assert.equal(legacyRenderMatches(f.design, { ...f.content, subject: '別の件名' }), false);
});

test('rendererOutdated / upgradeRender: 実際の旧版を完全一致で認識し、移行前の work を履歴に残す', () => {
  const f = blockDraft({ legacy: true });
  assert.equal(rendererOutdated(f.dir), true);
  assert.equal(upgradeRender(f.dir), true);
  assert.deepEqual(readWork(path.join(f.dir, 'work')).content, renderedContent(f.design, f.content));
  const rec = readJson(path.join(f.dir, 'rendered.json'));
  assert.equal(rec.renderer, RENDERER);
  assert.equal(rec.designSha, f.designSha);
  const backup = fs.readdirSync(path.join(f.dir, 'history')).find((n) => n.endsWith('before-renderer-upgrade'));
  assert.ok(backup);
  assert.deepEqual(readWork(path.join(f.dir, 'history', backup)).content, f.content);
  const before = tree(f.dir);
  assert.equal(rendererOutdated(f.dir), false);
  assert.equal(upgradeRender(f.dir), false);
  assert.deepEqual(tree(f.dir), before, '移行済みなら二度書かない');
});

test('CLI plan: 旧版を退避して現行版を staged に固定し、remote は変更しない', () => {
  const f = blockDraft({ legacy: true });
  writeJson(path.join(f.base, 'state.json'), { templates: [] });
  const remote = fs.readFileSync(path.join(f.base, 'state.json'), 'utf8');
  cli(f.base, ['plan', '--draft', 'draft']);
  const run = path.join(f.dir, 'runs', fs.readdirSync(path.join(f.dir, 'runs'))[0]);
  const plan = readJson(path.join(run, 'plan.json'));
  assert.equal(plan.decision, 'ready');
  assert.equal(plan.rendererUpgraded, true);
  assert.deepEqual(readWork(path.join(run, 'staged')).content, renderedContent(f.design, f.content));
  const backup = fs.readdirSync(path.join(f.dir, 'history')).find((n) => n.endsWith('before-renderer-upgrade'));
  assert.deepEqual(readWork(path.join(f.dir, 'history', backup)).content, f.content);
  assert.equal(fs.readFileSync(path.join(f.base, 'state.json'), 'utf8'), remote);
});

test('rendererOutdated: designSha のある旧版は設計の指紋が一致する場合だけ移行する', () => {
  const f = blockDraft({ legacy: true });
  const record = { ...readJson(path.join(f.dir, 'rendered.json')), renderer: 1, designSha: f.designSha };
  writeJson(path.join(f.dir, 'rendered.json'), record);
  assert.equal(rendererOutdated(f.dir), true);
  for (const [name, edit] of designEdits) {
    const design = structuredClone(f.design);
    edit(design);
    writeJson(path.join(f.dir, 'design.json'), design);
    assert.equal(rendererOutdated(f.dir), false, name);
  }
  writeJson(path.join(f.dir, 'design.json'), f.design);
  writeJson(path.join(f.dir, 'rendered.json'), { ...record, designSha: null });
  assert.equal(rendererOutdated(f.dir), false, '不正な指紋を版なしと取り違えない');
});

test('rendererOutdated: 現行版・未知の版は、設計の指紋があっても旧版移行に該当しない', () => {
  const f = blockDraft({ legacy: true });
  const record = readJson(path.join(f.dir, 'rendered.json'));
  for (const renderer of [RENDERER, RENDERER + 1, 99, 0, null, '1']) {
    for (const fingerprint of [{}, { designSha: f.designSha }]) {
      writeJson(path.join(f.dir, 'rendered.json'), { ...record, ...fingerprint, renderer });
      const before = tree(f.dir);
      assert.equal(rendererOutdated(f.dir), false);
      assert.equal(upgradeRender(f.dir), false);
      assert.deepEqual(tree(f.dir), before);
    }
  }
});

for (const [name, edit] of designEdits) {
  test(`旧版の設計のみ変更（${name}）: 移行と誤認せず、古い画面からの取り込みを無書き込みで拒否`, () => {
    const f = blockDraft({ legacy: true });
    const file = packageFile(f);
    const design = structuredClone(f.design);
    edit(design);
    writeJson(path.join(f.dir, 'design.json'), design);
    assert.equal(rendererOutdated(f.dir), false);
    assert.ok(syncProblem(f.dir));
    rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file }), /design\.json が直されています/);
  });
}

test('旧版の設計に 3 列を超える商品の列数がある場合は、旧版の出力と一致しても移行の根拠にしない', () => {
  const f = blockDraft({ legacy: true, design: fixtureDesign() });
  const edited = structuredClone(f.design);
  edited.blocks.push({ id: 'products-1', type: 'products', columns: '4', items: [{ title: '商品', price: '100', href: 'https://shop.example.test/item', label: '見る' }] });
  // v1 は 4 列を 2 列として描くので、旧版の出力と一致する本文を渡す。ガードが無ければ一致して移行されてしまう
  const legacyOutput = { ...legacyContentFromDesign(edited, f.content.subject), subject: f.content.subject };
  assert.equal(legacyContentFromDesign(edited, f.content.subject).html, legacyOutput.html, '旧版の出力とは一致する（ガードが無ければ移行されてしまう）');
  assert.equal(legacyRenderMatches(edited, legacyOutput, undefined), false);
  // 2 列・3 列は旧版でも描けていたので、従来どおり移行の対象になりうる
  for (const columns of ['2', '3']) {
    const ok = structuredClone(f.design);
    ok.blocks.push({ id: 'products-1', type: 'products', columns, items: [{ title: '商品', price: '100', href: 'https://shop.example.test/item', label: '見る' }] });
    assert.equal(legacyRenderMatches(ok, { ...legacyContentFromDesign(ok, f.content.subject), subject: f.content.subject }, undefined), true);
  }
});

for (const [type, field] of [['heading', 'bg'], ['text', 'bg'], ['products', 'bg'], ['products', 'color']]) {
  const makeDesign = () => {
    const d = fixtureDesign();
    if (type === 'products') d.blocks.push({ id: 'products-1', type: 'products', columns: '2', items: [{ title: '商品', price: '100', href: 'https://shop.example.test/item', label: '見る' }] });
    return d;
  };
  const addAppearance = (d) => { d.blocks.find((b) => b.type === type)[field] = '#ff0000'; };

  test(`旧版の設計に ${type}.${field} を追加: 完全一致を根拠に移行せず、古い取り込みを拒否して editor で反映する`, () => {
    const f = blockDraft({ legacy: true, design: makeDesign() });
    const file = packageFile(f);
    const edited = structuredClone(f.design);
    addAppearance(edited);
    assert.equal(legacyContentFromDesign(edited, f.content.subject).html, f.content.html, 'v1 はこの項目を無視していた');
    assert.notEqual(renderedContent(edited, f.content).html, renderedContent(f.design, f.content).html, '現行版では実際の見た目の変更');
    writeJson(path.join(f.dir, 'design.json'), edited);
    assert.equal(rendererOutdated(f.dir), false);
    const before = tree(f.dir);
    assert.equal(upgradeRender(f.dir), false);
    assert.deepEqual(tree(f.dir), before);
    rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file }), /design\.json が直されています/);
    assert.equal(rebuildEditor(f.base, { slug: 'draft' }).rerendered, true);
    assert.deepEqual(readJson(path.join(f.dir, 'design.json')), edited, '明示的な作り直しでは設計の変更を残す');
    assert.deepEqual(readWork(path.join(f.dir, 'work')).content, renderedContent(edited, f.content));
  });

  test(`旧版の保存ファイルに ${type}.${field}: v1 と完全一致していても再描画で取り込まない`, () => {
    const f = blockDraft({ design: makeDesign() });
    const edited = structuredClone(f.design);
    addAppearance(edited);
    const content = { ...f.content, ...legacyContentFromDesign(edited, f.content.subject) };
    for (const renderer of [undefined, 1]) {
      const file = packageFile(f, { renderer, design: edited, content });
      for (const force of [false, true]) {
        rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file, force }), /本文が、設計データから作ったものと一致しません/);
      }
    }
    const current = renderedContent(edited, f.content);
    const result = importPackage(f.base, { file: packageFile(f, { renderer: RENDERER, design: edited, content: current }) });
    assert.equal(result.rerendered, false, '現行版の正しい出力なら、この項目も通常どおり取り込める');
    assert.deepEqual(readWork(path.join(f.dir, 'work')).content, current);
  });

  test(`旧版の ${type}.${field}: designSha があれば一致を必須にして移行できる`, () => {
    const design = makeDesign();
    addAppearance(design);
    const f = blockDraft({ legacy: true, design });
    const record = { ...readJson(path.join(f.dir, 'rendered.json')), renderer: 1, designSha: f.designSha };
    writeJson(path.join(f.dir, 'rendered.json'), record);
    assert.equal(rendererOutdated(f.dir), true);
    const edited = structuredClone(design);
    edited.blocks.find((b) => b.type === type)[field] = '#00ff00';
    writeJson(path.join(f.dir, 'design.json'), edited);
    assert.equal(rendererOutdated(f.dir), false, '指紋のある記録でも変更後は移行しない');
    writeJson(path.join(f.dir, 'design.json'), design);
    assert.equal(upgradeRender(f.dir), true);
    assert.deepEqual(readWork(path.join(f.dir, 'work')).content, renderedContent(design, f.content));
  });
}

test('work の直接編集: 色だけの変更も移行せず、取り込みを無書き込みで拒否する', () => {
  for (const legacy of [false, true]) {
    const f = blockDraft({ legacy });
    const file = packageFile(f);
    const content = { ...f.content, html: htmlEdits[0][1](f.content.html) };
    writeWork(path.join(f.dir, 'work'), content);
    assert.equal(rendererOutdated(f.dir), false);
    rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file }), /下書きが別の方法で変わっています/);
  }
});

for (const renderer of [undefined, 1]) {
  test(`import: 実際の旧版（${renderer ?? '版なし'}）を移行し、件名・TXT・履歴と同じ画面からの続けて保存を保つ`, () => {
    const design = fixtureDesign();
    design.settings.plaintext = '手で書いた TXT {{ customer_name }}';
    const f = blockDraft({ legacy: true, design });
    const incoming = structuredClone(design);
    incoming.blocks.find((b) => b.type === 'heading').text = '画面で変えた見出し';
    const content = { subject: '画面で変えた件名', preheader: '画面で変えた導入文', ...legacyContentFromDesign(incoming, '画面で変えた件名') };
    const result = importPackage(f.base, { file: packageFile(f, { renderer, design: incoming, content, intent: 'save' }) });
    const after = readWork(path.join(f.dir, 'work')).content;
    assert.deepEqual(after, renderedContent(incoming, content));
    assert.equal(result.rerendered, true);
    assert.equal(result.intent, 'save');
    assert.deepEqual(readWork(result.backup).content, f.content);
    assert.deepEqual(readJson(path.join(result.backup, 'design.json')), design);
    assert.equal(readJson(path.join(f.dir, 'rendered.json')).renderer, RENDERER);
    assert.equal(readJson(path.join(f.dir, 'draft.json')).lastImport.resultSha, sha(after));
    assert.equal(fs.existsSync(path.join(f.dir, 'runs')), false);
    const again = importPackage(f.base, { file: packageFile(f, { renderer, design: incoming, content, intent: 'push' }) });
    assert.equal(again.saves, 2, '同じ旧い画面から続けて保存できる');
    assert.deepEqual(readJson(path.join(f.dir, 'draft.json')).saves.map((s) => s.intent), ['save', 'push']);
  });
}

test('import: 現行版の印がある保存ファイルは旧版と完全一致していても移行しない', () => {
  const f = blockDraft();
  const content = { ...f.content, ...legacyContentFromDesign(f.design, f.content.subject) };
  for (const force of [false, true]) {
    const file = packageFile(f, { content });
    rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file, force }), /本文が、設計データから作ったものと一致しません/);
  }
});

test('import: 未知・将来・不正な renderer は、本文が現行版と一致しても無書き込みで拒否', () => {
  const f = blockDraft();
  for (const renderer of [RENDERER + 1, 99, 0, null, '1']) {
    const file = packageFile(f, { renderer });
    rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file, force: true }), /エディタの版.*対応していません/);
  }
});

for (const [name, edit] of htmlEdits) {
  test(`import: 保存ファイルの ${name} だけの不一致も、現行・旧版ともに無書き込みで拒否`, () => {
    const f = blockDraft();
    for (const renderer of [undefined, 1, RENDERER]) {
      const original = renderer === RENDERER ? f.content : { ...f.content, ...legacyContentFromDesign(f.design, f.content.subject) };
      const content = { ...original, html: edit(original.html) };
      assert.notEqual(content.html, original.html);
      const file = packageFile(f, { renderer, content });
      rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file, force: true }), /本文が、設計データから作ったものと一致しません/);
    }
  });
}

test('import: TXT だけが設計と違う旧版の保存ファイルも拒否する', () => {
  const f = blockDraft({ legacy: true });
  const file = packageFile(f, { content: { ...f.content, plaintext: '違う TXT' } });
  rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file }), /本文が、設計データから作ったものと一致しません/);
});

test('import: エディタ ID の不一致は force の有無・現行/旧版を問わず何も書かない', () => {
  for (const legacy of [false, true]) {
    const f = blockDraft({ legacy });
    for (const force of [false, true]) {
      const file = packageFile(f, { editorId: 'E-ZZZZZZ', intent: 'save' });
      rejectsWithoutWrites(f.dir, () => importPackage(f.base, { file, force }), /エディタ ID.*違います/);
    }
  }
});

test('CLI import: save/push とも履歴を作るだけで plan・push しない（fake tdx）', () => {
  const f = blockDraft();
  writeJson(path.join(f.base, 'state.json'), { templates: [] });
  const remote = fs.readFileSync(path.join(f.base, 'state.json'), 'utf8');
  for (const intent of ['save', 'push']) {
    const design = structuredClone(f.design);
    design.blocks.find((b) => b.type === 'heading').text = `保存 ${intent}`;
    const content = renderedContent(design, f.content);
    const out = cli(f.base, ['import', '--file', packageFile(f, { intent, design, content })]);
    assert.match(out, intent === 'save' ? /plan・push はしていません/ : /次は plan/);
    assert.equal(fs.existsSync(path.join(f.dir, 'runs')), false);
    assert.equal(fs.readFileSync(path.join(f.base, 'state.json'), 'utf8'), remote);
    const draft = readJson(path.join(f.dir, 'draft.json'));
    const save = draft.saves.at(-1);
    assert.equal(save.intent, intent);
    assert.equal(save.sha, sha(content));
    assert.ok(fs.existsSync(path.join(f.dir, 'history', save.backup)));
    assert.equal(listDrafts(f.base)[0].lastSave, save.at);
    assert.equal(findDraftById(f.base, draft.editorId)[0].lastSave, save.at);
  }
  assert.equal(readJson(path.join(f.dir, 'draft.json')).saves.length, 2);
});

test('保存履歴: 最新 50 件に制限して、save/push の順・SHA・backup を維持する', () => {
  const f = blockDraft();
  const file = path.join(f.dir, 'draft.json');
  const older = Array.from({ length: 50 }, (_, i) => ({ at: `old-${i}`, sha: `sha-${i}`, intent: 'save', backup: null }));
  writeJson(file, { ...readJson(file), saves: older });
  for (const intent of ['save', 'push']) assert.equal(importPackage(f.base, { file: packageFile(f, { intent }) }).saves, 50);
  const saves = readJson(file).saves;
  assert.equal(saves.length, 50);
  assert.deepEqual(saves.slice(0, 48), older.slice(2));
  assert.deepEqual(saves.slice(-2).map((s) => s.intent), ['save', 'push']);
  saves.slice(-2).forEach((s) => { assert.equal(s.sha, sha(f.content)); assert.ok(fs.existsSync(path.join(f.dir, 'history', s.backup))); });
});

test('open: 通常/force ともエディタ ID・保存履歴を保ち、lastImport はリセットする', () => {
  const base = tmp();
  writeJson(path.join(base, 'state.json'), { templates: [{ id: 'id-1', workspace: 'WS', name: 'draft', editorType: 'grapesjs', subject: '件名', preheader: null, html: '<p>本文</p>', plaintext: '本文', updatedAt: '2026-12-01' }] });
  cli(base, ['open', '--workspace', 'WS', '--name', 'draft']);
  const dir = path.join(base, ROOT, 'draft');
  const f = { base, dir, content: readWork(path.join(dir, 'work')).content };
  cli(base, ['import', '--file', packageFile(f, { mode: 'html', intent: 'save' })]);
  const saved = readJson(path.join(dir, 'draft.json'));
  assert.ok(saved.lastImport);
  for (const force of [false, true]) {
    cli(base, ['open', '--workspace', 'WS', '--name', 'draft', ...(force ? ['--force'] : [])]);
    const draft = readJson(path.join(dir, 'draft.json'));
    assert.equal(draft.editorId, saved.editorId);
    assert.deepEqual(draft.saves, saved.saves);
    assert.equal(draft.lastImport, undefined);
    assert.equal(listDrafts(base)[0].lastSave, saved.saves[0].at);
    assert.equal(findDraftById(base, saved.editorId)[0].lastSave, saved.saves[0].at);
  }
  cli(base, ['import', '--file', packageFile(f, { mode: 'html', intent: 'push' })]);
  assert.deepEqual(readJson(path.join(dir, 'draft.json')).saves.map((s) => s.intent), ['save', 'push']);
});

test('new --force: 型を変えても同じエディタ ID・保存履歴を保ち、lastImport はリセットする', () => {
  const f = blockDraft();
  writeJson(path.join(f.base, 'state.json'), { templates: [] });
  importPackage(f.base, { file: packageFile(f, { intent: 'save' }) });
  const saved = readJson(path.join(f.dir, 'draft.json'));
  assert.ok(saved.lastImport);
  for (const mode of ['html', 'blocks']) {
    cli(f.base, ['new', '--workspace', 'WS', '--name', 'draft', '--mode', mode, '--force']);
    const draft = readJson(path.join(f.dir, 'draft.json'));
    assert.equal(draft.editorId, saved.editorId);
    assert.deepEqual(draft.saves, saved.saves);
    assert.equal(draft.lastImport, undefined);
    assert.equal(listDrafts(f.base)[0].lastSave, saved.saves[0].at);
  }
});
