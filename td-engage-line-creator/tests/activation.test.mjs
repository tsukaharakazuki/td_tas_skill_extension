import { test } from 'node:test';
import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { prepare, activationBlock } from '../scripts/richmenu_activation.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT = path.join(here, '..', 'scripts', 'richmenu_activation.mjs');

const tmp = () => fs.mkdtempSync(path.join(os.tmpdir(), 'td-line-activation-'));
const sha = p => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const treeHash = dir => {
  const out = [];
  const walk = d => { for (const e of fs.readdirSync(d, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) { const f = path.join(d, e.name); if (e.isDirectory()) walk(f); else out.push(path.relative(dir, f) + ':' + sha(f)); } };
  walk(dir);
  return crypto.createHash('sha256').update(out.join('\n')).digest('hex');
};

// Build a fake pulled project: tdx.json + one child segment YAML under a parent folder.
function project({ segmentBody = 'name: VIP\nkind: batch\nrule:\n  type: And\n  conditions: []\n' } = {}) {
  const root = tmp();
  const dir = path.join(root, 'project');
  fs.mkdirSync(path.join(dir, 'segments', 'customer-360'), { recursive: true });
  fs.writeFileSync(path.join(dir, 'tdx.json'), JSON.stringify({ parent_segment: 'Customer 360' }) + '\n');
  fs.writeFileSync(path.join(dir, 'segments', 'customer-360', 'vip.yml'), segmentBody);
  return { root, dir, rel: path.join('segments', 'customer-360', 'vip.yml') };
}

const good = (p, extra = {}) => ({
  project: p.dir,
  'segment-file': p.rel,
  out: path.join(p.root, 'check-copy'),
  connection: 'LINE Messaging Prod',
  'rich-menu-id': 'richmenu-abc123',
  'line-uid-column': 'line_uid',
  'activation-name': 'rich-menu-link-vip',
  ...extra,
});
const argvOf = o => ['prepare', ...Object.entries(o).flatMap(([k, v]) => [`--${k}`, v])];

test('prepare appends one rich-menu activation to a COPY and leaves the original project untouched', () => {
  const p = project();
  const before = treeHash(p.dir);
  const r = prepare(argvOf(good(p)));
  assert.equal(r.pushed, false);
  assert.equal(treeHash(p.dir), before, 'original project changed');
  const copied = fs.readFileSync(path.join(r.out, p.rel), 'utf8');
  assert.match(copied, /\nactivations:\n  - name: "rich-menu-link-vip"\n    connection: "LINE Messaging Prod"\n    columns:\n      - "line_uid"\n    connector_config:\n      target: "rich_menu"\n      rich_menu_action: "link"\n      use_rich_menu_id: true\n      rich_menu_id: "richmenu-abc123"\n      rich_menu_skip_invalid_users: true\n$/);
  assert.ok(fs.existsSync(path.join(r.out, 'tdx.json')), 'copy keeps tdx.json for dry-run context');
  assert.equal(fs.existsSync(path.join(r.out, 'activation-report.json')), true);
});

test('the dry-run command is --dry-run only: no -y, no plain push', () => {
  const p = project();
  const r = prepare(argvOf(good(p)));
  assert.match(r.dry_run_command, /tdx sg push --dry-run /);
  assert.doesNotMatch(r.dry_run_command, / -y|--yes| --delete/);
  assert.doesNotMatch(r.dry_run_command, /launch|activate/);
  const unsafeName = "copy '$(printf injected)`printf injected`";
  const quoted = prepare(argvOf(good(p, { out: path.join(p.root, unsafeName) })));
  const shellQuote = value => "'" + value.replace(/'/g, "'\\''") + "'";
  assert.equal(quoted.dry_run_command, `cd ${shellQuote(quoted.out)} && tdx sg push --dry-run ${shellQuote(p.rel)}`);
});

test('an existing top-level activations block is refused, never rewritten', () => {
  const p = project({ segmentBody: 'name: VIP\nactivations:\n  - name: old\n' });
  assert.throws(() => prepare(argvOf(good(p))), { code: 'ACTIVATIONS_EXIST' });
});

test('placeholder and malformed rich menu IDs are refused', () => {
  for (const id of ['__REQUIRED_INITIAL_MENU_ID__', 'YOUR_RICH_MENU_ID', '<richmenu id>', 'rich menu', 'richmenu/abc', '']) {
    const p = project();
    assert.throws(() => prepare(argvOf(good(p, { 'rich-menu-id': id }))), `should refuse ${JSON.stringify(id)}`);
  }
});

test('placeholder connection, bad column identifiers and multi-line names are refused', () => {
  const p = project();
  assert.throws(() => prepare(argvOf(good(p, { connection: 'TODO connection' }))), { code: 'PLACEHOLDER' });
  assert.throws(() => prepare(argvOf(good(p, { 'line-uid-column': 'line-uid' }))), { code: 'INVALID_ARG' });
  assert.throws(() => prepare(argvOf(good(p, { 'activation-name': 'a\nb' }))), { code: 'INVALID_ARG' });
});

test('segment file must be a relative YAML inside the project', () => {
  const p = project();
  assert.throws(() => prepare(argvOf(good(p, { 'segment-file': '../escape.yml' }))), { code: 'UNSAFE_PATH' });
  assert.throws(() => prepare(argvOf(good(p, { 'segment-file': path.join(p.dir, 'tdx.json') }))), { code: 'UNSAFE_PATH' });
  assert.throws(() => prepare(argvOf(good(p, { 'segment-file': 'segments/customer-360/vip.txt' }))), { code: 'UNSAFE_PATH' });
});

test('the output must be new and outside the project', () => {
  const p = project();
  fs.mkdirSync(path.join(p.root, 'already'));
  assert.throws(() => prepare(argvOf(good(p, { out: path.join(p.root, 'already') }))), { code: 'OUT_EXISTS' });
  assert.throws(() => prepare(argvOf(good(p, { out: path.join(p.dir, 'nested-copy') }))), { code: 'UNSAFE_PATH' });
  assert.throws(() => prepare(argvOf(good(p, { out: path.join(p.dir, '..copy') }))), { code: 'UNSAFE_PATH' });
  assert.equal(fs.existsSync(path.join(p.dir, '..copy')), false);
  const sibling = path.join(p.root, '..sibling-copy');
  prepare(argvOf(good(p, { out: sibling })));
  assert.ok(fs.existsSync(path.join(sibling, 'tdx.json')));
});

test('a project without tdx.json is refused', () => {
  const p = project();
  fs.rmSync(path.join(p.dir, 'tdx.json'));
  assert.throws(() => prepare(argvOf(good(p))), { code: 'NOT_A_PROJECT' });
});

test('symbolic links inside the project are refused before copying', () => {
  const p = project();
  fs.symlinkSync(path.join(p.root, 'outside.txt'), path.join(p.dir, 'link.yml'));
  assert.throws(() => prepare(argvOf(good(p))), { code: 'UNSAFE_PATH' });
});

test('missing or duplicate arguments fail with usage, and the CLI never runs tdx', () => {
  const p = project();
  assert.throws(() => prepare(argvOf({ ...good(p), 'connection': undefined })), { code: 'USAGE' });
  assert.throws(() => prepare(['push', '--project', p.dir]), { code: 'USAGE' });
  assert.throws(() => prepare(['prepare', '--project', p.dir, '--project', p.dir]), { code: 'USAGE' });
  const src = fs.readFileSync(SCRIPT, 'utf8');
  assert.doesNotMatch(src, /child_process|execFile|spawn|fetch\(|node:https|node:http/);
});

test('activationBlock quotes every string and omits schedule (dry-run decides)', () => {
  const block = activationBlock({ activationName: 'a "quoted" name', connection: 'C\\X', richMenuId: 'richmenu-1', lineUidColumn: 'line_uid' });
  assert.match(block, /name: "a \\"quoted\\" name"/);
  assert.match(block, /connection: "C\\\\X"/);
  assert.doesNotMatch(block, /schedule/);
});

test('CLI prints JSON errors and exits 2 on refusal', async () => {
  const { spawnSync } = await import('node:child_process');
  const p = project();
  const r = spawnSync(process.execPath, [SCRIPT, 'prepare', '--project', p.dir], { encoding: 'utf8' });
  assert.equal(r.status, 2);
  assert.equal(JSON.parse(r.stderr).pushed, false);
});
