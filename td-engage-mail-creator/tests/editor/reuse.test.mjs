// 保存済み full JSON から別名の HTML 型を作る。TD 接続は偽の tdx のみ。
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readJson, readWork, slugOf } from '../../scripts/lib/draft.mjs';
import { contentSum } from '../../scripts/lib/checks.mjs';
import { contentFromDesign, lintDesign } from '../../scripts/lib/blocks.mjs';
import { syncProblem } from '../../scripts/lib/design.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ME = path.join(here, '..', '..', 'scripts', 'me.mjs');
const WS = '保存先';
const NAME = '別名の新しいメール';
const ORIGINAL = { id: 'source-id', name: '元のメール', workspace: '元の WS', editorType: 'grapesjs', subject: '取得時の件名', preheader: '取得時のプレヘッダー', html: '<p>取得時の HTML</p>', plaintext: '取得時の TXT', updatedAt: '2026-12-01T00:00:00Z' };
const HTML = '<html><body>\n{% if profile.first_name %}<p>{{profile.first_name | escape}}</p>{% endif %}\n<a href="https://example.test/unsubscribe">配信停止</a><!-- "__DATA__" & </script> -->\n</body></html>';
const SUBJECT = ' ご案内: {{profile.first_name}} 様 "新着" ';
const PREHEADER = '先行案内 {{profile.first_name}}';
const TEXT = 'ご案内 {{profile.first_name}}\n配信停止 https://example.test/unsubscribe\n';

let tmp; let state; let source; let log; let env;
beforeEach(() => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-reuse-'));
  state = path.join(tmp, 'state.json');
  source = path.join(tmp, 'source', '保存済み ; response.json');
  log = path.join(tmp, 'calls.jsonl');
  fs.mkdirSync(path.dirname(source));
  fs.writeFileSync(state, JSON.stringify({ templates: [{ ...ORIGINAL }] }));
  // 偽 tdx のみを実行し、呼び出しも記録する。reuse が pull に逸れたら必ず失敗させる。
  const fake = path.join(tmp, 'fake-tdx.mjs');
  const code = fs.readFileSync(path.join(here, 'fake-tdx.mjs'), 'utf8').replace('const statePath =',
    "fs.appendFileSync(process.env.FAKE_LOG, JSON.stringify(process.argv.slice(2)) + '\\n');\nif (process.argv.includes('pull')) throw new Error('このテストでは pull 禁止');\nconst statePath =");
  fs.writeFileSync(fake, code, { mode: 0o755 });
  env = { ...process.env, TDX_BIN: fake, FAKE_STATE: state, FAKE_LOG: log };
  saveSource();
});
afterEach(() => { fs.rmSync(tmp, { recursive: true, force: true }); });

function fixture(patch = {}, type = 'emailTemplates') {
  return [{ data: { id: ORIGINAL.id, type, attributes: {
    name: ORIGINAL.name, workspaceId: 'source-workspace-id', editorType: 'grapesjs', htmlTemplate: HTML,
    subjectTemplate: SUBJECT, preheaderTemplate: PREHEADER, plaintextTemplate: TEXT,
    templateVariables: [
      { name: 'first_name', displayName: 'お名前 "表示名"', previewValue: '{{profile.first_name}}', defaultValue: 'お客様' },
      { name: 'unused', displayName: '未使用', previewValue: 'Beefree プレビュー', defaultValue: '' },
    ], ...patch,
  } } }];
}
function saveSource(patch, type) { fs.writeFileSync(source, JSON.stringify(fixture(patch, type))); }
const me = (args) => execFileSync(process.execPath, [ME, ...args, '--base', tmp], { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const fail = (args) => { try { me(args); } catch (e) { return e.stderr; } return assert.fail('失敗するはずが成功した'); };
const reuse = (name = NAME, extra = []) => ['reuse', '--source', source, '--workspace', WS, '--name', name, ...extra];
const dir = (name = NAME) => path.join(tmp, 'mail-edit', slugOf(name));
const work = (name = NAME) => path.join(dir(name), 'work');
const yaml = () => fs.readFileSync(path.join(work(), 'email.yaml'), 'utf8');
const editorData = () => JSON.parse(/var DATA = (.*);\n/.exec(fs.readFileSync(path.join(dir(), 'editor.html'), 'utf8'))[1]);
const calls = () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split('\n').map((s) => JSON.parse(s)) : [];
const runOf = (out) => /push --run "([^"]+)"/.exec(out)[1];
const noTemporaryWork = () => assert.deepEqual(fs.existsSync(path.join(tmp, 'mail-edit')) ? fs.readdirSync(path.join(tmp, 'mail-edit')).filter((s) => s.startsWith('.')) : [], []);
const remoteState = () => readJson(state);
const addTarget = () => { const s = remoteState(); s.templates.push({ ...ORIGINAL, id: 'other-id', name: NAME, workspace: WS }); fs.writeFileSync(state, JSON.stringify(s)); };
function snapshot(folder) {
  return Object.fromEntries(fs.readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const p = path.join(folder, entry.name);
    return entry.isDirectory() ? Object.entries(snapshot(p)).map(([f, bytes]) => [path.join(entry.name, f), bytes]) : [[entry.name, fs.readFileSync(p).toString('base64')]];
  }));
}
function assertReusedContent() {
  const expected = { subject: SUBJECT, preheader: PREHEADER, html: HTML, plaintext: TEXT };
  assert.deepEqual(readWork(work()).content, expected);
  assert.deepEqual(editorData().content, expected);
  assert.equal(editorData().isNew, true);
  assert.equal(editorData().workspace, WS);
  assert.equal(editorData().templateName, NAME);
  assert.equal(editorData().design, undefined);
  assert.equal(readWork(work()).meta.editorType, 'grapesjs');
  assert.match(yaml(), /editor_type: grapesjs/);
  assert.match(yaml(), /name: "first_name"\n    display_name: "お名前 \\"表示名\\""\n    preview_value: "\{\{profile.first_name\}\}"\n    default_value: "お客様"/);
  assert.match(yaml(), /name: "unused"\n    display_name: "未使用"\n    preview_value: "\{\{profile.unused\}\}"/);
  assert.doesNotMatch(yaml(), /source-id|source-workspace-id|^id:|beefreeJson/mi);
  assert.equal(fs.readFileSync(path.join(work(), 'subject.txt'), 'utf8'), `${SUBJECT}\n`);
  assert.equal(fs.readFileSync(path.join(work(), 'preheader.txt'), 'utf8'), `${PREHEADER}\n`);
  assert.equal(fs.existsSync(path.join(dir(), 'design.json')), false);
}

test('check: 配置の版と部品を書き込みなしで確認し、欠けがあれば失敗する', () => {
  const r = JSON.parse(me(['check']));
  assert.equal(r.ok, true);
  assert.ok(r.features.includes('reuse-beefree-blocks'));
  assert.deepEqual(r.missing, []);
  assert.match(r.python, /Python 3/);
  // 一部だけ古い（変換スクリプトが無い）配置を再現: スキルを複製して1ファイル抜く
  const copy = path.join(tmp, 'stale-skill');
  fs.cpSync(path.join(here, '..', '..'), copy, { recursive: true, filter: (p) => !p.includes('__pycache__') });
  fs.rmSync(path.join(copy, 'scripts', 'beefree_to_design.py'));
  let stderr = '';
  let stdout = '';
  try { execFileSync(process.execPath, [path.join(copy, 'scripts', 'me.mjs'), 'check'], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }); } catch (e) { stderr = e.stderr; stdout = e.stdout; }
  assert.match(stderr, /フォルダごと置き換え/);
  assert.deepEqual(JSON.parse(stdout).missing, ['scripts/beefree_to_design.py']);
  assert.equal(calls().length, 0);
});

test('new: 型の未指定は引き続きブロック型', () => {
  assert.match(me(['new', '--workspace', WS, '--name', NAME]), /ブロック型/);
  assert.equal(readJson(path.join(dir(), 'draft.json')).mode, 'blocks');
  assert.ok(editorData().design.blocks.length > 0);
});

test('new: blocks と html-file の明示的な競合を断り、既存の下書きを変更しない', () => {
  me(['new', '--workspace', WS, '--name', NAME]);
  const before = snapshot(dir());
  assert.match(fail(['new', '--workspace', WS, '--name', NAME, '--mode', 'blocks', '--html-file', source, '--force']), /同時に指定できません/);
  assert.deepEqual(snapshot(dir()), before);
  assert.match(fail(['new', '--workspace', WS, '--name', '未作成', '--mode', 'blocks', '--html-file', source]), /同時に指定できません/);
  assert.equal(fs.existsSync(dir('未作成')), false);
});

test('new: html-file のみの指定は従来どおり HTML 型', () => {
  const file = path.join(tmp, 'input.html');
  fs.writeFileSync(file, HTML);
  me(['new', '--workspace', WS, '--name', NAME, '--html-file', file]);
  assert.equal(readJson(path.join(dir(), 'draft.json')).mode, 'html');
  assert.equal(editorData().content.html, HTML);
});

function beefree(patch = {}) {
  const module = (type, descriptor) => ({ type: `mailup-bee-newsletter-modules-${type}`, descriptor });
  const row = (m) => ({ columns: [{ 'grid-columns': 12, modules: [m] }] });
  return { editorType: 'beefree', htmlTemplate: null, preheaderTemplate: null,
    beefreeJson: { page: { rows: [
      row(module('html', { html: { html: '<div class="preheader" style="display:none">元の隠しプレヘッダー</div>' } })),
      row(module('text', { text: { html: '<p><strong>{{ profile.first_name }}</strong>様、元メールの本文</p>', style: { color: '#555555' } } })),
      row(module('image', { image: { src: 'https://example.test/banner.png', alt: '元の画像', href: 'https://example.test/sale' } })),
      row(module('button', { button: { label: '元のボタン', href: 'https://example.test/sale', style: { 'background-color': '#123456' } } })),
      row(module('text', { text: { html: '<p>配信停止は<a href="https://example.test/unsubscribe">こちら</a></p><p>架空の発行元</p>' } })),
    ] } }, ...patch };
}

test('reuse: Beefree構造のみでも中身入りblocks・元情報・変換表・変数を引き継ぐ', () => {
  saveSource(beefree());
  const before = fs.readFileSync(source, 'utf8');
  const remote = fs.readFileSync(state, 'utf8');
  const out = me(reuse());
  assert.match(out, /ブロック型/);
  assert.match(out, /近似変換/);
  assert.match(out, /取得確認:.*5行・5モジュール/);
  const data = editorData();
  assert.equal(data.content.subject, SUBJECT);
  assert.equal(data.content.preheader, '元の隠しプレヘッダー');
  assert.equal(data.content.plaintext, TEXT);
  assert.deepEqual(data.design.blocks.map((b) => b.type), ['text', 'image', 'button', 'footer']);
  assert.match(data.content.html, /元メールの本文/);
  assert.match(data.content.html, /banner.png/);
  assert.match(data.content.html, /元のボタン/);
  assert.doesNotMatch(data.content.html, /見出しを入力/);
  assert.equal(readJson(path.join(dir(), 'draft.json')).remote, null);
  assert.equal(syncProblem(dir()), null);
  assert.ok(!lintDesign(data.design).some((c) => c.level === 'error'));
  assert.match(yaml(), /default_value: "お客様"/);
  assert.equal(fs.readFileSync(path.join(work(), 'preheader.txt'), 'utf8'), '元の隠しプレヘッダー\n');
  const report = readJson(path.join(dir(), 'conversion.json'));
  assert.equal(report.blocks, 4);
  assert.equal(report.map.length, 5);
  for (const w of report.warnings) assert.ok(out.includes(w));
  for (const mapping of report.map) assert.ok(out.includes(mapping.source));
  assert.equal(fs.readFileSync(source, 'utf8'), before);
  assert.equal(fs.readFileSync(state, 'utf8'), remote);
  assert.ok(calls().every((a) => a[2] === 'show'));
  noTemporaryWork();
});

test('reuse: Beefree文字列JSON、明示preheader、空TXTからの自動生成', () => {
  const b = beefree({ preheaderTemplate: '明示プレヘッダー', plaintextTemplate: null });
  b.beefreeJson = JSON.stringify(b.beefreeJson);
  saveSource(b); me(reuse());
  assert.equal(editorData().content.preheader, '明示プレヘッダー');
  assert.equal(editorData().design.settings.plaintext, null);
  assert.match(editorData().content.plaintext, /元メールの本文/);
});

test('reuse: --mode html では構造があっても保存済みHTMLをそのまま使う', () => {
  saveSource(beefree({ htmlTemplate: HTML, preheaderTemplate: PREHEADER }));
  assert.match(me(reuse(NAME, ['--mode', 'html'])), /HTML 型/);
  assertReusedContent();
});

test('reuse: HTML明示時の完成HTML欠落・不正modeで雛形を作らない。完成HTMLだけの元は変換待ちにする', () => {
  saveSource(beefree());
  assert.match(fail(reuse(NAME, ['--mode', 'html'])), /HTML/);
  assert.match(fail(reuse(NAME, ['--mode', 'invalid'])), /mode/);
  assert.equal(fs.existsSync(dir()), false);
  noTemporaryWork();
  saveSource();
  // 完成HTMLだけの元は、--mode blocks でも雛形ではなく変換待ち（HTML 型・エディタなし・design.json なし）
  assert.match(me(reuse(NAME, ['--mode', 'blocks'])), /変換待ち/);
  const draft = readJson(path.join(dir(), 'draft.json'));
  assert.equal(draft.mode, 'html');
  assert.equal(draft.pendingBlocks, true);
  assert.equal(fs.existsSync(path.join(dir(), 'editor.html')), false);
  assert.equal(fs.existsSync(path.join(dir(), 'design.json')), false);
  assert.equal(readWork(work()).content.html, HTML);
});

test('reuse: 元の件名がない場合だけ --subject で補い、仮件名は作らない', () => {
  saveSource(beefree({ subjectTemplate: '' }));
  assert.match(fail(reuse()), /subjectTemplate/);
  assert.equal(fs.existsSync(dir()), false);
  me(reuse(NAME, ['--subject', '利用者指定の件名']));
  assert.equal(editorData().content.subject, '利用者指定の件名');
});

test('reuse: 名前省略は元-copy-日付、ローカル・リモート競合時は連番で別名', () => {
  saveSource(beefree());
  const d = new Date();
  const day = `${d.getFullYear()}${String(d.getMonth()+1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
  const base = `${ORIGINAL.name}-copy-${day}`;
  const remote = remoteState(); remote.templates.push({ ...ORIGINAL, workspace: WS, name: base });
  fs.writeFileSync(state, JSON.stringify(remote));
  fs.mkdirSync(dir(`${base}-2`), { recursive: true });
  const args = ['reuse', '--source', source, '--workspace', WS];
  assert.match(me(args), /ブロック型/);
  assert.ok(fs.existsSync(path.join(dir(`${base}-3`), 'design.json')));
  me(args);
  assert.ok(fs.existsSync(path.join(dir(`${base}-4`), 'design.json')));
  assert.equal(remoteState().templates.length, 2);
});

test('reuse: 変換blocksの再生成→import→plan→fake pushで新規1件のみ', () => {
  saveSource(beefree()); me(reuse());
  me(['editor', '--draft', slugOf(NAME)]);
  const data = editorData();
  data.design.blocks.find((b) => b.type === 'button').label = '編集したボタン';
  const content = { ...data.content, ...contentFromDesign(data.design, data.content.subject) };
  const file = path.join(tmp, 'converted.mail.json');
  fs.writeFileSync(file, JSON.stringify({ format: 'engage-mail-edit/1', mode: 'blocks', slug: data.slug, workspace: WS, templateName: NAME, baseSha: data.baseSha, contentSum: contentSum(content), content, design: data.design }));
  me(['import', '--file', file]);
  const run = runOf(me(['plan', '--draft', slugOf(NAME)]));
  assert.equal(readJson(path.join(run, 'plan.json')).mode, 'create');
  assert.match(me(['push', '--run', run]), /--yes が無い/);
  assert.equal(remoteState().templates.length, 1);
  assert.match(me(['push', '--run', run, '--yes']), /pushed/);
  assert.match(remoteState().templates[1].html, /編集したボタン/);
  assert.equal(remoteState().templates[1].plaintext, TEXT);
  assert.deepEqual(remoteState().templates[0], ORIGINAL);
});

test('reuse: grapesjs の HTML・Liquid・件名・プレヘッダー・TXT・変数・警告を保つ', () => {
  const originalBytes = fs.readFileSync(state, 'utf8');
  const responseBytes = fs.readFileSync(source, 'utf8');
  const out = me(reuse(NAME, ['--mode', 'html']));
  assert.match(out, /HTML 型/);
  assertReusedContent();
  const draft = readJson(path.join(dir(), 'draft.json'));
  assert.equal(draft.mode, 'html');
  assert.equal(draft.remote, null);
  assert.deepEqual(draft.source, { file: source, id: ORIGINAL.id, editorType: 'grapesjs', report: 'work/draft-report.json' });
  const report = readJson(path.join(work(), 'draft-report.json'));
  assert.equal(report.source_id, ORIGINAL.id);
  assert.equal(report.source_editor_type, 'grapesjs');
  assert.equal(report.name, NAME);
  assert.equal(report.workspace, WS);
  assert.ok(report.warnings.some((w) => w.includes('previewValue')));
  assert.ok(report.warnings.some((w) => w.includes('no default_value')));
  assert.ok(report.warnings.some((w) => w.includes('not referenced')));
  for (const warning of report.warnings) assert.ok(out.includes(warning));
  assert.deepEqual(readJson(path.join(work(), 'tdx.json')), { engage_workspace: WS });
  assert.equal(fs.readFileSync(state, 'utf8'), originalBytes);
  assert.equal(fs.readFileSync(source, 'utf8'), responseBytes);
  assert.deepEqual(calls().map((a) => a.slice(0, 3)), [['engage', 'template', 'show']]);
  noTemporaryWork();
});

test('reuse: Beefree の保存済み HTML も新規 grapesjs になり、元を変更しない', () => {
  saveSource({ editorType: 'beefree', beefreeJson: { page: { rows: [{ untrusted: 'これは実行しない' }] } } });
  const s = remoteState();
  s.templates[0].editorType = 'beefree';
  fs.writeFileSync(state, JSON.stringify(s));
  const before = fs.readFileSync(state, 'utf8');
  const response = fs.readFileSync(source, 'utf8');
  assert.match(me(reuse(NAME, ['--mode', 'html'])), /Beefree の保存済み HTML/);
  assertReusedContent();
  assert.equal(readJson(path.join(dir(), 'draft.json')).source.editorType, 'beefree');
  assert.equal(fs.readFileSync(state, 'utf8'), before);
  assert.equal(fs.readFileSync(source, 'utf8'), response);
  assert.equal(calls().some((a) => a.includes('pull')), false);
});

test('open: Beefree は引き続き断り、保存済みレスポンスから別名の reuse を案内する', () => {
  const s = remoteState(); s.templates[0].editorType = 'beefree'; fs.writeFileSync(state, JSON.stringify(s));
  const out = fail(['open', '--workspace', ORIGINAL.workspace, '--name', ORIGINAL.name]);
  assert.match(out, /Beefree/);
  assert.match(out, /full JSON.*--source.*reuse.*異なる新しい名前/);
  assert.equal(fs.existsSync(dir(ORIGINAL.name)), false);
});

test('reuse: HTML が欠落・空・JSON のみなら、HTML エクスポートを案内して一時ファイルを片付ける', () => {
  for (const htmlTemplate of [undefined, null, '', '  ']) {
    saveSource({ editorType: 'beefree', htmlTemplate, beefreeJson: { page: {} } });
    assert.match(fail(reuse()), /HTML をエクスポート.*Beefree JSON/);
    assert.equal(fs.existsSync(dir()), false);
    noTemporaryWork();
  }
});

test('reuse: 元と同じ名前は、保存先 workspace が異なっても断る', () => {
  assert.match(fail(reuse(` ${ORIGINAL.name} `)), /New name equals the source name/);
  assert.equal(fs.existsSync(dir(ORIGINAL.name)), false);
  noTemporaryWork();
});

test('reuse: 保存先に既存の同名があれば断り、元も既存の宛先も変更しない', () => {
  addTarget();
  const before = fs.readFileSync(state, 'utf8');
  assert.match(fail(reuse()), /既にあります/);
  assert.equal(fs.readFileSync(state, 'utf8'), before);
  assert.equal(fs.existsSync(dir()), false);
});

test('reuse: 不正 JSON・ラッパー・複数 resource・campaign・種別欠落を抽出側で断る', () => {
  const invalid = ['{broken', JSON.stringify({ results: fixture() }), JSON.stringify([]), JSON.stringify([...fixture(), ...fixture()]), JSON.stringify(fixture({}, 'campaigns')), JSON.stringify(fixture({}, null))];
  for (const value of invalid) {
    fs.writeFileSync(source, value);
    assert.match(fail(reuse()), /保存済みレスポンスから流用できません/);
    assert.equal(fs.existsSync(dir()), false);
    noTemporaryWork();
  }
});

test('reuse: 単独 resource オブジェクトも受け付ける', () => {
  fs.writeFileSync(source, JSON.stringify(fixture()[0]));
  me(reuse(NAME, ['--mode', 'html']));
  assertReusedContent();
});

test('reuse: null の任意メタデータは空の仮データにせず保持する', () => {
  saveSource({ preheaderTemplate: null, plaintextTemplate: null, templateVariables: null });
  me(reuse(NAME, ['--mode', 'html']));
  assert.deepEqual(editorData().content, { subject: SUBJECT, html: HTML, preheader: null, plaintext: null });
  assert.match(yaml(), /^variables: \[\]$/m);
  assert.doesNotMatch(yaml(), /^plaintext_file:|^preheader:/m);
  assert.equal(fs.existsSync(path.join(work(), 'email.txt')), false);
  assert.equal(fs.existsSync(path.join(work(), 'preheader.txt')), false);
  me(['editor', '--draft', slugOf(NAME)]);
  assert.equal(editorData().content.preheader, null);
  assert.equal(editorData().content.plaintext, null);
});

test('reuse: 2回目は work・editor・draft・history・runs を上書きしない（force でも新規限定）', () => {
  me(reuse(NAME, ['--mode', 'html']));
  fs.mkdirSync(path.join(dir(), 'history', 'old'), { recursive: true });
  fs.writeFileSync(path.join(dir(), 'history', 'old', 'note.txt'), '残す');
  fs.mkdirSync(path.join(dir(), 'runs', 'old'), { recursive: true });
  fs.writeFileSync(path.join(dir(), 'runs', 'old', 'plan.json'), '{}');
  fs.appendFileSync(path.join(work(), 'email.html'), '<p>未 push の編集</p>');
  const before = snapshot(dir());
  saveSource({ subjectTemplate: '置き換えてはいけない' });
  for (const extra of [[], ['--force']]) {
    assert.match(fail(reuse(NAME, extra)), /既にあります.*上書きしません/);
    assert.deepEqual(snapshot(dir()), before);
    noTemporaryWork();
  }
});

test('reuse: draft.json のない既存フォルダも勝手に置き換えない', () => {
  fs.mkdirSync(work(), { recursive: true });
  fs.writeFileSync(path.join(work(), 'note.txt'), '既存の作業');
  const before = snapshot(dir());
  assert.match(fail(reuse()), /上書きしません/);
  assert.deepEqual(snapshot(dir()), before);
  noTemporaryWork();
});

test('reuse → editor → import → plan → fake push は別名の新規1件のみ', () => {
  const original = remoteState().templates[0];
  me(reuse(NAME, ['--mode', 'html']));
  const beforeYaml = yaml();
  const beforeData = editorData();
  me(['editor', '--draft', slugOf(NAME)]);
  assert.deepEqual(editorData().content, beforeData.content);
  assert.equal(yaml(), beforeYaml);
  const data = editorData();
  const file = path.join(tmp, 'edited.mail.json');
  const content = { ...data.content, subject: `${SUBJECT}（変更）` };
  fs.writeFileSync(file, JSON.stringify({ format: 'engage-mail-edit/1', slug: data.slug, workspace: data.workspace, templateName: data.templateName, baseSha: data.baseSha, contentSum: contentSum(content), content }));
  me(['import', '--file', file]);
  assert.match(yaml(), /default_value: "お客様"/);
  assert.match(yaml(), /preview_value: "\{\{profile.unused\}\}"/);
  const out = me(['plan', '--draft', slugOf(NAME)]);
  const run = runOf(out);
  const plan = readJson(path.join(run, 'plan.json'));
  assert.equal(plan.mode, 'create');
  assert.equal(plan.decision, 'ready');
  assert.equal(plan.remoteAtPlan, null);
  assert.match(plan.dryRun, /\+ 1 new templates/);
  assert.match(fs.readFileSync(path.join(run, 'staged', 'email.yaml'), 'utf8'), /default_value: "お客様"/);
  assert.match(me(['push', '--run', run]), /--yes が無い/);
  assert.deepEqual(remoteState().templates, [original]);
  assert.match(me(['push', '--run', run, '--yes']), /\| 結果 \| pushed \|/);
  assert.deepEqual(remoteState().templates[0], original);
  assert.equal(remoteState().templates.length, 2);
  const saved = remoteState().templates[1];
  assert.equal(saved.name, NAME);
  assert.equal(saved.workspace, WS);
  assert.equal(saved.editorType, 'grapesjs');
  assert.equal(saved.subject, content.subject);
  assert.equal(saved.preheader, PREHEADER);
  assert.equal(saved.plaintext, TEXT);
  assert.equal(saved.html, HTML);
  assert.match(fail(['rollback', '--run', run]), /新規作成/);
  assert.equal(calls().some((a) => a.includes('pull')), false);
});

test('reuse: plan 前に同名が現れたら新規限定の競合で止まる', () => {
  me(reuse(NAME, ['--mode', 'html'])); addTarget();
  const before = fs.readFileSync(state, 'utf8');
  assert.match(me(['plan', '--draft', slugOf(NAME)]), /競合/);
  assert.equal(fs.readFileSync(state, 'utf8'), before);
  assert.equal(calls().some((a) => a.includes('--dry-run')), false);
});

test('reuse: plan 後に同名が現れたら push で上書きせず止まる', () => {
  me(reuse(NAME, ['--mode', 'html']));
  const run = runOf(me(['plan', '--draft', slugOf(NAME)]));
  addTarget();
  const before = fs.readFileSync(state, 'utf8');
  assert.match(me(['push', '--run', run, '--yes']), /conflict/);
  assert.equal(fs.readFileSync(state, 'utf8'), before);
  assert.equal(calls().some((a) => a.includes('--yes')), false);
});
