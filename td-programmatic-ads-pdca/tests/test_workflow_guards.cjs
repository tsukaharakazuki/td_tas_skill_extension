// Local JS smoke tests only. Node's VM is NOT TD's Digdag expression runtime.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const text = fs.readFileSync(path.join(__dirname, '../assets/project-template/main.dig'), 'utf8');
const guards = {};
for (const match of text.matchAll(/^\+(require_[a-z_]+):\n  if>: \$\{(.+)\}$/gm)) guards[match[1]] = match[2];
assert.equal(Object.keys(guards).length, 4);
const approved = {
  allow_td_writes: true, as_of_epoch: 1800000000,
  feature_database: 'features', feature_table: 'products',
  output_database: 'outputs', candidate_table: 'candidate',
  policy_version: 'example-v1', sales_weight: 0.6, freshness_weight: 0.4,
  priority_threshold: 0.65, max_priority_share: 0.2,
};
let count = 0;
function check(name, patch, expected) {
  assert.equal(vm.runInNewContext(guards[name], { ...approved, ...patch }, { timeout: 1000 }), expected);
  count++;
}
for (const name of Object.keys(guards)) check(name, {}, false);
for (const value of [false, 'false', 'true', 1]) check('require_approval', { allow_td_writes: value }, true);
for (const value of [0, -1, Infinity, NaN, '1800000000', 1.5, 9007199254740992]) check('require_configuration', { as_of_epoch: value }, true);
check('require_configuration', { feature_database: 'YOUR_FEATURE_DATABASE' }, true);
for (const value of ['bad;DROP TABLE x', "bad'", '../db']) check('require_safe_identifiers', { feature_database: value }, true);
check('require_safe_identifiers', { policy_version: "v1' OR '1'='1" }, true);
for (const patch of [
  { sales_weight: NaN }, { sales_weight: Infinity }, { sales_weight: '0.6' },
  { sales_weight: -1 }, { sales_weight: 0, freshness_weight: 0 },
  { sales_weight: 1e308, freshness_weight: 1e308 },
  { priority_threshold: -0.1 }, { priority_threshold: 1.1 }, { priority_threshold: true },
  { max_priority_share: 1.1 }, { max_priority_share: NaN }, { max_priority_share: 1e-20 },
]) check('require_valid_policy', patch, true);
for (const value of [0, 1, 0.57]) check('require_valid_policy', { max_priority_share: value }, false);
console.log(`Workflow guard smoke checks passed: ${count}. TD runtime untested.`);
