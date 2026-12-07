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
import { sha, readJson, writeJson, readWork, writeWork } from './draft.mjs';
import { contentFromDesign, lintDesign } from './blocks.mjs';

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
  writeJson(file(dir, 'rendered.json'), { bodySha: bodySha(content), at: new Date().toISOString() });
  return content;
}

// work/ が design.json から作ったものと一致するか（一致しなければ理由を返す）
export function syncProblem(dir) {
  if (!hasDesign(dir)) return 'ブロック型の下書きなのに design.json がありません。';
  try { assertDesign(readDesign(dir)); } catch (e) { return e.message; }
  const work = readWork(file(dir, 'work')).content;
  const expected = renderedContent(readDesign(dir), work);
  if (work.html === expected.html && (work.plaintext || '') === (expected.plaintext || '')) return null;
  return '下書きの HTML・テキスト版が design.json から作ったものと一致しません。';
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
