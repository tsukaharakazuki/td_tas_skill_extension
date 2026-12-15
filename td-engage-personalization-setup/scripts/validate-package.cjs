'use strict';
// Offline package checks only. No TD, browser, network, or package installation.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const NAME = 'td-engage-personalization-setup';
const REQUIRED = [
  'SKILL.md', 'README.md', 'NOTICE.md', 'VALIDATION.md', 'marketplace-entry.json',
  ...['glossary','interview','architecture-patterns','master-and-identity','engage-setup',
    'personalization-setup','tag-handoff','safety-and-acceptance','sources','contact-attributes'].map(x => `references/${x}.md`),
  ...['design-record','brand-matrix','setup-checklist','tag-handoff'].map(x => `templates/${x}.md`),
  'tests/scenarios.json','scripts/validate-package.cjs','scripts/validate-package.test.cjs'
];
const SCENARIOS = ['novice-start','brand-email','shared-master','workspace-sharing','id-collision',
  'consent-conflict','multi-reactor','rt-routing-scope','mobile-inapp','triggered-payload',
  'schema-not-ready','launch-boundary','secret-handoff','no-tools','persistence','resume',
  'minimal-mastertable','attribute-join','contact-registration'];
function loadFiles(root) {
  const files = new Map();
  function walk(dir, prefix='') {
    for (const item of fs.readdirSync(dir, {withFileTypes:true})) {
      const relative = prefix + item.name;
      assert(!item.isSymbolicLink(), `Symlink not allowed: ${relative}`);
      if (item.isDirectory()) walk(path.join(dir,item.name), relative+'/');
      else files.set(relative,fs.readFileSync(path.join(dir,item.name),'utf8'));
    }
  }
  walk(root); return files;
}
function validateFiles(files, options={}) {
  const errors=[]; let checks=0;
  function check(ok, message) { checks++; if(!ok) errors.push(message); }
  for(const name of REQUIRED) check(files.has(name),`Missing required file: ${name}`);
  const skill=files.get('SKILL.md')||'';
  const front=skill.match(/^---\n([\s\S]*?)\n---\n/);
  check(Boolean(front),'Missing YAML frontmatter');
  check(new RegExp(`^name: ${NAME}$`,'m').test(front?.[1]||''),'Incorrect skill name');
  const description=(front?.[1]||'').match(/^description: (.+)$/m)?.[1]||'';
  check(description.startsWith('Use when'),'Description must begin with Use when');
  check(!/^[>|'"\s]/.test(description)&&!description.includes(': '),'Description must be a single unquoted scalar');
  check(skill.split('\n').length<=200,'SKILL.md exceeds the 200-line target');
  for (const [name,text] of files) {
    check(!/(^|\/)(?:\.env(?:\..*)?|node_modules|\.git|\.DS_Store)(?:\/|$)/.test(name),`Excluded artifact: ${name}`);
    if(!/\.(?:md|json)$/.test(name)) continue;
    check(!/(?:\/Users\/|\/home\/|[A-Z]:\\Users\\)/.test(text),`User-specific absolute path: ${name}`);
    check(!/(?:gh[pousr]_[A-Za-z0-9]{20,}|\b\d{4,}\/[A-Za-z0-9]{24,})/.test(text),`Credential-looking value: ${name}`);
    if(name.endsWith('.md')) {
      check(!/\bMaster\b(?! Table)|MasterTableTable/.test(text),`Abbreviated MasterTable terminology: ${name}`);
      for(const match of text.matchAll(/\[[^\]\n]*\]\(([^\s)]+)(?:\s+"[^"]*")?\)/g)) {
        const target=match[1];
        if(/^(?:https?:|mailto:|#)/.test(target)) continue;
        const clean=decodeURIComponent(target.split('#')[0]);
        const resolved=path.posix.normalize(path.posix.join(path.posix.dirname(name),clean));
        check(!resolved.startsWith('../')&&files.has(resolved),`Broken or escaping link in ${name}: ${target}`);
      }
    }
  }
  let entry;
  try { entry=JSON.parse(files.get('marketplace-entry.json')); }
  catch { check(false,'Invalid marketplace-entry.json'); }
  if(entry) {
    check(entry.name===NAME,'Manifest name mismatch');
    check(entry.source==='./'&&entry.strict===false,'Manifest source/strict mismatch');
    check(JSON.stringify(entry.skills)===JSON.stringify([`./${NAME}`,'./td-js-sdk-creator']),'Manifest must install setup plus existing SDK');
    if(options.marketplace) {
      const matches=options.marketplace.plugins?.filter(p=>p.name===NAME)||[];
      check(matches.length===1,'Root marketplace must contain exactly one entry');
      if(matches.length===1) check(JSON.stringify(matches[0])===JSON.stringify(entry),'Root marketplace entry differs from fragment');
    }
    if(options.repositoryPaths) for(const p of entry.skills||[]) check(options.repositoryPaths.has(p),`Missing installed skill path: ${p}`);
  }
  let scenarios=[];
  try { scenarios=JSON.parse(files.get('tests/scenarios.json')); }
  catch { check(false,'Invalid scenarios.json'); }
  check(Array.isArray(scenarios),'Scenarios must be an array');
  if(Array.isArray(scenarios)) {
    check(new Set(scenarios.map(x=>x.id)).size===scenarios.length,'Duplicate scenario ID');
    for(const id of SCENARIOS) check(scenarios.some(x=>x.id===id),`Missing scenario coverage: ${id}`);
    for(const s of scenarios) check(typeof s.input==='string'&&s.input.length>0&&Array.isArray(s.must)&&s.must.length>0&&Array.isArray(s.must_not)&&s.must_not.length>0,`Invalid scenario: ${s.id}`);
  }
  const guards = {
    'SKILL.md':['公式仕様／設計推奨／対象環境で要確認','設計承認と変更承認は別','2〜3','td-js-sdk-creator','仮設計','PS作成前に','メールのみならWebタグ引継ぎは対象外','一意のID＋PSフィルターに使用するカラムのみ','メールアドレス・同意情報・その他の顧客属性はアトリビュートとして設定する'],
    'references/contact-attributes.md':['メールアドレス・電話番号を登録する','Foreign Key','Join Key','文字列','明示承認'],
    'references/master-and-identity.md':['この例のMasterTableにはメール・同意・全社人物ID・その他会員情報を置かない','上表はMasterTableではない','属性のキー整合','属性の多重結合'],
    'references/engage-setup.md':['対象環境で要確認','td_log_member_id','automatic subscription updates','自動実行'],
    'references/personalization-setup.md':['Legacy','全経路','永続化','複数PS／reactor'],
    'references/safety-and-acceptance.md':['明示承認','--dry-run','実機検証済み'],
    'references/tag-handoff.md':['秘密本体','Public','Private','複製しない'],
    'README.md':['設定変更や配信を始めず','対話モデルの全挙動や製品仕様を自動検証するものではありません']
  };
  for(const [name,phrases] of Object.entries(guards)) for(const phrase of phrases) check((files.get(name)||'').includes(phrase),`Missing guard phrase in ${name}: ${phrase}`);
  for(let i=1;i<=24;i++) check((files.get('references/sources.md')||'').includes(`**S${i}**`),`Missing source S${i}`);
  return {ok:errors.length===0,checks,errors,files:files.size,scenarios:scenarios.length};
}
function main() {
  const root=path.resolve(__dirname,'..');
  const repo=path.dirname(root); const market=path.join(repo,'.claude-plugin','marketplace.json');
  const options=fs.existsSync(market)?{
    marketplace:JSON.parse(fs.readFileSync(market,'utf8')),
    repositoryPaths:new Set([`./${NAME}`,'./td-js-sdk-creator'].filter(p=>fs.existsSync(path.join(repo,p,'SKILL.md'))))
  }:{};
  const result=validateFiles(loadFiles(root),options);
  process.stdout.write(JSON.stringify(result,null,2)+'\n');
  if(!result.ok) process.exitCode=1;
}
if(require.main===module) main();
module.exports={loadFiles,validateFiles,REQUIRED,SCENARIOS};
