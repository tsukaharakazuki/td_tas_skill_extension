#!/usr/bin/env node
/* Offline-only CLI. No network, subprocesses, credentials, or TD CLI integration. */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { compile, newDesign } from './model.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
export const MAX_PAYLOAD_BYTES = 2 * 1024 * 1024;
export const REQUIRED_FILES = ['SKILL.md', 'scripts/model.mjs', 'scripts/le.mjs', 'assets/editor.html', 'assets/editor.js', 'assets/line-brand-icon.png', 'assets/line-brand-icon.NOTICE.md', 'tests/core.test.mjs', 'references/design.md', 'references/message-types.md', 'references/richmenu.md', 'references/dam-images.md', 'references/handoff.md', 'references/team-operation.md', 'references/imagemap.md'];
const fail = (code, message) => { const e = new Error(message); e.code = code; throw e; };
const own = (v, k) => Object.prototype.hasOwnProperty.call(v, k);
const json = v => JSON.stringify(v, null, 2) + '\n';
const sha = v => crypto.createHash('sha256').update(typeof v === 'string' ? v : canonical(v)).digest('hex');
const token = () => crypto.randomBytes(8).toString('hex');
const inside = (base, target) => target === base || target.startsWith(base + path.sep);

export function canonical(value) {
  if (value === null || typeof value !== 'object') return JSON.stringify(value);
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  return '{' + Object.keys(value).sort().map(k => JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
}
export function designSha(design) { return sha(design); }
const YAML_ORDER = ['type', 'name', 'campaign_type', 'line', 'line_sender_account_id', 'messages', 'text', 'alt_text', 'base_url', 'base_size', 'width', 'height', 'actions', 'link_uri', 'label', 'area', 'x', 'y', 'contents'];
function yamlScalar(v) {
  if (typeof v === 'string') return JSON.stringify(v);
  if (typeof v === 'number' && Number.isFinite(v)) return String(v);
  if (typeof v === 'boolean') return String(v);
  if (v === null) return 'null';
  fail('YAML_VALUE', 'Unsupported YAML scalar');
}
function yamlKeys(value) { return Object.keys(value).filter(k => value[k] !== undefined && value[k] !== '').sort((a, b) => { const ia = YAML_ORDER.indexOf(a), ib = YAML_ORDER.indexOf(b); return (ia < 0 ? 999 : ia) - (ib < 0 ? 999 : ib) || (a < b ? -1 : a > b ? 1 : 0); }); }
function yamlBlock(value, indent) {
  const pad = ' '.repeat(indent), lines = [];
  if (Array.isArray(value)) {
    if (!value.length) return [pad + '[]'];
    for (const item of value) {
      if (item !== null && typeof item === 'object' && !Array.isArray(item) && yamlKeys(item).length) {
        const nested = yamlObject(item, indent + 2);
        lines.push(pad + '- ' + nested[0].slice(indent + 2), ...nested.slice(1));
      } else if (Array.isArray(item) || (item && typeof item === 'object')) lines.push(pad + '- ' + JSON.stringify(item));
      else lines.push(pad + '- ' + yamlScalar(item));
    }
    return lines;
  }
  return yamlObject(value, indent);
}
function yamlObject(value, indent) {
  const pad = ' '.repeat(indent), lines = [];
  for (const key of yamlKeys(value)) {
    const v = value[key];
    if (Array.isArray(v)) { if (!v.length) lines.push(pad + key + ': []'); else lines.push(pad + key + ':', ...yamlBlock(v, indent + 2)); }
    else if (v !== null && typeof v === 'object') { if (!yamlKeys(v).length) lines.push(pad + key + ': {}'); else lines.push(pad + key + ':', ...yamlObject(v, indent + 2)); }
    else lines.push(pad + key + ': ' + yamlScalar(v));
  }
  return lines;
}
/* Deterministic block YAML: JSON-quoted strings, fixed key order, empty optional strings omitted. */
export function campaignYaml(campaign) { return yamlObject(campaign, 0).join('\n') + '\n'; }
export function scriptSafe(value) { return JSON.stringify(value).replace(/</g, '\\u003c').replace(/>/g, '\\u003e').replace(/&/g, '\\u0026').replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029'); }
export function slugify(name) {
  if (typeof name !== 'string') fail('INVALID_NAME', 'Name must be a string');
  name = name.normalize('NFKC');
  if (!name.trim() || /[./\\\u0000-\u001f\u007f]/u.test(name)) fail('INVALID_NAME', 'Name must not contain slashes, dots, or controls');
  const slug = name.trim().toLowerCase().replace(/[^\p{L}\p{N}_-]+/gu, '-').replace(/-+/g, '-').replace(/^[-_]+|[-_]+$/g, '');
  if (!slug || Array.from(slug).length > 80 || slug === 'my' || /[./\\\u0000-\u001f\u007f]/u.test(slug)) fail('INVALID_NAME', 'Choose a name of at most 80 characters other than reserved my');
  return slug;
}
function draftSlug(value) {
  const slug = slugify(value);
  if (slug !== value) fail('INVALID_DRAFT', '--draft must be the exact slug returned by new');
  return slug;
}
function rootBase(value) {
  if (typeof value !== 'string' || !value) fail('BASE_REQUIRED', '--base is required');
  const absolute = path.resolve(value);
  let stat;
  try { stat = fs.lstatSync(absolute); } catch { fail('BASE_NOT_FOUND', '--base must be an existing directory'); }
  if (!stat.isDirectory() || stat.isSymbolicLink()) fail('UNSAFE_PATH', '--base must be a directory, not a symlink');
  return fs.realpathSync(absolute);
}
/* Reject every symlink beneath the explicitly selected real base, including in-base links. */
function safePath(base, ...parts) {
  const target = path.resolve(base, ...parts);
  if (!inside(base, target)) fail('UNSAFE_PATH', 'Path escapes the selected base');
  let current = base;
  for (const part of path.relative(base, target).split(path.sep).filter(Boolean)) {
    current = path.join(current, part);
    try {
      const stat = fs.lstatSync(current);
      if (stat.isSymbolicLink() || !inside(base, fs.realpathSync(current))) fail('UNSAFE_PATH', 'Symlink paths are not allowed');
    } catch (e) { if (e.code !== 'ENOENT') throw e; }
  }
  return target;
}
function directory(base, ...parts) {
  let current = base;
  for (const part of parts) {
    current = safePath(base, path.relative(base, current), part);
    try { fs.mkdirSync(current, { mode: 0o700 }); } catch (e) { if (e.code !== 'EEXIST') throw e; }
    if (!fs.lstatSync(current).isDirectory()) fail('UNSAFE_PATH', 'Expected a directory');
  }
  return current;
}
function readJSON(file, limit = MAX_PAYLOAD_BYTES) {
  let fd;
  try {
    fd = fs.openSync(file, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
    const stat = fs.fstatSync(fd);
    if (!stat.isFile() || stat.size > limit) fail('PAYLOAD_SIZE', 'JSON must be a regular file no larger than ' + limit + ' bytes');
    const raw = fs.readFileSync(fd, 'utf8');
    if (Buffer.byteLength(raw) > limit) fail('PAYLOAD_SIZE', 'JSON payload exceeds the byte limit');
    try { return JSON.parse(raw); } catch { fail('INVALID_JSON', 'Invalid JSON in ' + path.basename(file)); }
  } finally { if (fd !== undefined) fs.closeSync(fd); }
}
function writeNew(base, file, value, mode = 0o600) {
  file = safePath(base, path.relative(base, file));
  fs.writeFileSync(file, value, { flag: 'wx', mode });
}
function replace(base, file, value) {
  safePath(base, path.relative(base, file));
  const tmp = file + '.tmp-' + token();
  try { writeNew(base, tmp, value); safePath(base, path.relative(base, file)); fs.renameSync(tmp, file); }
  finally { try { fs.unlinkSync(tmp); } catch (e) { if (e.code !== 'ENOENT') throw e; } }
}
function schema(design, kind) {
  if (!design || typeof design !== 'object' || Array.isArray(design) || design.schemaVersion !== 1 || !['message', 'richmenu'].includes(design.kind)) fail('INVALID_SCHEMA', 'Requires schemaVersion 1 and kind message or richmenu');
  if (kind && design.kind !== kind) fail('KIND_CHANGED', 'Import cannot change the draft kind');
  const obj = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  if (typeof design.name !== 'string' || typeof design.altText !== 'string' || !Array.isArray(design.messages) || !design.messages.length || design.messages.some(m => !obj(m) || typeof m.preset !== 'string' || !Array.isArray(m.cards) || !m.cards.length || m.cards.some(c => !obj(c) || (c.actions !== undefined && (!Array.isArray(c.actions) || c.actions.some(a => !obj(a))))))) fail('INVALID_SCHEMA', 'Invalid message/card/action structure');
  if (design.kind === 'richmenu' && (!obj(design.richMenu) || !Array.isArray(design.richMenu.tabs) || !design.richMenu.tabs.length || design.richMenu.tabs.some(t => !obj(t) || !Array.isArray(t.actions) || t.actions.some(a => !obj(a))))) fail('INVALID_SCHEMA', 'Invalid rich menu/tab/action structure');
  if (Buffer.byteLength(json(design)) > MAX_PAYLOAD_BYTES) fail('PAYLOAD_SIZE', 'Design exceeds 2 MB');
}
function envelope(meta, design, intent = 'save', revision = meta.revision || 0) {
  return { format: 'td-engage-line-draft', version: 1, editorId: meta.editorId, baseSha: designSha(design), revision, intent, design };
}
function load(baseValue, slugValue, allowDiskEdits = false) {
  const base = rootBase(baseValue), slug = draftSlug(slugValue);
  const dir = safePath(base, 'line-edit', slug);
  const design = readJSON(safePath(base, 'line-edit', slug, 'design.json'));
  const meta = readJSON(safePath(base, 'line-edit', slug, 'draft.json'), MAX_PAYLOAD_BYTES * 2);
  schema(design);
  if (!meta || meta.format !== 'td-engage-line-draft' || meta.version !== 1 || !/^L-[a-f0-9]{8}$/.test(meta.editorId) || (meta.revision !== undefined && (!Number.isSafeInteger(meta.revision) || meta.revision < 0))) fail('CORRUPT_DRAFT', 'Invalid draft identity or revision metadata');
  const dirty = meta.baseSha !== designSha(design);
  if (dirty && !allowDiskEdits) fail('CORRUPT_DRAFT', 'Design has unsynchronized on-disk edits; run editor to review/synchronize before planning or exporting');
  if (dirty && (!meta.design || meta.baseSha !== designSha(meta.design))) fail('CORRUPT_DRAFT', 'Stored prior design does not match its metadata hash');
  if (dirty && design.kind !== meta.design.kind) fail('KIND_CHANGED', 'Direct edits cannot change the draft kind');
  return { base, slug, dir, design, meta, dirty };
}

/* Operator-level imagemap registry: records baseUrls this skill registered after its own uploads.
   LINE/tdx offers no list command for imagemap assets, so this is candidate material only. */
const REGISTRY_FILE = 'imagemap-assets.json', REGISTRY_FORMAT = 'td-engage-line-imagemap-registry';
const REGISTRY_MAX = 100, CANDIDATE_MAX = 20;
const ASSET_INPUT_KEYS = ['baseUrl', 'name', 'sourceWidth', 'sourceHeight', 'uploadedAt'];
const ASSET_STORED_KEYS = [...ASSET_INPUT_KEYS, 'baseHeight'];
const PLACEHOLDER_URL = /(?:example\.(?:com|org|net)|\.invalid(?:\/|$)|__REQUIRED|YOUR_|TODO)/i;
const ISO_DATE_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?(?:Z|[+-]\d{2}:\d{2})$/;
const isObject = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const invalidAsset = message => fail('INVALID_IMAGEMAP_ASSET', message);
function assetBaseUrl(v) {
  if (typeof v !== 'string' || !v) invalidAsset('baseUrl is required');
  if (v.length > 2000) invalidAsset('baseUrl must be at most 2000 characters');
  if (/[\u0000- \u007f<>"'`\\{}]/.test(v)) invalidAsset('baseUrl must not contain spaces, control, quote, angle, or brace characters');
  if (PLACEHOLDER_URL.test(v)) invalidAsset('baseUrl looks like placeholder text; paste the baseUrl returned by line-imagemap-image upload');
  let parsed;
  try { parsed = new URL(v); } catch { invalidAsset('baseUrl must be an absolute URL'); }
  if (parsed.protocol !== 'https:' || !parsed.hostname || parsed.username || parsed.password) invalidAsset('baseUrl must be HTTPS without credentials');
  return v;
}
function assetName(v) {
  if (v === undefined) return '';
  if (typeof v !== 'string') invalidAsset('name must be a string');
  const name = v.replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029]+/g, " ").replace(/\s+/g, " ").trim();
  if (Array.from(name).length > 80) invalidAsset('name must be at most 80 characters after sanitizing');
  return name;
}
function assetInteger(v, key, min, max = Infinity) {
  if (v === undefined) return undefined;
  if (!Number.isInteger(v) || v < min || v > max) invalidAsset(key + ' must be an integer from ' + min + (max === Infinity ? ' upward' : ' to ' + max));
  return v;
}
function assetUploadedAt(v, required) {
  if (v === undefined) { if (required) invalidAsset('uploadedAt is required'); return undefined; }
  if (typeof v !== 'string' || !ISO_DATE_TIME.test(v)) invalidAsset('uploadedAt must be an ISO 8601 date-time string');
  const time = Date.parse(v);
  if (!Number.isFinite(time)) invalidAsset('uploadedAt is not a valid date');
  return new Date(time).toISOString();
}
/* Input (register) entries take now-default uploadedAt; stored entries must already carry one. */
export function normalizeAsset(raw, { stored = false, now = null } = {}) {
  if (!isObject(raw)) invalidAsset('entry must be a JSON object');
  const allowed = stored ? ASSET_STORED_KEYS : ASSET_INPUT_KEYS;
  for (const key of Object.keys(raw)) if (!allowed.includes(key)) invalidAsset('unknown field: ' + key);
  const baseUrl = assetBaseUrl(raw.baseUrl), name = assetName(raw.name);
  const sourceWidth = assetInteger(raw.sourceWidth, 'sourceWidth', 1040), sourceHeight = assetInteger(raw.sourceHeight, 'sourceHeight', 1);
  let baseHeight;
  if (sourceWidth !== undefined && sourceHeight !== undefined) {
    baseHeight = Math.round(1040 * sourceHeight / sourceWidth);
    if (baseHeight < 1 || baseHeight > 10000) invalidAsset('derived baseHeight must be from 1 to 10000');
  } else if (stored) baseHeight = assetInteger(raw.baseHeight, 'baseHeight', 1, 10000);
  const uploadedAt = assetUploadedAt(raw.uploadedAt, stored) ?? (now ? now.toISOString() : undefined);
  const entry = { name, baseUrl };
  if (sourceWidth !== undefined) entry.sourceWidth = sourceWidth;
  if (sourceHeight !== undefined) entry.sourceHeight = sourceHeight;
  if (baseHeight !== undefined) entry.baseHeight = baseHeight;
  entry.uploadedAt = uploadedAt;
  return entry;
}
function validAssets(list, stored) {
  const seen = new Set(), out = [];
  for (const raw of Array.isArray(list) ? list : []) {
    let entry;
    try { entry = normalizeAsset(raw, { stored }); } catch { continue; }
    if (seen.has(entry.baseUrl)) continue;
    seen.add(entry.baseUrl); out.push(entry);
    if (out.length === REGISTRY_MAX) break;
  }
  return out;
}
const operatorFolder = base => path.dirname(base);
function registryPath(base) { return safePath(operatorFolder(base), REGISTRY_FILE); }
/* strict (register): refuse symlinks and unparseable files so existing candidates are never silently discarded.
   lenient (editor): any problem yields no candidates and never crashes the editor. */
function registryEntries(base, strict) {
  const refuse = (code, message) => { if (strict) fail(code, message); return []; };
  let file;
  try { file = registryPath(base); } catch (e) { if (strict) throw e; return []; }
  let parsed;
  try { parsed = readJSON(file); } catch (e) {
    if (e.code === 'ENOENT') return [];
    return refuse('CORRUPT_REGISTRY', 'Imagemap registry cannot be read or parsed; move it aside to rebuild it');
  }
  if (!isObject(parsed) || parsed.format !== REGISTRY_FORMAT || parsed.version !== 1 || !Array.isArray(parsed.entries)) return refuse('CORRUPT_REGISTRY', 'Imagemap registry has an unexpected format; move it aside to rebuild it');
  return validAssets(parsed.entries, true);
}
export function readImagemapCandidates(base) { return registryEntries(base, false).slice(0, CANDIDATE_MAX); }
function imagemapRegister(options) {
  const base = rootBase(options.base);
  if (!options.file) fail('FILE_REQUIRED', '--file is required');
  const asset = normalizeAsset(readJSON(path.resolve(options.file)), { stored: false, now: new Date() });
  const file = registryPath(base);
  const current = registryEntries(base, true);
  const entries = [asset, ...current.filter(entry => entry.baseUrl !== asset.baseUrl)].slice(0, REGISTRY_MAX);
  replace(operatorFolder(base), file, json({ format: REGISTRY_FORMAT, version: 1, entries }));
  return { command: 'imagemap-register', registry: file, count: entries.length, baseUrl: asset.baseUrl, remoteRegistration: false };
}

export function buildEditor(data, root = ROOT) {
  const html = fs.readFileSync(path.join(root, 'assets', 'editor.html'), 'utf8');
  const model = fs.readFileSync(path.join(root, 'scripts', 'model.mjs'), 'utf8').replace(/^export\s+/gm, '');
  const app = fs.readFileSync(path.join(root, 'assets', 'editor.js'), 'utf8');
  const logo = fs.readFileSync(path.join(root, 'assets', 'line-brand-icon.png'));
  const logoUri = 'data:image/png;base64,' + logo.toString('base64');
  for (const marker of ['/*__MODEL__*/', '/*__APP__*/', '__DATA__', '__LINE_LOGO__']) if (!html.includes(marker)) fail('EDITOR_TEMPLATE', 'Editor HTML is missing ' + marker);
  // Function replacers keep literal $&, $`, and $' in user content intact.
  // Embed the unmodified official image so sandbox viewers need no network or sibling-file access.
  const payload = { ...data, imagemapCandidates: validAssets((data || {}).imagemapCandidates, true).slice(0, CANDIDATE_MAX) };
  const substitutions = { '/*__MODEL__*/': model, '/*__APP__*/': app, '__DATA__': scriptSafe(payload), '"__DATA__"': scriptSafe(payload), '__LINE_LOGO__': logoUri };
  return html.replace(/\/\*__MODEL__\*\/|\/\*__APP__\*\/|"__DATA__"|__DATA__|__LINE_LOGO__/g, marker => substitutions[marker]);
}
function editor(state) {
  const file = safePath(state.base, 'line-edit', state.slug, 'editor.html');
  const data = { editorId: state.meta.editorId, baseSha: designSha(state.design), revision: (state.meta.revision || 0) + (state.dirty ? 1 : 0), design: state.design, slug: state.slug, imagemapCandidates: readImagemapCandidates(state.base) };
  const html = buildEditor(data);
  let snapshot;
  if (state.dirty) {
    const versions = directory(state.base, 'line-edit', state.slug, 'versions');
    snapshot = path.join(versions, new Date().toISOString().replace(/[:.]/g, '-') + '-' + token() + '.json');
    writeNew(state.base, snapshot, json({ ...state.meta, savedAt: new Date().toISOString(), reason: 'before-explicit-editor-sync' }));
    state.meta = envelope(state.meta, state.design, 'save', (state.meta.revision || 0) + 1);
    replace(state.base, path.join(state.dir, 'draft.json'), json(state.meta));
  }
  replace(state.base, file, html);
  return { editor: file, editorId: data.editorId, baseSha: data.baseSha, revision: state.meta.revision || 0, slug: state.slug, synchronized: !!state.dirty, ...(snapshot ? { snapshot } : {}) };
}
function check() {
  const files = REQUIRED_FILES.map(file => ({ file, exists: fs.existsSync(path.join(ROOT, file)) && fs.statSync(path.join(ROOT, file)).isFile() }));
  const docsDir = path.join(ROOT, 'references');
  const docs = fs.existsSync(docsDir) ? fs.readdirSync(docsDir).filter(f => /\.(md|json|txt)$/i.test(f)) : [];
  return { command: 'check', ok: files.every(f => f.exists) && docs.length > 0, offline: true, tdxRequired: false, files, docs, warnings: docs.length ? [] : ['No reference docs found in references/'] };
}
function create(options) {
  const base = rootBase(options.base), slug = slugify(options.name), kind = options.kind || 'message';
  if (!['message', 'richmenu'].includes(kind)) fail('INVALID_KIND', '--kind must be message or richmenu');
  directory(base, 'line-edit');
  const dir = safePath(base, 'line-edit', slug);
  try { fs.mkdirSync(dir, { mode: 0o700 }); } catch (e) { if (e.code === 'EEXIST') fail('DRAFT_EXISTS', 'Draft already exists; new never overwrites'); throw e; }
  const design = newDesign(kind, options.name), meta = envelope({ editorId: 'L-' + crypto.randomBytes(4).toString('hex') }, design);
  writeNew(base, path.join(dir, 'design.json'), json(design));
  writeNew(base, path.join(dir, 'draft.json'), json(meta));
  const state = { base, slug, dir, design, meta };
  return { command: 'new', ...editor(state), design: path.join(dir, 'design.json'), draft: path.join(dir, 'draft.json'), remoteRegistration: false };
}
function importDraft(options) {
  const state = load(options.base, options.draft);
  if (!options.file) fail('FILE_REQUIRED', '--file is required');
  const incoming = readJSON(path.resolve(options.file));
  if (!incoming || incoming.format !== 'td-engage-line-draft' || incoming.version !== 1 || !['save', 'plan'].includes(incoming.intent)) fail('INVALID_ENVELOPE', 'Expected a version 1 draft envelope with save or plan intent');
  if (incoming.editorId !== state.meta.editorId) fail('EDITOR_MISMATCH', 'This download belongs to another editor');
  if (incoming.baseSha !== designSha(state.design)) fail('STALE_IMPORT', 'Editor baseSha is stale; reopen the current editor before editing');
  if (own(incoming, 'revision') && incoming.revision !== (state.meta.revision || 0)) fail('STALE_IMPORT', 'Editor revision is stale; reopen the current editor before editing');
  schema(incoming.design, state.design.kind);
  const nextMeta = envelope(state.meta, incoming.design, 'save', (state.meta.revision || 0) + 1);
  safePath(state.base, 'line-edit', state.slug, 'editor.html');
  const html = buildEditor({ editorId: state.meta.editorId, baseSha: nextMeta.baseSha, revision: nextMeta.revision, design: incoming.design, slug: state.slug, imagemapCandidates: readImagemapCandidates(state.base) });
  const versions = directory(state.base, 'line-edit', state.slug, 'versions');
  const snapshot = path.join(versions, new Date().toISOString().replace(/[:.]/g, '-') + '-' + token() + '.json');
  writeNew(state.base, snapshot, json({ ...envelope(state.meta, state.design), savedAt: new Date().toISOString() }));
  // Compilation errors are deliberately allowed on save, but never on export.
  const compiled = compile(incoming.design);
  replace(state.base, path.join(state.dir, 'design.json'), json(incoming.design));
  replace(state.base, path.join(state.dir, 'draft.json'), json(nextMeta));
  replace(state.base, path.join(state.dir, 'editor.html'), html);
  return { command: 'import', slug: state.slug, editorId: state.meta.editorId, baseSha: nextMeta.baseSha, revision: nextMeta.revision, intent: incoming.intent, snapshot, errors: compiled.errors, warnings: compiled.warnings, planCreated: false, remoteRegistration: false };
}
function plan(options) {
  const state = load(options.base, options.draft), compiled = compile(state.design);
  const plans = directory(state.base, 'line-edit', state.slug, 'plans');
  const planId = 'P-' + token();
  const record = { format: 'td-engage-line-plan', version: 1, planId, editorId: state.meta.editorId, revision: state.meta.revision || 0, designSha: designSha(state.design), createdAt: new Date().toISOString(), compiled, warnings: compiled.warnings, errors: compiled.errors, remoteRegistration: false };
  record.planHash = sha(record);
  const planFile = path.join(plans, planId + '.json');
  writeNew(state.base, planFile, json(record), 0o400);
  return { command: 'plan', ...record, planFile };
}
function exportPlan(options) {
  if (!/^P-[a-f0-9]{16}$/.test(options.plan || '')) fail('PLAN_REQUIRED', '--plan must be the explicit ID returned by plan');
  const state = load(options.base, options.draft);
  const record = readJSON(safePath(state.base, 'line-edit', state.slug, 'plans', options.plan + '.json'), 8 * MAX_PAYLOAD_BYTES);
  const { planHash, ...unsigned } = record || {};
  if (!record || record.format !== 'td-engage-line-plan' || record.version !== 1 || record.planId !== options.plan || planHash !== sha(unsigned)) fail('PLAN_TAMPERED', 'Plan identity or integrity check failed');
  if (record.editorId !== state.meta.editorId || record.revision !== (state.meta.revision || 0) || record.designSha !== designSha(state.design)) fail('STALE_PLAN', 'Plan does not match the current draft revision; create and review a new plan');
  const current = compile(state.design);
  if (current.errors.length || record.errors.length || record.compiled.errors.length) fail('VALIDATION_ERRORS', 'Export refused: ' + current.errors.join('; '));
  if (canonical(current) !== canonical(record.compiled)) fail('STALE_PLAN', 'Compiler output changed; create and review a new plan');
  directory(state.base, 'line-edit', state.slug, 'exports');
  const out = safePath(state.base, 'line-edit', state.slug, 'exports', options.plan);
  try { fs.mkdirSync(out, { mode: 0o700 }); } catch (e) { if (e.code === 'EEXIST') fail('EXPORT_EXISTS', 'Export is immutable and already exists'); throw e; }
  const files = [];
  const emit = (name, value, raw = false) => { const file = path.join(out, name); writeNew(state.base, file, raw ? value : json(value)); files.push(file); };
  if (state.design.kind === 'message') {
    emit('campaign.yaml', campaignYaml(current.engage.campaign), true);
    emit('routes.json', current.routes);
    current.flexMessages.forEach(message => {
      const n = message.index + 1;
      emit('message-' + n + '.flex.json', { type: 'flex', altText: message.altText, contents: message.contents });
      emit('message-' + n + '.contents.json', message.contents);
    });
    emit('engage-handoff-manifest.json', {
      destination: 'Treasure Engage LINE campaign',
      campaignFile: 'campaign.yaml',
      remoteRegistration: false,
      routes: current.routes.map(r => ({ ...r, ...(r.route === 'flex' ? { flexFile: 'message-' + (r.index + 1) + '.flex.json', contentsFile: 'message-' + (r.index + 1) + '.contents.json' } : {}) })),
      liquidColumns: current.engage.liquidColumns,
      steps: [
        'validate campaign.yaml locally with the installed tdx version (Flex acceptance is CLI-version dependent)',
        'dry-run push with --workspace',
        'check that no campaign with the same name already exists',
        'obtain explicit human approval',
        'push --yes with --workspace',
        'show the pushed campaign and verify messages',
        'do NOT launch'
      ],
      note: 'Workspace is not part of campaign.yaml; pass it to push via --workspace. Imagemap base_url must come from line-imagemap-image upload. Flex files are manual paste fallbacks. Nothing has been pushed, uploaded, or launched.'
    });
  } else {
    current.richMenus.forEach(menu => emit(menu.symbolicId + '.json', menu.create));
    emit('image-upload-manifest.json', current.richMenus.map(menu => ({ symbolicId: menu.symbolicId, richMenuId: '__REQUIRED_RICH_MENU_ID__:' + menu.symbolicId, sourceUrl: menu.imageUrl, requirements: { width: menu.create.size.width, height: menu.create.size.height, formats: ['image/jpeg', 'image/png'], maxBytes: 1000000 }, remoteUploadPerformed: false })));
    emit('alias-resolution.json', current.aliases);
    emit('connector-mapping.json', current.connector);
    emit('connector-config.json', current.connector.connector_config);
    emit('connector.csv', current.connector.csvHeader, true);
  }
  emit('export-manifest.json', { format: 'td-engage-line-local-export', version: 1, editorId: state.meta.editorId, designSha: record.designSha, planId: record.planId, planHash, remoteRegistration: false, note: 'Local artifacts only. No LINE registration, image upload, connector execution, or message delivery has occurred.', warnings: current.warnings });
  return { command: 'export', directory: out, files, planId: options.plan, remoteRegistration: false, warnings: current.warnings };
}
function findDraft(options) {
  const base = rootBase(options.base);
  if (!/^L-[a-fA-F0-9]{6,8}$/.test(options.id || '')) fail('INVALID_ID', '--id must be an L- editor ID or its minimum six-character prefix');
  const wanted = options.id.toLowerCase(), matches = [], visited = { count: 0 };
  function walk(dir, depth) {
    if (depth > 8) return;
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      if (++visited.count > 20000) fail('SEARCH_LIMIT', 'Search limit exceeded; select a narrower --base');
      if (entry.isSymbolicLink() || entry.name === '.git' || entry.name === 'node_modules' || entry.name === 'exports' || entry.name === 'versions') continue;
      const file = safePath(base, path.relative(base, dir), entry.name);
      if (entry.isDirectory()) walk(file, depth + 1);
      else if (entry.isFile() && entry.name === 'draft.json' && path.basename(path.dirname(path.dirname(file))) === 'line-edit') {
        const meta = readJSON(file, MAX_PAYLOAD_BYTES * 2);
        if (meta && typeof meta.editorId === 'string' && meta.editorId.toLowerCase().startsWith(wanted)) matches.push({ editorId: meta.editorId, draft: file, directory: path.dirname(file), slug: path.basename(path.dirname(file)) });
      }
    }
  }
  walk(base, 0);
  if (matches.length > 1) fail('AMBIGUOUS_ID', 'Editor ID prefix matches multiple drafts; use the complete ID');
  return { command: 'find', matches, found: matches.length === 1 };
}
export function run(argv = process.argv.slice(2)) {
  const [command, ...args] = argv, options = {};
  const allowed = { check: [], new: ['base', 'name', 'kind'], editor: ['base', 'draft'], import: ['base', 'draft', 'file'], plan: ['base', 'draft'], export: ['base', 'draft', 'plan'], find: ['base', 'id'], 'imagemap-register': ['base', 'file'] };
  if (!own(allowed, command)) fail('USAGE', 'Commands: check, new, editor, import, plan, export, find, imagemap-register (all offline)');
  for (let i = 0; i < args.length; i += 2) {
    const key = args[i].startsWith('--') ? args[i].slice(2) : '';
    if (!allowed[command].includes(key) || own(options, key) || args[i + 1] === undefined || args[i + 1].startsWith('--')) fail('USAGE', 'Invalid, duplicate, or missing argument: ' + args[i]);
    options[key] = args[i + 1];
  }
  if (command === 'check') return check();
  if (command === 'new') return create(options);
  if (command === 'import') return importDraft(options);
  if (command === 'plan') return plan(options);
  if (command === 'export') return exportPlan(options);
  if (command === 'find') return findDraft(options);
  if (command === 'imagemap-register') return imagemapRegister(options);
  return { command: 'editor', ...editor(load(options.base, options.draft, true)), remoteRegistration: false };
}
const invokedDirectly = process.argv[1] && (() => { try { return fs.realpathSync(process.argv[1]) === fs.realpathSync(fileURLToPath(import.meta.url)); } catch { return false; } })();
if (invokedDirectly) {
  try {
    const result = run();
    process.stdout.write(json(result));
    if (result.command === 'check' && !result.ok) process.exitCode = 1;
  } catch (e) {
    process.stdout.write(json({ ok: false, error: { code: typeof e.code === 'string' ? e.code : 'ERROR', message: e.message || String(e) }, offline: true, remoteRegistration: false }));
    process.exitCode = 1;
  }
}
