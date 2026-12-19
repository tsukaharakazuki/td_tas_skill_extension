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
import { newDesign } from '../scripts/model.mjs';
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
