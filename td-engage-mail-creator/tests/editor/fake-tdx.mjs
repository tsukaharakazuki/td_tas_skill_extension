#!/usr/bin/env node
// テスト用の tdx の偽物。Engage の状態は環境変数 FAKE_STATE の JSON に持つ。
// 本物と同じ引数・出力の形だけを真似る（show / list / pull / validate / push）。
// FAKE_SANITIZE=1 のときは保存時に HTML コメントと <!DOCTYPE> を消す（Engage のサニタイズの代わり）。
import fs from 'node:fs';
import path from 'node:path';

const statePath = process.env.FAKE_STATE;
const load = () => JSON.parse(fs.readFileSync(statePath, 'utf8'));
const save = (s) => fs.writeFileSync(statePath, JSON.stringify(s, null, 2));
const args = process.argv.slice(3); // engage を除く: template <sub> ...
const flag = (k) => { const i = args.indexOf(k); return i >= 0 ? args[i + 1] : undefined; };
const find = (s, ws, ref) => s.templates.find((t) => t.workspace === ws && (t.id === ref || t.name === ref));
const slug = (n) => n.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '_');

function readYaml(dir) {
  const f = fs.readdirSync(dir).find((x) => x.endsWith('.yaml'));
  const y = {};
  for (const line of fs.readFileSync(path.join(dir, f), 'utf8').split('\n')) {
    const m = /^([a-z_]+): (.*)$/.exec(line);
    if (!m) continue;
    const v = m[2].trim();
    y[m[1]] = v === 'null' ? null : v.startsWith('"') ? JSON.parse(v) : v;
  }
  return y;
}

const [, sub] = args;
const s = load();
const ws = flag('--workspace');
if (sub === 'show') {
  const t = find(s, ws, args[2]);
  if (!t) { process.stderr.write(`Template not found: ${args[2]}\n`); process.exit(1); }
  process.stdout.write(JSON.stringify([{ data: { id: t.id, attributes: { name: t.name, updatedAt: t.updatedAt, editorType: t.editorType, subjectTemplate: t.subject, preheaderTemplate: t.preheader, htmlTemplate: t.html, plaintextTemplate: t.plaintext } } }]));
} else if (sub === 'list') {
  process.stdout.write(JSON.stringify(s.templates.filter((t) => t.workspace === ws).map((t) => ({ name: t.name }))));
} else if (sub === 'pull') {
  const t = find(s, ws, flag('--name'));
  if (!t) { process.stdout.write(`No templates found in workspace '${ws}'\n`); process.exit(0); }
  const dir = path.join(process.cwd(), 'templates', slug(ws));
  fs.mkdirSync(dir, { recursive: true });
  const b = slug(t.name);
  // 本物の tdx と同じく、空の件名・本文・テキスト版は YAML にもファイルにも出さない
  const lines = ['type: template', `name: ${t.name}`];
  if (t.subject) lines.push(`subject: ${JSON.stringify(t.subject)}`);
  lines.push(`preheader: ${t.preheader == null ? 'null' : JSON.stringify(t.preheader)}`, `workspace: ${ws}`, `editor_type: ${t.editorType}`);
  if (t.html) { lines.push(`html_file: ${b}.html`); fs.writeFileSync(path.join(dir, `${b}.html`), t.html); }
  if (t.plaintext) { lines.push(`plaintext_file: ${b}.txt`); fs.writeFileSync(path.join(dir, `${b}.txt`), t.plaintext); }
  lines.push('', 'variables: []', '');
  fs.writeFileSync(path.join(dir, `${b}.yaml`), lines.join('\n'));
  fs.writeFileSync(path.join(dir, 'tdx.json'), JSON.stringify({ engage_workspace: ws }));
} else if (sub === 'validate') {
  const y = readYaml(args[2]);
  if (!y.name) { process.stderr.write('invalid\n'); process.exit(1); }
  process.stdout.write('All 1 template(s) valid\n');
} else if (sub === 'push') {
  const dir = args[2];
  const y = readYaml(dir);
  const t = find(s, ws, y.name);
  if (args.includes('--dry-run')) {
    process.stdout.write(`Push summary for workspace '${ws}':\n  ${t ? '~ 1 templates to update' : '+ 1 new templates'}:\n    ${t ? '~' : '+'} ${y.name}\n\n[Dry run] No changes were applied\n`);
    process.exit(0);
  }
  if (process.env.FAKE_PUSH_FAIL) { process.stderr.write('HTTP 500\n'); process.exit(1); }
  // 本物の tdx と同じく、YAML にファイル指定がある項目だけ送る
  const read = (f) => (f ? fs.readFileSync(path.join(dir, f), 'utf8') : undefined);
  let html = read(y.html_file);
  if (html !== undefined && process.env.FAKE_SANITIZE) html = html.replace(/<!--[\s\S]*?-->/g, '').replace(/^<!DOCTYPE html>/i, '');
  const txt = read(y.plaintext_file);
  const next = { ...(y.subject ? { subject: y.subject } : {}), preheader: y.preheader, ...(html !== undefined ? { html } : {}), ...(txt !== undefined ? { plaintext: txt || null } : {}), updatedAt: new Date().toISOString() };
  if (t) Object.assign(t, next);
  else s.templates.push({ id: `id-${s.templates.length + 1}`, name: y.name, workspace: ws, editorType: 'grapesjs', ...next });
  save(s);
  process.stdout.write(`pushed ${y.name}\n`);
} else {
  process.stderr.write(`fake-tdx: unsupported ${args.join(' ')}\n`);
  process.exit(2);
}
