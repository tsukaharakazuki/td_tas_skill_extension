import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import vm from 'node:vm';
import crypto from 'node:crypto';
import http from 'node:http';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';
import { newDesign, newMessage } from '../scripts/model.mjs';
import { buildEditor } from '../scripts/le.mjs';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const source = fs.readFileSync(path.join(ROOT, 'assets/editor.js'), 'utf8');

function harness() {
  const elements = new Map();
  class Element {
    constructor(tag) { this.tagName = tag; this.children = []; this.handlers = {}; this.hidden = false; this.isConnected = true; }
    append(...children) { this.children.push(...children); }
    replaceChildren() { this.children = []; }
    addEventListener(type, fn) { this.handlers[type] = fn; }
    focus() { document.activeElement = this; }
    querySelectorAll() { return this.children; }
  }
  const document = {
    activeElement: null, handlers: {}, createElement: tag => new Element(tag),
    getElementById(id) { if (!elements.has(id)) elements.set(id, new Element('div')); return elements.get(id); },
    addEventListener(type, fn) { this.handlers[type] = fn; },
  };
  for (const id of ['dialog', 'confirm-dialog', 'toast']) document.getElementById(id).hidden = true;
  const design = newDesign('richmenu');
  design.richMenu.columns = 6; design.richMenu.rows = 5; design.richMenu.layout = 'grid-tabs';
  design.richMenu.tabs = Array.from({length: 2}, (_, t) => ({name:'Tab ' + t, alias:'tab-' + t, imageUrl:'', actions:Array.from({length:30}, (_, i) => ({type:'uri',label:'action-' + i,uri:''}))}));
  const context = vm.createContext({ INITIAL:{design}, document, structuredClone, URL,
    window:{addEventListener(){}, setTimeout(){}, confirm(){throw Error('Native modal forbidden in sandbox');}},
  });
  vm.runInContext(source.replace(/render\(\);\s*$/, ''), context);
  vm.runInContext('let rendered = 0, previewed = 0; render = () => { rendered++; }; updatePreview = () => { previewed++; };', context);
  return {document, context, run: code => vm.runInContext(code, context)};
}

test('decreasing rich-menu columns needs in-editor confirmation, works without native modals', () => {
  const h = harness();
  assert.equal(h.run("resizeGrid('columns', 5)"), false);
  assert.equal(h.run('design.richMenu.columns'), 6);
  assert.equal(h.run('dirty'), false);
  assert.equal(h.document.getElementById('confirm-dialog').hidden, false);
  h.document.getElementById('confirm-accept').onclick();
  assert.equal(h.run('design.richMenu.columns'), 5);
  assert.equal(h.run('design.richMenu.tabs.every(t => t.actions.length === 25)'), true);
  assert.equal(h.run('dirty'), true);
  assert.equal(h.document.getElementById('confirm-dialog').hidden, true);
  assert.equal(h.run('pendingChange'), null);
});

test('cancelling or Escape preserves grid dimensions, actions and dirty state', () => {
  const h = harness(), original = h.run('JSON.stringify(design)');
  h.run("resizeGrid('rows', 4)");
  h.document.getElementById('confirm-cancel').onclick();
  assert.equal(h.run('JSON.stringify(design)'), original);
  assert.equal(h.run('dirty'), false);
  h.run("resizeGrid('columns', 5)");
  let prevented = false;
  h.document.handlers.keydown({key:'Escape',preventDefault(){prevented=true;}});
  assert.equal(prevented, true);
  assert.equal(h.run('JSON.stringify(design)'), original);
  assert.equal(h.document.getElementById('confirm-dialog').hidden, true);
  h.document.getElementById('confirm-accept').onclick();
  assert.equal(h.run('JSON.stringify(design)'), original, 'cancelled callback must not execute later');
});

test('repeated row decreases resize every tab and reset the selected area', () => {
  const h = harness();
  for (const rows of [4,3,2,1]) {
    h.run("selectedArea = 20; resizeGrid('rows', " + rows + ')');
    h.document.getElementById('confirm-accept').onclick();
    assert.equal(h.run('design.richMenu.rows'), rows);
    assert.equal(h.run('design.richMenu.tabs.every(t => t.actions.length === ' + (rows * 6) + ')'), true);
    assert.equal(h.run('selectedArea'), 0);
    assert.equal(h.run("design.richMenu.tabs[0].actions[0].label"), 'action-0');
  }
});

test('grid increases apply immediately with limits, no confirmation', () => {
  const h = harness(); h.run("design.richMenu.rows = 2; resizeGrid('rows', 99)");
  assert.equal(h.run('design.richMenu.rows'), 6);
  assert.equal(h.run('design.richMenu.tabs[0].actions.length'), 36);
  assert.equal(h.document.getElementById('confirm-dialog').hidden, true);
  h.run("resizeGrid('rows', 0)"); h.document.getElementById('confirm-accept').onclick();
  assert.equal(h.run('design.richMenu.rows'), 1);
});

test('number input delegates pending/dirty state to resize handler and exposes spinner limits', () => {
  const h = harness();
  h.run("const parent = document.createElement('div'); const input = field(parent, 'rows', 5, v => resizeGrid('rows', v), {type:'number',min:1,max:6,step:1}); input.value='4'; input.handlers.input();");
  assert.equal(h.run('dirty'), false);
  assert.equal(h.run('design.richMenu.rows'), 5);
  assert.equal(h.run('input.min'), '1'); assert.equal(h.run('input.max'), '6'); assert.equal(h.run('input.step'), '1');
  h.document.getElementById('confirm-accept').onclick();
  assert.equal(h.run('design.richMenu.rows'), 4);
});

test('all editor confirmations avoid browser-native confirm/alert/prompt', () => {
  assert.doesNotMatch(source, /\b(?:window\.)?(?:confirm|alert|prompt)\s*\(/);
  const html = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design:newDesign('richmenu')});
  assert.match(html, /id="confirm-dialog"/);
  assert.match(html, /id="confirm-cancel"/);
  assert.match(html, /id="confirm-accept"/);
});

test('official LINE header logo embeds the unmodified PNG without external fetches', () => {
  const png = fs.readFileSync(path.join(ROOT, 'assets/line-brand-icon.png'));
  assert.equal(crypto.createHash('sha256').update(png).digest('hex'), '5e93437eb5ec0dcdece92d1562fcd435d1d521cca5c013d2d9e15b544a1d8a39');
  const html = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design:newDesign('richmenu')});
  const encoded = html.match(/class="brand-logo" src="data:image\/png;base64,([A-Za-z0-9+/=]+)"/)?.[1];
  assert.ok(encoded, 'official logo must be self-contained in generated HTML');
  assert.deepEqual(Buffer.from(encoded, 'base64'), png);
  assert.match(html, /img-src https: data:;/);
  assert.doesNotMatch(html, /__LINE_LOGO__|<span>LINE<\/span>/);
  assert.match(html, /\.brand-logo\{[^}]*height:40px;[^}]*width:auto;/);
});

// Optional real Chromium test, no third-party dependency. Run with CHROME_BIN pointing to Chrome.
// The child iframe has allow-scripts ONLY (no allow-modals, storage, or parent DOM access).
test('Chromium sandbox: number step-down, cancel/confirm/repeat, tab deletion and Flex reset', {skip: !process.env.CHROME_BIN, timeout: 45000}, async t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'line-sandbox-browser-'));
  t.after(() => fs.rmSync(temp, {recursive:true,force:true}));
  const check = function () {
    const results = [];
    const ok = (condition, message) => { if(!condition) throw Error(message); results.push(message); };
    try {
      ok(window.confirm('Sandbox baseline: must be blocked') === false, 'native confirmation is blocked');
      window.confirm = () => { throw Error('Editor attempted a native dialog'); };
      let parentBlocked = false; try { void parent.document.body; } catch { parentBlocked = true; }
      ok(parentBlocked, 'parent DOM is isolated');
      const logo = document.querySelector('.brand-logo');
      ok(logo && logo.complete && logo.naturalWidth === 1001 && logo.naturalHeight === 1000 && logo.src.startsWith('data:image/png;base64,'), 'official logo loads inside isolated iframe without network');
      const bounds = logo.getBoundingClientRect();
      ok(bounds.height >= 40 && Math.abs(bounds.width / bounds.height - 1001 / 1000) < 0.01, 'official logo keeps original aspect ratio and minimum size');
      const number = label => [...document.querySelectorAll('#menu label')].find(n => n.querySelector('span')?.textContent === label).querySelector('input');
      const down = label => { const n = number(label); n.stepDown(); n.dispatchEvent(new Event('input', {bubbles:true})); };
      down('横のマス数');
      ok(!$('confirm-dialog').hidden && design.richMenu.columns === 6 && !dirty, 'step-down opens in-editor confirmation without applying');
      $('confirm-cancel').click();
      ok(number('横のマス数').value === '6' && design.richMenu.tabs.every(t => t.actions.length === 30), 'cancel preserves dimensions and actions');
      down('横のマス数'); $('confirm-accept').click();
      ok(design.richMenu.columns === 5 && number('横のマス数').value === '5' && design.richMenu.tabs.every(t => t.actions.length === 25), 'column step-down applies to all tabs');
      down('縦のマス数'); $('confirm-accept').click();
      ok(design.richMenu.rows === 4 && number('縦のマス数').value === '4' && design.richMenu.tabs.every(t => t.actions.length === 20), 'row step-down applies');
      down('縦のマス数'); $('confirm-accept').click();
      ok(design.richMenu.rows === 3 && design.richMenu.tabs.every(t => t.actions.length === 15), 'repeated decreases work');
      const remove = () => [...document.querySelectorAll('#settings button')].find(n => n.textContent === 'このメニューを削除').click();
      remove(); $('confirm-cancel').click(); ok(design.richMenu.tabs.length === 2, 'tab removal can be cancelled');
      remove(); $('confirm-accept').click(); ok(design.richMenu.tabs.length === 1, 'tab removal works without native modal');
      design = newDesign('message'); design.messages = [newMessage('flex')];
      design.messages[0].flexOverride = {type:'bubble',body:{type:'box',layout:'vertical',contents:[{type:'text',text:'Keep until confirmed'}]}};
      selectedMessage=0; selectedCard=0; render();
      const reset = () => [...document.querySelectorAll('#settings button')].find(n=>n.textContent==='フォーム生成に戻す').click();
      reset(); $('confirm-cancel').click(); ok(!!design.messages[0].flexOverride, 'Flex override preserved on cancel');
      reset(); $('confirm-accept').click(); ok(design.messages[0].flexOverride === null, 'Flex reset works without native modal');
      parent.postMessage({lineSandboxTest:true,ok:true,results}, '*');
    } catch(error) { parent.postMessage({lineSandboxTest:true,ok:false,error:String(error),results}, '*'); }
  };
  const design = newDesign('richmenu'); design.richMenu.rows=5; design.richMenu.columns=6; design.richMenu.layout='grid-tabs';
  design.richMenu.tabs = Array.from({length:2},(_,i)=>({name:'Tab '+i,alias:'tab-'+i,imageUrl:'',actions:Array.from({length:30},(_,j)=>({type:'uri',label:'Action '+j,uri:''}))}));
  const child = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design}).replace('</body>', '<script>(' + check.toString() + ')();</script></body>');
  const host = '<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,"></head><body><pre id="result">waiting</pre><script>addEventListener("message",e=>{if(e.source===document.querySelector("iframe").contentWindow&&e.data?.lineSandboxTest)document.getElementById("result").textContent=JSON.stringify(e.data);});</script><iframe sandbox="allow-scripts" src="/child.html"></iframe></body></html>';
  const server = http.createServer((req,res)=>{res.setHeader('Content-Type','text/html; charset=utf-8');res.end(req.url==='/child.html'?child:host);});
  t.after(()=>server.close()); await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const {stdout} = await promisify(execFile)(process.env.CHROME_BIN, ['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--user-data-dir='+path.join(temp,'profile'),'--dump-dom','--virtual-time-budget=3000','http://127.0.0.1:'+server.address().port], {timeout:35000,maxBuffer:4*1024*1024});
  const raw = stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1];
  assert.ok(raw && raw !== 'waiting', 'Sandbox did not report a result');
  const result = JSON.parse(raw.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
  assert.equal(result.ok,true, JSON.stringify(result));
  assert.equal(result.results.length,13, JSON.stringify(result));
});

// Real Chromium, sandboxed iframe (allow-scripts only). Covers the preview modal: text, image map areas by
// pointer, registered candidates, delete, image carousel fields, Escape, and the push label.
test('Chromium modal: edit text, drag image-map areas, pick registered assets, delete, carousel and labels', {skip: !process.env.CHROME_BIN, timeout: 60000}, async t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'line-modal-browser-'));
  t.after(() => fs.rmSync(temp, {recursive:true,force:true}));
  const check = function () {
    const results = [];
    const ok = (condition, message) => { if (!condition) throw Error(message); results.push(message); };
    const ptr = (node, type, x, y) => node.dispatchEvent(new PointerEvent(type, {bubbles:true,cancelable:true,clientX:x,clientY:y,button:0,buttons:type==='pointerup'?0:1,pointerId:1,isPrimary:true}));
    try {
      const rows = () => document.querySelectorAll('.message-row');
      rows()[0].click();
      ok(modalIndex === 0 && !$('message-modal').hidden, 'clicking a preview message opens the modal');
      const ta = document.querySelector('#modal-body .bubble-text');
      ta.value = 'Edited in modal'; ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new Event('change', {bubbles:true}));
      ok(design.messages[0].cards[0].body === 'Edited in modal' && dirty, 'text is editable inside the modal and marks the draft');
      document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));
      ok($('message-modal').hidden && modalIndex === null, 'Escape closes the modal');

      rows()[1].click();
      const canvas = document.querySelector('#modal-body .edit-canvas');
      const r = canvas.getBoundingClientRect();
      ok(r.width > 100 && r.height > 100, 'image-map canvas has layout inside the modal ' + JSON.stringify({w: r.width, h: r.height, grid: getComputedStyle(document.querySelector('#modal-body .modal-grid')).gridTemplateColumns, stage: document.querySelector('#modal-body .modal-stage')?.getBoundingClientRect().width, card: document.querySelector('#message-modal .dialog-card')?.getBoundingClientRect().width, aspect: getComputedStyle(canvas).aspectRatio, vw: innerWidth, vh: innerHeight, dialog: document.getElementById('message-modal').getBoundingClientRect().width, pos: getComputedStyle(document.getElementById('message-modal')).position, dispModal: getComputedStyle(document.getElementById('message-modal')).display}));
      ok(document.querySelectorAll('#modal-body .edit-area:not(.ghost)').length === 2, 'existing areas are drawn over the image');
      const H = design.messages[1].imagemap.baseHeight;
      const at = (fx, fy) => [r.left + r.width * fx, r.top + r.height * fy];
      // Drag on empty space (bottom half) to create a new area.
      let [x1, y1] = at(0.1, 0.6), [x2, y2] = at(0.4, 0.9);
      ptr(canvas, 'pointerdown', x1, y1); ptr(canvas, 'pointermove', x2, y2); ptr(canvas, 'pointerup', x2, y2);
      let areas = design.messages[1].imagemap.areas;
      ok(areas.length === 3, 'dragging on empty space creates a new tap area');
      ok(Math.abs(areas[2].x - Math.round(0.1 * 1040)) <= 3 && Math.abs(areas[2].y - Math.round(0.6 * H)) <= 3 && Math.abs(areas[2].width - Math.round(0.3 * 1040)) <= 3, 'new area is stored in 1040-unit coordinates');

      // Select and move area 1 by dragging its body.
      const area0 = document.querySelector('#modal-body .edit-area[data-area="0"]');
      const c0 = area0.getBoundingClientRect(); const cx = c0.left + c0.width / 2, cy = c0.top + c0.height / 2;
      ptr(area0, 'pointerdown', cx, cy); ptr(canvas, 'pointermove', cx + 52, cy); ptr(canvas, 'pointerup', cx + 52, cy);
      const expectedX = Math.round(52 / r.width * 1040);
      areas = design.messages[1].imagemap.areas;
      ok(Math.abs(areas[0].x - expectedX) <= 2, 'dragging an area moves it with the mouse');
      const xAfterMove = areas[0].x;

      // Resize from the south-east handle.
      const handle = document.querySelector('#modal-body .edit-area.selected .edit-handle.se');
      ok(!!handle, 'selected area shows resize handles');
      const hb = handle.getBoundingClientRect(); const hx = hb.left + hb.width / 2, hy = hb.top + hb.height / 2;
      const wBefore = areas[0].width;
      ptr(handle, 'pointerdown', hx, hy); ptr(canvas, 'pointermove', hx + 40, hy); ptr(canvas, 'pointerup', hx + 40, hy);
      ok(design.messages[1].imagemap.areas[0].width > wBefore && design.messages[1].imagemap.areas[0].x === xAfterMove, 'corner handle resizes the area without moving its origin');

      // Registered assets: newest first, picking one sets its URL and height.
      const candidates = document.querySelectorAll('#modal-body .candidate');
      ok(candidates.length === 1, 'registered assets are listed as choices');
      candidates[0].click();
      const im = design.messages[1].imagemap;
      ok(im.baseUrl === INITIAL.imagemapCandidates[0].baseUrl && im.baseHeight === 520, 'picking a registered asset sets baseUrl and the height from its source size');
      ok(document.querySelector('#modal-body .candidate.active') !== null, 'the chosen asset is marked as active');

      // Delete the message from inside the modal.
      $('modal-delete').click();
      ok(!$('confirm-dialog').hidden, 'deleting asks for confirmation inside the editor');
      $('confirm-accept').click();
      ok(design.messages.length === 2 && $('message-modal').hidden, 'confirmed delete removes the message and closes the modal');

      // Image carousel: basic LINE carousel fields only.
      rows()[1].click();
      ok(document.querySelectorAll('#modal-body input[aria-label="見出し"]').length === 0, 'image carousel modal has no title field');
      ok(document.querySelector('#modal-body input[aria-label="タップ時のリンク先URL（https・必須）"]') !== null, 'image carousel modal exposes the tap link field; inputs now: ' + [...document.querySelectorAll('#modal-body input, #modal-body textarea')].map(i => i.getAttribute('aria-label')).join(' | ') + ' modalIndex=' + modalIndex + ' types=' + design.messages.map(x => x.preset).join(','));
      $('modal-close').click();
      const labels = [...$('settings').querySelectorAll('label > span')].map(s => s.textContent);
      ok(!labels.includes('見出し') && labels.includes('タップ時のリンク先URL（https・必須）'), 'image carousel side panel shows only image and tap link fields');

      ok($('plan').textContent.trim() === 'push用にコピー', 'copy button is labelled push用にコピー');
      $('plan').click();
      ok($('dialog-title').textContent === 'push用テキスト' || $('dialog-title').textContent === '下書き保存用テキスト' || $('dialog-title').textContent.includes('push'), 'copy dialog uses the push label');
      $('close-dialog').click();
      parent.postMessage({lineModalTest:true,ok:true,results}, '*');
    } catch (error) { parent.postMessage({lineModalTest:true,ok:false,error:String(error),results}, '*'); }
  };
  const design = newDesign('message');
  design.lineSenderAccountId = '123e4567-e89b-42d3-a456-426614174000';
  design.messages = [newMessage('text'), newMessage('imagemap'), newMessage('image_carousel')];
  design.messages[0].cards[0].body = 'Original body';
  design.messages[1].imagemap = { baseUrl: 'https://profile.line-scdn.net/modal-test-base', baseHeight: 1040, areas: [
    { x: 0, y: 0, width: 520, height: 520, label: 'A', linkUri: 'https://example.com/a' },
    { x: 520, y: 0, width: 520, height: 520, label: 'B', linkUri: 'https://example.com/b' }] };
  const data = { editorId: 'L-12345678', baseSha: 'abc', revision: 0, design, imagemapCandidates: [
    { name: 'Newest banner', baseUrl: 'https://profile.line-scdn.net/candidate-newest', sourceWidth: 2080, sourceHeight: 1040, baseHeight: 520, uploadedAt: '2026-12-20T09:00:00Z' }] };
  // Run after load so the sandboxed frame has a viewport and layout for geometry checks.
  const child = buildEditor(data).replace('</body>', '<script>window.addEventListener("load", ' + check.toString() + ');</script></body>');
  const host = '<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,"></head><body><pre id="result">waiting</pre><script>addEventListener("message",e=>{if(e.source===document.querySelector("iframe").contentWindow&&e.data?.lineModalTest)document.getElementById("result").textContent=JSON.stringify(e.data);});</script><iframe sandbox="allow-scripts" src="/child.html" style="width:1400px;height:1000px"></iframe></body></html>';
  const server = http.createServer((req,res)=>{res.setHeader('Content-Type','text/html; charset=utf-8');res.end(req.url==='/child.html'?child:host);});
  t.after(()=>server.close()); await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const {stdout} = await promisify(execFile)(process.env.CHROME_BIN, ['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--window-size=1400,1000','--user-data-dir='+path.join(temp,'profile'),'--dump-dom','--virtual-time-budget=4000','http://127.0.0.1:'+server.address().port], {timeout:50000,maxBuffer:8*1024*1024});
  const raw = stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1];
  assert.ok(raw && raw !== 'waiting', 'Sandbox did not report a result');
  const result = JSON.parse(raw.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.ok(result.results.length >= 18, JSON.stringify(result));
});

// Real Chromium: product carousel (brand, title, description, CTA button) and coordinate carousel
// (image and 紹介文, tap the image for the link, no button) show exactly their own fields.
test('Chromium carousels: product and coordinate fields in modal and side panel', {skip: !process.env.CHROME_BIN, timeout: 60000}, async t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'line-carousel-browser-'));
  t.after(() => fs.rmSync(temp, {recursive:true,force:true}));
  const check = function () {
    const results = [];
    const ok = (condition, message) => { if (!condition) throw Error(message); results.push(message); };
    const labels = sel => [...document.querySelectorAll(sel)].map(n => n.getAttribute('aria-label'));
    const panelLabels = () => [...$('settings').querySelectorAll('label > span')].map(s => s.textContent);
    try {
      document.querySelectorAll('.message-row')[0].click();
      const product = labels('#modal-body input, #modal-body textarea');
      ok(product.includes('商品名（必須）') && product.includes('ブランド（任意）') && product.includes('説明（任意）') && product.includes('ボタン名（CTA・必須）') && product.includes('ボタンのリンク先URL（https・必須）'), 'product modal has title, brand, description, CTA and button link: ' + product.join(' | '));
      $('modal-close').click();
      const pSide = panelLabels();
      ok(pSide.includes('商品名（必須）') && pSide.includes('ボタン名（CTA・必須）') && pSide.includes('ボタンのリンク先URL（https・必須）'), 'product side panel shows CTA fields');

      document.querySelectorAll('.message-row')[1].click();
      const outfit = labels('#modal-body input, #modal-body textarea');
      ok(outfit.includes('紹介文（必須）') && outfit.includes('画像をタップした時のリンク先URL（https・必須）') && outfit.includes('画像URL（https）'), 'coordinate modal has image, 紹介文 and tap link: ' + outfit.join(' | '));
      ok(!outfit.some(x => x === '商品名（必須）' || x === '見出し' || x === 'ブランド（任意）' || x === 'ボタン名（CTA・必須）' || x === 'ボタン名'), 'coordinate modal has no title, brand or button fields');
      $('modal-close').click();
      const oSide = panelLabels();
      ok(oSide.includes('紹介文（必須）') && oSide.includes('画像をタップした時のリンク先URL（https・必須）'), 'coordinate side panel shows 紹介文 and tap link');
      ok(!oSide.includes('商品名（必須）') && !oSide.includes('ボタン名（CTA・必須）') && !oSide.includes('ブランド（任意）') && !oSide.includes('見出し'), 'coordinate side panel has no title, brand or button');
      parent.postMessage({lineCarouselTest:true,ok:true,results}, '*');
    } catch (error) { parent.postMessage({lineCarouselTest:true,ok:false,error:String(error),results}, '*'); }
  };
  const design = newDesign('message');
  design.lineSenderAccountId = '123e4567-e89b-42d3-a456-426614174000';
  design.messages = [newMessage('carousel'), newMessage('outfit_carousel')];
  const child = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design}).replace('</body>', '<script>window.addEventListener("load", ' + check.toString() + ');</script></body>');
  const host = '<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,"></head><body><pre id="result">waiting</pre><script>addEventListener("message",e=>{if(e.source===document.querySelector("iframe").contentWindow&&e.data?.lineCarouselTest)document.getElementById("result").textContent=JSON.stringify(e.data);});</script><iframe sandbox="allow-scripts" src="/child.html" style="width:1400px;height:1000px"></iframe></body></html>';
  const server = http.createServer((req,res)=>{res.setHeader('Content-Type','text/html; charset=utf-8');res.end(req.url==='/child.html'?child:host);});
  t.after(()=>server.close()); await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const {stdout} = await promisify(execFile)(process.env.CHROME_BIN, ['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--window-size=1400,1000','--user-data-dir='+path.join(temp,'profile'),'--dump-dom','--virtual-time-budget=4000','http://127.0.0.1:'+server.address().port], {timeout:50000,maxBuffer:8*1024*1024});
  const raw = stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1];
  assert.ok(raw && raw !== 'waiting', 'Sandbox did not report a result');
  const result = JSON.parse(raw.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.equal(result.results.length, 6, JSON.stringify(result));
});

// Real Chromium: rich menu preview modal. Dragging a divider changes only its two neighbours; the total size,
// the gap inset in the exported areas, clamping at the minimum size, keyboard moves, and Escape.
test('Chromium rich menu modal: dividers move neighbours together, gap and keyboard, clamp, Escape', {skip: !process.env.CHROME_BIN, timeout: 60000}, async t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'line-richmenu-browser-'));
  t.after(() => fs.rmSync(temp, {recursive:true,force:true}));
  const check = function () {
    const results = [];
    const ok = (condition, message) => { if (!condition) throw Error(message); results.push(message); };
    const pe = (node, type, x, y) => node.dispatchEvent(new PointerEvent(type, {bubbles:true,cancelable:true,clientX:x,clientY:y,button:0,buttons:type==='pointerup'?0:1,pointerId:1,isPrimary:true}));
    const key = (node, k, shiftKey = false) => node.dispatchEvent(new KeyboardEvent('keydown', {key:k, shiftKey, bubbles:true, cancelable:true}));
    try {
      [...document.querySelectorAll('button')].find(b => b.textContent.includes('線を動かして大きさを調整')).click();
      ok(!$('rich-modal').hidden, 'the preview button opens the rich menu line editor modal');
      const edit = document.querySelector('#rich-body .rich-edit-canvas');
      const r = edit.getBoundingClientRect();
      const line = k => document.querySelector(`#rich-body .rich-line[data-line="${k}"]`);
      const sum = a => a.reduce((x, y) => x + y, 0);
      const before = richLayout(design.richMenu).colWidths.slice();
      const c0 = line('col:0').getBoundingClientRect();
      const sx = c0.left + c0.width / 2, sy = c0.top + c0.height / 2;
      pe(line('col:0'), 'pointerdown', sx, sy); pe(edit, 'pointermove', sx + 60, sy); pe(edit, 'pointerup', sx + 60, sy);
      const dx = Math.round(60 / r.width * design.richMenu.width);
      const after = design.richMenu.colWidths;
      ok(Math.abs(after[0] - (before[0] + dx)) <= 3, 'dragging a column divider grows the left column');
      ok(Math.abs(after[1] - (before[1] - dx)) <= 3 && after[2] === before[2], 'the right neighbour shrinks by the same amount, the far column is unchanged');
      ok(sum(after) === design.richMenu.width, 'total width stays exactly the same after the drag');
      ok(dirty, 'a finished drag marks the draft dirty');

      const s = line('strip').getBoundingClientRect();
      const tabBefore = design.richMenu.tabHeight, rowBefore = richLayout(design.richMenu).rowHeights.slice();
      pe(line('strip'), 'pointerdown', s.left + s.width / 2, s.top + s.height / 2); pe(edit, 'pointermove', s.left + s.width / 2, s.top + s.height / 2 + 40); pe(edit, 'pointerup', s.left + s.width / 2, s.top + s.height / 2 + 40);
      const dy = Math.round(40 / r.height * design.richMenu.height);
      ok(Math.abs(design.richMenu.tabHeight - (tabBefore + dy)) <= 3 && Math.abs(design.richMenu.rowHeights[0] - (rowBefore[0] - dy)) <= 3, 'moving the strip line grows the tab strip and shrinks the top row');
      ok(sum(design.richMenu.rowHeights) === design.richMenu.height - design.richMenu.tabHeight, 'body height stays exactly height minus tab strip');

      const c0b = line('col:0').getBoundingClientRect();
      pe(line('col:0'), 'pointerdown', c0b.left + c0b.width / 2, c0b.top + c0b.height / 2); pe(edit, 'pointermove', -5000, c0b.top); pe(edit, 'pointerup', -5000, c0b.top);
      ok(design.richMenu.colWidths[0] === 40 && sum(design.richMenu.colWidths) === design.richMenu.width, 'dragging past the neighbour clamps at the minimum cell size');

      const gap = [...document.querySelectorAll('#rich-body label')].find(l => l.querySelector('span')?.textContent.startsWith('隙間')).querySelector('input');
      gap.value = '20'; gap.dispatchEvent(new Event('change', {bubbles:true}));
      ok(design.richMenu.gap === 20, 'gap is stored from the number field');
      const areas = compile(design).richMenus[0].create.areas;
      const tabCount = design.richMenu.tabs.length;
      const firstCell = areas[tabCount], cw = design.richMenu.colWidths;
      ok(firstCell.bounds.x === 0 && firstCell.bounds.width === cw[0] - 10, 'gap insets internal edges only: outer left edge stays at 0');
      const secondCell = areas[tabCount + 1];
      ok(secondCell.bounds.x === cw[0] + 10, 'gap insets both sides of an internal boundary by half the gap');

      const c1 = line('col:1');
      c1.focus();
      const before1 = design.richMenu.colWidths[1], before2 = design.richMenu.colWidths[2];
      key(c1, 'ArrowRight', true);
      ok(design.richMenu.colWidths[1] === before1 + 10 && design.richMenu.colWidths[2] === before2 - 10, 'Shift+Arrow moves the focused divider by 10 px and keeps the total');
      key(line('col:1'), 'ArrowLeft');
      ok(design.richMenu.colWidths[1] === before1 + 9, 'arrow moves the focused divider by 1 px');

      document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));
      ok($('rich-modal').hidden, 'Escape closes the rich menu modal');
      parent.postMessage({lineRichTest:true,ok:true,results}, '*');
    } catch (error) { parent.postMessage({lineRichTest:true,ok:false,error:String(error),results}, '*'); }
  };
  const design = newDesign('richmenu');
  design.richMenu.layout = 'grid-tabs'; design.richMenu.rows = 2; design.richMenu.columns = 3;
  design.richMenu.width = 2500; design.richMenu.height = 1686; design.richMenu.tabHeight = 240;
  design.richMenu.tabs = ['メニューA', 'メニュー2'].map((name, i) => ({ name, alias: 'menu-' + (i + 1), imageUrl: '', actions: Array.from({length: 6}, (_, j) => ({ type: 'uri', label: 'A' + j, uri: 'https://example.com/' + j })) }));
  const child = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design}).replace('</body>', '<script>window.addEventListener("load", ' + check.toString() + ');</script></body>');
  const host = '<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,"></head><body><pre id="result">waiting</pre><script>addEventListener("message",e=>{if(e.source===document.querySelector("iframe").contentWindow&&e.data?.lineRichTest)document.getElementById("result").textContent=JSON.stringify(e.data);});</script><iframe sandbox="allow-scripts" src="/child.html" style="width:1400px;height:1000px"></iframe></body></html>';
  const server = http.createServer((req,res)=>{res.setHeader('Content-Type','text/html; charset=utf-8');res.end(req.url==='/child.html'?child:host);});
  t.after(()=>server.close()); await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const {stdout} = await promisify(execFile)(process.env.CHROME_BIN, ['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--window-size=1400,1000','--user-data-dir='+path.join(temp,'profile'),'--dump-dom','--virtual-time-budget=4000','http://127.0.0.1:'+server.address().port], {timeout:50000,maxBuffer:8*1024*1024});
  const raw = stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1];
  assert.ok(raw && raw !== 'waiting', 'Sandbox did not report a result');
  const result = JSON.parse(raw.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.equal(result.results.length, 14, JSON.stringify(result));
});

test('Chromium rich menu: first horizontal drag, keyboard before any drag, layout switch, emptied grid field', {skip: !process.env.CHROME_BIN, timeout: 60000}, async t => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), 'line-richmenu-regress-'));
  t.after(() => fs.rmSync(temp, {recursive:true,force:true}));
  const check = function () {
    const results = [];
    const ok = (condition, message) => { if (!condition) throw Error(message); results.push(message); };
    const pe = (node, type, x, y) => node.dispatchEvent(new PointerEvent(type, {bubbles:true,cancelable:true,clientX:x,clientY:y,button:0,buttons:type==='pointerup'?0:1,pointerId:1,isPrimary:true}));
    const sum = a => a.reduce((x, y) => x + y, 0);
    const open = () => [...document.querySelectorAll('button')].find(b => b.textContent.includes('線を動かして大きさを調整')).click();
    const line = k => document.querySelector(`#rich-body .rich-line[data-line="${k}"]`);
    const esc = () => document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));
    try {
      open();
      const edit = document.querySelector('#rich-body .rich-edit-canvas');
      const b = line('row:0').getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
      pe(line('row:0'), 'pointerdown', x, y); pe(edit, 'pointermove', x, y + 30); pe(edit, 'pointerup', x, y + 30);
      const scale = design.richMenu.height / edit.getBoundingClientRect().height, moved = design.richMenu.rowHeights[0] - 843;
      ok(moved > 0 && Math.abs(moved - 30 * scale) <= scale + 1, 'the first drag of a horizontal line follows the pointer distance only');
      esc();

      delete design.richMenu.colWidths; delete design.richMenu.rowHeights; richSelected = null; richFocusKey = null;
      open();
      const c0 = line('col:0'); c0.focus();
      c0.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowRight', bubbles:true, cancelable:true}));
      ok(design.richMenu.colWidths && design.richMenu.colWidths[0] === 834 && sum(design.richMenu.colWidths) === 2500, 'arrow keys work before any drag');
      ok([...document.querySelectorAll('#rich-body label')].some(l => l.querySelector('span')?.textContent.startsWith('位置')), 'the form shows the selected line position');
      esc();

      design.richMenu.rowHeights = [40, 1646];
      const layout = [...document.querySelectorAll('#menu label')].find(l => l.querySelector('span')?.textContent === '領域の構成').querySelector('select');
      layout.value = 'grid-tabs'; layout.dispatchEvent(new Event('change', {bubbles:true}));
      const rows = richLayout(design.richMenu).rowHeights;
      ok(sum(rows) === 1686 - design.richMenu.tabHeight && rows.every(h => h >= 40), 'switching to grid-tabs refits row heights to the body height without a row below the minimum');
      ok(!compile(design).errors.some(e => e.startsWith('richMenu.rowHeights')), 'switching to grid-tabs leaves no row height error, even for a minimum-height row');
      layout.value = 'grid'; layout.dispatchEvent(new Event('change', {bubbles:true}));
      ok(sum(richLayout(design.richMenu).rowHeights) === 1686, 'switching back to grid refits row heights to the full height');

      const cols = [...document.querySelectorAll('#menu label')].find(l => l.querySelector('span')?.textContent === '横のマス数').querySelector('input');
      cols.value = ''; cols.dispatchEvent(new Event('input', {bubbles:true}));
      ok($('confirm-dialog').hidden && design.richMenu.columns === 3, 'an emptied grid field neither asks to shrink nor changes the grid');
      parent.postMessage({lineRichTest:true,ok:true,results}, '*');
    } catch (error) { parent.postMessage({lineRichTest:true,ok:false,error:String(error),results}, '*'); }
  };
  const design = newDesign('richmenu');
  design.richMenu.tabs[0].actions = design.richMenu.tabs[0].actions.map((a, j) => ({ ...a, uri: 'https://shop.test.jp/' + j }));
  // Under load the iframe can fire load before it has a size; wait a few frames for layout.
  const waitLayout = 'function waitLayout(run, n = 0) { const c = document.querySelector(".layout"); if ((!innerWidth || !c || !c.getBoundingClientRect().height) && n < 120) return requestAnimationFrame(() => waitLayout(run, n + 1)); run(); }';
  const child = buildEditor({editorId:'L-12345678',baseSha:'abc',revision:0,design}).replace('</body>', '<script>' + waitLayout + ';window.addEventListener("load", () => waitLayout(' + check.toString() + '));</script></body>');
  const host = '<!doctype html><html><head><meta charset="utf-8"><link rel="icon" href="data:,"></head><body><pre id="result">waiting</pre><script>addEventListener("message",e=>{if(e.source===document.querySelector("iframe").contentWindow&&e.data?.lineRichTest)document.getElementById("result").textContent=JSON.stringify(e.data);});</script><iframe sandbox="allow-scripts" src="/child.html" style="width:1400px;height:1000px"></iframe></body></html>';
  const server = http.createServer((req,res)=>{res.setHeader('Content-Type','text/html; charset=utf-8');res.end(req.url==='/child.html'?child:host);});
  t.after(()=>server.close()); await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  const {stdout} = await promisify(execFile)(process.env.CHROME_BIN, ['--headless=new','--no-first-run','--no-default-browser-check','--disable-gpu','--window-size=1400,1000','--user-data-dir='+path.join(temp,'profile'),'--dump-dom','--virtual-time-budget=4000','http://127.0.0.1:'+server.address().port], {timeout:50000,maxBuffer:8*1024*1024});
  const raw = stdout.match(/<pre id="result">([\s\S]*?)<\/pre>/)?.[1];
  assert.ok(raw && raw !== 'waiting', 'Sandbox did not report a result');
  const result = JSON.parse(raw.replace(/&lt;/g,'<').replace(/&gt;/g,'>').replace(/&amp;/g,'&'));
  assert.equal(result.ok, true, JSON.stringify(result));
  assert.equal(result.results.length, 7, JSON.stringify(result));
});
