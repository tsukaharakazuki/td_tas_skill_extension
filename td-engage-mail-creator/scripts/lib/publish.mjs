// plan（書き込みなし）→ 人の承認 → push → 確認、と切り戻し。
// push は plan の時点で写した staged/ だけを送る（承認した内容と送る内容を一致させる）。
import fs from 'node:fs';
import path from 'node:path';
import { sha, stamp, dirSha, draftDir, readJson, writeJson, readWork, writeWork, baseShaOf } from './draft.mjs';
import { showTemplate, pullTemplate, validateDir, pushDir } from './tdx.mjs';
import { lintMail } from './checks.mjs';
import { summarize, anyChange, visibleLines } from './diff.mjs';
import { buildEditor } from './editor.mjs';
import { lintDesign } from './blocks.mjs';
import { readDesign, renderedContent, renderInto, syncProblem, remoteDesign, saveRemoteDesign, dropDesign, hasDesign, upgradeRender } from './design.mjs';

const remoteRef = (r) => r && { id: r.id, name: r.name, updatedAt: r.updatedAt, sha: sha(r.content) };

function createExclusive(file, message) {
  try { fs.closeSync(fs.openSync(file, 'wx')); } catch (e) {
    if (e.code === 'EEXIST') throw new Error(message);
    throw e;
  }
}

// Engage 側が、下書きを開いた時点から変わっていないか
function conflictOf(draft, remote) {
  if (!draft.remote) return remote ? `同じ名前のテンプレート「${draft.templateName}」が Engage に作られています。` : null;
  if (!remote) return 'Engage 側でテンプレートが削除されています。';
  if (remote.name !== draft.templateName) return `Engage 側で名前が「${remote.name}」に変わっています（push は名前で照合するため、別のテンプレートができてしまいます）。`;
  if (remote.editorType === 'beefree') return 'Engage 側で Beefree のテンプレートになっています。';
  if (sha(remote.content) !== draft.remote.sha) return `下書きを開いた後に、Engage 側で本文が変更されています（更新 ${remote.updatedAt}）。`;
  return null;
}

// push を止める理由（競合・要修正・tdx の検証）
function planReasons(dir, draft, remote, lint) {
  const reasons = [];
  const conflict = conflictOf(draft, remote);
  if (conflict) reasons.push(`競合: ${conflict}`);
  lint.filter((c) => c.level === 'error').forEach((c) => reasons.push(`要修正: ${c.text}`));
  try { validateDir(path.join(dir, 'work')); } catch (e) { reasons.push(`tdx の検証で失敗: ${e.message}`); }
  if (draft.mode === 'blocks') {
    const problem = syncProblem(dir);
    if (problem) reasons.push(`要修正: ${problem}（editor --draft で作り直してください）`);
    else lintDesign(readDesign(dir)).filter((c) => c.level === 'error').forEach((c) => reasons.push(`要修正: ${c.text}`));
  }
  return reasons;
}

// 送る内容（staged/）と切り戻し用（before/）を実行フォルダに固定し、dry-run で対象を確かめる
function stageRun(dir, draft, plan, remote) {
  const { runDir } = plan;
  const staged = path.join(runDir, 'staged');
  fs.cpSync(path.join(dir, 'work'), staged, { recursive: true });
  plan.stagedDirSha = dirSha(staged);
  if (draft.mode === 'blocks') {
    writeJson(path.join(runDir, 'design.json'), readDesign(dir));
    const prev = remote && remoteDesign(dir, sha(remote.content));
    if (prev) writeJson(path.join(runDir, 'design-before.json'), { remoteSha: sha(remote.content), design: prev });
  }
  if (remote) {
    const beforeDir = path.join(runDir, 'before');
    pullTemplate(draft.workspace, draft.templateName, beforeDir);
    writeWork(beforeDir, readWork(beforeDir).content); // 空の本文・テキスト版もファイル指定つきにして、切り戻しで空に戻せるようにする
    plan.beforeDirSha = dirSha(beforeDir);
  }
  const meta = readWork(staged).meta;
  if (meta.name !== draft.templateName || meta.workspace !== draft.workspace || meta.editorType !== 'grapesjs') {
    plan.reasons.push(`YAML の name / workspace / editor_type が下書きと違います（${meta.name} / ${meta.workspace} / ${meta.editorType}）。`);
  }
  plan.dryRun = pushDir(staged, draft.workspace, { dryRun: true }).trim().split('\n').slice(-6).join('\n');
  const mark = plan.mode === 'create' ? '+' : '~';
  // 対象の行は 4 文字以上字下げされている（2 文字の字下げは「~ 1 templates to update:」などの見出し）
  const targets = plan.dryRun.split('\n').filter((l) => /^\s{4,}[+~-] /.test(l)).map((l) => l.trim());
  if (targets.length !== 1 || targets[0] !== `${mark} ${draft.templateName}`) {
    plan.reasons.push(`tdx の dry-run の結果が想定（${plan.mode === 'create' ? '新規作成' : '更新'} 1 件）と違います。`);
  }
  if (plan.reasons.length) plan.decision = 'blocked';
}

export function makePlan(base, { slug }) {
  const dir = draftDir(base, slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  if (draft.pendingBlocks) throw new Error('この下書きは HTML の変換待ちです。blockize でブロック型にしてから plan してください（HTML のまま登録するなら mode --to html）。');
  // スキルの更新で HTML の作り方が変わっていれば、送る前に今の作り方で作り直す（スマホ用の CSS などが入る）
  const upgraded = draft.mode === 'blocks' && upgradeRender(dir);
  const work = readWork(path.join(dir, 'work')).content;
  const remote = showTemplate(draft.workspace, draft.remote ? draft.remote.id : draft.templateName);
  const lint = lintMail(work);
  const diff = summarize(remote ? remote.content : null, work);
  const reasons = planReasons(dir, draft, remote, lint);
  // ブロック型は Engage が保存時に HTML を整えるので、送った時点の下書きと比べて変更の有無を決める
  const changed = !draft.remote || (draft.remote.localSha ? sha(work) !== draft.remote.localSha : anyChange(diff));
  let decision = reasons.length ? 'blocked' : 'ready';
  if (decision === 'ready' && !changed) decision = 'no-change';

  const runDir = path.join(dir, 'runs', stamp());
  fs.mkdirSync(path.dirname(runDir), { recursive: true });
  fs.mkdirSync(runDir); // 既にあれば例外（別の plan を上書きしない）
  const plan = {
    createdAt: new Date().toISOString(), slug, workspace: draft.workspace, templateName: draft.templateName,
    mode: draft.remote ? 'update' : 'create', draftMode: draft.mode === 'blocks' ? 'blocks' : 'html', decision, reasons, lint, diff,
    remoteAtPlan: remoteRef(remote), stagedSha: sha(work), runDir, rendererUpgraded: Boolean(upgraded),
  };
  if (decision === 'ready') stageRun(dir, draft, plan, remote);
  if (remote) fs.writeFileSync(path.join(runDir, 'preview-before.html'), remote.content.html);
  fs.writeFileSync(path.join(runDir, 'preview-after.html'), work.html);
  writeJson(path.join(runDir, 'plan.json'), plan);
  return plan;
}

function classify(sent, saved) {
  if (!saved) return { status: 'error', note: 'push の後、Engage でテンプレートが見つかりません。' };
  if (sha(saved.content) === sha(sent)) return { status: 'pushed', note: '' };
  const same = (k) => (sent[k] || null) === (saved.content[k] || null);
  if (same('subject') && same('preheader') && same('plaintext')) {
    const sameText = JSON.stringify(visibleLines(sent.html)) === JSON.stringify(visibleLines(saved.content.html));
    return { status: 'pushed-modified', note: `Engage が保存時に HTML を整えました（${sameText ? '表示される文は送った内容と同じ' : '表示される文にも違いあり。after.html を画面で確認してください'}）。` };
  }
  return { status: 'pushed-unverified', note: '保存後の件名・プレヘッダー・テキスト版のいずれかが送った内容と違います。画面で確認してください。' };
}

// 実行フォルダに残した設計データのうち、本文と一致するものだけを使う（ブロック型の記録）
function runDesign(run, file, content) {
  const p = path.join(run, file);
  if (!content || !fs.existsSync(p)) return null;
  const design = readJson(p);
  try {
    const r = renderedContent(design, content);
    return r.html === content.html && (r.plaintext || '') === (content.plaintext || '') ? design : null;
  } catch { return null; }
}

// push 前の Engage の版の設計データ（plan の時点で、その版がこのスキルのブロック型で送ったものだった場合だけある）
function designBefore(run, plan) {
  const p = path.join(run, 'design-before.json');
  if (!fs.existsSync(p) || !plan.remoteAtPlan) return null;
  const rec = readJson(p);
  return rec.remoteSha === plan.remoteAtPlan.sha ? rec.design : null;
}

// 保存後の内容を下書きの基準にする（次の plan は今の Engage との差分になる）。
// plan の後に work/ が直されていたら、その編集を残す（work/ は置き換えず、基準だけ更新する）。
// design はブロック型で、Engage に入った版の設計データ。ブロック型では work/ を設計データから作り直す
// （Engage が整えた HTML は取り込まない）。設計データが無ければ HTML 型に切り替える。
// ブロック型で、design.json が expected（plan・push の時点の版）から直されたか。読めなければ直されたとみなす
function designEdited(dir, draft, expected) {
  if (draft.mode !== 'blocks' || !hasDesign(dir)) return false;
  try {
    return expected ? JSON.stringify(readDesign(dir)) !== JSON.stringify(expected) : Boolean(syncProblem(dir));
  } catch { return true; }
}

function adoptSaved(dir, draft, saved, extra, { expectedWorkSha, expectedDesign, design }) {
  const workDir = path.join(dir, 'work');
  // work/ か design.json が直されていたら（design.json だけで、まだ work/ に反映していなくても）、下書きを残す
  const kept = (expectedWorkSha && sha(readWork(workDir).content) !== expectedWorkSha) || designEdited(dir, draft, expectedDesign);
  const blocks = draft.mode === 'blocks' && design;
  const ref = remoteRef(saved);
  if (blocks) ref.localSha = sha(renderedContent(design, saved.content));
  let mode = draft.mode || 'html';
  let note = kept ? '下書きが直されていたので、下書きはその内容のまま残しました（次の plan で、その編集が差分として出ます）。' : '';
  if (!kept) {
    const dest = path.join(dir, 'history', `${stamp()}-before-adopt`);
    fs.cpSync(workDir, dest, { recursive: true });
    if (hasDesign(dir)) fs.copyFileSync(path.join(dir, 'design.json'), path.join(dest, 'design.json'));
    if (blocks) renderInto(dir, design, saved.content);
    else {
      if (mode === 'blocks') { dropDesign(dir, dest); mode = 'html'; note = 'Engage の今の版にはブロック型の設計データが無いため、下書きを HTML 型に切り替えました。'; }
      writeWork(workDir, saved.content);
    }
  }
  if (blocks) saveRemoteDesign(dir, ref.sha, design);
  writeJson(path.join(dir, 'draft.json'), { ...draft, mode, remote: ref, ...extra });
  buildEditor(dir);
  return note;
}

// push の後に下書きの基準を更新する。ここで失敗しても Engage の状態（result.saved）は残す（切り戻しに使う）
function adoptAfterPush(run, dir, draft, saved, staged, plan, status) {
  try {
    fs.writeFileSync(path.join(run, 'after.html'), saved.content.html);
    const design = runDesign(run, 'design.json', staged);
    return adoptSaved(dir, draft, saved, { lastPush: { at: new Date().toISOString(), run, status } }, { expectedWorkSha: plan.stagedSha, expectedDesign: design, design });
  } catch (e) {
    return `Engage には反映済みですが、その後の下書きの更新が途中で失敗しました（${e.message}）。下書きの基準は更新済みの場合があります。design.json を直してから editor を実行するか、open し直してください。`;
  }
}

// 複製した下書きの runs/ では、push も切り戻しもしない（元の下書きの記録と食い違うため）
function assertOwnRun(base, plan, run) {
  const own = path.join(draftDir(base, plan.slug), 'runs');
  const real = (p) => fs.realpathSync.native(p);
  if (!fs.existsSync(own) || real(path.dirname(path.resolve(run))) !== real(own)) {
    throw new Error(`この実行フォルダは、下書き「${plan.slug}」のものではありません（下書きのフォルダを複製した等）。何も送っていません。元の下書きの runs/ にある実行フォルダを指定してください。`);
  }
}

// 承認した表より後に同じ下書きの plan があれば、古い表の push は承認の取り違えなので止める
function assertLatestPlan(base, plan, run) {
  const runs = path.join(draftDir(base, plan.slug), 'runs');
  const mine = path.basename(path.resolve(run));
  const newer = fs.existsSync(runs) ? fs.readdirSync(runs).filter((n) => n > mine && fs.existsSync(path.join(runs, n, 'plan.json'))) : [];
  if (newer.length) throw new Error(`この表の後に、新しい表（${newer.sort().pop()}）が作られています。古い表では push しません。新しい表を確かめて承認してください。`);
}

export function push(base, { run, yes }) {
  const plan = readJson(path.join(run, 'plan.json'));
  if (plan.decision !== 'ready') throw new Error(`この plan は push できません（判定: ${plan.decision}）。`);
  assertOwnRun(base, plan, run);
  if (!yes) return { status: 'needs-approval', plan };
  const staged = readWork(path.join(run, 'staged')).content;
  if (sha(staged) !== plan.stagedSha || dirSha(path.join(run, 'staged')) !== plan.stagedDirSha) throw new Error('staged/ の中身が plan の時点から変わっています。plan からやり直してください。');
  assertLatestPlan(base, plan, run);
  createExclusive(path.join(run, 'push.lock'), 'この plan では既に push を実行しています。もう一度送るときは plan からやり直してください。');

  const dir = draftDir(base, plan.slug);
  const draft = readJson(path.join(dir, 'draft.json'));
  if (draft.workspace !== plan.workspace || draft.templateName !== plan.templateName) throw new Error('この実行フォルダは、今の下書きとは別のテンプレートの plan です。');
  const ref = plan.remoteAtPlan ? plan.remoteAtPlan.id : plan.templateName;
  const now = showTemplate(plan.workspace, ref);
  const moved = plan.mode === 'create' ? now : (!now || sha(now.content) !== plan.remoteAtPlan.sha || now.name !== plan.templateName || now.editorType === 'beefree');
  let result;
  if (moved) {
    result = { status: 'conflict', note: 'plan の後に Engage 側が変わりました。書き込んでいません。plan からやり直してください。' };
  } else {
    let sent = false;
    try {
      fs.writeFileSync(path.join(run, 'push.log'), pushDir(path.join(run, 'staged'), plan.workspace, { dryRun: false }));
      sent = true;
      const saved = showTemplate(plan.workspace, ref);
      result = { ...classify(staged, saved), saved: remoteRef(saved) };
      if (saved) result.note = [result.note, adoptAfterPush(run, dir, draft, saved, staged, plan, result.status)].filter(Boolean).join(' ');
    } catch (e) {
      // tdx の push が成功した後の失敗は、Engage には書き込み済み
      result = sent
        ? { status: 'pushed-unverified', note: `Engage には書き込みましたが、その後の確認で失敗しました: ${e.message}` }
        : { status: 'error', note: `${e.message}（Engage に書き込まれたかは tdx engage template show で確かめてください）` };
    }
  }
  const out = { ...result, at: new Date().toISOString(), templateName: plan.templateName, workspace: plan.workspace, mode: plan.mode };
  writeJson(path.join(run, 'result.json'), out);
  return out;
}

export function rollback(base, { run, yes }) {
  const plan = readJson(path.join(run, 'plan.json'));
  const result = fs.existsSync(path.join(run, 'result.json')) ? readJson(path.join(run, 'result.json')) : null;
  if (!result || !String(result.status).startsWith('pushed')) throw new Error('この実行フォルダには、戻せる push の記録がありません。');
  assertOwnRun(base, plan, run);
  if (plan.mode === 'create') throw new Error('新規作成したテンプレートは、このスキルでは戻せません。不要なら Engage の画面で削除してください。');
  const now = showTemplate(plan.workspace, plan.remoteAtPlan.id);
  if (!result.saved) throw new Error('push 後の Engage の状態が記録されていないため、自動では戻せません。画面で確かめてください。');
  if (!now || sha(now.content) !== result.saved.sha || now.name !== plan.templateName || now.editorType === 'beefree') {
    return { status: 'conflict', note: 'push の後に Engage 側が変更されています。戻していません（上書きすると、その変更が消えます）。' };
  }
  const draftNow = readJson(path.join(draftDir(base, plan.slug), 'draft.json'));
  if (draftNow.workspace !== plan.workspace || draftNow.templateName !== plan.templateName) throw new Error('この実行フォルダは、今の下書きとは別のテンプレートの plan です（作業フォルダが違う可能性があります）。');
  if (dirSha(path.join(run, 'before')) !== plan.beforeDirSha) throw new Error('before/ の中身が plan の時点から変わっています。自動では戻せません。');
  const before = readWork(path.join(run, 'before')).content;
  const diff = summarize(now.content, before);
  if (!yes) return { status: 'needs-approval', diff };
  createExclusive(path.join(run, 'rollback.lock'), 'この実行フォルダでは既に切り戻しを実行しています。');
  try {
    fs.writeFileSync(path.join(run, 'rollback.log'), pushDir(path.join(run, 'before'), plan.workspace, { dryRun: false }));
  } catch (e) {
    // 書き込めていなければ、次の切り戻しは今の状態を照合してから行うので、ロックを外してやり直せるようにする
    const after = showTemplate(plan.workspace, plan.remoteAtPlan.id);
    if (after && sha(after.content) === result.saved.sha) fs.rmSync(path.join(run, 'rollback.lock'), { force: true });
    throw e;
  }
  const saved = showTemplate(plan.workspace, plan.remoteAtPlan.id);
  const ok = saved && sha(saved.content) === plan.remoteAtPlan.sha;
  const dir = draftDir(base, plan.slug);
  let adopted = '';
  if (saved) {
    try {
      const draft = readJson(path.join(dir, 'draft.json'));
      const pushed = fs.existsSync(path.join(run, 'design.json')) ? readJson(path.join(run, 'design.json')) : null;
      adopted = adoptSaved(dir, draft, saved, { lastRollback: { at: new Date().toISOString(), run } }, { expectedWorkSha: baseShaOf(draft), expectedDesign: pushed, design: designBefore(run, plan) });
    } catch (e) {
      adopted = `Engage は戻しましたが、その後の下書きの更新が途中で失敗しました（${e.message}）。open し直してください。`;
    }
  }
  const notes = [ok ? '' : '戻した後の本文が push 前と完全には一致しません。画面で確認してください。', adopted].filter(Boolean);
  const out = { status: ok ? 'restored' : 'restored-unverified', at: new Date().toISOString(), note: notes.join(' ') };
  writeJson(path.join(run, 'rollback.json'), out);
  return out;
}
