// 一連の流れ（open → import → plan → push → rollback）を偽の tdx で通すテスト。
// 実行: node --test scripts/test/
import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { sha, readWork } from '../../scripts/lib/draft.mjs';
import { contentSum } from '../../scripts/lib/checks.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ME = path.join(here, '..', '..', 'scripts', 'me.mjs');
const FAKE = path.join(here, 'fake-tdx.mjs');
fs.chmodSync(FAKE, 0o755);

let tmp; let state; let env;
const WS = 'WS_テスト';
const ORIGINAL = { id: 'id-1', name: '秋のお知らせ', workspace: WS, editorType: 'grapesjs', subject: '秋のお知らせ: "新作"', preheader: null, html: '<html><body><p>こんにちは</p><a href="https://a.example/">見る</a><p>配信停止</p></body></html>', plaintext: 'こんにちは', updatedAt: '2026-12-01T00:00:00Z' };

beforeEach(() => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-test-'));
  state = path.join(tmp, 'state.json');
  fs.writeFileSync(state, JSON.stringify({ templates: [{ ...ORIGINAL }, { id: 'id-9', name: 'ビジュアル', workspace: WS, editorType: 'beefree', subject: 's', preheader: null, html: '<p>b</p>', plaintext: null, updatedAt: 'x' }] }));
  env = { ...process.env, TDX_BIN: FAKE, FAKE_STATE: state };
});

const me = (args, extra = {}) => execFileSync(process.execPath, [ME, ...args, '--base', tmp], { env: { ...env, ...extra }, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const meFail = (args, extra) => { try { me(args, extra); } catch (e) { return e.stderr; } assert.fail('失敗するはずが成功した'); };
const remote = () => JSON.parse(fs.readFileSync(state, 'utf8')).templates.find((t) => t.id === 'id-1');
const setRemote = (patch) => { const s = JSON.parse(fs.readFileSync(state, 'utf8')); Object.assign(s.templates[0], patch); fs.writeFileSync(state, JSON.stringify(s)); };
const draftDir = () => path.join(tmp, 'mail-edit', '秋のお知らせ');
const editorData = () => {
  const html = fs.readFileSync(path.join(draftDir(), 'editor.html'), 'utf8');
  return JSON.parse(/var DATA = (.*);\n/.exec(html)[1]);
};
const savePackage = (content) => {
  const d = editorData();
  const file = path.join(tmp, 'uploads', `${d.slug}.mail.json`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const c = { ...d.content, ...content };
  fs.writeFileSync(file, JSON.stringify({ format: 'engage-mail-edit/1', slug: d.slug, workspace: d.workspace, templateName: d.templateName, baseSha: d.baseSha, contentSum: contentSum(c), content: c }));
  return file;
};
const runOf = (out) => /push --run "([^"]+)"/.exec(out)[1];

test('open: 下書きとエディタができ、本文が Engage と一致する', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const d = editorData();
  assert.equal(d.content.subject, ORIGINAL.subject);
  assert.equal(d.baseSha, sha(readWork(path.join(draftDir(), 'work')).content));
  assert.equal(sha(d.content), sha(ORIGINAL));
});

test('open: Beefree のテンプレートは断る', () => {
  assert.match(meFail(['open', '--workspace', WS, '--name', 'ビジュアル']), /Beefree/);
});

test('エディタへの埋め込みで </script> が本文にあっても壊れない', () => {
  setRemote({ html: '<p>a</p><script>x</script></script><!-- c -->' });
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const html = fs.readFileSync(path.join(draftDir(), 'editor.html'), 'utf8');
  assert.equal((html.match(/<\/script>/g) || []).length, 1);
  assert.match(editorData().content.html, /<\/script><\/script>/);
  assert.doesNotMatch(html, /__DATA__|__LINT__/);
});

test('import → plan → push → rollback の一連', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '冬のお知らせ', html: ORIGINAL.html.replace('こんにちは', 'こんばんは') })]);
  const planOut = me(['plan', '--draft', '秋のお知らせ']);
  assert.match(planOut, /push できます/);
  assert.match(planOut, /冬のお知らせ/);
  assert.match(planOut, /- こんにちは\n\+ こんばんは/);
  const run = runOf(planOut);
  assert.match(me(['push', '--run', run]), /--yes が無い/);
  assert.equal(remote().subject, ORIGINAL.subject);
  assert.match(me(['push', '--run', run, '--yes']), /\| 結果 \| pushed \|/);
  assert.equal(remote().subject, '冬のお知らせ');
  assert.match(meFail(['push', '--run', run, '--yes']), /既に push/);
  assert.match(me(['list']), /未編集（Engage と同じ）/);
  assert.match(me(['rollback', '--run', run]), /承認後に --yes/);
  assert.match(me(['rollback', '--run', run, '--yes']), /restored/);
  assert.equal(remote().subject, ORIGINAL.subject);
  assert.equal(remote().html, ORIGINAL.html);
});

test('開いた後に Engage 側が変わったら plan で止める', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '変更' })]);
  setRemote({ html: '<p>誰かが画面で直した</p>' });
  assert.match(me(['plan', '--draft', '秋のお知らせ']), /競合/);
});

test('plan の後に Engage 側が変わったら push しない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '変更' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  setRemote({ subject: '誰かが変えた' });
  assert.match(me(['push', '--run', run, '--yes']), /conflict/);
  assert.equal(remote().subject, '誰かが変えた');
});

test('エディタを開いた後に下書きが変わっていたら import を断る（--force で上書き）', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const file = savePackage({ subject: 'エディタで直した' });
  const work = readWork(path.join(draftDir(), 'work'));
  fs.writeFileSync(path.join(draftDir(), 'work', work.meta.htmlFile), '<p>AI が直した</p>');
  assert.match(meFail(['import', '--file', file]), /別の方法で変わって/);
  me(['import', '--file', file, '--force']);
  assert.equal(readWork(path.join(draftDir(), 'work')).content.subject, 'エディタで直した');
});

test('未 push の編集がある下書きは open で上書きしない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '直した' })]);
  assert.match(meFail(['open', '--workspace', WS, '--name', '秋のお知らせ']), /まだ push していない/);
});

test('要修正のチェックがあれば push できない・変更がなければ push しない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  assert.match(me(['plan', '--draft', '秋のお知らせ']), /変更がないので/);
  me(['import', '--file', savePackage({ html: '<p>{{ name </p>' })]);
  assert.match(me(['plan', '--draft', '秋のお知らせ']), /push できません[\s\S]*差し込み/);
});

test('Engage が保存時に HTML を整えたら pushed-modified にして、下書きを保存後の内容にする', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ html: `${ORIGINAL.html}<!-- メモ -->` })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  assert.match(me(['push', '--run', run, '--yes'], { FAKE_SANITIZE: '1' }), /pushed-modified/);
  assert.equal(readWork(path.join(draftDir(), 'work')).content.html, ORIGINAL.html);
});

test('push が失敗したら error を記録し、もう一度は送らない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '変更' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  assert.match(me(['push', '--run', run, '--yes'], { FAKE_PUSH_FAIL: '1' }), /\| 結果 \| error \|/);
  assert.match(meFail(['push', '--run', run, '--yes']), /既に push/);
});

test('new → push で新規作成し、同名があれば断る', () => {
  assert.match(meFail(['new', '--workspace', WS, '--name', '秋のお知らせ']), /既にあります/);
  me(['new', '--workspace', WS, '--name', '冬のセール', '--subject', '冬のセール開催', '--mode', 'html']);
  const run = runOf(me(['plan', '--draft', '冬のセール']));
  assert.match(me(['push', '--run', run, '--yes']), /pushed/);
  const s = JSON.parse(fs.readFileSync(state, 'utf8'));
  assert.equal(s.templates.find((t) => t.name === '冬のセール').subject, '冬のセール開催');
  assert.match(meFail(['rollback', '--run', run]), /新規作成/);
});

test('テキスト版が空のテンプレートでも、テキスト版を足して push できる', () => {
  setRemote({ plaintext: null });
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  assert.equal(readWork(path.join(draftDir(), 'work')).meta.plaintextFile, undefined);
  me(['import', '--file', savePackage({ plaintext: '足したテキスト' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  assert.match(me(['push', '--run', run, '--yes']), /\| 結果 \| pushed \|/);
  assert.equal(remote().plaintext, '足したテキスト');
});

test('貼り付けで中身が変わった保存ファイルは取り込まない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const file = savePackage({ subject: '直した' });
  const pkg = JSON.parse(fs.readFileSync(file, 'utf8'));
  pkg.content.html = pkg.content.html.slice(0, -3);
  fs.writeFileSync(file, JSON.stringify(pkg));
  assert.match(meFail(['import', '--file', file]), /保存した時と違います/);
});

test('「コピー」の先頭に付く取り込みの依頼文は、取り込みで読み飛ばす', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const file = savePackage({ subject: '依頼文つき' });
  fs.writeFileSync(file, 'この内容を取り込んで、反映計画の表を出して\n\n' + fs.readFileSync(file, 'utf8') + '\n');
  me(['import', '--file', file]);
  assert.equal(readWork(path.join(draftDir(), 'work')).content.subject, '依頼文つき');
});

test('前置きが長すぎる・JSON が欠けた貼り付けは取り込まない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  const file = savePackage({ subject: '直した' });
  const body = fs.readFileSync(file, 'utf8');
  fs.writeFileSync(file, 'あ'.repeat(201) + body);
  assert.match(meFail(['import', '--file', file]), /余計な文/);
  fs.writeFileSync(file, body.slice(0, -40));
  assert.match(meFail(['import', '--file', file]), /読めません|形式が違います/);
});

test('新しい表を作った後は、古い表の実行フォルダでは push しない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '1回目' })]);
  const run1 = runOf(me(['plan', '--draft', '秋のお知らせ']));
  me(['import', '--file', savePackage({ subject: '2回目' })]);
  const run2 = runOf(me(['plan', '--draft', '秋のお知らせ']));
  assert.match(meFail(['push', '--run', run1, '--yes']), /新しい表/);
  assert.equal(fs.existsSync(path.join(run1, 'push.lock')), false);
  assert.match(me(['push', '--run', run2, '--yes']), /\| 結果 \| pushed \|/);
  assert.equal(remote().subject, '2回目');
});

test('plan の後に下書きを直してから push しても、その編集は消えない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '承認した件名' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  const work = readWork(path.join(draftDir(), 'work'));
  fs.writeFileSync(path.join(draftDir(), 'work', work.meta.htmlFile), '<p>後から直した</p>');
  assert.match(me(['push', '--run', run, '--yes']), /下書きはその内容のまま/);
  assert.equal(remote().subject, '承認した件名');
  assert.equal(remote().html, ORIGINAL.html);
  assert.equal(readWork(path.join(draftDir(), 'work')).content.html, '<p>後から直した</p>');
  assert.match(me(['plan', '--draft', '秋のお知らせ']), /後から直した/);
});

test('push の後に名前が変わっていたら切り戻さない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '変更' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  me(['push', '--run', run, '--yes']);
  setRemote({ name: '改名' });
  assert.match(me(['rollback', '--run', run, '--yes']), /conflict/);
});

test('plan の後に staged/ の YAML の名前を書き換えたら push しない', () => {
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ subject: '変更' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  const y = readWork(path.join(run, 'staged')).meta.yamlPath;
  fs.writeFileSync(y, fs.readFileSync(y, 'utf8').replace(/^name: .*$/m, 'name: ビジュアル'));
  assert.match(meFail(['push', '--run', run, '--yes']), /plan の時点から変わって/);
});

test('本文に置き換えの目印と同じ文字列があってもエディタが壊れない', () => {
  setRemote({ html: '<p>/*__LINT__*/ と "__DATA__"</p>' });
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  assert.equal(editorData().content.html, '<p>/*__LINT__*/ と "__DATA__"</p>');
  assert.match(fs.readFileSync(path.join(draftDir(), 'editor.html'), 'utf8'), /function lintMail/);
});

test('別のワークスペースの同名テンプレートで同じ下書きフォルダを使わない', () => {
  const s = JSON.parse(fs.readFileSync(state, 'utf8'));
  s.templates.push({ ...ORIGINAL, id: 'id-2', workspace: 'WS_別' });
  fs.writeFileSync(state, JSON.stringify(s));
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  assert.match(meFail(['open', '--workspace', 'WS_別', '--name', '秋のお知らせ']), /別のテンプレート/);
});

test('元が空のテキスト版は、切り戻しで空に戻る', () => {
  setRemote({ plaintext: null });
  me(['open', '--workspace', WS, '--name', '秋のお知らせ']);
  me(['import', '--file', savePackage({ plaintext: '足したテキスト' })]);
  const run = runOf(me(['plan', '--draft', '秋のお知らせ']));
  me(['push', '--run', run, '--yes']);
  assert.match(me(['rollback', '--run', run, '--yes']), /切り戻し: restored/);
  assert.equal(remote().plaintext, null);
});
