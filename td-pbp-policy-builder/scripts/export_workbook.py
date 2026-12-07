#!/usr/bin/env python3
"""Render one PBP plan to macro-free XLSX and optional RAW Sheets payload. No dependencies."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from xml.sax.saxutils import escape
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pbp_model import CATEGORIES, SPEC, controls, load_plan, plan_digest, risky_control, selection_text, validate_plan


def build_tables(plan):
    sha = plan_digest(plan)
    target = plan['target']
    roles = plan['roles']
    overview = [
        ['PBP設定設計書', plan['title']],
        ['状態', '設計レビュー済み・実環境は未検証' if plan['status'] == 'reviewed' else 'ドラフト・未確定'],
        ['作成日', plan['created_at']], ['リージョン', target['region']],
        ['TDアカウントID', target['account_id']], ['環境', target['environment']],
        ['対象確認の根拠', target.get('evidence', '')], ['ポリシー数', str(len(roles))],
        ['設計JSON SHA-256', sha],
        ['重要', '未指定は明示設定がない意味です。既定動作や他ポリシー等で許可される場合があります。特にAudience属性は未設定がClearとなり得ます。拒否を保証しません。'],
        ['API作成の範囲', '新規・未割当ポリシーのみ。既存変更・削除・利用者割当・配信・WF実行は行いません。'],
        ['カラム制御', 'DBカラムタグとAudience Studio属性PIIは別の制御です。ハッシュ化は匿名化や持ち出し許可を意味しません。'],
        ['本番反映', 'このExcelの出力やレビューでは権限は変更されません。API作成には別途明示承認が必要です。'],
        ['編集方法', '対話で設計JSONを更新し、帳票を再生成してください。Excel単独の編集はAPIに反映されません。'],
        ['テスト', '未割当のため、実ユーザーでの許可・拒否テストは未実施の場合があります。受入テストタブで確認してください。'],
        ['作成支援', 'Treasure Work'],
    ]
    matrix = [
        ['凡例', '設定する = 明示設定 / 未指定 = 既定動作・他の許可を確認。拒否を意味しない。'],
        ['ユーザータイプ（ポリシー設定）', '', '', '', '', ''] + [r['name'] for r in roles],
        ['TD User Type', '', '', '', '', ''] + [r['user_type'] for r in roles],
        ['利用範囲', '', '', '', '', ''] + [r['use_case'] for r in roles],
        ['想定利用者・説明', '', '', '', '', ''] + [r['description'] for r in roles],
        ['確認済み分野', '', '', '', '', ''] + [', '.join(r.get('reviewed_categories', [])) for r in roles],
        ['説明（大項目）', '機能（中項目）', '設定1（API種別）', '設定2・詳細', '注意', '公式資料'] + [r['name'] for r in roles],
    ]
    for c in controls():
        matrix.append([CATEGORIES[c['category']], SPEC['resources'][c['resource']]['label'],
                       c['resource'], c['operation'] + ' / ' + c['label'],
                       '要リスク確認' if risky_control(c['resource'], c['operation']) else '',
                       c['source']] + [selection_text(r, c['resource'], c['operation']) for r in roles])
    matrix.append([CATEGORIES['column'], 'DBカラムタグ制御', 'column_permissions', '許可・除外・ハッシュ・DBスコープ',
                   'カラム制御タブに全条件を記載', SPEC['source']] +
                  [('API設定なし（省略）' if 'column_permissions' not in r else
                    json.dumps(r['column_permissions'], ensure_ascii=False)) for r in roles])
    usecases = [['ポリシー', '業務ユースケース', '要望・できるようにしたいこと', 'リスク・留意事項']]
    definitions = [['ポリシー', 'API項目', 'JSON（実行なし・設計値）']]
    columns = [['ポリシー', 'ルール番号', 'タグ', 'except', 'masking', 'スコープ種別', '対象DB名', '備考']]
    assignments = [['ポリシー', 'ユーザーID', 'メール', '既存ポリシー', '備考', '状態']]
    review = [['種別', 'ポリシー', '内容', '状態']]
    for r in roles:
        usecases.append([r['name'], r['use_case'], '\n'.join(r.get('requirements', [])), '\n'.join(r.get('risks', []))])
        definitions.append([r['name'], 'policy', json.dumps({'name': r['name'], 'description': r['description']}, ensure_ascii=False)])
        definitions.append([r['name'], 'permissions', json.dumps(r['permissions'], ensure_ascii=False, sort_keys=True)])
        if 'column_permissions' not in r:
            columns.append([r['name'], '', '', '', '', '', '', 'APIではcolumn_permissionsを変更しない。空配列との区別に注意。'])
        elif not r['column_permissions']:
            columns.append([r['name'], '', '', '', '', '', '', '空配列を明示。タグ制御の既定動作を実機で確認する。'])
        for i, rule in enumerate(r.get('column_permissions', []), 1):
            scope = rule.get('scope') or {}
            columns.append([r['name'], str(i), ', '.join(rule['tags']), str(rule.get('except', False)),
                            rule.get('masking', ''), scope.get('type', '全DB'), ', '.join(scope.get('names', [])),
                            'DBアクセス権は別途必要。最終実効権限は他ポリシーも含め検証。'])
        for a in r.get('assignments', []):
            assignments.append([r['name'], a['user_id'], a.get('email', ''), ', '.join(a.get('existing_policies', [])),
                                a.get('notes', ''), '割当案のみ・API作成では割り当てない'])
        if not r.get('assignments'):
            assignments.append([r['name'], '', '', '', '', '割当対象未登録・未割当で作成'])
        for cat in CATEGORIES:
            review.append(['分野確認', r['name'], CATEGORIES[cat],
                           '設計確認済み' if cat in r.get('reviewed_categories', []) else '未確認'])
        for risk in r.get('risks', []):
            review.append(['リスク説明', r['name'], risk, '要確認'])
        for ack in r.get('risk_acknowledgements', []):
            review.append(['リスク承認の設計記録', r['name'], ack, 'ヒアリングで確認・API実行承認とは別'])
        for step in r.get('manual_steps', []):
            review.append(['手動対応', r['name'], step, 'API作成を停止する未完了事項'])
    for q in plan.get('open_questions', []):
        review.append(['未決事項', '', q, '未確定・API不可'])
    resources = [['種別', 'ID', '名称', '確認済み', '根拠']]
    resources += [[r['kind'], r['id'], r['name'], '確認済み' if r['verified'] else '未確認', r.get('evidence', '')]
                  for r in plan.get('resources', [])]
    tests = [['利用者タイプ', 'テスト内容', '期待結果', '実施結果', '証跡']]
    tests += [[t['role'], t['scenario'], '許可される' if t['expected'] == 'allow' else '拒否される',
               {'not_run': '未実施', 'pass': '合格', 'fail': '不合格'}[t['actual']], t.get('evidence', '')]
              for t in plan.get('tests', [])]
    sources = [['資料', 'URL', '確認日・備考'],
               ['PBP概要', 'https://docs.treasure.ai/products/control-panel/security/policies', SPEC['verified_at']],
               ['API解説', 'https://docs.treasure.ai/products/control-panel/security/policies/permission-policy-api', '表記差あり。現行OpenAPIと照合'],
               ['OpenAPI v3', SPEC['source'], SPEC['verified_at']],
               ['Skill同梱の参照資料', 'references/sources.md', '分野別の全参照URL・網羅範囲を参照']]
    return [
        ('はじめに', overview, 1), ('権限マトリクス', matrix, 7), ('ユースケース', usecases, 1),
        ('対象リソース', resources, 1), ('カラム制御', columns, 1), ('利用者割当案', assignments, 1),
        ('確認・未決事項', review, 1), ('受入テスト', tests, 1), ('API設定案', definitions, 1),
        ('変更履歴', [['版', '状態', '日付', 'SHA-256', '備考'],
                  ['1', plan['status'], plan['created_at'], sha, 'API適用結果は別のreceipt.jsonを正本とする。']], 1),
        ('出典', sources, 1),
    ]


def col_name(n):
    result = ''
    while n:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


def xml_text(value):
    return escape(str(value), {'"': '&quot;'})


def sheet_xml(rows, header):
    count = max(len(row) for row in rows)
    widths = [26, 35, 32, 52, 32, 44] + [42] * max(0, count - 6)
    xml = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">',
           '<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>',
           f'<dimension ref="A1:{col_name(count)}{len(rows)}"/>',
           '<sheetViews><sheetView workbookViewId="0">',
           f'<pane xSplit="1" ySplit="{header}" topLeftCell="B{header+1}" activePane="bottomRight" state="frozen"/>',
           '</sheetView></sheetViews><sheetFormatPr defaultRowHeight="38"/><cols>']
    xml += [f'<col min="{i}" max="{i}" width="{widths[i-1]}" customWidth="1"/>' for i in range(1, count+1)]
    xml.append('</cols><sheetData>')
    for ri, row in enumerate(rows, 1):
        max_lines = max((len(str(v)) // 45 + str(v).count('\n') + 1 for v in row), default=1)
        height = min(180, max(38, max_lines * 16))
        xml.append(f'<row r="{ri}" ht="{height}" customHeight="1">')
        for ci, val in enumerate(row, 1):
            style = 1 if ri == header else (2 if ri % 2 == 0 else 0)
            # inlineStr is deliberate: text beginning =,+,-,@ never becomes an executable formula.
            xml.append(f'<c r="{col_name(ci)}{ri}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{xml_text(val)}</t></is></c>')
        xml.append('</row>')
    xml.append('</sheetData>')
    if len(rows) > header:
        xml.append(f'<autoFilter ref="A{header}:{col_name(count)}{len(rows)}"/>')
    xml.append('<pageMargins left="0.25" right="0.25" top="0.5" bottom="0.5" header="0.2" footer="0.2"/>')
    xml.append('<pageSetup orientation="landscape" paperSize="9" fitToWidth="1" fitToHeight="0"/></worksheet>')
    return ''.join(xml)


STYLES = '''<?xml version="1.0" encoding="UTF-8"?>
<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
<fonts count="2"><font><sz val="10"/><name val="Yu Gothic"/><family val="2"/><charset val="128"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Yu Gothic"/><family val="2"/><charset val="128"/></font></fonts>
<fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF6038A0"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFF3F0F8"/><bgColor indexed="64"/></patternFill></fill></fills>
<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>
<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
<cellXfs count="3"><xf numFmtId="49" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="49" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="49" fontId="0" fillId="3" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf></cellXfs>
<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'''


def write_xlsx(path, tables):
    ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    types = [f'<Types xmlns="{ns}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>',
             '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
             '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>']
    types += [f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1, len(tables)+1)]
    types.append('</Types>')
    workbook = '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
    workbook += ''.join(f'<sheet name="{xml_text(name)}" sheetId="{i}" r:id="rId{i}"/>' for i, (name, _, _) in enumerate(tables, 1))
    workbook += '</sheets></workbook>'
    relns = 'http://schemas.openxmlformats.org/package/2006/relationships'
    rels = f'<Relationships xmlns="{relns}">'
    rels += ''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1, len(tables)+1))
    rels += f'<Relationship Id="rId{len(tables)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>'
    with open(path, 'xb') as file:
        with ZipFile(file, 'w', compression=ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml', ''.join(types))
            z.writestr('_rels/.rels', f'<Relationships xmlns="{relns}"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
            z.writestr('xl/workbook.xml', workbook)
            z.writestr('xl/_rels/workbook.xml.rels', rels)
            z.writestr('xl/styles.xml', STYLES)
            for i, (_, rows, header) in enumerate(tables, 1):
                z.writestr(f'xl/worksheets/sheet{i}.xml', sheet_xml(rows, header))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', required=True)
    parser.add_argument('--output', required=True, help='New .xlsx path; never overwrite')
    parser.add_argument('--sheets-json', help='Optional new JSON path containing RAW value tables, no upload')
    parser.add_argument('--check-ready', action='store_true')
    args = parser.parse_args(argv)
    plan = load_plan(args.plan)
    validate_plan(plan, ready=args.check_ready)
    paths = [Path(args.output)] + ([Path(args.sheets_json)] if args.sheets_json else [])
    if len({p.resolve() for p in paths}) != len(paths):
        raise ValueError('Output paths must differ')
    for p in paths:
        if p.exists() or p.is_symlink():
            raise ValueError('Output already exists; choose a new revision path')
        if not p.parent.is_dir():
            raise ValueError('Output parent directory must exist')
    tables = build_tables(plan)
    write_xlsx(paths[0], tables)
    if args.sheets_json:
        payload = {'valueInputOption': 'RAW', 'plan_sha256': plan_digest(plan),
                   'sheets': [{'title': name, 'header_row': header, 'values': rows} for name, rows, header in tables]}
        with open(args.sheets_json, 'x', encoding='utf-8') as file:
            json.dump(payload, file, ensure_ascii=False, indent=2)
    print(json.dumps({'xlsx': str(paths[0].resolve()), 'sheet_count': len(tables),
                      'plan_sha256': plan_digest(plan), 'status': plan['status']}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, TypeError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        sys.exit(1)
