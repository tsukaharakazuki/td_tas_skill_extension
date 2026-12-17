// 表示用の Markdown。plan.md は承認に使うので、省略せずにチャットへ貼る前提で短く作る。
import fs from 'node:fs';
import path from 'node:path';

const cut = (s, n = 120) => {
  const t = String(s ?? '（空）').replace(/\s+/g, ' ');
  return t.length > n ? `${t.slice(0, n)}…` : t;
};
const esc = (s) => cut(s).replace(/\|/g, '\\|');
// 件名・プレヘッダーは承認の対象なので省略しない
const full = (s) => String(s ?? '（空）').replace(/\s+/g, ' ').replace(/\|/g, '\\|');
const yesNo = (b) => (b ? '変更あり' : '変更なし');
const DECISION = { ready: 'push できます（承認待ち）', blocked: 'push できません', 'no-change': '変更がないので push しません' };

// 差分の行は省略しない（行の末尾だけ変わった場合も見えるように）。行数が多いときは、
// 削除と追加の両方が見えるよう、それぞれの先頭から半分ずつ出す
function diffLines(list, max = 80) {
  if (list.length <= max) return list.map((d) => `${d.op} ${d.t}`);
  const half = max / 2;
  const removed = list.filter((d) => d.op === '-'); const added = list.filter((d) => d.op === '+');
  const pick = (arr, n) => arr.slice(0, n).map((d) => `${d.op} ${d.t}`).concat(arr.length > n ? [`…${arr[0].op === '-' ? '削除' : '追加'}はほか ${arr.length - n} 行（全部は plan.json の diff にある）`] : []);
  return [...pick(removed, half), ...pick(added, half)];
}

export function planMarkdown(plan) {
  const d = plan.diff;
  const out = [
    `## push の計画: ${plan.templateName}`,
    '',
    '| 項目 | 内容 |',
    '|---|---|',
    `| ワークスペース | ${esc(plan.workspace)} |`,
    `| 操作 | ${plan.mode === 'create' ? 'テンプレートを新しく作る' : '既存のテンプレートを更新する'} |`,
    `| 判定 | ${DECISION[plan.decision] || plan.decision} |`,
    `| 件名 | ${d.subject.changed ? `${full(d.subject.before)} → ${full(d.subject.after)}` : `変更なし（${full(d.subject.after)}）`} |`,
    `| プレヘッダー | ${d.preheader.changed ? `${full(d.preheader.before)} → ${full(d.preheader.after)}` : '変更なし'} |`,
    `| HTML | ${yesNo(d.html.changed)}（${d.html.beforeBytes} → ${d.html.afterBytes} バイト）${plan.rendererUpgraded ? '。スキルの更新で、スマホ表示の対策（<head> の CSS など）を入れた HTML に作り直しました（文面は変えていません）' : ''} |`,
    `| テキスト版 | ${yesNo(d.plaintext.changed)} |`,
    `| リンク | 追加 ${d.links.added.length} 件・削除 ${d.links.removed.length} 件 |`,
    `| 画像 | 追加 ${d.images.added.length} 件・削除 ${d.images.removed.length} 件 |`,
    `| 実行フォルダ | ${plan.runDir} |`,
    '',
  ];
  if (plan.reasons.length) out.push('**push できない理由**', '', ...plan.reasons.map((r) => `- ${r}`), '');
  const warns = plan.lint.filter((c) => c.level !== 'error');
  if (warns.length) out.push('**チェック（注意・参考）**', '', ...warns.map((c) => `- ${c.level === 'warn' ? '注意' : '参考'}: ${c.text}`), '');
  const links = [...d.links.added.map((u) => `+ ${u}`), ...d.links.removed.map((u) => `- ${u}`)];
  if (links.length) out.push('**リンクの増減**', '', '```', ...links.slice(0, 60), ...(links.length > 60 ? [`…ほか ${links.length - 60} 件（全部は plan.json の diff にある）`] : []), '```', '');
  if (d.text.length) out.push('**表示される文の差分**（- 削除 / + 追加）', '', '```', ...diffLines(d.text), '```', '');
  if (d.html.changed && !d.text.length && !d.links.added.length && !d.links.removed.length && !d.images.added.length && !d.images.removed.length) {
    out.push('HTML の変更は、表示される文・リンク・画像以外（色・余白などの style、属性、差し込みの条件など）です。見た目の比較で確かめてください。', '');
  }
  if (d.plainText && d.plainText.length) out.push('**テキスト版の差分**（- 削除 / + 追加）', '', '```', ...diffLines(d.plainText), '```', '');
  out.push(plan.mode === 'create'
    ? '見た目の確認: 実行フォルダの `preview-after.html`（push する内容）を開いてください。'
    : '見た目の比較: 実行フォルダの `preview-before.html`（今の Engage）と `preview-after.html`（push する内容）を開いてください。');
  return `${out.join('\n')}\n`;
}

export function rollbackMarkdown(d) {
  const out = [
    '## 切り戻しの内容（今の Engage → push 前）',
    '',
    '| 項目 | 内容 |',
    '|---|---|',
    `| 件名 | ${d.subject.changed ? `${full(d.subject.before)} → ${full(d.subject.after)}` : '変わらない'} |`,
    `| プレヘッダー | ${d.preheader.changed ? `${full(d.preheader.before)} → ${full(d.preheader.after)}` : '変わらない'} |`,
    `| HTML | ${d.html.changed ? `変わる（${d.html.beforeBytes} → ${d.html.afterBytes} バイト）` : '変わらない'} |`,
    `| テキスト版 | ${d.plaintext.changed ? '変わる' : '変わらない'} |`,
    `| リンク | 追加 ${d.links.added.length} 件・削除 ${d.links.removed.length} 件 |`,
    '',
  ];
  if (d.text.length) out.push('**表示される文の差分**', '', '```', ...diffLines(d.text), '```', '');
  if (d.plainText.length) out.push('**テキスト版の差分**', '', '```', ...diffLines(d.plainText), '```', '');
  out.push('承認後に --yes を付けて実行してください。');
  return `${out.join('\n')}\n`;
}

export function resultMarkdown(r, run) {
  return [
    `## push の結果: ${r.templateName}`,
    '',
    '| 項目 | 内容 |',
    '|---|---|',
    `| 結果 | ${r.status} |`,
    `| 備考 | ${esc(r.note || '-')} |`,
    `| Engage の更新日時 | ${r.saved ? r.saved.updatedAt : '-'} |`,
    `| 実行フォルダ | ${run} |`,
    '',
  ].join('\n');
}

export function writeMd(dir, name, text) {
  fs.writeFileSync(path.join(dir, name), text);
  return text;
}
