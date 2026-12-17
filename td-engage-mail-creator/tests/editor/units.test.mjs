import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { readYamlFields, setYamlFields, sha } from '../../scripts/lib/draft.mjs';
import { lintMail } from '../../scripts/lib/checks.mjs';
import { lineDiff, visibleLines } from '../../scripts/lib/diff.mjs';

test('YAML: 記号を含む件名を書いて読み戻せる', () => {
  const y = 'type: template\nname: a\nsubject: 旧\npreheader: null\nworkspace: W\n\nvariables: []\n';
  for (const s of ['【SALE】最大50%OFF: 本日 #1 "限定"', "it's", 'a\\b', '{{ profile.name }} 様']) {
    const out = setYamlFields(y, { subject: s, preheader: '前置き: x' });
    assert.equal(readYamlFields(out).subject, s);
    assert.equal(readYamlFields(out).preheader, '前置き: x');
    assert.match(out, /variables: \[\]/);
  }
  assert.equal(readYamlFields(setYamlFields(y, { preheader: '' })).preheader, null);
  assert.equal(readYamlFields("subject: 'it''s'\n").subject, "it's");
  assert.equal(readYamlFields('subject: abc # c\n').subject, 'abc');
});

test('Liquid: CSSの閉じ括弧とコメントは差し込みとして数えない', () => {
  const html = '<head><style>@media(max-width:600px){.row{display:block}}</style></head><!-- }} {% if ignored %} --><p>配信停止</p>';
  const issues = lintMail({ subject: 's', html, plaintext: 't' });
  assert.ok(!issues.some((c) => c.code.startsWith('liquid')));
  // 2026-12 以降は <head> の <style> を Engage が消さないので、警告しない
  assert.ok(!issues.some((c) => c.code === 'head-style'));
});

test('Liquid: scriptを差し込み検査から除いてもscript禁止は有効', () => {
  const issues = lintMail({ subject: 's', html: '<script>if(a){if(b){x()}}; /* {% if a %} */</script>配信停止', plaintext: 't' });
  assert.ok(!issues.some((c) => c.code.startsWith('liquid')));
  assert.ok(issues.some((c) => c.code === 'script'));
});

test('Liquid: CSSとコメントの外の本物の本文・属性・TXTの壊れた差し込みは検知', () => {
  const css = '<style>@media(x){a{color:red}}</style>';
  for (const html of ['<p>{{ name</p>配信停止', '<a href="{{ url">配信停止</a>', '{% if a %}配信停止']) {
    assert.ok(lintMail({ subject: 's', html: css + html, plaintext: 't' }).some((c) => c.code.startsWith('liquid')));
  }
  assert.ok(lintMail({ subject: 's', html: css + '配信停止', plaintext: '{{ x' }).some((c) => c.code === 'liquid-text'));
});

test('Liquid: 本文をHTMLから除かず、raw内のCSSも誤検知しない', () => {
  const html = '{% if profile.a %}<style>@media(x){a{color:red}}</style>{% endif %}{% raw %}{{{% endraw %}<p>{{ profile.a }}</p>配信停止';
  assert.ok(!lintMail({ subject: 's', html, plaintext: 't' }).some((c) => c.code.startsWith('liquid')));
});

test('Liquid: <style> の中の壊れた差し込みも検知し、正しいものは止めない', () => {
  const liquid = (css, body = '') => lintMail({ subject: 's', html: `<style>${css}</style>${body}<p>配信停止</p>`, plaintext: 't' }).filter((c) => c.code.startsWith('liquid')).map((c) => c.code);
  for (const css of ['a{color:{{ profile.color }}', 'a{color:{{ profile.color }}}', '.a{{% if x %}color:red{% endif %}}', '.a{{{ x }}}', "a{color:{{ x | default: '}' }}}", 'a{width:100%}@media(x){b{width:50%}}', "{% # it's a note %}a{color:red}", '{% assign c = "{{" %}']) {
    assert.deepEqual(liquid(css), [], css);
  }
  for (const css of ['a{color:{{ profile.color }', 'a{color:{{ profile.color;} @media(x){b{color:red}}', '{% if x a{width:100%}']) {
    assert.ok(liquid(css).includes('liquid'), css);
  }
  assert.deepEqual(liquid('{% if x %}a{color:red}'), ['liquid-block']);
  assert.deepEqual(liquid('{% if x %}a{color:red}', '{% endif %}'), []);
});

test('Beefree のスマホ用 CSS: 残っているものは通し、消えたもの・効かないものは知らせる', () => {
  const cases = JSON.parse(readFileSync(new URL('../mobile_css_cases.json', import.meta.url), 'utf8'));
  for (const { name, mobile, head } of cases) {
    const html = `<html><head>${head}</head><body><table class="row-content stack"><tr><td>配信停止</td></tr></table></body></html>`;
    assert.equal(lintMail({ subject: 's', html, plaintext: 't' }).some((c) => c.code === 'beefree-mobile-css'), !mobile, name);
  }
  // 名前の似た別の class は Beefree とみなさない
  assert.ok(!lintMail({ subject: 's', html: '<p class="my-row-content">配信停止</p>', plaintext: 't' }).some((c) => c.code === 'beefree-mobile-css'));
});

test('sha: 空文字と null を同じとみなす', () => {
  assert.equal(sha({ subject: 'a', preheader: null, html: 'h', plaintext: null }), sha({ subject: 'a', preheader: '', html: 'h', plaintext: '' }));
});

test('チェック: 代表的な規則', () => {
  const codes = (m) => lintMail(m).map((c) => c.code);
  const ok = { subject: 's', preheader: 'p', html: '<p>配信停止</p>', plaintext: 't' };
  assert.deepEqual(codes(ok), []);
  assert.ok(codes({ ...ok, subject: '' }).includes('subject-empty'));
  assert.ok(codes({ ...ok, html: '<p>{{ a </p>配信停止' }).includes('liquid'));
  assert.ok(!codes({ ...ok, html: '<head><style>a{}</style></head>配信停止' }).includes('head-style'));
  // Beefree の HTML（row-content）で、スマホ用の @media が無いときだけ止める
  assert.ok(codes({ ...ok, html: '<p class="row-content">配信停止</p>' }).includes('beefree-mobile-css'));
  assert.ok(!codes({ ...ok, html: '<style>@media (max-width:520px){.row-content{width:100%!important}}</style><p class="row-content">配信停止</p>' }).includes('beefree-mobile-css'));
  assert.ok(codes({ ...ok, html: '<img src="a.png">配信停止' }).includes('relative-url'));
  assert.ok(codes({ ...ok, html: '<img src="https://x/a.png">配信停止' }).includes('img-alt'));
  assert.ok(codes({ ...ok, html: '<a href="{{ url }}">配信停止</a>' }).every((c) => c !== 'relative-url'));
  assert.ok(codes({ ...ok, preheader: 'x'.repeat(221) }).includes('preheader-long'));
  assert.ok(codes({ ...ok, html: '<p>x</p>' }).includes('unsubscribe'));
});

test('差分: 表示される文の行差分', () => {
  const b = visibleLines('<table><tr><td>A</td></tr></table><p>B</p><p>C</p>');
  const a = visibleLines('<p>A</p><p>B2</p><p>C</p>');
  assert.deepEqual(lineDiff(b, a), [{ op: '-', t: 'B' }, { op: '+', t: 'B2' }]);
});

test('YAML: 引用符の後のコメント・続き行・下書きの外を指すファイル名', () => {
  assert.equal(readYamlFields("subject: 'Sale' # note\n").subject, 'Sale');
  assert.equal(readYamlFields('subject: "Sale" # note\n').subject, 'Sale');
  assert.throws(() => readYamlFields('subject: first\n  second\n'), /複数行/);
  assert.throws(() => readYamlFields('html_file: ../../x.html\n'), /ファイル名だけ/);
  assert.equal(readYamlFields('variables:\n  - name: a\n').subject, undefined);
});

test('差分: 属性の = の前後に空白があるリンクも拾う・テキスト版の {% の閉じ忘れ', async () => {
  const { summarize } = await import('../../scripts/lib/diff.mjs');
  const d = summarize({ html: '<a href = "https://old.example">x</a>' }, { html: '<a href = "https://new.example">x</a>' });
  assert.deepEqual(d.links, { added: ['https://new.example'], removed: ['https://old.example'] });
  assert.ok(lintMail({ subject: 's', html: '配信停止', plaintext: '{% if a %}本文' }).some((c) => c.code === 'liquid-block-text'));
  assert.ok(lintMail({ subject: 's', html: '配信停止{% if a %}x{% endif %}{% for i in l %}{%- endfor %}', plaintext: 't' }).every((c) => !c.code.startsWith('liquid')));
});

test('Round 2: null のコメント・空行を挟む続き行・Liquid 内の引用符・raw の中の if', async () => {
  assert.equal(readYamlFields('preheader: null # note\n').preheader, null);
  assert.throws(() => readYamlFields('subject: first\n\n  second\n'), /複数行/);
  const { summarize } = await import('../../scripts/lib/diff.mjs');
  const d = summarize({ html: `<a href="{{ x | default: 'https://old' }}">a</a>` }, { html: `<a href="{{ x | default: 'https://new' }}">a</a><img src=https://i/x.png alt="">` });
  assert.equal(d.links.added.length, 1);
  assert.equal(d.images.added[0], 'https://i/x.png');
  const { liquidBlocks } = await import('../../scripts/lib/checks.mjs');
  assert.equal(liquidBlocks('{% raw %}{% if user %}{% endraw %}'), null);
  assert.equal(liquidBlocks('{% if a %}{% for x in y %}{% endif %}{% endfor %}'), 'endif');
  assert.equal(liquidBlocks('{% endif %}{% if a %}'), 'endif');
});

test('Round 3: raw の中の括弧・別属性内の href・null のファイル指定', async () => {
  const codes = (m) => lintMail(m).map((c) => c.code);
  assert.ok(!codes({ subject: 's', html: '{% raw %}{{{% endraw %}配信停止', plaintext: '{% comment %}{%{% endcomment %}t' }).some((c) => c.startsWith('liquid')));
  const { summarize } = await import('../../scripts/lib/diff.mjs');
  const tag = (u) => `<a title=' href="https://title.example"' href="${u}">購入</a>`;
  assert.deepEqual(summarize({ html: tag('https://old.example') }, { html: tag('https://new.example') }).links, { added: ['https://new.example'], removed: ['https://old.example'] });
  const fs = await import('node:fs'); const os = await import('node:os'); const path = await import('node:path');
  const { writeWork, readWork } = await import('../../scripts/lib/draft.mjs');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'me-unit-'));
  fs.writeFileSync(path.join(dir, 't.yaml'), 'type: template\nname: a\nsubject: s\nhtml_file: t.html\nplaintext_file: null # initially empty\n\nvariables: []\n');
  fs.writeFileSync(path.join(dir, 't.html'), '<p>x</p>');
  writeWork(dir, { subject: 's', preheader: null, html: '<p>x</p>', plaintext: 'New text' });
  assert.equal(readWork(dir).content.plaintext, 'New text');
});
