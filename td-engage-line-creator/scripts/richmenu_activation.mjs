#!/usr/bin/env node
/* Offline only. Prepares a COPY of a pulled segment project with ONE LINE rich-menu activation.
   Never pushes, never calls tdx or the network, never edits the original project.
   The caller then runs `tdx sg push --dry-run` on the copy (see references/richmenu.md). */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const fail = (code, message) => { const e = new Error(message); e.code = code; throw e; };
const SKIP = new Set(['.git', 'node_modules', '.DS_Store']);
const PLACEHOLDER = /__|YOUR[_ -]|TODO|<[^>]+>|example\.(com|org|net)|未設定|要指定|REQUIRED/i;
const q = value => JSON.stringify(value); // JSON strings are valid YAML double-quoted scalars.
const shellQuote = value => "'" + String(value).replace(/'/g, "'\\''") + "'";
const USAGE = 'Usage: richmenu_activation.mjs prepare --project <pulled project dir> --segment-file <relative .yml> --out <new dir outside the project> --connection <LINE connection name> --rich-menu-id <real LINE rich menu id> --line-uid-column <segment column holding LINE user id> --activation-name <name>';
const ARGS = ['project', 'segment-file', 'out', 'connection', 'rich-menu-id', 'line-uid-column', 'activation-name'];

export function parseArgs(argv) {
  if (argv[0] !== 'prepare') fail('USAGE', USAGE);
  const options = {};
  for (let i = 1; i < argv.length; i += 2) {
    const key = (argv[i] || '').replace(/^--/, '');
    const value = argv[i + 1];
    if (!ARGS.includes(key) || value === undefined || value.startsWith('--') || Object.hasOwn(options, key)) fail('USAGE', `Invalid, duplicate, or missing argument: ${argv[i]}\n${USAGE}`);
    options[key] = value;
  }
  for (const key of ARGS) if (!Object.hasOwn(options, key)) fail('USAGE', `--${key} is required\n${USAGE}`);
  return options;
}

function oneLine(value, label, max) {
  if (typeof value !== 'string' || !value.trim() || value.length > max || /[\r\n\u0000-\u001f]/.test(value)) fail('INVALID_ARG', `${label} must be one line of 1 to ${max} characters`);
  if (PLACEHOLDER.test(value)) fail('PLACEHOLDER', `${label} is a placeholder. Provide the real value.`);
  return value.trim();
}

function realDirectory(value, label) {
  const abs = path.resolve(value);
  let stat;
  try { stat = fs.lstatSync(abs); } catch { fail('NOT_FOUND', `${label} does not exist`); }
  if (!stat.isDirectory() || stat.isSymbolicLink()) fail('UNSAFE_PATH', `${label} must be a real directory, not a symbolic link`);
  return fs.realpathSync(abs);
}

function copyTree(src, dst) {
  fs.mkdirSync(dst, { mode: 0o700 });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    if (SKIP.has(entry.name)) continue;
    if (entry.isSymbolicLink()) fail('UNSAFE_PATH', `Symbolic link in the project is refused: ${entry.name}`);
    const from = path.join(src, entry.name), to = path.join(dst, entry.name);
    if (entry.isDirectory()) copyTree(from, to);
    else if (entry.isFile()) fs.copyFileSync(from, to);
  }
}

export function activationBlock({ activationName, connection, richMenuId, lineUidColumn }) {
  // Keys follow tdx segment activations (name, connection, columns, connector_config) and the
  // connector schema for line_messaging. `schedule` is intentionally omitted: dry-run decides whether it is required.
  return [
    '',
    'activations:',
    `  - name: ${q(activationName)}`,
    `    connection: ${q(connection)}`,
    '    columns:',
    `      - ${q(lineUidColumn)}`,
    '    connector_config:',
    '      target: "rich_menu"',
    '      rich_menu_action: "link"',
    '      use_rich_menu_id: true',
    `      rich_menu_id: ${q(richMenuId)}`,
    '      rich_menu_skip_invalid_users: true',
    '',
  ].join('\n');
}

export function prepare(argv) {
  const options = parseArgs(argv);
  const project = realDirectory(options.project, '--project');
  if (!fs.existsSync(path.join(project, 'tdx.json'))) fail('NOT_A_PROJECT', 'The project must contain tdx.json (created by tdx sg pull)');

  const rel = options['segment-file'];
  if (path.isAbsolute(rel) || rel.split(/[\\/]/).includes('..') || !/\.ya?ml$/i.test(rel)) fail('UNSAFE_PATH', '--segment-file must be a relative .yml or .yaml path inside the project');
  const source = path.join(project, rel);
  let stat;
  try { stat = fs.lstatSync(source); } catch { fail('NOT_FOUND', '--segment-file does not exist in the project'); }
  if (!stat.isFile() || stat.isSymbolicLink()) fail('UNSAFE_PATH', '--segment-file must be a regular file');

  const connection = oneLine(options.connection, '--connection', 200);
  const richMenuId = oneLine(options['rich-menu-id'], '--rich-menu-id', 128);
  if (!/^[A-Za-z0-9_-]+$/.test(richMenuId)) fail('INVALID_ARG', '--rich-menu-id may contain only letters, digits, underscore and hyphen');
  const lineUidColumn = oneLine(options['line-uid-column'], '--line-uid-column', 128);
  if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(lineUidColumn)) fail('INVALID_ARG', '--line-uid-column must be a plain column identifier');
  const activationName = oneLine(options['activation-name'], '--activation-name', 100);

  const text = fs.readFileSync(source, 'utf8');
  if (/^activations\s*:/m.test(text)) fail('ACTIVATIONS_EXIST', 'The segment already has activations. Merge by hand in a copy; this tool will not rewrite them.');

  const outParent = fs.realpathSync(path.dirname(path.resolve(options.out)));
  const out = path.join(outParent, path.basename(path.resolve(options.out)));
  if (fs.existsSync(out)) fail('OUT_EXISTS', '--out must not exist yet');
  // A sibling named like "..copy" also starts with "..", so compare whole path segments.
  const inside = (parent, child) => { const r = path.relative(parent, child); return r === '' || (r !== '..' && !r.startsWith('..' + path.sep) && !path.isAbsolute(r)); };
  if (inside(project, out)) fail('UNSAFE_PATH', '--out must be outside the project');
  if (inside(out, project)) fail('UNSAFE_PATH', 'The project must not be inside --out');

  copyTree(project, out);
  const target = path.join(out, rel);
  const block = activationBlock({ activationName, connection, richMenuId, lineUidColumn });
  fs.writeFileSync(target, (text.endsWith('\n') ? text : text + '\n') + block, { flag: 'w' });

  const report = {
    format: 'td-engage-richmenu-activation-check',
    version: 1,
    pushed: false,
    note: 'Prepared copy only. Nothing was pushed or activated.',
    segment_file: rel,
    activation: { name: activationName, connection, rich_menu_id: richMenuId, line_uid_column: lineUidColumn, target: 'rich_menu', rich_menu_action: 'link', rich_menu_skip_invalid_users: true },
    warnings: [
      'Linking applies to every user in the segment. Unlinking takes effect quickly. Do not push without separate approval.',
      'The rich menu must already exist in LINE, belong to the same channel as the connection, and have its image applied.',
      'The line_uid mapping (columns) and whether schedule is required are unverified; the dry-run output decides.',
      'When and how the activation runs after push is not documented. Confirm before any push.',
    ],
  };
  fs.writeFileSync(path.join(out, 'activation-report.json'), JSON.stringify(report, null, 2) + '\n', { flag: 'wx' });
  return {
    command: 'prepare',
    out,
    segment_file: target,
    pushed: false,
    dry_run_command: `cd ${shellQuote(out)} && tdx sg push --dry-run ${shellQuote(rel)}`,
    warnings: report.warnings,
  };
}

const invokedDirectly = process.argv[1] && (() => { try { return fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url)); } catch { return false; } })();
if (invokedDirectly) {
  try {
    console.log(JSON.stringify(prepare(process.argv.slice(2)), null, 2));
  } catch (error) {
    console.error(JSON.stringify({ ok: false, error: { code: error.code || 'ERROR', message: error.message }, pushed: false, offline: true }, null, 2));
    process.exitCode = 2;
  }
}
