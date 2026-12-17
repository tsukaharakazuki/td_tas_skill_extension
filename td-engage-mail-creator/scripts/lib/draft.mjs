// 下書きフォルダの読み書き。下書きは tdx の pull 形式（YAML＋HTML＋テキスト）のまま持ち、
// push はこの形式を tdx engage template push にそのまま渡す。
//
// mail-edit/<下書き名>/
//   work/          編集中の本文（tdx の pull 形式）。AI が直すときもここを直す
//   editor.html    work/ の内容を埋め込んだエディタ（開くための写し。編集結果はここに戻らない）
//   draft.json     どのテンプレートの下書きか・開いた時点の Engage 側の状態
//   runs/<日時>/   plan と push の記録（消さない）
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

export const ROOT = 'mail-edit';

// 空文字と null は同じとみなす（Engage は空のテキスト版を null で返すことがある）
export const sha = (c) => crypto.createHash('sha256')
  .update(JSON.stringify([c.subject || '', c.preheader || null, c.html || '', c.plaintext || null])).digest('hex').slice(0, 16);

// 秒より細かい時刻（同じ秒に 2 回実行しても別フォルダになる）
export const stamp = () => new Date().toISOString().replace(/[-:]/g, '').replace('T', '-').replace('Z', '').replace('.', '-');

export const writeJson = (p, v) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, `${JSON.stringify(v, null, 2)}\n`); };
export const readJson = (p) => JSON.parse(fs.readFileSync(p, 'utf8'));

// エディタ ID: 下書きごとに 1 つ（作り直しても変わらない）。チャットで「エディタID ○○ を開いて」と呼び出すための名前。
// 見間違えやすい文字（0 O 1 I L）を使わない 6 文字
const ID_CHARS = '23456789ABCDEFGHJKMNPQRSTUVWXYZ';
export const newEditorId = () => `E-${Array.from(crypto.randomBytes(6), (b) => ID_CHARS[b % ID_CHARS.length]).join('')}`;
export const editorIdOf = (dir) => {
  const file = path.join(dir, 'draft.json');
  if (!fs.existsSync(file)) return null;
  try { return JSON.parse(fs.readFileSync(file, 'utf8')).editorId || null; } catch (e) { return null; }
};

// フォルダ名に使えない文字を置き換える（日本語はそのまま）
export const slugOf = (name) => cutName(name.trim().replace(/[\\/:*?"<>|\s]+/g, '_').replace(/^\.+/, '_'), 80);

// 長い名前を切る。絵文字の途中で切れたときは、残った半分を捨てる（フォルダ名に使えない文字になるため）
export const cutName = (name, max) => name.slice(0, max).replace(/[\uD800-\uDBFF]$/, '');

// 下書きの記録にある元の名前。フォルダ名と合っていれば null（複製・改名した下書きを見分ける）。
// 大文字・小文字、濁点の表し方、絵文字の途中で切れた文字の違いは、同じ名前とみなす
export function movedFrom(draft, folder) {
  const key = (s) => s.replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])/g, '\uFFFD').normalize('NFC').toLowerCase();
  return typeof draft.slug === 'string' && key(draft.slug) !== key(folder) ? draft.slug : null;
}

export function draftDir(base, slug) {
  if (!slug || /[\\/]|^\.\.?$/.test(slug)) throw new Error(`下書き名が不正です: ${slug}`);
  const dir = path.join(base, ROOT, slug);
  if (!fs.existsSync(path.join(dir, 'draft.json'))) throw new Error(`下書き「${slug}」が見つかりません（${dir}）。list で一覧を確認してください。`);
  // 複製した下書きの中身は、元の下書き・元のテンプレートを指したままなので、使うと元を書き換えてしまう
  const original = movedFrom(readJson(path.join(dir, 'draft.json')), slug);
  if (original) {
    throw new Error(`下書き「${slug}」は、「${original}」を複製したか、フォルダ名を変えたものです。このまま使うと元の下書きやテンプレートを書き換えるため止めました。何も変更していません。名前を変えただけなら、フォルダ名を「${original}」に戻してください。別のメールを作るなら、new か reuse で新しい下書きを作ってください。`);
  }
  return dir;
}

// ---- YAML（tdx の template 形式）の最小限の読み書き ----
// 1 行の値（素の文字列・"..."・'...'・null）だけを扱う。複数行の値なら止める。
function parseScalar(raw) {
  const v = raw.trim();
  const bare = v.replace(/\s+#.*$/, '');
  if (bare === '' || bare === 'null' || bare === '~' || v.startsWith('#')) return null;
  if (/^[|>]/.test(v)) throw new Error('YAML の値が複数行の形式です。このスキルでは扱えません。');
  if (v.startsWith('"')) {
    const m = /^("(?:[^"\\]|\\.)*")\s*(#.*)?$/.exec(v);
    if (!m) throw new Error(`YAML の値が読めません: ${v}`);
    return JSON.parse(m[1]);
  }
  if (v.startsWith("'")) {
    const m = /^'((?:[^']|'')*)'\s*(#.*)?$/.exec(v);
    if (!m) throw new Error(`YAML の値が読めません: ${v}`);
    return m[1].replace(/''/g, "'");
  }
  return v.replace(/\s+#.*$/, '');
}

const KEYS = ['type', 'name', 'subject', 'preheader', 'workspace', 'editor_type', 'html_file', 'plaintext_file'];

export function readYamlFields(text) {
  const out = {};
  const lines = text.split('\n');
  lines.forEach((line, i) => {
    const m = /^([a-z_]+):(.*)$/.exec(line);
    if (!m || !KEYS.includes(m[1])) return;
    // 次の行が字下げされていれば、値が複数行に続いている（このスキルでは扱わない）
    const next = lines.slice(i + 1).find((l) => l.trim() !== '') || '';
    if (/^\s+\S/.test(next) && !/^\s*#/.test(next)) throw new Error(`YAML の ${m[1]} の値が複数行に続いています。1 行に直してください。`);
    out[m[1]] = parseScalar(m[2]);
  });
  for (const k of ['html_file', 'plaintext_file']) {
    if (out[k] && (out[k] !== path.basename(out[k]) || out[k].startsWith('.'))) throw new Error(`YAML の ${k} は、同じフォルダのファイル名だけにしてください: ${out[k]}`);
  }
  return out;
}

// フォルダの中のファイル全部（名前と中身）のハッシュ。送る内容を YAML の名前・種別まで含めて固定する
export function dirSha(dir) {
  const h = crypto.createHash('sha256');
  for (const f of fs.readdirSync(dir).sort()) {
    const p = path.join(dir, f);
    if (!fs.statSync(p).isFile()) continue;
    h.update(f).update('\0').update(fs.readFileSync(p)).update('\0');
  }
  return h.digest('hex').slice(0, 16);
}

// 指定キーの行だけを JSON 形式の文字列（YAML の "..." として有効）で置き換える
export function setYamlFields(text, fields) {
  let out = text;
  for (const [key, value] of Object.entries(fields)) {
    const line = `${key}: ${value == null || value === '' ? 'null' : JSON.stringify(value)}`;
    const re = new RegExp(`^${key}:.*$`, 'm');
    out = re.test(out) ? out.replace(re, () => line) : out.replace(/^(name:.*)$/m, (l) => `${l}\n${line}`);
  }
  return out;
}

export function findYaml(dir) {
  const ymls = fs.readdirSync(dir).filter((f) => /\.ya?ml$/.test(f));
  if (ymls.length !== 1) throw new Error(`${dir} に YAML が ${ymls.length} 個あります（1 個のはず）。`);
  return path.join(dir, ymls[0]);
}

// work/ から本文 4 項目を読む
export function readWork(workDir) {
  const yamlPath = findYaml(workDir);
  const y = readYamlFields(fs.readFileSync(yamlPath, 'utf8'));
  const read = (f) => (f && fs.existsSync(path.join(workDir, f)) ? fs.readFileSync(path.join(workDir, f), 'utf8') : null);
  return {
    meta: { name: y.name, workspace: y.workspace, editorType: y.editor_type, yamlPath, htmlFile: y.html_file, plaintextFile: y.plaintext_file },
    content: { subject: y.subject ?? '', preheader: y.preheader ?? null, html: read(y.html_file) ?? '', plaintext: read(y.plaintext_file) },
  };
}

// tdx は本文が空の項目（html_file / plaintext_file）を YAML に出さない。
// 書き込むときに無ければ、YAML と同じ名前のファイルを作って YAML に足す。
function ensureFileKey(yaml, key, file) {
  const re = new RegExp(`^${key}:.*$`, 'm');
  const current = re.exec(yaml);
  if (current && readYamlFields(current[0])[key]) return yaml;
  if (current) return yaml.replace(re, () => `${key}: ${JSON.stringify(file)}`); // null や空の指定はファイル名に置き換える
  return yaml.replace(/^(variables:.*)$/m, (l) => `${key}: ${JSON.stringify(file)}\n\n${l}`).replace(/\n\n\n/g, '\n\n');
}

export function writeWork(workDir, content) {
  const { meta } = readWork(workDir);
  const stem = path.basename(meta.yamlPath).replace(/\.ya?ml$/, '');
  const htmlFile = meta.htmlFile || `${stem}.html`;
  const textFile = meta.plaintextFile || `${stem}.txt`;
  let yaml = setYamlFields(fs.readFileSync(meta.yamlPath, 'utf8'), { subject: content.subject, preheader: content.preheader });
  yaml = ensureFileKey(ensureFileKey(yaml, 'html_file', htmlFile), 'plaintext_file', textFile);
  if (!/^html_file:/m.test(yaml) || !/^plaintext_file:/m.test(yaml)) throw new Error('YAML に html_file / plaintext_file を足せませんでした（variables: の行がありません）。');
  fs.writeFileSync(meta.yamlPath, yaml);
  fs.writeFileSync(path.join(workDir, htmlFile), content.html ?? '');
  fs.writeFileSync(path.join(workDir, textFile), content.plaintext ?? '');
}

// 新規テンプレートの work/ を作る（tdx の pull と同じ形）
export function createWork(workDir, { workspace, name, subject, html, plaintext }) {
  fs.mkdirSync(workDir, { recursive: true });
  const file = 'template';
  const yaml = [
    'type: template',
    `name: ${JSON.stringify(name)}`,
    `subject: ${JSON.stringify(subject)}`,
    'preheader: null',
    `workspace: ${JSON.stringify(workspace)}`,
    'editor_type: grapesjs',
    `html_file: ${file}.html`,
    `plaintext_file: ${file}.txt`,
    '',
    'variables: []',
    '',
  ].join('\n');
  fs.writeFileSync(path.join(workDir, `${file}.yaml`), yaml);
  fs.writeFileSync(path.join(workDir, `${file}.html`), html);
  fs.writeFileSync(path.join(workDir, `${file}.txt`), plaintext);
  writeJson(path.join(workDir, 'tdx.json'), { engage_workspace: workspace });
}

// 下書きが「Engage と同じ」とみなす本文の指紋。ブロック型では Engage が保存時に HTML を整えるため、
// 送った時点の下書きの指紋（localSha）を基準にする
export const baseShaOf = (draft) => (draft.remote ? (draft.remote.localSha || draft.remote.sha) : null);
