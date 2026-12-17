// work/ の内容を埋め込んだ editor.html を作る。
// エディタは AI Studio の閲覧画面（sandbox）で動くだけで、作業フォルダには書き戻せない。
// 編集結果は「保存ファイル（<下書き名>.mail.json）」として外に出し、import で取り込む。
// HTML 型は assets/editor.html、ブロック型は assets/block-editor.html（＋blocks.mjs と block-editor.js）を使う。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { readWork, readJson, writeJson, sha, newEditorId } from './draft.mjs';
import { readDesign } from './design.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const ASSETS = path.join(here, '..', '..', 'assets');
const asScript = (file) => fs.readFileSync(file, 'utf8').replace(/^export\s+/gm, '');

// <script> の中に置いても壊れない JSON（</script> や U+2028 を逃がす）
const scriptSafeJson = (v) => JSON.stringify(v)
  .replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026')
  .replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');

export function buildEditor(dir) {
  const draft = readJson(path.join(dir, 'draft.json'));
  const { content } = readWork(path.join(dir, 'work'));
  const baseSha = sha(content);
  const blocks = draft.mode === 'blocks';
  // エディタ ID が無い古い下書きには、ここで付ける（作り直しても同じ ID を使う）
  const editorId = draft.editorId || newEditorId();
  const lastSave = draft.saves && draft.saves.length ? draft.saves[draft.saves.length - 1].at : null;
  const data = { slug: draft.slug, workspace: draft.workspace, templateName: draft.templateName, isNew: !draft.remote, baseSha, content, editorId, lastSave };
  if (blocks) data.design = readDesign(dir);
  // 本文に置き換えの目印と同じ文字列があっても壊れないよう、プログラムを先に、本文（DATA）を最後に埋め込む
  let html = fs.readFileSync(path.join(ASSETS, blocks ? 'block-editor.html' : 'editor.html'), 'utf8')
    .replace('/*__LINT__*/', () => asScript(path.join(here, 'checks.mjs')));
  if (blocks) {
    html = html.replace('/*__BLOCKS__*/', () => asScript(path.join(here, 'blocks.mjs')))
      .replace('/*__APP__*/', () => fs.readFileSync(path.join(ASSETS, 'block-editor.js'), 'utf8'));
  }
  html = html.replace('"__DATA__"', () => scriptSafeJson(data));
  fs.writeFileSync(path.join(dir, 'editor.html'), html);
  writeJson(path.join(dir, 'draft.json'), { ...draft, editorId, editorSha: baseSha, editorBuiltAt: new Date().toISOString() });
  return { path: path.join(dir, 'editor.html'), baseSha, editorId };
}
