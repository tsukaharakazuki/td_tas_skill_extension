import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { PRESETS, newMessage, newDesign, compile as compileModel } from '../scripts/model.mjs';
// Legacy Flex assertions read the flex-route fallback array; native shape is asserted separately via compileModel.
const compile = d => { const r = compileModel(d); return { ...r, messages: r.flexMessages }; };
const SENDER = '123e4567-e89b-42d3-a456-426614174000';
import { run, campaignYaml, buildEditor, canonical, designSha, slugify, scriptSafe, MAX_PAYLOAD_BYTES } from '../scripts/le.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const URL = 'https://cdn.test.jp/creative.png';
const LINK = 'https://shop.test.jp/product';
function temp(t) { const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'line-core-test-')); t.after(() => fs.rmSync(dir, { recursive: true, force: true })); return dir; }
function call(command, args = {}) { return run([command, ...Object.entries(args).flatMap(([k, v]) => ['--' + k, String(v)])]); }
function create(t, name = 'テスト A', kind = 'message', base = temp(t)) { return { base, ...call('new', { base, name, kind }) }; }
function ready(t) { const draft=create(t),e=envelope(draft);e.design.messages=validMessage().messages;e.design.lineSenderAccountId=SENDER;transfer(draft,e);return draft; }
function read(file) { return JSON.parse(fs.readFileSync(file, 'utf8')); }
function envelope(draft, intent = 'save') { return { ...read(draft.draft), intent }; }
function transfer(draft, data, file = path.join(draft.base, 'transfer.json')) { fs.writeFileSync(file, JSON.stringify(data)); return call('import', { base: draft.base, draft: draft.slug, file }); }
function code(fn, expected) { assert.throws(fn, e => e.code === expected); }
function validMessage(preset = 'flex') {
  const design = newDesign();
  design.lineSenderAccountId = SENDER;
  design.messages = [newMessage(preset)];
  for (const card of design.messages[0].cards) {
    Object.assign(card, { title:'春のおすすめ', body:'新商品をご紹介します', imageUrl: URL, previewUrl: URL, videoUrl: 'https://cdn.test.jp/video.mp4', linkUrl: LINK, latitude: 35.6, longitude: 139.7, address: '東京都千代田区', buttonLabel: '詳しく見る' });
    if (preset === 'confirm') { card.buttonLabel='';card.linkUrl='';card.actions.forEach(a=>{a.uri=LINK;}); }
  }
  return design;
}
function validMenu(tabs = 1) {
  const d = newDesign('richmenu');
  d.richMenu.tabs = Array.from({ length: tabs }, (_, i) => ({ name: 'メニュー' + (i + 1), alias: 'menu-' + (i + 1), imageUrl: URL, actions: Array.from({ length: 6 }, (_, j) => ({ type: 'uri', label: '選択' + j, uri: LINK })) }));
  d.richMenu.layout = tabs > 1 ? 'grid-tabs' : 'grid';
  return d;
}

test('pure universal model has no imports; presets are fresh and every Flex-route preset compiles to Flex', () => {
  assert.doesNotMatch(fs.readFileSync(path.join(ROOT, 'scripts/model.mjs'), 'utf8'), /^\s*import\s/m);
  assert.deepEqual(PRESETS.map(p => p.id), ['text','imagemap','image','video','audio','sticker','location','coupon','buttons','confirm','carousel','outfit_carousel','image_button_carousel','image_carousel','flex']);
  assert.ok(!PRESETS.some(p => p.id === 'text_v2'));
  assert.deepEqual(PRESETS.filter(p => p.route !== 'flex').map(p => [p.id, p.route]), [['text','native-textv2'],['imagemap','native-imagemap']]);
  for (const preset of PRESETS.filter(p => p.route === 'flex')) {
    assert.ok(preset.label && preset.note);
    const d = validMessage(preset.id), original = JSON.stringify(d), compiled = compile(d);
    assert.deepEqual(compiled.errors, [], preset.id + ': ' + compiled.errors.join('; '));
    assert.equal(compiled.messages[0].type, 'flex');
    assert.ok(['bubble', 'carousel'].includes(compiled.messages[0].contents.type));
    assert.equal(JSON.stringify(d), original, 'compile must not mutate');
  }
  const a = newDesign(), b = newDesign();
  a.messages[0].cards[0].title = 'changed'; a.richMenu.tabs[0].actions[0].label = 'changed';
  assert.notEqual(a.messages[0].cards[0].title, b.messages[0].cards[0].title);
  assert.notEqual(a.richMenu.tabs[0].actions[0].label, b.richMenu.tabs[0].actions[0].label);
  assert.throws(() => newMessage('bad')); assert.throws(() => newDesign('bad'));
});

test('substitute formats disclose limitations and never emit fake native audio/video/stickers/maps', () => {
  for (const id of ['video', 'audio', 'sticker', 'location', 'confirm']) {
    const c = compile(validMessage(id));
    assert.ok(c.warnings.length, id);
    assert.doesNotMatch(JSON.stringify(c.messages), /"type":"(?:audio|video|sticker|location|imagemap|template)"/);
  }
  const video = compile(validMessage('video')).messages[0].contents;
  assert.equal(video.hero.type, 'image'); assert.equal(video.hero.url, URL);
  assert.match(video.footer.contents[0].action.uri, /video\.mp4$/);
  const location = validMessage('location'); location.messages[0].cards[0].linkUrl = '';
  assert.match(compile(location).messages[0].contents.footer.contents[0].action.uri, /google\.com\/maps/);
});

test('Flex gravity, text limits, altText, 5-message and 12-card limits', () => {
  for (const [gravity, expected] of [['top','flex-start'], ['center','center'], ['bottom','flex-end']]) {
    const d = validMessage(); d.messages[0].cards[0].gravity = gravity;
    const body = compile(d).messages[0].contents.body;
    assert.equal(body.justifyContent, expected); assert.equal(body.contents[0].gravity, gravity);
  }
  const d = validMessage('carousel'); d.messages[0].cards = Array.from({length:12}, () => structuredClone(d.messages[0].cards[0]));
  assert.deepEqual(compile(d).errors, []);
  d.messages[0].cards.push(d.messages[0].cards[0]); assert.match(compile(d).errors.join(), /12 cards/);
  const five = validMessage(); five.messages = Array.from({length:5}, () => validMessage().messages[0]);
  assert.deepEqual(compile(five).errors, []); five.messages.push(newMessage()); assert.match(compile(five).errors.join(), /1 to 5/);
  const alt = validMessage(); alt.altText = 'a'.repeat(1501); assert.match(compile(alt).errors.join(), /1500/);
  alt.altText = 'a'.repeat(1500); assert.deepEqual(compile(alt).errors, []); assert.match(compile(alt).warnings.join(), /400/);
  alt.altText = 'a'.repeat(399); assert.doesNotMatch(compile(alt).warnings.join(), /under 400/);
  alt.messages[0].cards[0].body = 'a'.repeat(2001); assert.match(compile(alt).errors.join(), /2000/);
  alt.messages[0].cards[0].body = 'a'.repeat(2000); alt.messages[0].cards[0].gravity = 'invalid'; assert.match(compile(alt).errors.join(), /gravity/);
});

test('URL/label placeholders, dangerous URLs, colors and coordinates become export-blocking errors', () => {
  for (const value of ['', 'https://example.com/a', 'javascript:alert(1)', 'http://shop.test.jp/', 'https://user:secret@shop.test.jp/', 'https://a.invalid/']) {
    const d = validMessage('buttons'); d.messages[0].cards[0].linkUrl = value;
    assert.ok(compile(d).errors.length, value);
  }
  const d = validMessage('buttons'); d.messages[0].cards[0].buttonLabel = '...'; assert.match(compile(d).errors.join(), /placeholder/);
  const image = validMessage('image'); image.messages[0].cards[0].imageUrl = 'data:image/png;base64,abc'; assert.match(compile(image).errors.join(), /HTTPS/);
  const color = validMessage(); color.messages[0].cards[0].color = 'red'; assert.match(compile(color).errors.join(), /RRGGBB/);
  for (const latitude of ['', null, 91, 'not-a-number']) {
    const loc = validMessage('location'); loc.messages[0].cards[0].latitude = latitude;
    assert.ok(compile(loc).errors.length, String(latitude));
  }
});

test('optional URI card.actions compile as multiple buttons and malformed actions yield errors', () => {
  for (const id of ['buttons', 'confirm']) {
    const d = validMessage(id), card = d.messages[0].cards[0]; card.linkUrl = ''; card.buttonLabel = '';
    card.actions = [{type:'uri', label:'見る', uri:LINK}, {type:'uri', label:'読む', uri:LINK + '/2'}];
    const result = compile(d); assert.deepEqual(result.errors, []); assert.equal(result.messages[0].contents.footer.contents.length, 2);
    card.actions = [null]; assert.match(compile(d).errors.join(), /action must be an object/);
    card.actions = 'bad'; assert.match(compile(d).errors.join(), /must be an array/);
  }
});

test('Flex overrides work for all presets and reject malformed, oversized or fake video components', () => {
  const d = validMessage();
  d.messages[0].flexOverride = { type:'bubble', body:{type:'box', layout:'vertical', contents:[{type:'text', text:'上書き'}]} };
  assert.deepEqual(compile(d).errors, []);
  assert.equal(compile(d).messages[0].contents.body.contents[0].text, '上書き');
  for (const override of [[], null, {type:'text',text:'bad'}, {type:'bubble',hero:{type:'video',url:LINK}}, {type:'carousel',contents:[]}, {type:'bubble',body:{type:'box',layout:'invalid',contents:[]}}, {type:'bubble',body:{type:'button'}}]) {
    if (override === null) continue;
    d.messages[0].flexOverride = override; assert.ok(compile(d).errors.length, JSON.stringify(override));
  }
  d.messages[0].flexOverride = {type:'bubble', body:{type:'box',layout:'vertical',contents:Array.from({length:20},()=>({type:'text',text:'あ'.repeat(1000)}))}};
  assert.match(compile(d).errors.join(), /byte limit/);
});

test('invalid JSON-like structures never crash compile', () => {
  for (const value of [undefined, null, [], {}, 7, {schemaVersion:1,kind:'message',messages:[null]}, {schemaVersion:1,kind:'message',messages:[{preset:'text',cards:[null]}]}, {schemaVersion:1,kind:'message',messages:'bad'}, {schemaVersion:1,kind:'richmenu',richMenu:{tabs:[null]}}, {schemaVersion:1,kind:'richmenu',richMenu:{width:2500,height:1686,rows:2,columns:3,layout:'grid',tabs:[{name:{},alias:[],actions:'bad'}]}}]) {
    const result = compile(value); assert.ok(Array.isArray(result.errors)); assert.ok(result.errors.length); assert.doesNotThrow(() => JSON.stringify(result));
  }
});

test('rich menu grid bounds exactly tile every pixel without images in create JSON', () => {
  const d = validMenu(); d.richMenu.width = 2500; d.richMenu.height = 1685;
  const c = compile(d); assert.deepEqual(c.errors, []);
  const menu = c.richMenus[0].create; assert.equal(menu.selected, false); assert.equal(menu.areas.length, 6);
  assert.deepEqual(menu.areas[0].bounds, {x:0,y:0,width:833,height:842});
  assert.deepEqual(menu.areas[5].bounds, {x:1666,y:842,width:834,height:843});
  assert.equal(menu.areas.reduce((n,a)=>n+a.bounds.width*a.bounds.height,0),2500*1685);
  assert.ok(!own(menu,'imageUrl')); assert.equal(c.richMenus[0].imageUrl, URL);
  assert.deepEqual(c.connector.outputColumns, ['line_uid']);
  assert.deepEqual(c.connector.connector_config, {target:'rich_menu',rich_menu_action:'link',use_rich_menu_id:true,rich_menu_id:'__REQUIRED_INITIAL_MENU_ID__',rich_menu_skip_invalid_users:true});
  assert.match(c.aliases[0].richMenuId,/^__REQUIRED_RICH_MENU_ID__:/);
});
const own = (v,k) => Object.prototype.hasOwnProperty.call(v,k);

test('tabbed rich menus have exact strip bounds and symbolic switch aliases for all tabs', () => {
  const d = validMenu(3), c = compile(d); assert.deepEqual(c.errors, []);
  for (const menu of c.richMenus) {
    const a = menu.create.areas; assert.equal(a.length, 9);
    assert.deepEqual(a[0].bounds,{x:0,y:0,width:833,height:240});
    assert.deepEqual(a[2].bounds,{x:1666,y:0,width:834,height:240});
    assert.equal(a[3].bounds.y,240); assert.equal(a[8].bounds.y+a[8].bounds.height,1686);
    assert.equal(a.reduce((n,x)=>n+x.bounds.width*x.bounds.height,0),2500*1686);
    for(let i=0;i<3;i++) assert.deepEqual(a[i].action,{type:'richmenuswitch',richMenuAliasId:'menu-'+(i+1),data:'tab=menu-'+(i+1)});
  }
});

test('rich menu limits, alias uniqueness and actions are validated', () => {
  for (const modify of [d=>{d.richMenu.width=799;},d=>{d.richMenu.height=1730;},d=>{d.richMenu.rows=0;},d=>{d.richMenu.tabHeight=1686;d.richMenu.layout='grid-tabs';},d=>{d.richMenu.rows=6;d.richMenu.columns=6;},d=>{d.richMenu.tabs[0].alias='UPPER';},d=>{d.richMenu.tabs[0].actions=[];},d=>{d.richMenu.tabs[0].actions[0]={type:'uri',label:'a'.repeat(21),uri:LINK};}]) {
    const d=validMenu(); modify(d); assert.ok(compile(d).errors.length);
  }
  const d=validMenu(2);d.richMenu.tabs[1].alias=d.richMenu.tabs[0].alias;assert.match(compile(d).errors.join(),/unique/);
});

test('canonical SHA ignores object key order but changes with content', () => {
  assert.equal(canonical({b:2,a:{z:0,y:[2,1]}}),canonical({a:{y:[2,1],z:0},b:2}));
  assert.equal(designSha({a:1,b:2}),designSha({b:2,a:1})); assert.notEqual(designSha({a:1}),designSha({a:2}));
});

test('new preserves Unicode names, creates independent immutable identities and never overwrites', t => {
  const draft=create(t);assert.equal(draft.slug,'テスト-a');assert.match(draft.editorId,/^L-[a-f0-9]{8}$/);
  assert.equal(read(draft.draft).baseSha,designSha(read(draft.design)));assert.equal(read(draft.draft).intent,'save');
  assert.ok(fs.existsSync(draft.editor));
  const other=create(t,'別の下書き','richmenu',draft.base);assert.notEqual(other.editorId,draft.editorId);
  code(()=>call('new',{base:draft.base,name:'テスト A'}),'DRAFT_EXISTS');
});

test('names and draft slugs reject traversal, controls, reserved names and normalized slash variants', t => {
  for(const name of ['my','MY','../outside','a/b','a\\b','a.b','a\nname','／outside','a．b','   ','-','a'.repeat(81)]) assert.throws(()=>slugify(name),name);
  assert.equal(slugify('  夏の お知らせ！ '),'夏の-お知らせ');
  const draft=create(t);code(()=>call('editor',{base:draft.base,draft:'../x'}),'INVALID_NAME');
  code(()=>call('editor',{base:draft.base,draft:'テスト A'}),'INVALID_DRAFT');
});

test('save imports snapshot previous design, preserve editorId, and never create plans', t => {
  const draft=create(t), incoming=envelope(draft);incoming.design.messages[0].cards[0].title='更新';
  const result=transfer(draft,incoming);assert.equal(result.intent,'save');assert.equal(result.planCreated,false);
  assert.equal(read(result.snapshot).design.messages[0].cards[0].title,'タイトル');assert.equal(read(draft.design).messages[0].cards[0].title,'更新');
  assert.equal(read(draft.draft).editorId,draft.editorId);assert.ok(!fs.existsSync(path.join(path.dirname(draft.design),'plans')));
  code(()=>transfer(draft,incoming),'STALE_IMPORT');
  const planIntent=envelope(draft,'plan');planIntent.design.altText='次のお知らせ';
  assert.equal(transfer(draft,planIntent).intent,'plan');assert.ok(!fs.existsSync(path.join(path.dirname(draft.design),'plans')));
});

test('import rejects different editor IDs, operators, schemas, kinds and invalid UI arrays', t => {
  const draft=create(t), other=create(t,'別','message',draft.base), foreign=envelope(other);
  code(()=>transfer(draft,foreign),'EDITOR_MISMATCH');
  const operator2=create(t,'テスト A');code(()=>transfer(operator2,envelope(draft)),'EDITOR_MISMATCH');
  for(const mutate of [e=>{e.design.schemaVersion=2;},e=>{e.design.messages=null;},e=>{e.design.messages[0].cards=[null];}]) {
    const e=envelope(draft);mutate(e);code(()=>transfer(draft,e),'INVALID_SCHEMA');
  }
  const e=envelope(draft);e.design.kind='richmenu';code(()=>transfer(draft,e),'KIND_CHANGED');
  const unknown=envelope(draft);unknown.intent='push';code(()=>transfer(draft,unknown),'INVALID_ENVELOPE');
});

test('import enforces 2 MB cap and handles malformed JSON without changes', t => {
  const draft=create(t), file=path.join(draft.base,'bad.json'), before=fs.readFileSync(draft.design,'utf8');
  fs.writeFileSync(file,'x'.repeat(MAX_PAYLOAD_BYTES+1));code(()=>call('import',{base:draft.base,draft:draft.slug,file}),'PAYLOAD_SIZE');
  fs.writeFileSync(file,'{oops');code(()=>call('import',{base:draft.base,draft:draft.slug,file}),'INVALID_JSON');
  assert.equal(fs.readFileSync(draft.design,'utf8'),before);
});

test('symlink containment prevents directory and leaf escapes and find skips links', t => {
  const base=temp(t), outside=temp(t);fs.mkdirSync(path.join(base,'line-edit'));fs.symlinkSync(outside,path.join(base,'line-edit','evil'));
  code(()=>call('new',{base,name:'evil'}),'UNSAFE_PATH');assert.deepEqual(fs.readdirSync(outside),[]);
  const draft=create(t,'safe','message',base), design=read(draft.design);
  fs.writeFileSync(path.join(outside,'design.json'),JSON.stringify(design));fs.unlinkSync(draft.design);fs.symlinkSync(path.join(outside,'design.json'),draft.design);
  code(()=>call('plan',{base,draft:draft.slug}),'UNSAFE_PATH');
  fs.symlinkSync(base,path.join(outside,'base-link'));code(()=>call('new',{base:path.join(outside,'base-link'),name:'unsafe'}),'UNSAFE_PATH');
  assert.equal(call('find',{base,id:draft.editorId}).matches.length,1);
  const root=temp(t);fs.symlinkSync(outside,path.join(root,'line-edit'));code(()=>call('new',{base:root,name:'unsafe'}),'UNSAFE_PATH');
});

test('plan and export directories cannot be redirected by symlinks', t => {
  const draft=ready(t), outside=temp(t), dir=path.dirname(draft.design);
  fs.symlinkSync(outside,path.join(dir,'plans'));code(()=>call('plan',{base:draft.base,draft:draft.slug}),'UNSAFE_PATH');fs.unlinkSync(path.join(dir,'plans'));
  const planned=call('plan',{base:draft.base,draft:draft.slug});fs.symlinkSync(outside,path.join(dir,'exports'));
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'UNSAFE_PATH');assert.deepEqual(fs.readdirSync(outside),[]);
});

test('editor embedding escapes script injection and uses literal function replacements', t => {
  const fixture=temp(t);fs.mkdirSync(path.join(fixture,'assets'));fs.mkdirSync(path.join(fixture,'scripts'));
  fs.copyFileSync(path.join(ROOT,'assets/line-brand-icon.png'),path.join(fixture,'assets/line-brand-icon.png'));
  fs.writeFileSync(path.join(fixture,'assets/editor.html'),'<script>/*__MODEL__*/\nconst INITIAL = "__DATA__";\n/*__APP__*/\n// __LINE_LOGO__\n</script>');
  fs.writeFileSync(path.join(fixture,'assets/editor.js'),'globalThis.result = INITIAL; // $&');
  fs.writeFileSync(path.join(fixture,'scripts/model.mjs'),'export const PRESETS = []; // $&');
  const design=newDesign();design.name='</script><script>alert(1)</script> $& $` $\' \u2028\u2029';
  const data={editorId:'L-12345678',baseSha:'abc',slug:'abc',design};const html=buildEditor(data,fixture);
  assert.equal((html.match(/<\/script>/g)||[]).length,1);assert.ok(html.includes('\\u003c/script\\u003e'));assert.ok(html.includes('// $&'));
  const context={};vm.runInNewContext(html.replace(/^<script>|<\/script>$/g,''),context);assert.equal(context.result.design.name,design.name);
  assert.equal(JSON.parse(scriptSafe(data)).design.name,design.name);
  const draft=create(t);const real=fs.readFileSync(draft.editor,'utf8');const script=real.split('<script>')[1].split('</script>')[0];assert.doesNotThrow(()=>new vm.Script(script));
});

test('editor explicitly synchronizes direct on-disk design edits, snapshots prior design and invalidates stale plans/envelopes', t => {
  const draft=create(t),oldEnvelope=envelope(draft),planned=call('plan',{base:draft.base,draft:draft.slug}),oldDesign=read(draft.design);
  const edited=structuredClone(oldDesign);edited.messages[0].cards[0].title='チャットからの編集';fs.writeFileSync(draft.design,JSON.stringify(edited));
  code(()=>call('plan',{base:draft.base,draft:draft.slug}),'CORRUPT_DRAFT');
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'CORRUPT_DRAFT');
  const synced=call('editor',{base:draft.base,draft:draft.slug});assert.equal(synced.synchronized,true);assert.equal(synced.editorId,draft.editorId);assert.equal(synced.revision,1);
  assert.equal(synced.baseSha,designSha(edited));assert.deepEqual(read(synced.snapshot).design,oldDesign);
  assert.equal(read(draft.draft).baseSha,designSha(edited));assert.equal(read(draft.draft).design.messages[0].cards[0].title,'チャットからの編集');
  code(()=>transfer(draft,oldEnvelope),'STALE_IMPORT');code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'STALE_PLAN');
  assert.equal(call('editor',{base:draft.base,draft:draft.slug}).synchronized,false);
  fs.writeFileSync(draft.design,JSON.stringify(oldDesign));assert.equal(call('editor',{base:draft.base,draft:draft.slug}).revision,2);
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'STALE_PLAN');
  const useful=envelope(draft);useful.design.messages=validMessage().messages;useful.design.lineSenderAccountId=SENDER;transfer(draft,useful);
  const fresh=call('plan',{base:draft.base,draft:draft.slug});assert.equal(call('export',{base:draft.base,draft:draft.slug,plan:fresh.planId}).remoteRegistration,false);
});

test('editor sync refuses kind changes and malformed disk edits', t => {
  const draft=create(t),design=read(draft.design);design.kind='richmenu';fs.writeFileSync(draft.design,JSON.stringify(design));
  code(()=>call('editor',{base:draft.base,draft:draft.slug}),'KIND_CHANGED');
  design.kind='message';design.messages=[null];fs.writeFileSync(draft.design,JSON.stringify(design));
  code(()=>call('editor',{base:draft.base,draft:draft.slug}),'INVALID_SCHEMA');
});

test('plan is immutable, hashed, current-design-bound; export produces only local handoff artifacts', t => {
  const draft=ready(t), planned=call('plan',{base:draft.base,draft:draft.slug});assert.match(planned.planId,/^P-[a-f0-9]{16}$/);assert.equal(planned.designSha,read(draft.draft).baseSha);
  assert.equal(fs.statSync(planned.planFile).mode & 0o222,0);assert.equal(planned.remoteRegistration,false);
  code(()=>call('export',{base:draft.base,draft:draft.slug}),'PLAN_REQUIRED');
  const out=call('export',{base:draft.base,draft:draft.slug,plan:planned.planId});assert.equal(out.remoteRegistration,false);
  assert.ok(!fs.existsSync(path.join(out.directory,'message.json')));assert.match(fs.readFileSync(path.join(out.directory,'campaign.yaml'),'utf8'),/^type: "campaign"/);assert.equal(read(path.join(out.directory,'message-1.contents.json')).type,'bubble');assert.equal(read(path.join(out.directory,'message-1.flex.json')).type,'flex');
  const manifest=read(path.join(out.directory,'engage-handoff-manifest.json'));assert.equal(manifest.routes[0].route,'flex');assert.equal(manifest.routes[0].flexFile,'message-1.flex.json');assert.ok(manifest.steps.at(-1).includes('NOT launch'));assert.equal(manifest.remoteRegistration,false);
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'EXPORT_EXISTS');
  const e=envelope(draft);e.design.name='変更';transfer(draft,e);code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'STALE_PLAN');
});

test('validation errors block export and tampering is detected', t => {
  const draft=create(t,'要修正','richmenu'), planned=call('plan',{base:draft.base,draft:draft.slug});assert.ok(planned.errors.length);
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'VALIDATION_ERRORS');
  fs.chmodSync(planned.planFile,0o600);const p=read(planned.planFile);p.compiled.errors=[];p.errors=[];fs.writeFileSync(planned.planFile,JSON.stringify(p));
  code(()=>call('export',{base:draft.base,draft:draft.slug,plan:planned.planId}),'PLAN_TAMPERED');
});

test('rich menu exports API-only payloads plus image/alias/connector sidecars and header-only CSV', t => {
  const draft=create(t,'メニュー','richmenu'), e=envelope(draft);e.design=validMenu(2);transfer(draft,e);
  const planned=call('plan',{base:draft.base,draft:draft.slug});assert.deepEqual(planned.errors,[]);
  const out=call('export',{base:draft.base,draft:draft.slug,plan:planned.planId});
  const payload=read(path.join(out.directory,'richmenu-1.json'));assert.ok(payload.areas);assert.ok(!own(payload,'imageUrl'));assert.ok(!own(payload,'alias'));
  const image=read(path.join(out.directory,'image-upload-manifest.json'))[0];assert.equal(image.sourceUrl,URL);assert.equal(image.remoteUploadPerformed,false);assert.match(image.richMenuId,/REQUIRED/);
  assert.match(read(path.join(out.directory,'alias-resolution.json'))[0].richMenuId,/REQUIRED/);
  assert.equal(fs.readFileSync(path.join(out.directory,'connector.csv'),'utf8'),'line_uid\n');
  assert.equal(read(path.join(out.directory,'connector-config.json')).rich_menu_id,'__REQUIRED_INITIAL_MENU_ID__');
});

test('find is bounded to provided operator base, uses complete IDs/prefixes, and never follows symlinks', t => {
  const operatorA=temp(t),operatorB=temp(t),a=create(t,'共通','message',operatorA),b=create(t,'共通','message',operatorB);
  assert.equal(call('find',{base:operatorA,id:a.editorId.slice(0,8)}).matches[0].directory,path.dirname(a.design));
  assert.equal(call('find',{base:operatorA,id:b.editorId}).found,false);
  fs.symlinkSync(operatorB,path.join(operatorA,'other-operator'));assert.equal(call('find',{base:operatorA,id:b.editorId}).found,false);
  code(()=>call('find',{base:operatorA,id:'L-12'}),'INVALID_ID');
});

test('brand, coupon, image aspect options and four reference carousel presets compile honestly', () => {
  for (const id of ['carousel','image_carousel','outfit_carousel','image_button_carousel']) {
    const d = validMessage(id), card = d.messages[0].cards[0];
    Object.assign(card, {brand:'ブランド', aspectRatio:'4:5', aspectMode:'fit'});
    const c = compile(d); assert.deepEqual(c.errors, []); assert.equal(c.messages[0].contents.type,'carousel');
    assert.equal(c.messages[0].contents.contents[0].hero.aspectRatio,'4:5');
    assert.equal(c.messages[0].contents.contents[0].hero.aspectMode,'fit');
    assert.equal(c.messages[0].contents.contents[0].body.contents[0].text,'ブランド');
    card.aspectRatio='100:1';assert.match(compile(d).errors.join(),/aspectRatio/);
    card.aspectRatio='1:1';card.aspectMode='stretch';assert.match(compile(d).errors.join(),/aspectMode/);
  }
  const coupon=validMessage('coupon');coupon.messages[0].cards[0].couponCode='SPRING26';
  const c=compile(coupon);assert.match(JSON.stringify(c.messages),/SPRING26/);assert.match(c.warnings.join(),/no native coupon/);
});

test('override carousel uniform sizes, individual bubble byte limits, nesting depth and component gravity', () => {
  const d=validMessage(),bubble=()=>({type:'bubble',size:'mega',body:{type:'box',layout:'vertical',contents:[{type:'text',text:'ok'}]}});
  const first=bubble(),second=bubble();second.size='giga';
  d.messages[0].flexOverride={type:'carousel',contents:[first,second]};assert.match(compile(d).errors.join(),/uniform size/);
  second.size='mega';second.body.contents=Array.from({length:11},()=>({type:'text',text:'あ'.repeat(1000)}));
  assert.match(compile(d).errors.join(),/30000 byte/);
  let nested={type:'text',text:'deep'};for(let i=0;i<22;i++) nested={type:'box',layout:'vertical',contents:[nested]};
  d.messages[0].flexOverride={type:'bubble',body:nested};assert.match(compile(d).errors.join(),/nested/);
  const invalid=bubble();invalid.body.gravity='bottom';d.messages[0].flexOverride=invalid;assert.match(compile(d).errors.join(),/gravity is only supported/);
  const switchAction=bubble();switchAction.body.contents=[{type:'button',action:{type:'richmenuswitch',label:'切替',richMenuAliasId:'menu-a',data:'tab=a'}}];
  d.messages[0].flexOverride=switchAction;assert.match(compile(d).errors.join(),/unsupported action/);
});

test('chat bar text, optional rich menu labels and non-default valid native height', () => {
  const d=validMenu();d.richMenu.chatBarText='開く';d.richMenu.height=1700;
  delete d.richMenu.tabs[0].actions[0].label;
  const c=compile(d);assert.deepEqual(c.errors,[]);assert.equal(c.richMenus[0].create.chatBarText,'開く');assert.equal(c.richMenus[0].create.size.height,1700);
  assert.ok(!own(c.richMenus[0].create.areas[0].action,'label'));
  d.richMenu.chatBarText='あ'.repeat(15);assert.match(compile(d).errors.join(),/14 characters/);
});

test('import preflights editor symlinks before changing design or metadata', t => {
  const draft=create(t),e=envelope(draft),outside=temp(t),before=fs.readFileSync(draft.design,'utf8');
  fs.writeFileSync(path.join(outside,'editor.html'),'outside');fs.unlinkSync(draft.editor);fs.symlinkSync(path.join(outside,'editor.html'),draft.editor);
  e.design.name='変更';code(()=>transfer(draft,e),'UNSAFE_PATH');assert.equal(fs.readFileSync(draft.design,'utf8'),before);
  assert.equal(fs.readFileSync(path.join(outside,'editor.html'),'utf8'),'outside');
});

test('CLI executes through a symlinked parent directory (including macOS /tmp)', t => {
  const fixture=temp(t);fs.symlinkSync(ROOT,path.join(fixture,'skill-link'));
  const child=spawnSync(process.execPath,[path.join(fixture,'skill-link','scripts','le.mjs'),'check'],{encoding:'utf8',env:{...process.env,PATH:''}});
  assert.equal(JSON.parse(child.stdout).command,'check');
});

test('manual grid richmenuswitch actions resolve only existing rich menu aliases and never Flex actions', () => {
  const d=validMenu(2),a={type:'richmenuswitch',label:'切替',richMenuAliasId:'menu-2',data:'tab=second'};
  d.richMenu.tabs[0].actions[0]=a;assert.deepEqual(compile(d).errors,[]);
  assert.deepEqual(compile(d).richMenus[0].create.areas[2].action,a);
  a.richMenuAliasId='missing';assert.match(compile(d).errors.join(),/existing rich menu tab alias/);a.richMenuAliasId='menu-2';
  a.data='x'.repeat(301);assert.match(compile(d).errors.join(),/300 characters/);a.data='ok';a.label='x'.repeat(21);assert.match(compile(d).errors.join(),/20 characters/);
  const flex=validMessage('buttons');flex.messages[0].cards[0].actions=[{...a,label:'切替'}];assert.match(compile(flex).errors.join(),/richmenu-only/);
});

test('horizontal gravity does not misuse main-axis justification and baseline ignores gravity honestly', () => {
  const d=validMessage(),card=d.messages[0].cards[0];card.layout='horizontal';card.gravity='bottom';
  let c=compile(d),body=c.messages[0].contents.body;assert.deepEqual(c.errors,[]);assert.ok(!own(body,'justifyContent'));assert.ok(!own(body,'gravity'));
  assert.ok(body.contents.every(v=>v.flex===0&&v.gravity==='bottom'));
  card.layout='baseline';c=compile(d);assert.match(c.warnings.join(),/ignores gravity/);assert.ok(c.messages[0].contents.body.contents.every(v=>!own(v,'gravity')));
  d.messages[0].flexOverride={type:'bubble',body:{type:'box',layout:'baseline',contents:[{type:'image',url:URL}]}};
  assert.match(compile(d).errors.join(),/baseline boxes only allow/);
  d.messages[0].flexOverride.body.contents=[{type:'text',text:'価格'},{type:'icon',url:URL},{type:'filler'}];assert.deepEqual(compile(d).errors,[]);
});

function heroVideo() { return {type:'bubble',size:'mega',hero:{type:'video',url:'https://cdn.test.jp/video.mp4',previewUrl:URL,aspectRatio:'16:9',altContent:{type:'image',url:URL,size:'full'}}}; }

test('advanced native video survives only as a constrained direct root bubble hero', () => {
  const d=validMessage();
  for(const size of ['kilo','mega','giga']) { const native=heroVideo();native.size=size;d.messages[0].flexOverride=native;const c=compile(d);assert.deepEqual(c.errors,[]);assert.deepEqual(c.messages[0].contents,native); }
  for(const mutate of [v=>{v.size='hecto';},v=>{delete v.hero.previewUrl;},v=>{delete v.hero.altContent;},v=>{v.hero.altContent={type:'text',text:'代替'};},v=>{delete v.hero.aspectRatio;},v=>{v.hero.url='http://cdn.test.jp/v.mp4';},v=>{v.hero.previewUrl='http://cdn.test.jp/preview.png';}]) {
    const native=heroVideo();mutate(native);d.messages[0].flexOverride=native;assert.ok(compile(d).errors.length,JSON.stringify(native));
  }
  d.messages[0].flexOverride={type:'carousel',contents:[heroVideo()]};assert.match(compile(d).errors.join(),/never in a carousel/);
  d.messages[0].flexOverride={type:'bubble',hero:{type:'box',layout:'vertical',contents:[heroVideo().hero]}};assert.match(compile(d).errors.join(),/never in a carousel or nested box/);
  const altBox=heroVideo();altBox.hero.altContent={type:'box',layout:'vertical',contents:[{type:'text',text:'動画を開く'}]};d.messages[0].flexOverride=altBox;assert.deepEqual(compile(d).errors,[]);
});

test('visible placeholders and planned CTAs block export but useful hero-only content is allowed', () => {
  assert.match(compile(newDesign()).errors.join(),/visible draft placeholder/);
  const product=newDesign();product.messages=[newMessage('carousel')];const errors=compile(product).errors.join();assert.match(errors,/imageUrl/);assert.match(errors,/linkUrl/);
  for(const id of ['carousel','image_carousel','outfit_carousel','image_button_carousel','buttons','coupon','image']) {
    const d=validMessage(id);d.messages[0].cards[0].linkUrl='';assert.match(compile(d).errors.join(),/linkUrl/,id);
  }
  const optional=validMessage('image');Object.assign(optional.messages[0].cards[0],{title:'',body:'',buttonLabel:'',linkUrl:''});
  const c=compile(optional);assert.deepEqual(c.errors,[]);assert.ok(c.messages[0].contents.hero);assert.ok(!own(c.messages[0].contents,'body'));
  optional.messages[0].flexOverride={type:'bubble',body:{type:'box',layout:'vertical',contents:[{type:'text',text:'本文を入力してください'}]}};assert.match(compile(optional).errors.join(),/visible draft placeholder/);
});

test('confirmation defaults and compilation require exactly two explicit actions, not a generic CTA', () => {
  const seeded=newMessage('confirm');assert.deepEqual(seeded.cards[0].actions,[{type:'uri',label:'はい',uri:''},{type:'uri',label:'いいえ',uri:''}]);
  const d=validMessage('confirm');assert.deepEqual(compile(d).errors,[]);assert.equal(compile(d).messages[0].contents.footer.contents.length,2);
  d.messages[0].cards[0].actions.pop();assert.match(compile(d).errors.join(),/exactly 2 actions/);
  d.messages[0].cards[0].actions.push({type:'uri',label:'いいえ',uri:LINK});d.messages[0].cards[0].linkUrl=LINK;assert.match(compile(d).errors.join(),/no additional generic linkUrl/);
});

test('image-centered defaults allow hero-only output and image carousels preserve tap links without buttons', () => {
  for(const id of ['image','image_carousel','sticker']) {
    const d=newDesign();d.lineSenderAccountId=SENDER;d.messages=[newMessage(id)];
    for(const card of d.messages[0].cards) {assert.equal(card.title,'');assert.equal(card.body,'');card.imageUrl=URL;card.buttonLabel='';card.linkUrl=LINK;}
    const c=compile(d);assert.deepEqual(c.errors,[]);const bubbles=c.messages[0].contents.type==='carousel'?c.messages[0].contents.contents:[c.messages[0].contents];
    for(const b of bubbles) {assert.ok(!own(b,'body'));assert.ok(!own(b,'footer'));assert.equal(b.hero.action.uri,LINK);}
  }
});

test('revision travels through DATA and envelope, rejecting a repeated same-hash save', t => {
  const draft=create(t),before=envelope(draft),hash=before.baseSha;assert.equal(before.revision,0);
  const result=transfer(draft,before);assert.equal(result.baseSha,hash);assert.equal(result.revision,1);
  code(()=>transfer(draft,before),'STALE_IMPORT');
  const html=fs.readFileSync(draft.editor,'utf8'),data=JSON.parse(html.match(/const INITIAL = (.*);/)[1]);assert.equal(data.revision,1);
  const legacy=envelope(draft);delete legacy.revision;assert.equal(transfer(draft,legacy).revision,2);
});

test('video hero mode builds a genuine constrained video while keeping link fallback as default', () => {
  const d=validMessage('video'),card=d.messages[0].cards[0];assert.equal(card.videoMode,'link');
  card.videoMode='hero';card.linkUrl='';const c=compile(d);assert.deepEqual(c.errors,[]);
  const b=c.messages[0].contents;assert.equal(b.size,'mega');assert.equal(b.hero.type,'video');assert.equal(b.hero.url,card.videoUrl);assert.equal(b.hero.previewUrl,URL);
  assert.deepEqual(b.hero.altContent,{type:'image',url:URL,size:'full',aspectRatio:card.aspectRatio,aspectMode:'cover'});assert.ok(!own(b,'footer'));assert.match(c.warnings.join(),/200 MB/);assert.match(c.warnings.join(),/unverified/);
  card.linkUrl=LINK;assert.equal(compile(d).messages[0].contents.footer.contents[0].action.uri,LINK);
  card.previewUrl='';assert.match(compile(d).errors.join(),/previewUrl/);card.previewUrl=URL;card.videoMode='unknown';assert.match(compile(d).errors.join(),/videoMode/);
});

/* Test-only YAML subset parser: block maps/lists, JSON-quoted strings, numbers, booleans, null, [] and {}. */
function parseYaml(src) {
  const lines = src.split('\n').filter(l => l.trim() !== '').map(l => ({ indent: l.length - l.trimStart().length, text: l.trim() }));
  let i = 0;
  const scalar = v => { if (v === '[]') return []; if (v === '{}') return {}; if (v === 'true') return true; if (v === 'false') return false; if (v === 'null') return null; if (/^-?\d+(?:\.\d+)?(?:e[+-]?\d+)?$/i.test(v)) return Number(v); if (v.startsWith('"') || v.startsWith('[') || v.startsWith('{')) return JSON.parse(v); throw new Error('Unquoted scalar: ' + v); };
  const keyValue = text => { const m = /^([A-Za-z0-9_]+):(?: (.*))?$/.exec(text); if (!m) throw new Error('Bad line: ' + text); return [m[1], m[2]]; };
  function block(indent) {
    if (lines[i].text.startsWith('- ')) {
      const list = [];
      while (i < lines.length && lines[i].indent === indent && lines[i].text.startsWith('- ')) {
        const rest = lines[i].text.slice(2);
        if (/^[A-Za-z0-9_]+:( |$)/.test(rest)) { lines[i] = { indent: indent + 2, text: rest }; list.push(map(indent + 2)); }
        else { list.push(scalar(rest)); i++; }
      }
      return list;
    }
    return map(indent);
  }
  function map(indent) {
    const out = {};
    while (i < lines.length && lines[i].indent === indent && !lines[i].text.startsWith('- ')) {
      const [key, value] = keyValue(lines[i].text); i++;
      if (value !== undefined) out[key] = scalar(value);
      else out[key] = block(lines[i].indent);
    }
    return out;
  }
  const result = block(0);
  assert.equal(i, lines.length, 'YAML fully consumed');
  return result;
}
function nativeText(body = 'こんにちは {{ profile.first_name | default: "お客様" }} さん') { const m = newMessage('text'); m.cards[0].body = body; return m; }
function nativeMap() { const m = newMessage('imagemap'); m.altText = 'セール画像'; m.imagemap = { baseUrl: 'https://cdn.engage.test.jp/imagemap/abc123', baseHeight: 700, areas: [{ type:'uri', linkUri: LINK, label: '左', x: 0, y: 0, width: 520, height: 700 }, { linkUri: LINK + '/r', area: { x: 520, y: 0, width: 520, height: 700 } }] }; return m; }
function campaignDesign(messages) { const d = newDesign('message', 'LINE 春"キャンペーン"'); d.lineSenderAccountId = SENDER; d.messages = messages; return d; }

test('native textV2 and imagemap compile into the Engage campaign shape with routes', () => {
  const c = compileModel(campaignDesign([nativeText(), nativeMap()]));
  assert.deepEqual(c.errors, []);
  assert.deepEqual(c.engage.campaign, { type:'campaign', name:'LINE 春"キャンペーン"', campaign_type:'line', line:{ line_sender_account_id: SENDER, messages: c.engage.messages } });
  assert.deepEqual(c.engage.messages[0], { type:'textV2', text:'こんにちは {{ profile.first_name | default: "お客様" }} さん' });
  assert.deepEqual(c.engage.messages[1], { type:'imagemap', alt_text:'セール画像', base_url:'https://cdn.engage.test.jp/imagemap/abc123', base_size:{width:1040,height:700}, actions:[{type:'uri',link_uri:LINK,label:'左',area:{x:0,y:0,width:520,height:700}},{type:'uri',link_uri:LINK+'/r',area:{x:520,y:0,width:520,height:700}}] });
  assert.deepEqual(c.routes, [{index:0,preset:'text',route:'native-textv2',engageType:'textV2'},{index:1,preset:'imagemap',route:'native-imagemap',engageType:'imagemap'}]);
  assert.deepEqual(c.flexMessages, []); assert.ok(!own(c, 'messages'));
  assert.deepEqual(c.engage.liquidColumns, ['first_name']); assert.match(c.warnings.join(), /output mapping/); assert.match(c.warnings.join(), /expansion is unverified/); assert.match(c.warnings.join(), /label limit is undocumented/);
  const seeded = newMessage('imagemap'); assert.deepEqual(seeded.imagemap, { baseUrl:'', baseHeight:1040, areas:[] }); assert.equal(seeded.cards.length, 1);
  const d = newDesign(); assert.equal(d.campaignName, d.name); assert.equal(d.lineSenderAccountId, '');
});

test('imagemap requires uploaded baseUrl, bounded integer areas and URI-only actions', () => {
  const run = mutate => { const m = nativeMap(); mutate(m); return compileModel(campaignDesign([m])).errors.join('\n'); };
  assert.match(run(m => { m.imagemap.baseUrl = ''; }), /line-imagemap-image upload/);
  assert.match(run(m => { m.imagemap.baseUrl = 'http://cdn.test.jp/x'; }), /HTTPS/);
  assert.match(run(m => { m.imagemap.baseUrl = 'https://example.com/x'; }), /line-imagemap-image upload/);
  assert.match(run(m => { m.imagemap.baseHeight = 0; }), /1 to 10000/);
  assert.match(run(m => { m.imagemap.baseHeight = 10001; }), /1 to 10000/);
  assert.match(run(m => { m.imagemap.areas = []; }), /1 to 20/);
  assert.match(run(m => { m.imagemap.areas = Array.from({length:21}, () => ({linkUri:LINK,x:0,y:0,width:10,height:10})); }), /1 to 20/);
  assert.equal(run(m => { m.imagemap.areas = Array.from({length:20}, () => ({linkUri:LINK,x:0,y:0,width:1040,height:700})); }), '');
  for (const bad of [{x:1,width:1040}, {y:1,height:700}, {x:-1}, {width:0}, {x:0.5}, {height:'10'}]) assert.match(run(m => Object.assign(m.imagemap.areas[0], bad)), /inside 1040/, JSON.stringify(bad));
  assert.equal(run(m => Object.assign(m.imagemap.areas[0], {x:0,width:1040,y:0,height:700})), '');
  for (const type of ['message', 'clipboard', 'postback']) assert.match(run(m => { m.imagemap.areas[0].type = type; }), /uri actions only/);
  assert.match(run(m => { m.imagemap.areas[0].linkUri = ''; }), /linkUri/);
  assert.match(run(m => { m.imagemap.areas[0].label = 'x'.repeat(41); }), /40 characters/);
  assert.match(run(m => { m.imagemap.areas[0].linkUri = 'https://shop.test.jp/{{ profile.id }}'; }), /linkUri/);
  const noAlt = nativeMap(); noAlt.altText = ''; const noAltDesign = campaignDesign([noAlt]); noAltDesign.altText = ''; assert.match(compileModel(noAltDesign).errors.join(), /altText/);
  const long = nativeMap(); long.altText = 'a'.repeat(400); assert.match(compileModel(campaignDesign([long])).warnings.join(), /under 400/);
});

test('Liquid profile expressions are allowed while placeholders and other braces are blocked', () => {
  const errs = body => compileModel(campaignDesign([nativeText(body)])).errors.join('\n');
  assert.equal(errs('{{ profile.first_name }}様'), '');
  assert.equal(errs('{% if profile.vip %}VIP{% endif %} {{profile.last_name|default:"-"}}'), '');
  for (const body of ['{{TODO}}', '{{ first_name }}', '{{ profile.first_name | upcase }}', 'Hello {{ profile.x', '{{ profile.a-b }}', 'TODO 本文', 'YOUR_NAME', '未設定', '']) assert.ok(errs(body), body);
  assert.match(errs('a'.repeat(5001)), /5000/); assert.equal(errs('a'.repeat(5000)), '');
  const mixed = validMessage('buttons'); mixed.messages[0].cards[0].title = '{{ profile.zeta }} と {{ profile.alpha }}'; mixed.messages.unshift(nativeText('{{ profile.alpha }}'));
  const c = compileModel(mixed); assert.deepEqual(c.errors, []); assert.deepEqual(c.engage.liquidColumns, ['alpha', 'zeta']);
  const bad = validMessage('buttons'); bad.messages[0].cards[0].body = '{{TODO}}'; assert.ok(compileModel(bad).errors.length);
});

test('campaignName and LINE sender UUID are validated', () => {
  const errs = mutate => { const d = campaignDesign([nativeText()]); mutate(d); return compileModel(d).errors.join('\n'); };
  for (const id of ['', 'abc', '00000000-0000-0000-0000-000000000000', 'YOUR_SENDER_ID', SENDER + 'x']) assert.match(errs(d => { d.lineSenderAccountId = id; }), /lineSenderAccountId/, id);
  assert.equal(errs(d => { d.lineSenderAccountId = SENDER.toUpperCase(); }), '');
  for (const name of ['', '   ', 'a\nb', 'TODO']) assert.match(errs(d => { d.campaignName = name; }), /campaignName/, JSON.stringify(name));
  const d = campaignDesign([nativeText()]); d.campaignName = '  春  '; assert.equal(compileModel(d).engage.campaign.name, '春');
  assert.match(errs(d => { d.messages = [1,2,3,4,5,6].map(() => nativeText()); }), /1 to 5/);
  assert.match(errs(d => { d.messages[0].flexOverride = { type:'bubble' }; }), /native presets do not use Flex overrides/);
});

test('mixed campaigns list Flex routes with LINE-shape fallback and Engage alt_text shape', () => {
  const d = campaignDesign([nativeText(), validMessage('buttons').messages[0], nativeMap(), validMessage('carousel').messages[0]]);
  const c = compileModel(d); assert.deepEqual(c.errors, []);
  assert.deepEqual(c.routes.map(r => [r.index, r.route, r.engageType]), [[0,'native-textv2','textV2'],[1,'flex','flex'],[2,'native-imagemap','imagemap'],[3,'flex','flex']]);
  assert.deepEqual(c.flexMessages.map(m => [m.index, m.type, m.altText, m.contents.type]), [[1,'flex',d.altText,'bubble'],[3,'flex',d.altText,'carousel']]);
  assert.deepEqual(c.engage.messages[1], { type:'flex', alt_text: d.altText, contents: c.flexMessages[0].contents });
  assert.match(c.warnings.join(), /CLI-version dependent/);
});

test('campaign.yaml is deterministic block YAML that round-trips exactly', () => {
  const samples = [
    campaignDesign([nativeText(), nativeMap()]),
    campaignDesign([nativeText(), validMessage('buttons').messages[0], nativeMap(), validMessage('carousel').messages[0]]),
    campaignDesign([nativeText('引用"符" \\ バックスラッシュ\n改行\tタブ 🎉 {{ profile.name }}'), nativeMap()])
  ];
  samples[2].campaignName = 'ユニコード "名前" \\ test\n2行目'.replace('\n', ' ');
  for (const d of samples) {
    const c = compileModel(d); assert.deepEqual(c.errors, []);
    const yaml = campaignYaml(c.engage.campaign);
    assert.equal(yaml, campaignYaml(structuredClone(c.engage.campaign)));
    assert.match(yaml, /^type: "campaign"\nname: .*\ncampaign_type: "line"\nline:\n  line_sender_account_id: /);
    assert.match(yaml, /\n    - type: "textV2"\n/);
    assert.deepEqual(parseYaml(yaml), JSON.parse(JSON.stringify(c.engage.campaign)));
  }
  assert.deepEqual(parseYaml(campaignYaml({ type:'campaign', a:'', b:[], c:{}, d:true, e:1.5 })), { type:'campaign', b:[], c:{}, d:true, e:1.5 });
});

test('native/mixed export writes campaign.yaml, routes, flex-only fallbacks and handoff steps', t => {
  const draft = create(t), e = envelope(draft);
  e.design.lineSenderAccountId = SENDER; e.design.messages = [nativeText(), validMessage('buttons').messages[0], nativeMap()]; transfer(draft, e);
  const planned = call('plan', { base: draft.base, draft: draft.slug }); assert.deepEqual(planned.errors, []);
  const out = call('export', { base: draft.base, draft: draft.slug, plan: planned.planId });
  assert.deepEqual(out.files.map(f => path.basename(f)), ['campaign.yaml','routes.json','message-2.flex.json','message-2.contents.json','engage-handoff-manifest.json','export-manifest.json']);
  const yaml = fs.readFileSync(path.join(out.directory, 'campaign.yaml'), 'utf8');
  assert.deepEqual(parseYaml(yaml), JSON.parse(JSON.stringify(compileModel(read(draft.design)).engage.campaign)));
  assert.doesNotMatch(yaml, /workspace/);
  assert.deepEqual(read(path.join(out.directory, 'routes.json')).map(r => r.engageType), ['textV2','flex','imagemap']);
  assert.equal(read(path.join(out.directory, 'message-2.flex.json')).type, 'flex');
  const manifest = read(path.join(out.directory, 'engage-handoff-manifest.json'));
  assert.equal(manifest.remoteRegistration, false); assert.equal(manifest.steps.length, 7); assert.match(manifest.steps.join('|'), /validate.*dry-run.*same name.*approval.*push --yes.*show.*NOT launch/);
  assert.deepEqual(manifest.liquidColumns, ['first_name']);
  assert.equal(read(path.join(out.directory, 'export-manifest.json')).remoteRegistration, false);
  const blocked = envelope(draft); blocked.design.messages[2].imagemap.baseUrl = ''; transfer(draft, blocked);
  const badPlan = call('plan', { base: draft.base, draft: draft.slug }); code(() => call('export', { base: draft.base, draft: draft.slug, plan: badPlan.planId }), 'VALIDATION_ERRORS');
  const nativeOnly = envelope(draft); nativeOnly.design.messages = [nativeText('ネイティブのみ'), nativeMap()]; transfer(draft, nativeOnly);
  const nativePlan = call('plan', { base: draft.base, draft: draft.slug });
  const nativeOut = call('export', { base: draft.base, draft: draft.slug, plan: nativePlan.planId });
  assert.deepEqual(nativeOut.files.map(f => path.basename(f)), ['campaign.yaml','routes.json','engage-handoff-manifest.json','export-manifest.json']);
  assert.deepEqual(parseYaml(fs.readFileSync(path.join(nativeOut.directory,'campaign.yaml'),'utf8')), JSON.parse(JSON.stringify(compileModel(read(draft.design)).engage.campaign)));
});

test('message-only designs need no richMenu through disk sync, import, editor, plan and export', t => {
  const draft = create(t), d = campaignDesign([nativeText('メッセージ専用'), validMessage('buttons').messages[0]]);
  delete d.richMenu;
  fs.writeFileSync(draft.design, JSON.stringify(d));
  const synced = call('editor', { base: draft.base, draft: draft.slug });
  assert.equal(synced.synchronized, true);
  const e = envelope(draft); assert.ok(!own(e.design, 'richMenu')); e.design.messages[0].cards[0].body = '更新済みメッセージ';
  const imported = transfer(draft, e); assert.deepEqual(imported.errors, []);
  assert.equal(call('editor', { base: draft.base, draft: draft.slug }).synchronized, false);
  const c = compileModel(read(draft.design)); assert.deepEqual(c.errors, []); assert.deepEqual(c.richMenus, []); assert.deepEqual(c.aliases, []); assert.deepEqual(c.connector, {});
  assert.ok(!own(c.engage.campaign, 'richMenu')); assert.ok(!own(c.engage.campaign.line, 'richMenu'));
  const p = call('plan', { base: draft.base, draft: draft.slug }); assert.deepEqual(p.errors, []);
  const out = call('export', { base: draft.base, draft: draft.slug, plan: p.planId });
  assert.deepEqual(out.files.map(f => path.basename(f)), ['campaign.yaml','routes.json','message-2.flex.json','message-2.contents.json','engage-handoff-manifest.json','export-manifest.json']);
  assert.deepEqual(parseYaml(fs.readFileSync(path.join(out.directory, 'campaign.yaml'), 'utf8')), JSON.parse(JSON.stringify(c.engage.campaign)));
});

test('richmenu designs still require valid richMenu tabs and actions', t => {
  const draft = create(t, '必須メニュー', 'richmenu');
  for (const mutate of [e => { delete e.design.richMenu; }, e => { e.design.richMenu.tabs = []; }, e => { e.design.richMenu.tabs[0].actions = [null]; }]) {
    const e = envelope(draft); mutate(e); code(() => transfer(draft, e), 'INVALID_SCHEMA');
  }
});

test('CLI argument failures are JSON-serializable and offline check does not invoke tdx', () => {
  const env={...process.env,PATH:''};const child=spawnSync(process.execPath,[path.join(ROOT,'scripts/le.mjs'),'not-a-command'],{encoding:'utf8',env});
  assert.equal(child.status,1);const error=JSON.parse(child.stdout);assert.equal(error.error.code,'USAGE');assert.equal(error.offline,true);
  const check=spawnSync(process.execPath,[path.join(ROOT,'scripts/le.mjs'),'check'],{encoding:'utf8',env});
  const data=JSON.parse(check.stdout);assert.equal(data.tdxRequired,false);assert.equal(data.offline,true);assert.ok(data.files.length>=6);
  code(()=>run(['new','--base','x','--base','y']),'USAGE');
});
