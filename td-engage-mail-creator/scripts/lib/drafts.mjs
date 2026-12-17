// 下書きを作る・取り込む・一覧する（Engage には書き込まない）
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { ROOT, sha, stamp, slugOf, cutName, movedFrom, draftDir, readJson, writeJson, readWork, writeWork, createWork, baseShaOf, editorIdOf } from './draft.mjs';
import { showTemplate, pullTemplate } from './tdx.mjs';
import { buildEditor } from './editor.mjs';
import { summarize } from './diff.mjs';
import { contentSum } from './checks.mjs';
import { defaultDesign, contentFromDesign, lintDesign, RENDERER } from './blocks.mjs';
import { hasDesign, renderInto, renderedContent, assertDesign, syncFromDesign, syncProblem, remoteDesign, dropDesign, editState, readDesign, legacyRenderMatches } from './design.mjs';
import { checkCoverage, hasMissing } from './coverage.mjs';

// HTML の変換待ち（pendingBlocks）の下書きはエディタを作らない。AI が design.json を書いて blockize するまで、HTML 型としても登録させない
const PENDING_HINT = 'この下書きは HTML の変換待ちです。AI が work/ の HTML を読んで design.json を書き、blockize でブロック型にしてください（書き方は references/html-to-blocks.md）。HTML のまま進めるなら mode --to html。';

const here = path.dirname(fileURLToPath(import.meta.url));
const STARTER = path.join(here, '..', '..', 'assets', 'starter.html');

// 同じ下書きを開き直す・作り直すときも、エディタ ID と保存履歴は引き継ぐ。
// lastImport は引き継がない（古い画面からの取り込みを同じ編集セッションとみなさないため）。
const keepEditorHistory = (dir) => {
  const file = path.join(dir, 'draft.json');
  if (!fs.existsSync(file)) return {};
  const { editorId, saves } = readJson(file);
  return { ...(editorId ? { editorId } : {}), ...(Array.isArray(saves) ? { saves } : {}) };
};

function assertEditable(remote) {
  if (remote.editorType === 'beefree') {
    throw new Error(`「${remote.name}」は Beefree（ビジュアルエディタ）のテンプレートなので、open で直接編集しません。元を残して流用するなら、保存済みの full JSON レスポンスを --source に渡し、reuse --workspace <保存先> --name <元と異なる新しい名前> で別名のブロック型へ近似変換してください（構造がない場合は保存済みHTMLを使います）。元のビジュアル設計を編集する場合は Engage の画面を使ってください。`);
  }
}

// 未 push の編集が残っている下書きは、--force なしでは作り直さない
function guardExisting(dir, { force, workspace, name }) {
  const file = path.join(dir, 'draft.json');
  if (!fs.existsSync(file)) return;
  const draft = readJson(file);
  if (draft.templateName !== name || draft.workspace !== workspace) {
    const copied = movedFrom(draft, path.basename(dir)) ? `「${draft.slug}」の複製か、改名したもので、` : '';
    throw new Error(`下書きフォルダ「${path.basename(dir)}」は、${copied}別のテンプレート（${draft.workspace} / ${draft.templateName}）が使っています。先にそちらを片付けるか、名前を変えてください。`);
  }
  if (force) return;
  const now = sha(readWork(path.join(dir, 'work')).content);
  if (now !== baseShaOf(draft) || (draft.mode === 'blocks' && syncProblem(dir))) {
    throw new Error(`下書き「${draft.slug}」に、まだ push していない編集があります。作り直すとその編集は消えます（runs/ の記録は残ります）。作り直すなら --force を付けてください。`);
  }
}

// 作り直すとき、直前の work/（ブロック型なら design.json も）を history/ に退避する
function backupWork(dir, label) {
  const work = path.join(dir, 'work');
  if (!fs.existsSync(work)) return null;
  const dest = path.join(dir, 'history', `${stamp()}-${label}`);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.cpSync(work, dest, { recursive: true });
  if (hasDesign(dir)) fs.copyFileSync(path.join(dir, 'design.json'), path.join(dest, 'design.json'));
  return dest;
}

// 新しい work/ ができてから、古い work/ を history/ に退避して入れ替える（途中で失敗しても work/ が消えない）
function swapWork(dir, fresh, label) {
  backupWork(dir, label);
  fs.rmSync(path.join(dir, 'work'), { recursive: true, force: true });
  fs.renameSync(fresh, path.join(dir, 'work'));
}

export function openDraft(base, { workspace, name, force }) {
  const remote = showTemplate(workspace, name);
  if (!remote) throw new Error(`ワークスペース「${workspace}」にテンプレート「${name}」が見つかりません。新しく作るなら new を使ってください。`);
  assertEditable(remote);
  const slug = slugOf(name);
  const dir = path.join(base, ROOT, slug);
  guardExisting(dir, { force, workspace, name });
  const fresh = path.join(dir, `.work-${stamp()}`);
  try {
    pullTemplate(workspace, name, fresh);
    readWork(fresh);
  } catch (e) {
    fs.rmSync(fresh, { recursive: true, force: true });
    throw e;
  }
  swapWork(dir, fresh, 'before-open');
  const pulled = readWork(path.join(dir, 'work')).content;
  const notes = sha(pulled) === sha(remote.content) ? [] : ['取得の途中で Engage 側が変わった可能性があります。もう一度 open してください。'];
  // このスキルのブロック型で push した版のままなら、ブロック型で開く（それ以外は HTML 型）
  const design = remoteDesign(dir, sha(remote.content));
  const ref = { id: remote.id, updatedAt: remote.updatedAt, sha: sha(remote.content) };
  if (design) {
    const local = renderInto(dir, design, pulled);
    ref.localSha = sha(local);
    notes.push('このスキルのブロック型で作った版なので、ブロック型のエディタで開きます。');
  } else {
    dropDesign(dir, path.join(dir, 'history', `${stamp()}-before-open-design`));
  }
  writeJson(path.join(dir, 'draft.json'), { slug, workspace, templateName: name, mode: design ? 'blocks' : 'html', openedAt: new Date().toISOString(), remote: ref, ...keepEditorHistory(dir) });
  const built = buildEditor(dir);
  return { slug, dir, mode: design ? 'blocks' : 'html', editor: built.path, editorId: built.editorId, notes };
}

export function newDraft(base, { workspace, name, subject, htmlFile, mode, force }) {
  if (mode === 'blocks' && htmlFile) throw new Error('--mode blocks と --html-file は同時に指定できません。HTML を取り込むなら --mode html を使ってください。');
  if (showTemplate(workspace, name)) throw new Error(`「${name}」は既にあります。編集するなら open を使ってください。`);
  const slug = slugOf(name);
  const dir = path.join(base, ROOT, slug);
  guardExisting(dir, { force, workspace, name });
  if (fs.existsSync(path.join(dir, 'draft.json')) && !force) throw new Error(`下書き「${slug}」が既にあります。作り直すなら --force を付けてください。`);
  if (mode && !['blocks', 'html'].includes(mode)) throw new Error('--mode は blocks か html を指定してください。');
  const kind = htmlFile || mode === 'html' ? 'html' : 'blocks';
  const html = kind === 'html' ? fs.readFileSync(htmlFile || STARTER, 'utf8') : '';
  const kept = keepEditorHistory(dir);
  const fresh = path.join(dir, `.work-${stamp()}`);
  createWork(fresh, { workspace, name, subject: subject || name, html, plaintext: '' });
  swapWork(dir, fresh, 'before-new');
  dropDesign(dir, null);
  fs.rmSync(path.join(dir, 'design-remote.json'), { force: true });
  if (kind === 'blocks') renderInto(dir, defaultDesign());
  writeJson(path.join(dir, 'draft.json'), { slug, workspace, templateName: name, mode: kind, openedAt: new Date().toISOString(), remote: null, ...kept });
  const built = buildEditor(dir);
  return { slug, dir, mode: kind, editor: built.path, editorId: built.editorId, notes: [] };
}

// 判定と変換は固定のPythonスクリプトのみで行う（フィールド名の手書き推測をしない）。
function pythonJson(script, args) {
  const r = spawnSync('python3', ['-I', path.join(here, '..', script), ...args], { encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  if (r.error || r.status !== 0) {
    throw new Error(`保存済みレスポンスから流用できません。${r.error?.message || (r.stderr || '').trim()}`);
  }
  try { return JSON.parse(r.stdout); } catch {
    throw new Error('変換スクリプトの出力形式が不正です。既存の下書きは変更していません。');
  }
}

// 既定: Beefreeに行・モジュールがあれば中身入りblocks。それ以外は完成HTMLからhtml。
// work/・メタデータ・エディタを一時フォルダで完成させ、新規フォルダへまとめて移す。
export function reuseDraft(base, { workspace, name, source, mode, subject }) {
  workspace = (workspace || '').trim();
  if (!workspace || !source) throw new Error('--source / --workspace を指定してください。');
  if (mode && !['html', 'blocks'].includes(mode)) throw new Error('--mode は blocks か html を指定してください。');
  const response = path.resolve(source);
  const inspection = pythonJson('beefree_to_design.py', [response, '--inspect']);
  if (inspection.decision === 'stop') throw new Error('保存済みレスポンスから流用できません。beefreeJson の行・モジュールと完成HTMLを確認できません。元の画面から HTML をエクスポートしてください（Beefree JSON の完全再現はしません）。');
  // Beefree の行・モジュールは固定スクリプトで変換する（blocks）。完成HTMLだけの元（grapesjs・構造のないBeefree）は、
  // AI が HTML を読んで design.json を書く変換待ち（pending）にする。HTML 型は mode html を明示したときだけ。
  const blocks = mode !== 'html' && inspection.decision === 'blocks';
  const pending = mode !== 'html' && !blocks;
  const root = path.join(base, ROOT);
  if (name !== undefined) {
    name = name.trim();
    if (!name) throw new Error('--name は空にできません。');
    if (showTemplate(workspace, name)) throw new Error(`「${name}」は既にあります。流用では元と異なる未使用の名前を指定してください。`);
  } else {
    if (typeof inspection.name !== 'string' || !inspection.name.trim()) throw new Error('元の名前がないため --name を指定してください。');
    const d = new Date();
    const day = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
    const prefix = `${cutName(inspection.name.trim(), 55)}-copy-${day}`;
    for (let n = 1; n <= 20; n += 1) {
      const candidate = n === 1 ? prefix : `${prefix}-${n}`;
      if (!fs.existsSync(path.join(root, slugOf(candidate))) && !showTemplate(workspace, candidate)) { name = candidate; break; }
    }
    if (!name) throw new Error('仮名候補が使用済みです。別の --name を指定してください。');
  }
  const slug = slugOf(name);
  const dir = path.join(root, slug);
  const assertNew = () => {
    if (fs.existsSync(dir)) throw new Error(`下書きフォルダ「${slug}」が既にあります。既存の下書きは上書きしません。別の新しい名前を指定してください。`);
  };
  assertNew();
  fs.mkdirSync(root, { recursive: true });
  const staged = fs.mkdtempSync(path.join(root, '.reuse-'));
  const work = path.join(staged, 'work');
  try {
    let conversion;
    let design;
    const extra = subject === undefined ? [] : ['--subject', subject];
    if (blocks) {
      conversion = pythonJson('beefree_to_design.py', [response, '--output', path.join(staged, 'design.json')]);
      design = readJson(path.join(staged, 'design.json'));
      assertDesign(design);
      if (!design.blocks.length) throw new Error('変換結果のブロックが空です。雛形で置き換えず停止しました。');
      const generated = path.join(staged, 'converted.html');
      fs.writeFileSync(generated, contentFromDesign(design, subject ?? inspection.subjectTemplate).html);
      extra.push('--converted-html', generated);
    }
    pythonJson('extract_email.py', ['draft', response, '--output-dir', work, '--workspace', workspace, '--name', name, ...extra]);
    const { meta, content } = readWork(work);
    const report = readJson(path.join(work, 'draft-report.json'));
    if (meta.name !== name || meta.workspace !== workspace || meta.editorType !== 'grapesjs'
      || !content.subject.trim() || !content.html.trim() || (meta.plaintextFile && content.plaintext === null)
      || report.name !== name || report.workspace !== workspace || report.editor_type !== 'grapesjs'
      || !Array.isArray(report.warnings) || !Array.isArray(report.files)
      || !report.files.every((f) => fs.existsSync(path.join(work, f)))) {
      throw new Error('生成した下書きの本文・保存先・レポートを確認できません。既存の下書きは変更していません。');
    }
    writeJson(path.join(work, 'tdx.json'), { engage_workspace: workspace });
    if (blocks) {
      const rendered = renderInto(staged, design, { ...content, preheader: content.preheader || conversion.preheader || null });
      if (rendered.preheader !== null) fs.writeFileSync(path.join(work, 'preheader.txt'), `${rendered.preheader}\n`);
      fs.rmSync(path.join(staged, 'converted.html'));
      conversion.output = 'design.json';
      writeJson(path.join(staged, 'conversion.json'), conversion);
    }
    writeJson(path.join(staged, 'draft.json'), {
      slug, workspace, templateName: name, mode: blocks ? 'blocks' : 'html', pendingBlocks: pending, openedAt: new Date().toISOString(), remote: null,
      source: { file: response, id: report.source_id, editorType: report.source_editor_type, report: 'work/draft-report.json', ...(blocks ? { conversion: 'conversion.json' } : {}) },
    });
    // 変換待ちはエディタを作らない（HTML 型のエディタを先に開かないため）。blockize で作る
    const built = pending ? null : buildEditor(staged);
    assertNew();
    fs.renameSync(staged, dir);
    const notes = [...report.warnings, ...(conversion?.warnings || inspection.warnings || [])];
    if (blocks) notes.unshift('Beefree の構成を中身入りのブロック型へ近似変換しました。元は変更していません。部分的な色・文字サイズ・横並び・メール幅は完全には再現されません。');
    else if (pending) notes.unshift('完成HTMLを取り込みました（元は変更していません）。ブロック型へ変換する待ちです。AI が HTML を読んで design.json を書き、blockize を実行します。変換で落とせない部分は html ブロックに原文のまま入れます。');
    else if (report.source_editor_type === 'beefree') notes.unshift('Beefree の保存済み HTML を流用しました。元のテンプレートは変更していません。HTML 型で編集します。');
    return { slug, dir, mode: blocks ? 'blocks' : 'html', pending, editor: pending ? null : path.join(dir, 'editor.html'), editorId: built ? built.editorId : null, inspection, conversion, notes };
  } finally {
    fs.rmSync(staged, { recursive: true, force: true });
  }
}

function validatePackage(pkg) {
  if (!pkg || pkg.format !== 'engage-mail-edit/1') throw new Error('保存ファイルの形式が違います（format: engage-mail-edit/1 ではありません）。');
  const c = pkg.content || {};
  const str = (v) => typeof v === 'string';
  if (!str(pkg.slug) || !str(c.subject) || !str(c.html) || !(c.preheader === null || str(c.preheader)) || !(c.plaintext === null || str(c.plaintext))) {
    throw new Error('保存ファイルの中身が足りません（slug / subject / html / preheader / plaintext）。');
  }
  if (pkg.slug !== slugOf(String(pkg.templateName || ''))) throw new Error('保存ファイルの下書き名とテンプレート名が合いません。');
  if (pkg.contentSum !== contentSum(c)) {
    throw new Error('保存ファイルの中身が、エディタで保存した時と違います（コピーや貼り付けの途中で欠けた・変わった可能性があります）。コピーした内容はまだ残っているので、チャットにもう一度貼って送ってください（エディタを開き直すと、編集前の内容に戻ることがあります）。ダウンロードした保存ファイルなら、作り直してください。');
  }
  return { subject: c.subject, preheader: c.preheader === '' ? null : c.preheader, html: c.html, plaintext: c.plaintext ?? '' };
}

// ブロック型の保存ファイル: 設計データから作り直した本文と完全一致するか。
// 版の記録なし・版 1 の保存ファイルだけは、既知の旧版の出力と完全一致すれば今の版で作り直す。
// 見た目の編集を移行と取り違えないよう、色・配置・画像属性等も省略せずに照合する。戻り値は作り直した本文か null
function checkBlocksPackage(pkg, draft, content) {
  const blocks = pkg.mode === 'blocks';
  if (draft.mode === 'blocks' && !blocks) throw new Error('この下書きはブロック型です。HTML 型のエディタの保存ファイルは取り込めません。HTML のまま進めるなら、先に `mode --draft <下書き名> --to html` で切り替えてください。');
  if (draft.mode !== 'blocks' && blocks) throw new Error('この下書きは HTML 型です。ブロック型のエディタの保存ファイルは取り込めません（下書きの型が保存ファイルを作った後に変わっています）。');
  if (!blocks) return null;
  if (pkg.renderer !== undefined && pkg.renderer !== 1 && pkg.renderer !== RENDERER) {
    throw new Error(`保存ファイルのエディタの版（${pkg.renderer}）には対応していません。editor --draft で作り直したエディタを使ってください。`);
  }
  assertDesign(pkg.design);
  const expected = renderedContent(pkg.design, content);
  if (expected.html === content.html && (expected.plaintext || '') === (content.plaintext || '')) return null;
  // 現行版の保存ファイルの不一致は移行ではない。旧版の出力と完全一致するものだけ作り直す。
  if (legacyRenderMatches(pkg.design, content, pkg.renderer)) return expected;
  throw new Error('保存ファイルの本文が、設計データから作ったものと一致しません（エディタの版が違うか、保存ファイルが手で直されています）。まず、コピーした内容をもう一度貼って送ってください。それでも止まるときは、`editor --draft` で作り直したエディタで直し、もう一度「push 用にコピー」して貼ってください。');
}

// エディタの「コピー」は先頭に取り込みの依頼文を付けるので、最初の { から最後の } までを保存ファイルとして読む。
// 中身の欠け・変化は contentSum で見つける。前置きは依頼文程度の長さだけ認める
export function parsePackageText(raw) {
  const text = raw.replace(/^\uFEFF/, '');
  const start = text.indexOf('{');
  const end = text.lastIndexOf('}');
  if (start < 0 || end < start) throw new Error('保存ファイルの形式が違います（JSON が見つかりません）。');
  if (start > 200 || text.length - end - 1 > 200) throw new Error('保存ファイルの前後に余計な文が付いています。エディタで「push 用にコピー」した内容を、前後に文を足さずに貼って送ってください。');
  try { return JSON.parse(text.slice(start, end + 1)); } catch (e) {
    throw new Error('保存ファイルを読めません（貼り付けの途中で欠けたか、前後に足した文に { や } が含まれている可能性があります）。コピーした内容を、前後に文を足さずにもう一度貼って送ってください。');
  }
}

// エディタの保存ファイル（<下書き名>.mail.json）を work/ に取り込む
export function importPackage(base, { file, force }) {
  const pkg = parsePackageText(fs.readFileSync(file, 'utf8'));
  const content = validatePackage(pkg);
  const dir = draftDir(base, pkg.slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  if (draft.pendingBlocks) throw new Error(PENDING_HINT);
  if (pkg.workspace !== draft.workspace || pkg.templateName !== draft.templateName) {
    throw new Error(`保存ファイルの宛先（${pkg.workspace} / ${pkg.templateName}）が下書き（${draft.workspace} / ${draft.templateName}）と違います。`);
  }
  const before = readWork(path.join(dir, 'work')).content;
  // 同じエディタの画面で直して保存し直した場合（前回の取り込みと同じ画面から作られ、その後に下書きが変わっていない）は続けて取り込める
  const last = draft.lastImport;
  const sameSession = last && pkg.baseSha === last.baseSha && sha(before) === last.resultSha;
  if (pkg.baseSha !== sha(before) && !sameSession && !force) {
    throw new Error('エディタを開いた後に、下書きが別の方法で変わっています（AI が直した、別の画面の保存ファイルを取り込んだ等）。取り込むと、その変更は消えます。AI は自分の判断で --force を付けず、ユーザーに選んでもらってください: (a) `editor --draft` でエディタを作り直し、開き直して編集し直す (b) 置き換えてよければ --force で取り込む（置き換え前は history/ に残ります）。');
  }
  if (draft.mode === 'blocks' && syncProblem(dir) && !force) {
    throw new Error('エディタを開いた後に、design.json が直されています（AI が直した等）。取り込むと、その変更は消えます。AI は自分の判断で --force を付けず、ユーザーに選んでもらってください: (a) `editor --draft` でエディタを作り直して編集し直す (b) 置き換えてよければ --force で取り込む。');
  }
  const rerendered = checkBlocksPackage(pkg, draft, content);
  if (pkg.editorId && draft.editorId && pkg.editorId !== draft.editorId) {
    throw new Error(`保存ファイルのエディタ ID（${pkg.editorId}）が、この下書きのエディタ ID（${draft.editorId}）と違います。別の下書きのエディタからコピーした内容かもしれません。`);
  }
  const backup = backupWork(dir, 'before-import');
  if (draft.mode === 'blocks') renderInto(dir, pkg.design, content);
  else writeWork(path.join(dir, 'work'), content);
  const after = readWork(path.join(dir, 'work')).content;
  const resultSha = sha(after);
  const at = new Date().toISOString();
  // 「下書き保存」（plan しない）も「push 用にコピー」も、取り込んだ時点を saves に残す（呼び出し・一覧で使う。最新 50 件）
  const cur = readJson(path.join(dir, 'draft.json'));
  const saves = [...(cur.saves || []), { at, sha: resultSha, intent: pkg.intent === 'save' ? 'save' : 'push', backup: backup ? path.basename(backup) : null }].slice(-50);
  writeJson(path.join(dir, 'draft.json'), { ...cur, lastImport: { baseSha: pkg.baseSha, resultSha, at }, saves });
  const built = buildEditor(dir);
  return { slug: pkg.slug, dir, backup, diff: summarize(before, after), intent: pkg.intent === 'save' ? 'save' : 'push', editorId: built.editorId, editor: built.path, saves: saves.length, rerendered: Boolean(rerendered), copies: copiesOf(base, pkg.slug) };
}

// 同じ案件フォルダにある、この下書きの複製。複製側の editor.html の保存ファイルは、元のものと見分けられない
function copiesOf(base, slug) {
  return listDrafts(base).filter((d) => d.movedFrom === slug).map((d) => d.slug);
}

// AI が work/（ブロック型なら design.json）を直した後に、エディタを作り直す
export function rebuildEditor(base, { slug }) {
  const dir = draftDir(base, slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  if (draft.pendingBlocks) throw new Error(PENDING_HINT);
  let rerendered = false;
  if (draft.mode === 'blocks') {
    const before = backupWork(dir, 'before-rerender');
    rerendered = syncFromDesign(dir);
    if (!rerendered && before) fs.rmSync(before, { recursive: true, force: true });
  }
  return { slug, dir, rerendered, editor: buildEditor(dir).path };
}

// 下書きの型を切り替える。blocks → html は設計データを history/ に退避して HTML のまま続ける。
// html → blocks は今の HTML を捨てて雛形から作り直すので --force が要る。
export function setMode(base, { slug, to, force }) {
  if (!['blocks', 'html'].includes(to)) throw new Error('--to は blocks か html を指定してください。');
  const dir = draftDir(base, slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  // 変換待ちは、HTML のまま進めると決めたときだけ HTML 型にできる（ブロック型への変換は blockize）
  if (draft.pendingBlocks) {
    if (to !== 'html') throw new Error(PENDING_HINT);
    writeJson(path.join(dir, 'draft.json'), { ...draft, pendingBlocks: false });
    return { slug, dir, changed: true, backup: null, editor: buildEditor(dir).path };
  }
  if ((draft.mode || 'html') === to) return { slug, dir, changed: false, editor: buildEditor(dir).path };
  if (to === 'html' && hasDesign(dir) && syncProblem(dir)) {
    const st = editState(dir);
    if (st.designChanged && st.workChanged) throw new Error('design.json と work/ の HTML・テキスト版の両方が直されています。どちらを残すか決めてから切り替えてください（design.json を残すなら work/ を history/ から戻して `editor`、HTML を残すなら design.json を元に戻す）。');
  }
  if (to === 'blocks' && !force) throw new Error('ブロック型に切り替えると、今の HTML は使わず雛形から作り直します（今の HTML は history/ に残ります）。よければ --force を付けてください。');
  const backup = backupWork(dir, `before-mode-${to}`);
  if (to === 'html') {
    // design.json だけが直されていれば、それを反映した HTML で HTML 型に移る
    if (hasDesign(dir) && syncProblem(dir) && !editState(dir).workChanged) renderInto(dir, readDesign(dir));
    dropDesign(dir, null);
  } else {
    renderInto(dir, defaultDesign());
  }
  writeJson(path.join(dir, 'draft.json'), { ...draft, mode: to });
  return { slug, dir, changed: true, backup, editor: buildEditor(dir).path };
}

// 欠けの報告。原文の行・リンク・画像・差し込みを、足りないものとして全件（多い場合は先頭 15 件）示す
function missingMessage(m) {
  const lines = [];
  const list = (label, items) => {
    if (!items.length) return;
    lines.push(`${label}（${items.length} 件）:`);
    items.slice(0, 15).forEach((s) => lines.push(`- ${s.length > 90 ? `${s.slice(0, 90)}…` : s}`));
    if (items.length > 15) lines.push(`- ほか ${items.length - 15} 件`);
  };
  list('元にあって変換後に無い文言', m.text);
  list('元にあって変換後に無いリンク', m.links);
  list('元にあって変換後に無い画像', m.images);
  list('元にあって変換後に無い差し込み', m.liquid);
  return `変換後に欠けたものがあるため、何も書いていません。design.json に足すか（該当するブロック、または html ブロックに原文を入れる）、欠けが無い設計にしてから、もう一度 blockize してください。\n${lines.join('\n')}`;
}

// AI が work/ の HTML を読んで書いた design.json を検査し、ブロック型の下書きにする（HTML 型の変換待ちから）。
// 検査に通らなければ何も書かない（design.json を直して、もう一度 blockize できる）。
// 通ったら、元の HTML は history/ に退避してから work/ と design.json を作り直す。
export function blockizeDraft(base, { slug }) {
  const dir = draftDir(base, slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  // reuse で取り込んだ完成HTMLの変換待ちにだけ使う。既存テンプレート（open）や手作業の HTML 型は対象外
  if (!draft.pendingBlocks) {
    throw new Error(draft.mode === 'blocks'
      ? `下書き「${slug}」は既にブロック型です。設計データを直したら editor --draft で作り直してください。`
      : `下書き「${slug}」は変換待ちではありません。blockize は reuse で取り込んだ完成HTMLの変換にだけ使います。`);
  }
  const designFile = path.join(dir, 'design.json');
  if (!fs.existsSync(designFile)) {
    throw new Error(`design.json がありません。work/ の HTML を読み、${designFile} を書いてから、もう一度 blockize してください（書き方は references/html-to-blocks.md）。`);
  }
  const design = readJson(designFile);
  assertDesign(design);
  const errors = lintDesign(design).filter((c) => c.level === 'error');
  if (errors.length) throw new Error(`設計データに直す点があります（何も書いていません）:\n${errors.map((c) => `- ${c.text}`).join('\n')}`);

  const current = readWork(path.join(dir, 'work')).content;
  if (!current.html.trim()) throw new Error('work/ の HTML が空です。変換の元がないため、blockize を止めました。');
  // Beefree 変換と同じく、元の TXT は settings.plaintext に保つ（ブロック編集では自動更新されない）
  const keptPlaintext = !(design.settings && typeof design.settings.plaintext === 'string') && Boolean(current.plaintext && current.plaintext.trim());
  if (keptPlaintext) design.settings = { ...(design.settings || {}), plaintext: current.plaintext };

  const coverage = checkCoverage(current.html, renderedContent(design, current).html);
  if (hasMissing(coverage.missing)) throw new Error(missingMessage(coverage.missing));

  backupWork(dir, 'before-blockize');
  renderInto(dir, design, current);
  writeJson(path.join(dir, 'draft.json'), { ...draft, mode: 'blocks', pendingBlocks: false, blockizedAt: new Date().toISOString() });
  const editor = buildEditor(dir).path;

  const conversionFile = path.join(dir, 'conversion.json');
  const conversion = fs.existsSync(conversionFile) ? readJson(conversionFile) : null;
  const htmlBlocks = design.blocks.filter((b) => b.type === 'html').length;
  const warnings = [];
  if (keptPlaintext) warnings.push('元の TXT を settings.plaintext に保持しました。ブロック編集では自動更新されません。null にすると自動生成に戻ります。');
  if (htmlBlocks) warnings.push(`html ブロックを ${htmlBlocks} 個残しました（その部分は HTML のまま。ブロックの欄では直せません）。`);
  warnings.push('色・余白・フォント・レイアウトは比べていません（近似）。元の画面と見た目を確かめてください。');
  warnings.push('display:none の要素（プリヘッダー用の隠し文字など）・head・style・script は変換の対象外です。');
  if (!conversion || !Array.isArray(conversion.map)) warnings.push('変換表（conversion.json の map）がありません。どの要素をどのブロックにしたかを、利用者に示してください。');
  return { slug, dir, editor, keptPlaintext, coverage: coverage.checked, htmlBlocks, conversion: Array.isArray(conversion?.map) ? conversion : null, warnings };
}

export function listDrafts(base) {
  const root = path.join(base, ROOT);
  if (!fs.existsSync(root)) return [];
  return fs.readdirSync(root).filter((d) => fs.existsSync(path.join(root, d, 'draft.json'))).map((d) => {
    const dir = path.join(root, d);
    let draft; let now; let pending;
    try {
      draft = readJson(path.join(dir, 'draft.json'));
      now = sha(readWork(path.join(dir, 'work')).content);
      pending = draft.mode === 'blocks' && Boolean(syncProblem(dir));
    } catch (e) {
      return { slug: d, workspace: '-', templateName: '-', kind: '-', state: `壊れています（${e.message.split('\n')[0]}）`, lastPush: null };
    }
    const original = movedFrom(draft, d);
    return {
      slug: d, movedFrom: original, workspace: draft.workspace, templateName: draft.templateName, editorId: draft.editorId || '-',
      lastSave: draft.saves && draft.saves.length ? draft.saves[draft.saves.length - 1].at : null,
      kind: `${draft.remote ? '既存' : '新規'}・${draft.pendingBlocks ? 'HTML 型（ブロック変換待ち）' : (draft.mode === 'blocks' ? 'ブロック型' : 'HTML 型')}`,
      state: original ? `複製・改名（元の名前: ${original}）。このままでは使えません` : draft.pendingBlocks ? '変換待ち（design.json を書いて blockize）'
        : pending ? '設計データの反映待ち（editor で作り直す）'
          : (draft.remote && now === baseShaOf(draft) ? '未編集（Engage と同じ）' : '編集あり（未 push）'),
      lastPush: draft.lastPush || null,
    };
  });
}

// エディタ ID から下書きを探す（作業フォルダの下の <担当者>/<案件>/mail-edit/<下書き名>/draft.json）。
// チャットが変わっても「エディタID ○○ を開いて」で続きから開くため。深さは 6 段まで、node_modules・.claude は見ない
export function findDraftById(root, id) {
  const want = String(id || '').normalize('NFKC').replace(/[ー‐‑–—−]/g, '-').trim().toUpperCase().replace(/^E-?/, 'E-');
  // 作るときと同じ文字だけを使う（0 O 1 I L は使わない）
  if (!/^E-[23456789ABCDEFGHJKMNPQRSTUVWXYZ]{6}$/.test(want)) throw new Error(`エディタ ID の形が違います: ${id}（例: E-7K3Q9P）`);
  const hits = [];
  const walk = (dir, depth) => {
    if (depth > 6) return;
    let entries;
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch (e) { return; }
    for (const e of entries) {
      if (!e.isDirectory() || e.name.startsWith('.') || e.name === 'node_modules') continue;
      const sub = path.join(dir, e.name);
      if (path.basename(dir) === ROOT) {
        if (editorIdOf(sub) === want) {
          const draft = readJson(path.join(sub, 'draft.json'));
          hits.push({ base: path.dirname(dir), dir: sub, slug: e.name, moved: movedFrom(draft, e.name), workspace: draft.workspace, templateName: draft.templateName,
            mode: draft.mode === 'blocks' ? 'ブロック型' : 'HTML 型', lastSave: draft.saves && draft.saves.length ? draft.saves[draft.saves.length - 1].at : null,
            editor: path.join(sub, 'editor.html') });
        }
      } else walk(sub, depth + 1);
    }
  };
  walk(root, 0);
  // 下書きフォルダの複製は同じ ID を持つ。同じ案件フォルダに元の下書きがあれば、複製は返さない
  return hits.filter((h) => !h.moved || !hits.some((o) => !o.moved && o.base === h.base));
}
