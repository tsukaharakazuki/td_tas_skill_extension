// tdx CLI の呼び出し。読み取り（show / pull）と書き込み（push）だけをここに集める。
// 認証は tdx CLI のものをそのまま使う（AI Studio では Treasure Data の接続）。
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

const TDX = process.env.TDX_BIN || 'tdx';

// merge: 標準エラーも返す（tdx は push / validate の要約を標準エラーに出す）
function tdx(args, { cwd, merge } = {}) {
  const r = spawnSync(TDX, args, { cwd, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 });
  const out = `${r.stdout || ''}`;
  const all = `${r.stdout || ''}${r.stderr || ''}`;
  if (r.error || r.status !== 0) {
    const msg = all.trim().split('\n').slice(-6).join('\n');
    throw new Error(`tdx ${args.slice(0, 3).join(' ')} が失敗しました:\n${msg || (r.error && r.error.message) || `終了コード ${r.status}`}`);
  }
  return merge ? all : out;
}

const unwrap = (d) => {
  const x = Array.isArray(d) ? d[0] : d;
  return x && x.data ? x.data : x;
};

// テンプレートの今の状態。見つからなければ null。
export function showTemplate(workspace, nameOrId) {
  let raw;
  try {
    raw = tdx(['engage', 'template', 'show', nameOrId, '--workspace', workspace, '--full', '--json']);
  } catch (e) {
    if (/not found|見つかりません|No template/i.test(e.message)) return null;
    throw e;
  }
  const d = unwrap(JSON.parse(raw));
  if (!d || !d.attributes) return null;
  const a = d.attributes;
  return {
    id: d.id,
    name: a.name,
    updatedAt: a.updatedAt,
    editorType: a.editorType,
    content: { subject: a.subjectTemplate ?? '', preheader: a.preheaderTemplate ?? null, html: a.htmlTemplate ?? '', plaintext: a.plaintextTemplate ?? null },
  };
}

export function listTemplateNames(workspace) {
  const raw = tdx(['engage', 'template', 'list', '--workspace', workspace, '--json']);
  const arr = JSON.parse(raw);
  return (Array.isArray(arr) ? arr : arr.data || []).map((t) => (t.attributes ? t.attributes.name : t.name));
}

// tdx の pull 形式（YAML・HTML・テキスト・tdx.json）で destDir に書き出す。
// tdx は templates/<WS>/ の下に書くので、一時フォルダに pull してから移す。
export function pullTemplate(workspace, name, destDir) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'me-pull-'));
  try {
    tdx(['engage', 'template', 'pull', '--workspace', workspace, '--name', name, '--yes'], { cwd: tmp });
    const root = path.join(tmp, 'templates');
    const dirs = fs.existsSync(root) ? fs.readdirSync(root) : [];
    if (dirs.length !== 1) throw new Error(`pull の結果が想定外です（templates/ の下に ${dirs.length} 個のフォルダ）。`);
    fs.mkdirSync(destDir, { recursive: true });
    fs.cpSync(path.join(root, dirs[0]), destDir, { recursive: true });
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}

export function validateDir(dir) {
  return tdx(['engage', 'template', 'validate', dir], { merge: true });
}

export function pushDir(dir, workspace, { dryRun }) {
  const args = ['engage', 'template', 'push', dir, '--workspace', workspace, dryRun ? '--dry-run' : '--yes'];
  return tdx(args, { merge: true });
}
