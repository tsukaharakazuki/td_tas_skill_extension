import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { PRESETS, newMessage, newDesign, compile, richLayout, richCellBounds, moveBoundary, RICH_MIN } from '../scripts/model.mjs';
import { run, buildEditor, canonical, designSha, slugify, scriptSafe } from '../scripts/lw.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const IMG = 'https://cdn.test.jp/a.png', LINK = 'https://shop.test.jp/p';
const UID = 'U0123456789abcdef0123456789abcdef';
function temp(t) { const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'lw-core-')); t.after(() => fs.rmSync(dir, { recursive: true, force: true })); return dir; }
function call(command, args = {}) { return run([command, ...Object.entries(args).flatMap(([k, v]) => ['--' + k, String(v)])]); }
function read(file) { return JSON.parse(fs.readFileSync(file, 'utf8')); }
function code(fn, expected) { assert.throws(fn, e => e.code === expected, 'expected ' + expected); }

function filled(preset, creativeId = 'spring_sale') {
  const d = newDesign(); d.creativeId = creativeId; d.messages = [newMessage(preset)];
  const m = d.messages[0];
  for (const c of m.cards) {
    Object.assign(c, { title: '春のおすすめ', body: '新商品をご紹介します', brand: 'TD', imageUrl: IMG, previewUrl: IMG, videoUrl: 'https://cdn.test.jp/v.mp4', audioUrl: 'https://cdn.test.jp/a.m4a', duration: '60000', packageId: '446', stickerId: '1988', couponId: '01HABCDEF', latitude: '35.6', longitude: '139.7', address: '東京都千代田区', linkUrl: LINK, defaultActionUrl: LINK });
    c.actions.forEach(a => { if (a.type === 'uri') a.uri = LINK; if (!a.label) a.label = '見る'; });
  }
  if (preset === 'imagemap') { m.imagemap.baseUrl = 'https://cdn.test.jp/im'; m.imagemap.areas = [{ x: 0, y: 0, width: 1040, height: 1040, type: 'uri', linkUri: LINK }]; }
  if (preset === 'flex') m.flexOverride = { type: 'bubble', body: { type: 'box', layout: 'vertical', contents: [{ type: 'text', text: 'hi' }] } };
  return d;
}
function menu(tabs = 1) {
  const d = newDesign('richmenu'); d.creativeId = 'menu_main';
  d.richMenu.tabs = Array.from({ length: tabs }, (_, i) => ({ name: 'メニュー' + (i + 1), alias: 'menu-' + (i + 1), imageUrl: IMG, actions: Array.from({ length: 6 }, (_, j) => ({ type: 'uri', label: '選択' + j, uri: LINK })) }));
  d.richMenu.layout = tabs > 1 ? 'grid-tabs' : 'grid';
  return d;
}

test('model has no imports and every preset compiles to its native LINE type without mutation', () => {
  assert.doesNotMatch(fs.readFileSync(path.join(ROOT, 'scripts/model.mjs'), 'utf8'), /^\s*import\s/m);
  const types = new Set();
  for (const p of PRESETS) {
    const d = filled(p.id), before = JSON.stringify(d), r = compile(d);
    assert.deepEqual(r.errors, [], p.id + ': ' + r.errors.join('; '));
    assert.equal(r.api.messages.length, 1);
    assert.equal(r.api.messages[0].type, p.type, p.id);
    assert.equal(JSON.stringify(d), before, 'compile must not mutate ' + p.id);
    types.add(p.type);
  }
  for (const t of ['text', 'textV2', 'sticker', 'image', 'video', 'audio', 'location', 'imagemap', 'template', 'flex', 'coupon']) assert.ok(types.has(t), 'covers ' + t);
  assert.throws(() => newMessage('bad')); assert.throws(() => newDesign('bad'));
});

test('template messages follow LINE limits', () => {
  const b = compile(filled('buttons')).api.messages[0];
  assert.equal(b.template.type, 'buttons'); assert.equal(b.template.thumbnailImageUrl, IMG);
  const c = compile(filled('confirm')).api.messages[0]; assert.equal(c.template.type, 'confirm'); assert.equal(c.template.actions.length, 2);
  const car = compile(filled('template_carousel')).api.messages[0]; assert.equal(car.template.type, 'carousel'); assert.equal(car.template.columns.length, 3);
  const ic = compile(filled('image_carousel')).api.messages[0]; assert.equal(ic.template.type, 'image_carousel');
  const long = filled('buttons'); long.messages[0].cards[0].title = 'あ'.repeat(41);
  assert.ok(compile(long).errors.some(e => /title/.test(e)));
  const uneven = filled('template_carousel'); uneven.messages[0].cards[1].actions.push({ type: 'message', label: '他', text: '他' });
  assert.ok(compile(uneven).errors.length > 0, 'carousel columns need the same number of actions');
  const many = filled('text'); many.messages = Array.from({ length: 6 }, () => filled('text').messages[0]);
  assert.ok(compile(many).errors.length > 0, 'push allows at most 5 messages');
});

test('creativeId, Liquid and reserved variables are rejected', () => {
  for (const bad of ['', 'Spring', '1abc', 'a', 'a-b']) assert.ok(compile(filled('text', bad)).errors.some(e => /creativeId/.test(e)), bad);
  const liquid = filled('text'); liquid.messages[0].cards[0].body = '{% if x %}hi{% endif %}';
  assert.ok(compile(liquid).errors.length > 0);
  const uid = filled('text'); uid.messages[0].cards[0].body = '{{ profile.line_uid }}';
  assert.ok(compile(uid).errors.some(e => /reserved/.test(e)));
});

test('profile variables are collected and make the send personalized', () => {
  const d = filled('text'); d.messages[0].cards[0].body = '{{ profile.first_name | default: "お客様" }}さん、{{ profile.rank }}会員特典';
  const r = compile(d);
  assert.deepEqual(r.errors, []);
  assert.deepEqual([...r.variables].map(v => v.column || v).sort(), ['first_name', 'rank']);
  assert.equal(r.personalized, true);
  assert.match(r.api.messages[0].text, /\{\{ profile\.first_name/);
  assert.equal(compile(filled('text')).personalized, false);
});

test('tracking: UTM and hashed mapping key settings are validated', () => {
  const d = filled('flex_card');
  d.tracking.utm = { enabled: true, source: 'line', medium: 'message', campaign: 'spring_2026', content: '', term: '' };
  d.tracking.mapping = { enabled: true, param: 'trk_id' };
  d.tracking.domains = ['shop.test.jp'];
  const r = compile(d);
  assert.deepEqual(r.errors, []);
  assert.equal(r.tracking.utm.campaign, 'spring_2026');
  assert.equal(r.personalized, true, 'per-user mapping key forces per-user push');
  d.tracking.mapping.param = 'utm_source'; assert.ok(compile(d).errors.some(e => /mapping\.param/.test(e)));
  d.tracking.mapping.param = 'trk_id'; d.tracking.utm.campaign = ''; assert.ok(compile(d).errors.some(e => /campaign/.test(e)));
  const open = filled('flex_card'); open.tracking.utm.enabled = true; open.tracking.utm.campaign = 'x';
  assert.ok(compile(open).warnings.some(w => /tracking\.domains/.test(w)));
});

test('rich menu compiles menus, tab aliases and connector config', () => {
  const one = compile(menu(1));
  assert.deepEqual(one.errors, []);
  assert.equal(one.richMenus.length, 1);
  const cc = one.connector.connector_config; assert.equal(cc.target, 'rich_menu'); assert.equal(cc.rich_menu_action, 'link'); assert.equal(cc.rich_menu_id, '${rich_menu_id}'); assert.deepEqual(one.connector.outputColumns, ['line_uid']);
  const two = compile(menu(2));
  assert.deepEqual(two.errors, []);
  assert.equal(two.richMenus.length, 2); assert.equal(two.aliases.length, 2);
  assert.ok(two.richMenus.every(m => m.create.size.width === 2500));
  assert.equal(one.richMenus[0].create.areas.length, 6); assert.equal(two.richMenus[0].create.areas.length, 8, '6 cells + 2 tab switches'); assert.ok(richCellBounds(menu(1).richMenu));
  assert.ok(two.richMenus[0].create.areas.some(a => a.action.type === 'richmenuswitch'));
  assert.ok(richLayout(menu(1).richMenu));
  const moved = moveBoundary([800, 800, 900], 0, 10); assert.ok(moved[0] >= RICH_MIN);
});

test('CLI: new → import → plan → export writes Workflow artifacts only', t => {
  const base = temp(t);
  const created = call('new', { base, name: '春セール', kind: 'message' });
  assert.equal(created.remoteRegistration, false);
  assert.ok(fs.existsSync(created.editor));
  const meta = read(created.draft);
  assert.equal(meta.format, 'td-wf-line-draft');
  const design = filled('flex_product_carousel');
  const transfer = path.join(base, 't.json');
  fs.writeFileSync(transfer, JSON.stringify({ ...meta, intent: 'plan', design }));
  const imported = call('import', { base, draft: created.slug, file: transfer });
  assert.deepEqual(imported.errors, []);
  code(() => call('import', { base, draft: created.slug, file: transfer }), 'STALE_IMPORT');
  const plan = call('plan', { base, draft: created.slug });
  assert.equal(plan.format, 'td-wf-line-plan'); assert.deepEqual(plan.errors, []);
  const out = call('export', { base, draft: created.slug, plan: plan.planId });
  const msg = read(path.join(out.directory, 'messages.json'));
  assert.equal(msg.creativeId, 'spring_sale'); assert.equal(msg.messages[0].type, 'flex');
  assert.equal(read(path.join(out.directory, 'export-manifest.json')).remoteRegistration, false);
  code(() => call('export', { base, draft: created.slug, plan: plan.planId }), 'EXPORT_EXISTS');
});

test('CLI: export refuses compile errors and tampered plans', t => {
  const base = temp(t);
  const created = call('new', { base, name: 'エラー', kind: 'message' });
  const plan = call('plan', { base, draft: created.slug });
  assert.ok(plan.errors.length > 0, 'a new draft has no creativeId yet');
  code(() => call('export', { base, draft: created.slug, plan: plan.planId }), 'VALIDATION_ERRORS');
  code(() => call('export', { base, draft: created.slug, plan: 'P-bad' }), 'PLAN_REQUIRED');
  code(() => call('new', { base, name: 'エラー', kind: 'message' }), 'DRAFT_EXISTS');
});

test('editor embeds model, app and data safely', () => {
  const html = buildEditor({ editorId: 'L-abcdef12', baseSha: 'x', revision: 0, design: filled('text'), slug: 's', imagemapCandidates: [] });
  assert.doesNotMatch(html, /\/\*__MODEL__\*\/|\/\*__APP__\*\/|__LINE_LOGO__/);
  assert.match(html, /td-wf-line-draft/);
  assert.doesNotMatch(scriptSafe({ a: '</script>' }), /<\/script>/);
  assert.equal(canonical({ b: 1, a: 2 }), canonical({ a: 2, b: 1 }));
  assert.equal(designSha(filled('text')), designSha(filled('text')));
  assert.ok(slugify('春セール 2026').length > 0);
});

test('check lists every required file', () => {
  const r = call('check');
  assert.equal(r.skill, 'td-wf-line-creator');
  assert.deepEqual(r.files.filter(f => !f.exists).map(f => f.file), []);
  assert.equal(r.ok, true);
});

test('wf_project: init → add-creative → check builds a nested project without -p params', t => {
  const base = temp(t);
  const created = call('new', { base, name: '春', kind: 'message' });
  const meta = read(created.draft), design = filled('text');
  design.messages[0].cards[0].body = '{{ profile.first_name | default: "お客様" }}さん';
  design.tracking.utm = { enabled: true, source: 'line', medium: 'message', campaign: 'spring', content: '', term: '' };
  design.tracking.mapping = { enabled: true, param: 'trk_id' }; design.tracking.domains = ['shop.test.jp'];
  fs.writeFileSync(path.join(base, 't.json'), JSON.stringify({ ...meta, intent: 'plan', design }));
  call('import', { base, draft: created.slug, file: path.join(base, 't.json') });
  const plan = call('plan', { base, draft: created.slug });
  const out = call('export', { base, draft: created.slug, plan: plan.planId });
  const settings = { format: 'td-wf-line-settings', version: 1, main_db: 'line_crm', td_endpoint: 'api.treasuredata.co.jp', dam_enabled: false,
    secrets: { td_apikey: 'td.apikey', line_token: 'line.channel_access_token', mapping_salt: 'line.mapping_salt' },
    profile_source: { enabled: true, type: 'audience_studio', database: 'cdp_audience_12345', table: 'customers', line_uid_column: 'line_user_id', key_column: 'cdp_customer_id' },
    richmenu: { link_method: 'connector', line_connection: 'line_messaging_prod' }, notify_to: ['ops@shop.test.jp'],
    weblog: { enabled: true, database: 'web', table: 'pageviews', url_column: 'td_url', cookie_column: 'td_client_id', member_id_column: 'member_id', days: 90 } };
  const files = { settings: path.join(base, 's.json'), seg: path.join(base, 'seg.sql'), aud: path.join(base, 'aud.sql'), test: path.join(base, 'test.json') };
  fs.writeFileSync(files.settings, JSON.stringify(settings));
  fs.writeFileSync(files.seg, 'SELECT a.cdp_customer_id FROM cdp_audience_12345.customers a WHERE a.segment_flag = 1');
  fs.writeFileSync(files.test, JSON.stringify({ line_uids: [UID] }));
  const proj = path.join(base, 'td-wf-line-creator');
  const py = (...args) => { const r = spawnSync('python3', ['-I', path.join(ROOT, 'scripts/wf_project.py'), ...args], { encoding: 'utf8' }); assert.equal(r.status, 0, r.stdout + r.stderr); return JSON.parse(r.stdout); };
  const init = py('init', '--project-dir', proj, '--settings', files.settings);
  assert.equal(init.pushed, false);
  assert.ok(init.secrets.some(s => s.name === 'line.mapping_salt'));
  py('segment-sql', '--project-dir', proj, '--segment-sql', files.seg, '--segment-name', 'Spring/Active', '--variables', 'first_name', '--out', files.aud);
  py('add-creative', '--project-dir', proj, '--export-dir', out.directory, '--audience-sql', files.aud, '--test-recipients', files.test);
  const check = py('check', '--project-dir', proj);
  assert.equal(check.ok, true, JSON.stringify(check));
  const cdir = path.join(proj, 'creatives', 'spring_sale');
  assert.equal(read(path.join(cdir, 'creative.json')).prod_send_enabled, false);
  assert.ok(fs.existsSync(path.join(proj, 'msg_spring_sale__test.dig')) && fs.existsSync(path.join(proj, 'msg_spring_sale__prod.dig')));
  const digs = fs.readdirSync(proj).filter(f => f.endsWith('.dig')).map(f => fs.readFileSync(path.join(proj, f), 'utf8')).join('\n');
  assert.doesNotMatch(digs, /\$\{[^}'"]*\?[^}]*\}/, 'no unquoted ternaries');
  assert.match(fs.readFileSync(path.join(cdir, 'audience_test.sql'), 'utf8'), new RegExp(UID));
  assert.match(fs.readFileSync(path.join(cdir, 'run.dig'), 'utf8'), /image: "treasuredata\/customscript-python:3\.12\.11-td4"/, 'current stable TD custom-script image');
  assert.ok(!check.warnings.some(w => /Dockerイメージ/.test(w)));
  for (const f of fs.readdirSync(path.join(ROOT, 'wf-template/creative')).filter(f => f.endsWith('.tmpl'))) assert.doesNotMatch(fs.readFileSync(path.join(ROOT, 'wf-template/creative', f), 'utf8'), /digdag-python/, f);
  assert.equal(read(path.join(proj, 'tdx.json')).workflow_project, 'td-wf-line-creator');
  assert.match(fs.readFileSync(path.join(proj, '.gitignore'), 'utf8'), /test_recipients\.json/);
  py('enable-prod', '--project-dir', proj, '--creative-id', 'spring_sale', '--max-recipients', '1000');
  const cfg = read(path.join(cdir, 'creative.json'));
  assert.equal(cfg.prod_send_enabled, true); assert.equal(cfg.max_recipients, 1000);
});
