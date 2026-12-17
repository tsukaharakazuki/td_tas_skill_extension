#!/usr/bin/env node
// Engage メールの簡易エディタ。下書きを作る → エディタで直す → 取り込む → plan → 承認 → push。
//
//   node me.mjs open    --workspace <WS> --name <テンプレート名> [--force]
//   node me.mjs new     --workspace <WS> --name <テンプレート名> [--subject <件名>] [--mode blocks|html] [--html-file <path>] [--force]
//                       （既定はブロック型。--html-file を付けると HTML 型）
//   node me.mjs reuse   --source <保存済み full JSON> --workspace <WS> [--name <新名>] [--mode html|blocks] [--subject <件名>]
//                       （Beefreeの行・モジュールがあれば中身入りblocks。完成HTMLだけなら変換待ち（HTML型・エディタなし）。
//                         名前省略は <元>-copy-<YYYYMMDD>。--mode html は HTML 型を明示したときだけ）
//   node me.mjs blockize --draft <下書き名>         （変換待ちの HTML を、AI が書いた design.json でブロック型にし、エディタを開く。欠けがあれば何も書かない）
//   node me.mjs import  --file <下書き名>.mail.json [--force]
//   node me.mjs editor  --draft <下書き名>          （AI が work/・design.json を直した後、エディタを作り直す）
//   node me.mjs mode    --draft <下書き名> --to <blocks|html> [--force]
//   node me.mjs list
//   node me.mjs find    --id <エディタID> [--base <作業フォルダ>]   （エディタ ID から下書きを探す。別のチャットで続きを開くとき）
//   node me.mjs plan    --draft <下書き名>
//   node me.mjs push    --run <実行フォルダ> [--yes]
//   node me.mjs rollback --run <実行フォルダ> [--yes]
//   node me.mjs check                                （配置の版と部品の確認。書き込みなし。古い me.mjs はこのコマンドを知らない）
//
// 下書きは --base で指定したフォルダ（既定は実行したフォルダ）の mail-edit/ に置く。Skill では --base に案件フォルダ（CASE_DIR）を渡す。
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { openDraft, newDraft, reuseDraft, importPackage, rebuildEditor, listDrafts, setMode, blockizeDraft, findDraftById } from './lib/drafts.mjs';
import { makePlan, push, rollback } from './lib/publish.mjs';
import { planMarkdown, resultMarkdown, rollbackMarkdown, writeMd } from './lib/report.mjs';

function parseArgs(argv) {
  const [cmd, ...rest] = argv;
  const opt = {};
  for (let i = 0; i < rest.length; i += 1) {
    const m = /^--([a-z-]+)$/.exec(rest[i]);
    if (!m) throw new Error(`引数が読めません: ${rest[i]}`);
    const key = m[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase());
    if (['yes', 'force'].includes(key)) opt[key] = true;
    else { opt[key] = rest[i + 1]; i += 1; }
  }
  return { cmd, opt };
}

const need = (opt, ...keys) => keys.forEach((k) => { if (!opt[k]) throw new Error(`--${k.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)} を指定してください。`); });

function printConversion(conversion) {
  if (!conversion || !Array.isArray(conversion.map)) return;
  const cell = (s) => String(s || '').replace(/\|/g, '\\|').replace(/[\r\n]+/g, ' ');
  console.log('| 元の行・要素 | ブロック | ID | 引き継ぎ・近似の注意 |\n|---|---|---|---|');
  for (const row of conversion.map) console.log(`| ${cell(row.source)} | ${cell(row.block)} | ${cell(row.id)} | ${cell(row.note)} |`);
}

function printOpened(r, verb) {
  if (r.pending) {
    // 変換待ち: エディタは作らない。AI が元の HTML を読んで design.json を書き、blockize を実行する
    const base = path.dirname(path.dirname(r.dir));
    console.log(`${verb}: ${r.slug}（HTML 型の変換待ち。エディタはまだ作っていません）`);
    console.log(`元の HTML: ${path.join(r.dir, 'work')}`);
    console.log(`次の手順: 元の HTML を読み、${path.join(r.dir, 'design.json')} を書いてから、次を実行する（書き方は references/html-to-blocks.md）`);
    console.log(`  node "${fileURLToPath(import.meta.url)}" blockize --base "${base}" --draft "${r.slug}"`);
    r.notes.forEach((n) => console.log(`注意: ${n}`));
    return;
  }
  console.log(`${verb}: ${r.slug}（${r.mode === 'blocks' ? 'ブロック型' : 'HTML 型'}）`);
  console.log(`エディタ: ${r.editor}`);
  if (r.editorId) console.log(`エディタID: ${r.editorId}`);
  console.log(`下書き:   ${path.join(r.dir, 'work')}`);
  if (r.inspection) {
    const i = r.inspection;
    console.log(`取得確認: 件名 ${JSON.stringify(i.subjectTemplate)} / ${i.beefreeJson.rows}行・${i.beefreeJson.modules}モジュール / 判定 ${i.decision}`);
  }
  printConversion(r.conversion);
  r.notes.forEach((n) => console.log(`注意: ${n}`));
}

// 「SKILL.md は新しいがスクリプトは古い」状態を止めるための確認。何も書き込まない。
// features はこの版の me.mjs が持つ機能。SKILL.md はこれを前提に手順を書いている。
const FEATURES = ['reuse-beefree-blocks', 'html-to-blocks', 'reuse-auto-name', 'inspect', 'liquid-css-safe', 'work-output-guard', 'draft-save', 'editor-id', 'preview-inline-edit', 'renderer-v2', 'restore-beefree-css'];
function checkInstall() {
  const scripts = path.dirname(fileURLToPath(import.meta.url));
  const skill = path.dirname(scripts);
  const manifest = fs.readFileSync(path.join(skill, 'setup', 'manifest.txt'), 'utf8').split('\n').map((s) => s.trim()).filter((s) => s && !s.startsWith('#'));
  const missing = manifest.filter((rel) => !fs.existsSync(path.join(skill, rel)) || fs.statSync(path.join(skill, rel)).size === 0);
  const required = ['scripts/beefree_to_design.py', 'scripts/extract_email.py', 'scripts/lib/drafts.mjs', 'scripts/restore_beefree_css.py', 'scripts/lib/blocks-v1.mjs'].filter((rel) => !manifest.includes(rel));
  const py = spawnSync('python3', ['--version'], { encoding: 'utf8' });
  const python = py.status === 0 ? `${py.stdout || py.stderr}`.trim() : null;
  const ok = !missing.length && !required.length && Boolean(python);
  return { ok, features: FEATURES, node: process.version, python, missing, manifest_lacks: required };
}

const commands = {
  check() {
    const r = checkInstall();
    console.log(JSON.stringify(r, null, 2));
    if (!r.ok) {
      console.error('エラー: 配置が不完全か古い版です。SKILL.md とスクリプトを一部だけ合わせず、リポジトリの最新版にフォルダごと置き換えてください。');
      process.exit(1);
    }
  },
  open(base, o) { need(o, 'workspace', 'name'); printOpened(openDraft(base, o), '下書きを作りました'); },
  new(base, o) { need(o, 'workspace', 'name'); printOpened(newDraft(base, o), '新規の下書きを作りました'); },
  reuse(base, o) { need(o, 'source', 'workspace'); printOpened(reuseDraft(base, o), '流用して別名の新規下書きを作りました'); },
  blockize(base, o) {
    need(o, 'draft');
    const r = blockizeDraft(base, { slug: o.draft });
    console.log(`ブロック型に変換しました: ${r.slug}`);
    console.log(`エディタ: ${r.editor}`);
    console.log(`検査: 文言 ${r.coverage.text} 行・リンク ${r.coverage.links} 件・画像 ${r.coverage.images} 件・差し込み ${r.coverage.liquid} 個を元と比べ、欠けはありませんでした。`);
    printConversion(r.conversion);
    r.warnings.forEach((w) => console.log(`注意: ${w}`));
  },
  import(base, o) {
    need(o, 'file');
    const r = importPackage(base, o);
    const d = r.diff;
    console.log(`取り込みました: ${r.slug}（件名 ${d.subject.changed ? '変更' : '同じ'}・プレヘッダー ${d.preheader.changed ? '変更' : '同じ'}・HTML ${d.html.changed ? '変更' : '同じ'}・テキスト版 ${d.plaintext.changed ? '変更' : '同じ'}）`);
    if (r.backup) console.log(`取り込む前の下書き: ${r.backup}`);
    if (r.copies.length) console.log(`注意: この下書きには複製（${r.copies.join('、')}）があります。複製した側の editor.html で編集した内容も、この下書きに入ります。どちらの画面で編集したかを利用者に確かめてください。違っていたら、上の「取り込む前の下書き」から戻せます。`);
    if (r.rerendered) console.log('古い版のエディタで作った内容なので、今の版で HTML を作り直して取り込みました（表示される文・テキスト版は同じ）。');
    console.log(`エディタID: ${r.editorId}（保存 ${r.saves} 回目）`);
    console.log(`エディタ: ${r.editor}`);
    console.log(r.intent === 'save'
      ? '下書きとして保存しました（plan・push はしていません）。エディタを開き直して続きを編集できます。'
      : '次は plan で push の計画を作ってください。');
  },
  editor(base, o) {
    need(o, 'draft');
    const r = rebuildEditor(base, { slug: o.draft });
    if (r.rerendered) console.log('design.json から HTML とテキスト版を作り直しました。');
    console.log(`エディタを作り直しました: ${r.editor}`);
  },
  mode(base, o) {
    need(o, 'draft', 'to');
    const r = setMode(base, { slug: o.draft, to: o.to, force: o.force });
    console.log(r.changed ? `${o.to === 'blocks' ? 'ブロック型' : 'HTML 型'}に切り替えました${r.backup ? `（切り替え前: ${r.backup}）` : ''}。` : '既にその型です。');
    console.log(`エディタ: ${r.editor}`);
  },
  list(base) {
    const rows = listDrafts(base);
    if (!rows.length) { console.log('下書きはありません。'); return; }
    console.log('| 下書き | エディタID | テンプレート | ワークスペース | 種別 | 状態 | 最後の保存 | 最後の push |\n|---|---|---|---|---|---|---|---|');
    rows.forEach((r) => console.log(`| ${r.slug} | ${r.editorId} | ${r.templateName} | ${r.workspace} | ${r.kind} | ${r.state} | ${r.lastSave || '-'} | ${r.lastPush ? `${r.lastPush.at} ${r.lastPush.status}` : '-'} |`));
  },
  find(base, o) {
    need(o, 'id');
    const hits = findDraftById(base, o.id);
    if (!hits.length) { console.log(`エディタID ${o.id} の下書きは、${base} の下に見つかりません。`); process.exitCode = 1; return; }
    console.log('| 案件フォルダ（--base） | 下書き | テンプレート | ワークスペース | 型 | 最後の保存 |\n|---|---|---|---|---|---|');
    hits.forEach((h) => console.log(`| ${h.base} | ${h.slug}${h.moved ? `（複製・改名。元の名前: ${h.moved}）` : ''} | ${h.templateName} | ${h.workspace} | ${h.mode} | ${h.lastSave || '-'} |`));
    if (hits.length > 1) console.log('同じ ID が複数あります（下書きフォルダをコピーした等）。どれを開くか利用者に確かめてください。');
    else if (hits[0].moved) console.log(`\nこの下書きは、フォルダの名前が変わっているので開けません。フォルダ名を「${hits[0].moved}」に戻してから editor を実行してください。`);
    else console.log(`\n開くには: node <me.mjs> editor --base "${hits[0].base}" --draft "${hits[0].slug}"`);
  },
  plan(base, o) {
    need(o, 'draft');
    const p = makePlan(base, { slug: o.draft });
    process.stdout.write(writeMd(p.runDir, 'plan.md', planMarkdown(p)));
    if (p.decision === 'ready') console.log(`\n承認後に実行: node <me.mjs> push --run "${p.runDir}" --yes`);
  },
  push(base, o) {
    need(o, 'run');
    const r = push(base, o);
    if (r.status === 'needs-approval') { console.log('--yes が無いので送っていません。plan.md を見せて承認を得てから --yes を付けてください。'); return; }
    process.stdout.write(writeMd(o.run, 'result.md', resultMarkdown(r, o.run)));
  },
  rollback(base, o) {
    need(o, 'run');
    const r = rollback(base, o);
    if (r.status === 'needs-approval') { process.stdout.write(rollbackMarkdown(r.diff)); return; }
    console.log(`切り戻し: ${r.status}${r.note ? `（${r.note}）` : ''}`);
  },
};

try {
  const { cmd, opt } = parseArgs(process.argv.slice(2));
  if (!commands[cmd]) throw new Error(`使い方: node me.mjs <check|open|new|reuse|blockize|import|editor|mode|list|find|plan|push|rollback> ...（先頭のコメントを参照）`);
  if (opt.run) opt.run = path.resolve(opt.run);
  commands[cmd](path.resolve(opt.base || '.'), opt);
} catch (e) {
  console.error(`エラー: ${e.message}`);
  process.exit(1);
}
