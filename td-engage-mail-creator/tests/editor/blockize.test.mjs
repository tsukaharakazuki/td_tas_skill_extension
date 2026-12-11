// HTML 型の変換待ち（reuse の既定）→ AI が書いた design.json → blockize の流れを確かめる。TD 接続は偽の tdx のみ。
import { test, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readJson, readWork, slugOf } from '../../scripts/lib/draft.mjs';
import { lintDesign, contentFromDesign } from '../../scripts/lib/blocks.mjs';
import { checkCoverage, decodeEntities, visibleHtml, plainText } from '../../scripts/lib/coverage.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ME = path.join(here, '..', '..', 'scripts', 'me.mjs');
const WS = '保存先';
const NAME = '変換して作るメール';
const ORIGINAL = { id: 'source-id', name: '元のメール', workspace: '元の WS', editorType: 'grapesjs', subject: '元の件名', preheader: '元のプレヘッダー', html: '<p>元</p>', plaintext: '元のTXT', updatedAt: '2026-12-01T00:00:00Z' };
const SUBJECT = '春のご案内 {{profile.first_name}} 様';
const PREHEADER = '新製品のご案内';
const TXT = 'TXT 原文 {{profile.first_name}}\n';
// 元の HTML。ヘッダー（ロゴ）・見出し・文章・ボタン・条件付きの文・配信停止。head・隠し要素・コメントは変換の対象外
const HTML = `<!DOCTYPE html><html><head><title>元の件名</title><style>.x{color:red}</style></head>
<body>
<!-- 元のコメント -->
<div style="display:none">隠しプレヘッダー文</div>
<table><tr><td><img src="https://example.test/logo.png" alt="ロゴ"></td></tr></table>
<h1>{{profile.first_name}} 様、春のご案内</h1>
<p>いつもご利用ありがとうございます。<br>新製品を発表しました。</p>
<p><a href="https://example.test/sale">詳しくはこちら</a></p>
{% if profile.vip %}<p>VIP 限定の特典があります。</p>{% endif %}
<p>配信停止は<a href="https://example.test/unsubscribe">こちら</a></p>
</body></html>`;
const INNER_BODY = HTML.slice(HTML.indexOf('<body>') + 6, HTML.indexOf('</body>'));

// AI が書く想定の設計データ（全部を正しく写した版）
const GOOD_DESIGN = {
  version: 1,
  settings: { bg: '#f4f5f7', contentBg: '#ffffff', text: '#1d2430', accent: '#1a5cd6', font: 'gothic', plaintext: null },
  blocks: [
    { id: 'b1', type: 'header', text: '', logoUrl: 'https://example.test/logo.png', logoAlt: 'ロゴ', logoWidth: 160, href: '', align: 'center', bg: '', color: '' },
    { id: 'b2', type: 'heading', text: '{{profile.first_name}} 様、春のご案内', level: '1', align: 'left', color: '' },
    { id: 'b3', type: 'text', text: 'いつもご利用ありがとうございます。\n新製品を発表しました。', align: 'left', color: '' },
    { id: 'b4', type: 'button', label: '詳しくはこちら', href: 'https://example.test/sale', align: 'center', bg: '', color: '#ffffff', radius: 4 },
    { id: 'b5', type: 'text', text: '{% if profile.vip %}VIP 限定の特典があります。{% endif %}', align: 'left', color: '' },
    { id: 'b6', type: 'footer', text: '', unsubscribeText: '配信停止は', unsubscribeLabel: 'こちら', unsubscribeUrl: 'https://example.test/unsubscribe', company: '', align: 'center', bg: '', color: '' },
  ],
};

let tmp; let state; let source; let log; let env;
beforeEach(() => {
  tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-blockize-'));
  state = path.join(tmp, 'state.json');
  source = path.join(tmp, 'source', 'response.json');
  log = path.join(tmp, 'calls.jsonl');
  fs.mkdirSync(path.dirname(source));
  fs.writeFileSync(state, JSON.stringify({ templates: [{ ...ORIGINAL }] }));
  const fake = path.join(tmp, 'fake-tdx.mjs');
  const code = fs.readFileSync(path.join(here, 'fake-tdx.mjs'), 'utf8').replace('const statePath =',
    "fs.appendFileSync(process.env.FAKE_LOG, JSON.stringify(process.argv.slice(2)) + '\\n');\nif (process.argv.includes('pull')) throw new Error('このテストでは pull 禁止');\nconst statePath =");
  fs.writeFileSync(fake, code, { mode: 0o755 });
  env = { ...process.env, TDX_BIN: fake, FAKE_STATE: state, FAKE_LOG: log };
  saveSource();
});
afterEach(() => { fs.rmSync(tmp, { recursive: true, force: true }); });

function fixture(patch = {}) {
  return [{ data: { id: ORIGINAL.id, type: 'emailTemplates', attributes: {
    name: ORIGINAL.name, workspaceId: 'source-workspace-id', editorType: 'grapesjs', htmlTemplate: HTML,
    subjectTemplate: SUBJECT, preheaderTemplate: PREHEADER, plaintextTemplate: TXT, templateVariables: [], ...patch,
  } } }];
}
function saveSource(patch) { fs.writeFileSync(source, JSON.stringify(fixture(patch))); }
const me = (args) => execFileSync(process.execPath, [ME, ...args, '--base', tmp], { env, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
const fail = (args) => { try { me(args); } catch (e) { return e.stderr; } return assert.fail('失敗するはずが成功した'); };
const reuse = (extra = []) => ['reuse', '--source', source, '--workspace', WS, '--name', NAME, ...extra];
const slug = slugOf(NAME);
const dir = () => path.join(tmp, 'mail-edit', slug);
const work = () => path.join(dir(), 'work');
const draft = () => readJson(path.join(dir(), 'draft.json'));
const remoteState = () => readJson(state);
const calls = () => fs.existsSync(log) ? fs.readFileSync(log, 'utf8').trim().split('\n').map((s) => JSON.parse(s)) : [];
const runOf = (out) => /push --run "([^"]+)"/.exec(out)[1];
const writeDesign = (design) => fs.writeFileSync(path.join(dir(), 'design.json'), JSON.stringify(design, null, 2));
const blockize = () => ['blockize', '--draft', slug];
function snapshot(folder) {
  return Object.fromEntries(fs.readdirSync(folder, { withFileTypes: true }).flatMap((entry) => {
    const p = path.join(folder, entry.name);
    return entry.isDirectory() ? Object.entries(snapshot(p)).map(([f, bytes]) => [path.join(entry.name, f), bytes]) : [[entry.name, fs.readFileSync(p).toString('base64')]];
  }));
}

test('reuse の既定: 完成HTMLだけの元は変換待ち（HTML型・エディタなし・design.json なし）で、手順を案内する', () => {
  const out = me(reuse());
  assert.match(out, /変換待ち/);
  assert.match(out, /blockize --base/);
  assert.match(out, new RegExp(`--draft "${slug}"`));
  const d = draft();
  assert.equal(d.mode, 'html');
  assert.equal(d.pendingBlocks, true);
  assert.equal(readWork(work()).content.html, HTML);
  assert.equal(fs.existsSync(path.join(dir(), 'editor.html')), false);
  assert.equal(fs.existsSync(path.join(dir(), 'design.json')), false);
  assert.equal(calls().some((a) => a.includes('pull')), false);
});

test('reuse の既定: Beefree の完成HTMLだけ（構造なし）も変換待ちになる', () => {
  saveSource({ editorType: 'beefree', beefreeJson: { page: { rows: [{ untrusted: 'これは実行しない' }] } } });
  assert.match(me(reuse()), /変換待ち/);
  assert.equal(draft().pendingBlocks, true);
  assert.equal(draft().source.editorType, 'beefree');
});

test('変換待ちの下書きは、editor・plan・import・--to blocks で先に進めない', () => {
  me(reuse());
  assert.match(fail(['editor', '--draft', slug]), /変換待ち/);
  assert.match(fail(['plan', '--draft', slug]), /変換待ち/);
  assert.match(fail(['mode', '--draft', slug, '--to', 'blocks', '--force']), /変換待ち/);
  assert.equal(fs.existsSync(path.join(dir(), 'editor.html')), false);
  assert.equal(calls().some((a) => a.includes('--dry-run')), false);
});

test('blockize: design.json が無ければ何も書かずに止まる', () => {
  me(reuse());
  const before = snapshot(dir());
  assert.match(fail(blockize()), /design\.json がありません/);
  assert.deepEqual(snapshot(dir()), before);
});

test('blockize: 文言・リンク・画像・差し込みが欠けたら、何も書かずに全件示して止まる', () => {
  me(reuse());
  const lossy = structuredClone(GOOD_DESIGN);
  lossy.blocks = lossy.blocks.filter((b) => b.type !== 'header' && b.id !== 'b5'); // 画像（ロゴ）と条件付きの文を落とす
  lossy.blocks.find((b) => b.type === 'footer').unsubscribeUrl = 'https://example.test/other';
  lossy.blocks.find((b) => b.type === 'text').text = '新製品を発表しました。';
  writeDesign(lossy);
  const before = snapshot(dir());
  const err = fail(blockize());
  assert.match(err, /何も書いていません/);
  assert.match(err, /元にあって変換後に無い文言/);
  assert.match(err, /いつもご利用ありがとうございます。/);
  assert.match(err, /元にあって変換後に無いリンク/);
  assert.match(err, /https:\/\/example\.test\/unsubscribe/);
  assert.match(err, /元にあって変換後に無い画像/);
  assert.match(err, /元にあって変換後に無い差し込み/);
  assert.deepEqual(snapshot(dir()), before);
  assert.equal(draft().mode, 'html');
});

test('blockize: 設計データの形式が違えば止まり、html 型のまま何も書かない', () => {
  me(reuse());
  writeDesign({ version: 2, blocks: [] });
  const before = snapshot(dir());
  assert.match(fail(blockize()), /設計データ（design.json）の形式が違います/);
  assert.deepEqual(snapshot(dir()), before);
});

test('blockize: html ブロックに文書全体のタグを入れると止まる（表の中に入れられない）', () => {
  me(reuse());
  const bad = structuredClone(GOOD_DESIGN);
  bad.blocks.push({ id: 'b7', type: 'html', html: '<html><body><p>x</p></body></html>', padded: false });
  writeDesign(bad);
  assert.match(fail(blockize()), /入れられません/);
  assert.equal(draft().mode, 'html');
});

test('blockize: 正しく写した設計データで、ブロック型に変換し、元 HTML は history に残り、TXT は保持される', () => {
  me(reuse());
  writeDesign(GOOD_DESIGN);
  const out = me(blockize());
  assert.match(out, /ブロック型に変換しました/);
  assert.match(out, /欠けはありませんでした/);
  assert.match(out, /settings\.plaintext に保持/);
  const d = draft();
  assert.equal(d.mode, 'blocks');
  assert.equal(d.pendingBlocks, false);
  const design = readJson(path.join(dir(), 'design.json'));
  assert.equal(design.settings.plaintext, TXT);
  const content = readWork(work()).content;
  assert.equal(content.subject, SUBJECT);
  assert.equal(content.preheader, PREHEADER);
  assert.equal(content.plaintext, TXT);
  assert.equal(content.html, contentFromDesign(design, SUBJECT).html);
  assert.match(content.html, /https:\/\/example\.test\/sale/);
  const history = fs.readdirSync(path.join(dir(), 'history')).find((n) => n.endsWith('-before-blockize'));
  assert.ok(history, '元の work/ を history に残す');
  assert.equal(fs.readFileSync(path.join(dir(), 'history', history, 'email.html'), 'utf8'), HTML);
  const editor = fs.readFileSync(path.join(dir(), 'editor.html'), 'utf8');
  assert.ok(JSON.parse(/var DATA = (.*);\n/.exec(editor)[1]).design, 'エディタはブロック型のデータで開く');
  assert.equal(calls().some((a) => a.includes('pull')), false);
});

test('blockize: 変換後のブロック型は、そのまま plan → push で新規1件として登録できる', () => {
  me(reuse());
  writeDesign(GOOD_DESIGN);
  me(blockize());
  const run = runOf(me(['plan', '--draft', slug]));
  assert.equal(readJson(path.join(run, 'plan.json')).decision, 'ready');
  assert.match(me(['push', '--run', run, '--yes']), /pushed/);
  assert.equal(remoteState().templates.length, 2);
  const saved = remoteState().templates[1];
  assert.equal(saved.name, NAME);
  assert.match(saved.html, /詳しくはこちら/);
  assert.equal(saved.plaintext, TXT);
  assert.deepEqual(remoteState().templates[0], ORIGINAL);
});

test('blockize: 原文を 1 つの html ブロックに入れれば、欠けの検査を通る（最後の手段）', () => {
  me(reuse());
  writeDesign({ version: 1, settings: { plaintext: null }, blocks: [{ id: 'b1', type: 'html', html: INNER_BODY, padded: false }] });
  const out = me(blockize());
  assert.match(out, /ブロック型に変換しました/);
  assert.match(out, /html ブロックを 1 個残しました/);
  assert.match(readWork(work()).content.html, /https:\/\/example\.test\/unsubscribe/);
});

test('blockize: 変換済みの下書きをもう一度 blockize しても止まる', () => {
  me(reuse());
  writeDesign(GOOD_DESIGN);
  me(blockize());
  assert.match(fail(blockize()), /既にブロック型/);
});

test('blockize: HTML 型を明示して作った下書きは変換待ちではないので、変換しない', () => {
  me(reuse(['--mode', 'html']));
  writeDesign(GOOD_DESIGN);
  const before = snapshot(dir());
  assert.match(fail(blockize()), /変換待ちではありません/);
  assert.deepEqual(snapshot(dir()), before);
});

test('mode --to html で変換待ちをやめると、HTML のまま編集できる（エディタを作る）', () => {
  me(reuse());
  const out = me(['mode', '--draft', slug, '--to', 'html']);
  assert.match(out, /HTML 型に切り替えました/);
  assert.doesNotMatch(out, /null/);
  const d = draft();
  assert.equal(d.mode, 'html');
  assert.equal(d.pendingBlocks, false);
  const editor = fs.readFileSync(path.join(dir(), 'editor.html'), 'utf8');
  assert.equal(JSON.parse(/var DATA = (.*);\n/.exec(editor)[1]).content.html, HTML);
});

test('検査（coverage）: 空白・エンティティ・非表示・head は比べず、文言と差し込みの欠けは見つける', () => {
  assert.equal(decodeEntities('&amp;&lt;&#x41;&#65;&unknown;&constructor;'), '&<AA&unknown;&constructor;');
  // 空白・エンティティの違いは欠けにしない
  assert.deepEqual(checkCoverage('<p>A&amp;B   C</p>', '<p>A&amp;B C</p>').missing, { text: [], links: [], images: [], liquid: [] });
  // 非表示・head・style・コメントは元にあっても比べない
  assert.deepEqual(checkCoverage('<head><title>件名</title></head><div style="display:none">隠し</div><!-- x --><p>本文</p>', '<p>本文</p>').missing.text, []);
  // 文言が変わったら欠けとして原文の行を返す
  assert.deepEqual(checkCoverage('<p>新製品です</p>', '<p>新商品です</p>').missing.text, ['新製品です']);
  // リンク・画像・差し込み（個数）
  const c = checkCoverage('<p><a href="https://a.test/x?a=1&amp;b=2">x</a><img src="https://a.test/i.png">{{ n }}{{ n }}</p>', '<p><a href="https://a.test/x?a=1&b=2">x</a>{{ n }}</p>');
  assert.deepEqual(c.missing.links, []);
  assert.deepEqual(c.missing.images, ['https://a.test/i.png']);
  assert.deepEqual(c.missing.liquid, ['{{ n }}（元 2 個・変換後 1 個）']);
  assert.match(plainText('<p>a<br>b</p>'), /a\nb/);
  assert.doesNotMatch(visibleHtml('<p style="display: none">x</p>'), /x/);
});

test('lint: html ブロックの文書全体タグは error、<style> は warn', () => {
  const doc = { version: 1, blocks: [{ id: 'b1', type: 'html', html: '<body>x</body>', padded: false }] };
  assert.equal(lintDesign(doc).find((c) => c.code === 'html-structure').level, 'error');
  const style = { version: 1, blocks: [{ id: 'b1', type: 'html', html: '<style>p{}</style><p>x</p>', padded: false }] };
  assert.equal(lintDesign(style).find((c) => c.code === 'html-style').level, 'warn');
  assert.equal(lintDesign({ version: 1, blocks: [{ id: 'b1', type: 'html', html: '<p style="margin:0">x</p>', padded: false }] }).length, 0);
});
