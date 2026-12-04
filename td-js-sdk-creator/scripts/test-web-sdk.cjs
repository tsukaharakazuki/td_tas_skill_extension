'use strict';
// Offline checks of consent start-up, regional PAPI config and non-PII event extraction.
// Run: node scripts/test-web-sdk.cjs
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '..');
const doc = fs.readFileSync(path.join(root, 'web-sdk/SKILL.md'), 'utf8');
const migration = fs.readFileSync(path.join(root, 'web-sdk/migration-from-js-sdk.md'), 'utf8');
const blocks = [...doc.matchAll(/```javascript\n([\s\S]*?)```/g)].map(m => m[1]);
function one(marker) {
  const selected = blocks.filter(s => s.includes(marker));
  assert.equal(selected.length, 1, marker);
  return selected[0];
}
const init = one('var td = new Treasure');
const pv = one('var firePageviewOnce');
const execution = one('function startWebTrackingAfterConsent');
const convert = one('function toWebRtEvent');
// Mirrors Web SDK 1.0.1: the official stub has no getUUID and no working ready();
// getUUID appears only after the bundle replaces the stub.
function setup(opts = {}) {
  const calls = [];
  const timers = [];
  let config, ssc, sdk;
  const ctx = {
    Treasure: function (cfg) {
      config = cfg; sdk = this;
      this.setSignedMode = () => calls.push('signed');
      this.set = (...args) => calls.push({ set: args });
      this.collectTags = () => calls.push('collect');
      if (!opts.delayLoad && !opts.neverLoad) this.getUUID = () => 'test-client-id';
      this.fetchServerCookie = (ok, fail) => {
        calls.push('ssc');
        if (opts.delaySSC) ssc = ok;
        else if (opts.sscFail) fail('down');
        else ok(opts.sscValue === undefined ? 'test-ssc-id' : opts.sscValue);
      };
      this.trackEvent = (table, payload) => calls.push({ table, payload });
    },
    setTimeout: fn => { timers.push(fn); },
    safeRun: fn => fn(),
    startClickTracking: () => calls.push('clicks'),
    execIdSync: () => calls.push('idSync'),
    callProfileApi: () => calls.push('papi')
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  const testInit = init
    .replace("'YOUR_REGION_CDP_HOST'", "'cdp-tokyo.in.treasuredata.com'")
    .replace('var SSC_ENABLED = true;', 'var SSC_ENABLED = ' + !opts.noSSC + ';');
  vm.runInContext(testInit + '\nvar tdSscId = null;\n' + pv + '\n' + execution + '\n' + convert, ctx);
  const tick = (n = 1) => { for (let i = 0; i < n; i++) { const due = timers.splice(0); due.forEach(fn => fn()); } };
  return {
    ctx, calls, config, tick,
    start(value) { ctx.startWebTrackingAfterConsent(value); },
    load() { sdk.getUUID = () => 'test-client-id'; tick(); },
    laterSSC() { assert(ssc); ssc('late-ssc-id'); }
  };
}
let count = 0;
function check(name, fn) { fn(); console.log('PASS ' + name); count++; }
const events = r => r.calls.filter(x => typeof x === 'object' && x.table);
const sets = r => r.calls.filter(x => typeof x === 'object' && x.set).map(x => JSON.stringify(x.set));
check('Init is anonymous; does not start automatically; Tokyo PAPI config is retained', () => {
  const r = setup();
  assert.equal(r.config.startInSignedMode, false);
  assert.equal(r.config.cdpHost, 'cdp-tokyo.in.treasuredata.com');
  assert.equal(r.calls.length, 0);
  assert(migration.includes("cdpHost: 'cdp-tokyo.in.treasuredata.com'"));
  assert(!migration.includes('`cdpHost` / `sscServer` / `pvTable` を外す'));
});
check('Denied/unresolved consent does not sign, collect, fetch SSC, or send PV', () => {
  const r = setup();
  for (const v of [false, undefined, null, 'true']) r.start(v);
  r.ctx.firePageviewOnce();
  assert.deepEqual(r.calls, []);
});
check('Affirmative consent signs before SSC, sends one PV then starts independent integrations', () => {
  const r = setup(); r.start(true);
  assert(r.calls.indexOf('signed') < r.calls.indexOf('ssc'));
  assert(r.calls.indexOf('collect') < r.calls.indexOf('ssc'));
  assert.equal(events(r).length, 1);
  assert.equal(events(r)[0].table, 'events');
  assert.equal(events(r)[0].payload.event_name, 'page_view');
  assert.equal(r.calls.filter(x => x === 'papi').length, 1);
  assert.equal(r.ctx.tdSscId, 'test-ssc-id');
});
check('SSC disabled still requires consent, then sends one PV without SSC call', () => {
  const r = setup({ noSSC: true });
  assert.equal(r.calls.length, 0);
  r.start(true);
  assert(!r.calls.includes('ssc'));
  assert.equal(events(r).length, 1);
});
check('SSC failure after consent still sends exactly one PV', () => {
  const r = setup({ sscFail: true }); r.start(true);
  assert.equal(events(r).length, 1); assert.equal(r.ctx.tdSscId, null);
});
check('Repeated consent events do not bind or send twice', () => {
  const r = setup(); r.start(true); r.start(true); r.ctx.firePageviewOnce();
  assert.equal(events(r).length, 1);
  assert.equal(r.calls.filter(x => x === 'collect').length, 1);
  assert.equal(r.calls.filter(x => x === 'papi').length, 1);
});
check('Withdrawal while the SDK is loading stops SSC and PV', () => {
  const r = setup({ delayLoad: true }); r.start(true);
  r.tick(3); assert(!r.calls.includes('ssc'));
  r.ctx.tdWebTrackingConsent = false;
  r.load(); assert(!r.calls.includes('ssc')); assert.equal(events(r).length, 0);
  // signing and ad-cookie collection are not queued before load (stub replays by method type, not call order)
  assert(!r.calls.includes('signed')); assert(!r.calls.includes('collect'));
});
check('Waits for the real SDK (getUUID) instead of ready(), then sends one PV', () => {
  const r = setup({ delayLoad: true }); r.start(true);
  r.tick(5); assert.equal(events(r).length, 0);
  r.load(); assert.equal(events(r).length, 1); assert(r.calls.includes('ssc'));
});
check('If the SDK never loads, waiting stops without PV or errors', () => {
  const r = setup({ neverLoad: true }); r.start(true);
  r.tick(1000); assert.equal(events(r).length, 0); assert(!r.calls.includes('ssc'));
});
check('Global ID sentinel and SSC ID are set on $global (not automatic in 1.0.1)', () => {
  const r = setup(); r.start(true);
  assert(sets(r).includes(JSON.stringify(['$global', 'td_global_id', 'td_global_id'])));
  assert(sets(r).includes(JSON.stringify(['$global', { td_ssc_id: 'test-ssc-id' }])));
  assert(r.calls.findIndex(x => x.set && x.set[1] && x.set[1].td_ssc_id) < r.calls.findIndex(x => x.table));
});
check('Empty SSC response does not set td_ssc_id but still sends one PV', () => {
  const r = setup({ sscValue: '' }); r.start(true);
  assert(!sets(r).some(x => x.includes('td_ssc_id'))); assert.equal(events(r).length, 1);
});
check('Docs do not use td.ready() on the Web SDK path and keep sscServer', () => {
  blocks.forEach(b => assert(!/\btd\.ready\s*\(/.test(b)));
  assert(init.includes('sscServer'));
  const webInit = migration.split('// web 版（`web-sdk/SKILL.md` §3）')[1].split('```')[0];
  assert(webInit.includes('sscServer'));
});
check('Two-instance example keeps cdpHost and reuses the P13N client ID for records', () => {
  const block = [...migration.matchAll(/```javascript\n([\s\S]*?)```/g)].map(m => m[1])
    .filter(b => b.includes('function createRecordsInstance'));
  assert.equal(block.length, 1);
  const made = [];
  const ctx = {
    Object, TD_COLLECT_VENDORS: ['meta'],
    Treasure: function (cfg) {
      made.push(cfg);
      this.getUUID = () => 'p13n-client-id';
      this.setSignedMode = () => {}; this.set = () => {}; this.collectTags = () => {};
    }
  };
  vm.createContext(ctx);
  vm.runInContext(block[0], ctx);
  assert.equal(made.length, 1); // records instance is not created up front
  assert(made[0].personalization && made[0].cdpHost);
  ctx.createRecordsInstance(); ctx.createRecordsInstance();
  assert.equal(made.length, 2);
  assert.equal(made[1].clientId, 'p13n-client-id');
  assert.equal(made[1].personalization, undefined);
  assert.equal(made[1].cdpHost, made[0].cdpHost);
  // the start-up function is told where to call it: right after signing, and SSC ID goes to both instances
  const wiring = [...migration.matchAll(/```javascript\n([\s\S]*?)```/g)].map(m => m[1])
    .filter(b => b.includes('createRecordsInstance(); //'));
  assert.equal(wiring.length, 1);
  assert(wiring[0].indexOf('td.setSignedMode()') < wiring[0].indexOf('createRecordsInstance();'));
  assert(execution.includes('td.setSignedMode(); // SSC取得より前'));
  assert(wiring[0].includes("tdRecords.set('$global', { td_ssc_id: tdSscId })"));
});
check('Withdrawal while SSC is pending stops callback PV and integrations', () => {
  const r = setup({ delaySSC: true }); r.start(true);
  r.ctx.tdWebTrackingConsent = false;
  r.laterSSC(); assert.equal(events(r).length, 0); assert(!r.calls.includes('papi'));
  assert.equal(r.ctx.tdSscId, null);
});
check('Unselected or missing GA4 event is not forwarded', () => {
  const r = setup();
  for (const x of [null, {}, { event: 'unexpected' }]) assert.equal(r.ctx.toWebRtEvent(x), null);
});
check('Top-level event fields exclude email, hashed PII, user_properties and arbitrary data', () => {
  const r = setup();
  const output = r.ctx.toWebRtEvent({ event: 'login', method: 'email', email: 'test@example.com',
    hashedmailaddress: 'not-forwarded', user_properties: { user_id: 'not-forwarded' }, gtm: { id: 1 } });
  assert.deepEqual(JSON.parse(JSON.stringify(output)), { event_name: 'login', method: 'email' });
});
check('Nested item fields are explicitly filtered; invalid numeric values are dropped', () => {
  const r = setup();
  const output = r.ctx.toWebRtEvent({ event: 'purchase', revenue: Infinity, price: 10, items: [
    { item_id: 'SKU-1', price: 10, email: 'test@example.com', hidden: 'not-forwarded' }
  ] });
  assert.equal(output.price, 10); assert.equal(output.revenue, undefined);
  assert.deepEqual(JSON.parse(output.items), [{ item_id: 'SKU-1', price: 10 }]);
});
console.log('\n' + count + ' checks passed (offline mocks; no external sends).');
