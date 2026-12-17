// ブロック型の下書き（draft.json の mode が blocks）の設計データを扱う。
//
// mail-edit/<下書き名>/
//   design.json         ブロックの設計データ（ブロック型ではこれが正本。HTML とテキスト版はここから作る）
//   rendered.json       最後に design.json から work/ を作ったときの本文の指紋（work/ が直接直されたかの判定用）
//   design-remote.json  Engage に送った版の設計データと、その時の Engage 側の本文の指紋（open でブロック型に戻すため）
//
// 件名・プレヘッダーは work/ の YAML が正本（エディタでもチャットでも直せる）。
import fs from 'node:fs';
import path from 'node:path';
import { sha, stamp, readJson, writeJson, readWork, writeWork } from './draft.mjs';
import crypto from 'node:crypto';
import { contentFromDesign, lintDesign, RENDERER } from './blocks.mjs';
import { contentFromDesign as legacyContentFromDesign } from './blocks-v1.mjs';

const file = (dir, name) => path.join(dir, name);
export const hasDesign = (dir) => fs.existsSync(file(dir, 'design.json'));
export const readDesign = (dir) => readJson(file(dir, 'design.json'));

// HTML とテキスト版だけの指紋（件名・プレヘッダーは含めない）
export const bodySha = (c) => sha({ subject: '', preheader: null, html: c.html, plaintext: c.plaintext });

export function assertDesign(design) {
  const bad = lintDesign(design).find((c) => c.code === 'design-format');
  if (bad) throw new Error(`設計データ（design.json）の形式が違います: ${bad.text}`);
}

// 設計データから作った本文（件名・プレヘッダーは work/ のもの）
export function renderedContent(design, work) {
  const body = contentFromDesign(design, work.subject);
  return { subject: work.subject, preheader: work.preheader, html: body.html, plaintext: body.plaintext };
}

// design.json を書き、work/ の HTML・テキスト版を作り直す
export function renderInto(dir, design, base) {
  assertDesign(design);
  const work = base || readWork(file(dir, 'work')).content;
  const content = renderedContent(design, work);
  writeJson(file(dir, 'design.json'), design);
  writeWork(file(dir, 'work'), content);
  writeJson(file(dir, 'rendered.json'), { bodySha: bodySha(content), designSha: designSha(design), renderer: RENDERER, at: new Date().toISOString() });
  return content;
}

const designSha = (design) => crypto.createHash('sha256').update(JSON.stringify(design)).digest('hex').slice(0, 16);
// 既知の旧版（版の記録なし、または 1）の出力と完全一致する場合だけ移行できる。
// 文・URL だけの比較では、色・配置・画像の大きさ等の実際の編集を見落とす。
// 旧版が無視していた v2 の見た目の項目は、完全一致しても未編集と証明できないため拒否する。
// その場合は design.json を残して editor --draft で作り直す（無断で古い設計へ置き換えない）。
export function legacyRenderMatches(design, content, renderer) {
  if (renderer !== undefined && renderer !== 1) return false;
  const nonempty = (v) => v !== undefined && v !== null && v !== '';
  if (design.blocks.some((b) => (['heading', 'text', 'products'].includes(b.type) && nonempty(b.bg))
    || (b.type === 'products' && nonempty(b.color))
    // 旧版は 2 列・3 列しか描かなかった。それ以外の列数は旧版の出力と区別できないため、移行の根拠にしない
    || (b.type === 'products' && b.columns !== undefined && !['2', '3'].includes(String(b.columns))))) return false;
  const expected = legacyContentFromDesign(design, content.subject);
  return expected.html === content.html && (expected.plaintext || '') === (content.plaintext || '');
}

// スキルの更新で HTML の作り方（RENDERER）だけが変わり、design.json も work/ も直されていないか。
// そうなら work/ を今の作り方で作り直してよい（利用者・AI の編集は消えない）
export function rendererOutdated(dir) {
  const p = file(dir, 'rendered.json');
  if (!hasDesign(dir) || !fs.existsSync(p)) return false;
  const rec = readJson(p);
  // 現行版・未知の版・将来の版を、既知の旧版と取り違えない。
  if (rec.renderer !== undefined && rec.renderer !== 1) return false;
  const work = readWork(file(dir, 'work')).content;
  if (bodySha(work) !== rec.bodySha) return false; // work/ が直接直されている
  const design = readDesign(dir);
  if (rec.designSha !== undefined) return rec.designSha === designSha(design);
  // 設計データの指紋が無い旧い下書きは、旧版で作った本文と完全一致する場合だけ移行する。
  return legacyRenderMatches(design, work, rec.renderer);
}

// work/ が design.json から作ったものと一致するか（一致しなければ理由を返す）
// （HTML の作り方だけが新しくなった場合は問題にしない。plan・取り込み・作り直しの時に今の作り方で作り直す）
export function syncProblem(dir) {
  if (!hasDesign(dir)) return 'ブロック型の下書きなのに design.json がありません。';
  if (rendererOutdated(dir)) return null;
  try { assertDesign(readDesign(dir)); } catch (e) { return e.message; }
  const work = readWork(file(dir, 'work')).content;
  const expected = renderedContent(readDesign(dir), work);
  if (work.html === expected.html && (work.plaintext || '') === (expected.plaintext || '')) return null;
  return '下書きの HTML・テキスト版が design.json から作ったものと一致しません。';
}

// HTML の作り方だけが新しくなっていたら、work/ を今の作り方で作り直す（前の work/ は history/ に残す）
export function upgradeRender(dir) {
  if (!rendererOutdated(dir)) return false;
  const work = file(dir, 'work');
  const dest = path.join(dir, 'history', `${stamp()}-before-renderer-upgrade`);
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  fs.cpSync(work, dest, { recursive: true });
  renderInto(dir, readDesign(dir), readWork(work).content);
  return true;
}

// 最後に design.json から work/ を作った後に、どちらが変わったか
// （designChanged: design.json か件名が変わり、作り直しが要る / workChanged: work/ の HTML・テキスト版が直接直された）
export function editState(dir) {
  const work = readWork(file(dir, 'work')).content;
  const last = fs.existsSync(file(dir, 'rendered.json')) ? readJson(file(dir, 'rendered.json')).bodySha : null;
  return { work, designChanged: bodySha(renderedContent(readDesign(dir), work)) !== last, workChanged: bodySha(work) !== last };
}

// AI が design.json や件名を直した後に、work/ を作り直す。
// work/ の HTML・テキスト版が直接直されていたら、その編集を消さないよう止める。
export function syncFromDesign(dir) {
  if (upgradeRender(dir)) return true;
  if (!syncProblem(dir)) return false;
  const st = editState(dir);
  if (st.workChanged) {
    throw new Error(`ブロック型の下書きで、work/ の HTML かテキスト版が直接直されています${st.designChanged ? '（design.json も直されています）' : ''}。ブロック型では design.json を直してください（work/ は design.json から作り直されます）。HTML のまま進めるなら \`mode --draft <下書き名> --to html\` で HTML 型に切り替えてください。`);
  }
  renderInto(dir, readDesign(dir), st.work);
  return true;
}

// push した版の設計データを残す（次に open したとき、Engage がこの版のままならブロック型で開ける）
export function saveRemoteDesign(dir, remoteSha, design) {
  writeJson(file(dir, 'design-remote.json'), { remoteSha, savedAt: new Date().toISOString(), design });
}

export function remoteDesign(dir, remoteSha) {
  const p = file(dir, 'design-remote.json');
  if (!fs.existsSync(p)) return null;
  const rec = readJson(p);
  return rec.remoteSha === remoteSha ? rec.design : null;
}

// ブロック型をやめる（design.json は history/ に残す）
export function dropDesign(dir, backupDir) {
  ['design.json', 'rendered.json'].forEach((name) => {
    if (!fs.existsSync(file(dir, name))) return;
    if (backupDir) { fs.mkdirSync(backupDir, { recursive: true }); fs.copyFileSync(file(dir, name), path.join(backupDir, name)); }
    fs.rmSync(file(dir, name));
  });
}
