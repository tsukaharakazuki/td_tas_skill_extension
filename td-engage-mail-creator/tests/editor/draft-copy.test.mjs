// 下書きフォルダを複製・改名したときに、元の下書きや元のテンプレートを書き換えないことを、偽の tdx で確かめる。
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { draftDir, slugOf, editorIdOf, movedFrom } from '../../scripts/lib/draft.mjs';
import { listDrafts, findDraftById } from '../../scripts/lib/drafts.mjs';
import { contentSum } from '../../scripts/lib/checks.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ME = path.join(here, '..', '..', 'scripts', 'me.mjs');
const FAKE = path.join(here, 'fake-tdx.mjs');
const WS = 'WS_テスト';
const NAME = '秋のお知らせ';
const COPY = '秋のお知らせ のコピー';
const HTML = '<html><body><p>こんにちは</p><a href="https://a.example/">見る</a><p>配信停止</p></body></html>';

let tmp; let state; let env;
const dirOf = (slug) => path.join(tmp, 'mail-edit', slug);
const run = (...args) => {
  const r = spawnSync(process.execPath, [ME, ...args, '--base', tmp], { env, encoding: 'utf8' });
  return { ok: r.status === 0, out: r.stdout, err: r.stderr };
};
const tree = (dir) => fs.readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile())
  .map((e) => path.join(e.parentPath || e.path, e.name)).sort()
  .map((f) => [path.relative(dir, f), fs.readFileSync(f, 'utf8')]);

beforeEach(() => {
  fs.chmodSync(FAKE, 0o755);
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-copy-'));
  state = path.join(tmp, 'state.json');
  fs.writeFileSync(state, JSON.stringify({ templates: [{ id: 'id-1', name: NAME, workspace: WS, editorType: 'grapesjs', subject: '件名', preheader: null, html: HTML, plaintext: 'こんにちは', updatedAt: '2026-12-01T00:00:00Z' }] }));
  env = { ...process.env, TDX_BIN: FAKE, FAKE_STATE: state };
  assert.ok(run('open', '--workspace', WS, '--name', NAME).ok);
  fs.cpSync(dirOf(NAME), dirOf(COPY), { recursive: true });
});

test('複製した下書き: editor・plan・mode は何も書かずに止まり、直し方を伝える', () => {
  const before = [tree(dirOf(NAME)), tree(dirOf(COPY)), fs.readFileSync(state, 'utf8')];
  for (const args of [['editor'], ['plan'], ['mode', '--to', 'blocks', '--force']]) {
    const r = run(args[0], '--draft', COPY, ...args.slice(1));
    assert.equal(r.ok, false, args[0]);
    assert.match(r.err, /複製したか、フォルダ名を変えた/);
    assert.match(r.err, /「秋のお知らせ」/);
  }
  assert.deepEqual([tree(dirOf(NAME)), tree(dirOf(COPY)), fs.readFileSync(state, 'utf8')], before);
});

test('複製した下書き: 元の下書きは今までどおり使える', () => {
  assert.ok(run('editor', '--draft', NAME).ok);
  assert.equal(draftDir(tmp, NAME), dirOf(NAME));
});

test('名前を変えただけの下書きも止まり、元の名前に戻せば使える', () => {
  fs.rmSync(dirOf(COPY), { recursive: true });
  fs.renameSync(dirOf(NAME), dirOf('別名'));
  assert.equal(run('editor', '--draft', '別名').ok, false);
  fs.renameSync(dirOf('別名'), dirOf(NAME));
  assert.ok(run('editor', '--draft', NAME).ok);
});

test('一覧: 実際のフォルダ名を出し、複製だと分かる', () => {
  const rows = listDrafts(tmp);
  assert.deepEqual(rows.map((r) => r.slug).sort(), [NAME, COPY].sort());
  assert.match(rows.find((r) => r.slug === COPY).state, /複製・改名（元の名前: 秋のお知らせ）/);
  assert.doesNotMatch(rows.find((r) => r.slug === NAME).state, /複製/);
});

test('エディタ ID での検索: 複製があっても元の下書きだけを返す', () => {
  const hits = findDraftById(tmp, editorIdOf(dirOf(NAME)));
  assert.deepEqual(hits.map((h) => h.slug), [NAME]);
});

test('エディタ ID での検索: 改名した下書きしか無いときは、実際のフォルダ名で返す', () => {
  const id = editorIdOf(dirOf(NAME));
  fs.rmSync(dirOf(NAME), { recursive: true });
  assert.deepEqual(findDraftById(tmp, id).map((h) => h.slug), [COPY]);
});

test('案件フォルダごとの複製は、今までどおり両方を返す', () => {
  const id = editorIdOf(dirOf(NAME));
  fs.rmSync(dirOf(COPY), { recursive: true });
  fs.cpSync(path.join(tmp, 'mail-edit'), path.join(tmp, '案件2', 'mail-edit'), { recursive: true });
  assert.equal(findDraftById(tmp, id).length, 2);
});

test('エディタ ID での検索: 別の案件フォルダで改名した下書きも隠さない', () => {
  const id = editorIdOf(dirOf(NAME));
  fs.cpSync(dirOf(COPY), path.join(tmp, '案件2', 'mail-edit', COPY), { recursive: true });
  assert.deepEqual(findDraftById(tmp, id).map((h) => [h.slug, h.moved]).sort(), [[NAME, null], [COPY, NAME]].sort());
});

test('find: 改名した下書きには、開くコマンドではなく名前の戻し方を出す', () => {
  const id = editorIdOf(dirOf(NAME));
  assert.match(run('find', '--id', id).out, /開くには: .*--draft "秋のお知らせ"/);
  fs.rmSync(dirOf(NAME), { recursive: true });
  const r = run('find', '--id', id);
  assert.match(r.out, /フォルダ名を「秋のお知らせ」に戻して/);
  assert.doesNotMatch(r.out, /開くには/);
});

test('複製した側の runs/ では push も切り戻しもしない。元の runs/ では今までどおり', () => {
  const work = path.join(dirOf(NAME), 'work');
  const html = fs.readdirSync(work, { recursive: true }).map((f) => path.join(work, f)).find((f) => f.endsWith('.html'));
  fs.writeFileSync(html, fs.readFileSync(html, 'utf8').replace('こんにちは', 'こんばんは'));
  assert.ok(run('plan', '--draft', NAME).ok);
  const id = fs.readdirSync(path.join(dirOf(NAME), 'runs'))[0];
  const own = path.join(dirOf(NAME), 'runs', id);
  const copied = () => { fs.rmSync(dirOf(COPY), { recursive: true, force: true }); fs.cpSync(dirOf(NAME), dirOf(COPY), { recursive: true }); return path.join(dirOf(COPY), 'runs', id); };
  const remote = () => fs.readFileSync(state, 'utf8');
  const stops = (cmd) => {
    const before = [remote(), tree(dirOf(NAME))];
    const r = run(cmd, '--run', copied(), '--yes');
    assert.equal(r.ok, false, cmd);
    assert.match(r.err, /「秋のお知らせ」のものではありません/);
    assert.deepEqual([remote(), tree(dirOf(NAME))], before);
  };
  stops('push');
  const pushed = run('push', '--run', own, '--yes');
  assert.ok(pushed.ok, pushed.err);
  assert.match(remote(), /こんばんは/);
  stops('rollback');
  const back = run('rollback', '--run', own, '--yes');
  assert.ok(back.ok, back.err);
  assert.doesNotMatch(remote(), /こんばんは/);
});

test('取り込み: 複製がある間は、どちらの画面で編集したかを確かめるよう知らせる', () => {
  const draft = JSON.parse(fs.readFileSync(path.join(dirOf(NAME), 'draft.json'), 'utf8'));
  const save = (baseSha, html) => {
    const f = path.join(tmp, 'save.json');
    const content = { subject: '件名', preheader: null, html, plaintext: 'こんにちは' };
    fs.writeFileSync(f, JSON.stringify({ format: 'engage-mail-edit/1', slug: NAME, workspace: WS, templateName: NAME, editorId: draft.editorId, baseSha, contentSum: contentSum(content), content }));
    return f;
  };
  const first = run('import', '--file', save(draft.remote.sha, HTML.replace('こんにちは', '変更 1')));
  assert.ok(first.ok, first.err);
  assert.match(first.out, /複製（秋のお知らせ のコピー）があります/);
  fs.rmSync(dirOf(COPY), { recursive: true });
  const second = run('import', '--file', save(draft.remote.sha, HTML.replace('こんにちは', '変更 2')));
  assert.ok(second.ok, second.err);
  assert.doesNotMatch(second.out, /複製/);
});

test('open: 複製がフォルダ名をふさいでいるときは、複製の名前で知らせる', () => {
  const s = JSON.parse(fs.readFileSync(state, 'utf8'));
  const name = '秋のお知らせ_のコピー';
  s.templates.push({ ...s.templates[0], id: 'id-3', name });
  fs.writeFileSync(state, JSON.stringify(s));
  fs.renameSync(dirOf(COPY), dirOf(name));
  const r = run('open', '--workspace', WS, '--name', name);
  assert.equal(r.ok, false);
  assert.match(r.err, /「秋のお知らせ_のコピー」は、「秋のお知らせ」の複製か、改名したもの/);
});

test('以前の版が絵文字の途中で切った名前の下書きは、複製とみなさない', () => {
  assert.equal(movedFrom({ slug: 'あ\uD83D' }, 'あ\uFFFD'), null);
});

test('エディタ ID の横線は、長音や別の横線で書かれても探せる', () => {
  const id = editorIdOf(dirOf(NAME));
  for (const dash of ['ー', '‐', '−', '－']) assert.equal(findDraftById(tmp, id.replace('-', dash)).length, 1, dash);
});

test('エディタ ID は全角で書かれても探せる', () => {
  const id = editorIdOf(dirOf(NAME));
  const wide = id.replace(/[!-~]/g, (c) => String.fromCharCode(c.charCodeAt(0) + 0xFEE0));
  assert.equal(findDraftById(tmp, wide).length, 1);
});

test('濁点の表し方や大文字・小文字だけの違いでは止めない', () => {
  const s = JSON.parse(fs.readFileSync(state, 'utf8'));
  s.templates.push({ ...s.templates[0], id: 'id-2', name: 'ギフトSale' });
  fs.writeFileSync(state, JSON.stringify(s));
  assert.ok(run('open', '--workspace', WS, '--name', 'ギフトSale').ok);
  const nfd = 'ギフトSale'.normalize('NFD');
  if (!fs.existsSync(dirOf(nfd))) fs.renameSync(dirOf('ギフトSale'), dirOf(nfd));
  assert.ok(draftDir(tmp, nfd));
});

test('長い名前を切る位置が絵文字の途中でも、フォルダ名が欠けた文字にならない', () => {
  const slug = slugOf(`${'あ'.repeat(79)}😀い`);
  assert.equal(slug, 'あ'.repeat(79));
  assert.equal(slugOf(`${'あ'.repeat(78)}😀い`), `${'あ'.repeat(78)}😀`);
});

test('reuse: 元の名前の 55 文字目が絵文字の途中でも、仮の名前で下書きを作れる', () => {
  const source = path.join(tmp, 'source.json');
  fs.writeFileSync(source, JSON.stringify([{ data: { id: '11111111-1111-1111-1111-111111111111', type: 'emailTemplates', attributes: { workspaceId: '22222222-2222-2222-2222-222222222222', name: `${'あ'.repeat(54)}😀い`, editorType: 'grapesjs', subjectTemplate: 's', preheaderTemplate: 'p', htmlTemplate: HTML, plaintextTemplate: 't', templateVariables: [] } } }]));
  const r = run('reuse', '--source', source, '--workspace', WS);
  assert.ok(r.ok, r.err);
  assert.ok(listDrafts(tmp).some((d) => d.templateName.startsWith(`${'あ'.repeat(54)}-copy-`)));
});
