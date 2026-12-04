#!/usr/bin/env python3
"""Render an aggregate-only Golden Path bundle locally (stdlib; no data fetching).

BUNDLE CONTRACT v1 (no additional fields; no raw person, browser, order IDs):
  meta: schema_version=1, run_id, status=published|validated,
    source_mode=web_only|purchase_join, purchase_source_label,
    count_unit=order|observed_cv, timezone (IANA), purchase_start, purchase_end
    (exclusive), data_as_of, generated_at (ISO dates/datetimes), product_grain,
    config_digest, validation_level=synthetic|td_small_range|td_production_like,
    mock (boolean, true exactly when validation_level=synthetic).
  datasets: all eight array keys below are required. window_summary and
    qa_results cannot be empty; [] in other datasets means unavailable, not 0.
  Every row: run_id must match meta.run_id. All except QA: window_days is a
    positive integer, except copurchase_pairs uses 0 once, independent of window.
  window_summary: all 15 integer counts listed in SUMMARY_FIELDS.
  source_summary: the same counts + source (literal label).
  customer_summary: the same counts + customer_status=new|existing|unknown.
    Nonempty source/customer arrays partition all counts in every window;
    customer exports include all three buckets, including zero-count rows.
  path_summary: source, landing_label, landing_product, interest_product,
    interest_basis, browse_type=single_product|multi_product|no_observed_product,
    purchased_products (distinct string array), orders. Product scalars may be
    null. Rows are display patterns, not individual paths or raw URLs.
  interest_purchase_matrix: product_a (interest label), product_b (purchase
    label), joint_orders. Absent cells are unknown, not inferred zero.
  view_purchase_pairs / copurchase_pairs: product_a, product_b, joint_orders,
    antecedent_orders, consequent_orders, universe_orders, support, confidence,
    lift, low_support (boolean supplied by upstream config, not guessed here).
    support=joint/universe; confidence=joint/antecedent; lift=confidence /
    (consequent/universe). Zero denominator yields null, never zero. Co-purchase
    has canonical product_a < product_b, universe=purchase_complete_orders.
  qa_results: check_id, status=pass|warning|fail|not_run, actual, expected,
    reason, optional severity=hard|warning (default hard). actual/expected are
    scalar string/bool/null or nonnegative finite number. Hard fail/not_run
    refuses rendering; at least one hard pass is required.
  Populated windowed optional datasets cover all windows; missing exports use
    []. Counts are nonnegative integers. Labels are raw literal strings, never
    HTML or ID-to-name dictionaries. Revenue and user counts are not supported.

Published status is required unless allow_validated=True / --allow-validated;
that explicit preview is always visibly marked NOT PUBLISHED. Synthetic data
is always marked not TD-verified, even when its local run status is published.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime
import html
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parents[1]
SUMMARY_FIELDS = (
    'total_orders', 'linked_orders', 'classifiable_orders', 'unclassified_orders',
    'unlinked_orders', 'linked_information_unknown', 'linked_path_incomplete',
    'interest_only', 'interest_plus_other', 'other_only', 'single_product_orders',
    'multi_product_orders', 'purchase_complete_orders', 'purchase_partial_orders',
    'purchase_unknown_orders',
)
META_FIELDS = {
    'schema_version', 'run_id', 'status', 'source_mode', 'purchase_source_label',
    'count_unit', 'timezone', 'purchase_start', 'purchase_end', 'data_as_of',
    'generated_at', 'product_grain', 'config_digest', 'validation_level', 'mock',
}
PAIR_FIELDS = {'product_a', 'product_b', 'joint_orders', 'antecedent_orders',
               'consequent_orders', 'universe_orders', 'support', 'confidence',
               'lift', 'low_support'}
BASE = {'run_id', 'window_days'}
ROW_FIELDS = {
    'window_summary': BASE | set(SUMMARY_FIELDS),
    'source_summary': BASE | set(SUMMARY_FIELDS) | {'source'},
    'customer_summary': BASE | set(SUMMARY_FIELDS) | {'customer_status'},
    'path_summary': BASE | {'source', 'landing_label', 'landing_product',
                            'interest_product', 'interest_basis', 'browse_type',
                            'purchased_products', 'orders'},
    'interest_purchase_matrix': BASE | {'product_a', 'product_b', 'joint_orders'},
    'view_purchase_pairs': BASE | PAIR_FIELDS,
    'copurchase_pairs': BASE | PAIR_FIELDS,
    'qa_results': {'run_id', 'check_id', 'status', 'actual', 'expected', 'reason'},
}
CUSTOMERS = {'new': '新規', 'existing': '既存', 'unknown': '判定不明'}


def _number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def _count(value):
    return type(value) is int and _number(value)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _iso(value):
    if not _text(value):
        raise ValueError('expected ISO date or datetime')
    return datetime.fromisoformat(value.replace('Z', '+00:00'))


def validate_bundle(bundle: dict, *, allow_validated: bool = False) -> list[str]:
    """Return all discovered errors; never repair, infer, or coerce bundle data.

    Published is the default gate, including for library callers. A validated
    preview requires an explicit allow_validated=True and is watermarked.
    Unknown columns are rejected to prevent accidentally shipping raw records.
    """
    errors = []
    if not isinstance(bundle, dict):
        return ['bundle: expected object']
    if set(bundle) != {'meta', 'datasets'}:
        errors.append('bundle: exactly meta and datasets are required')
    meta, datasets = bundle.get('meta'), bundle.get('datasets')
    if not isinstance(meta, dict) or not isinstance(datasets, dict):
        return errors + ['meta and datasets must be objects']
    if set(meta) != META_FIELDS:
        errors.append('meta: missing/unknown fields: ' + ', '.join(sorted(set(meta) ^ META_FIELDS)))
    if type(meta.get('schema_version')) is not int or meta['schema_version'] != 1:
        errors.append('meta.schema_version: expected 1')
    for key in META_FIELDS - {'schema_version', 'mock'}:
        if not _text(meta.get(key)):
            errors.append(f'meta.{key}: nonempty string required')
    if type(meta.get('mock')) is not bool:
        errors.append('meta.mock: boolean required')
    elif meta['mock'] != (meta.get('validation_level') == 'synthetic'):
        errors.append('meta.mock must be true exactly when validation_level=synthetic')
    for key, choices in (
        ('source_mode', {'web_only', 'purchase_join'}),
        ('count_unit', {'order', 'observed_cv'}),
        ('validation_level', {'synthetic', 'td_small_range', 'td_production_like'}),
    ):
        if not isinstance(meta.get(key), str) or meta[key] not in choices:
            errors.append(f'meta.{key}: invalid value')
    if meta.get('status') != 'published' and not (allow_validated and meta.get('status') == 'validated'):
        errors.append('meta.status: published required (validated preview needs --allow-validated)')
    if meta.get('source_mode') == 'purchase_join' and meta.get('count_unit') != 'order':
        errors.append('purchase_join requires count_unit=order; do not add Web CVs')
    try:
        ZoneInfo(meta.get('timezone', ''))
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        errors.append('meta.timezone: expected IANA timezone')
    parsed = {}
    for key in ('purchase_start', 'purchase_end', 'data_as_of', 'generated_at'):
        try:
            parsed[key] = _iso(meta.get(key))
        except (ValueError, TypeError, OverflowError):
            errors.append(f'meta.{key}: expected ISO date or datetime')
    try:
        if parsed.get('purchase_start') and parsed.get('purchase_end') and parsed['purchase_start'] >= parsed['purchase_end']:
            errors.append('purchase_start must precede exclusive purchase_end')
    except TypeError:
        errors.append('purchase_start/end must have consistent timezone offsets')
    if set(datasets) != set(ROW_FIELDS):
        errors.append('datasets: missing/unknown arrays: ' + ', '.join(sorted(set(datasets) ^ set(ROW_FIELDS))))
    structural_errors = len(errors)
    for name, fields in ROW_FIELDS.items():
        rows = datasets.get(name)
        if not isinstance(rows, list):
            errors.append(f'{name}: array required (use [] for unavailable optional data)')
            continue
        if name in ('window_summary', 'qa_results') and not rows:
            errors.append(f'{name}: must not be empty')
        for i, row in enumerate(rows):
            at = f'{name}[{i}]'
            if not isinstance(row, dict):
                errors.append(f'{at}: expected object')
                continue
            allowed = fields | ({'severity'} if name == 'qa_results' else set())
            if not fields <= set(row) or set(row) - allowed:
                errors.append(f'{at}: missing/unknown columns: ' + ', '.join(sorted((fields - set(row)) | (set(row) - allowed))))
            if not _text(row.get('run_id')) or row.get('run_id') != meta.get('run_id'):
                errors.append(f'{at}: missing/mixed run_id')
            if name != 'qa_results':
                window = row.get('window_days')
                if not _count(window) or (window == 0) != (name == 'copurchase_pairs'):
                    errors.append(f'{at}: positive integer window_days required; copurchase_pairs must use 0')
            for field in SUMMARY_FIELDS if name.endswith('_summary') and name != 'path_summary' else ():
                if not _count(row.get(field)):
                    errors.append(f'{at}.{field}: nonnegative integer required')
            count_fields = ({'joint_orders', 'antecedent_orders', 'consequent_orders', 'universe_orders'}
                            if name in ('view_purchase_pairs', 'copurchase_pairs') else
                            {'joint_orders'} if name == 'interest_purchase_matrix' else
                            {'orders'} if name == 'path_summary' else set())
            for field in count_fields:
                if not _count(row.get(field)):
                    errors.append(f'{at}.{field}: nonnegative integer required')
            for field in ('product_a', 'product_b') if name in ('view_purchase_pairs', 'copurchase_pairs', 'interest_purchase_matrix') else ():
                if not _text(row.get(field)):
                    errors.append(f'{at}.{field}: raw nonempty product label required')
            if name in ('view_purchase_pairs', 'copurchase_pairs'):
                for field in ('support', 'confidence', 'lift'):
                    if row.get(field) is not None and not _number(row.get(field)):
                        errors.append(f'{at}.{field}: finite nonnegative number or null required')
                if type(row.get('low_support')) is not bool:
                    errors.append(f'{at}.low_support: boolean required')
            if name == 'source_summary' and not _text(row.get('source')):
                errors.append(f'{at}.source: literal source label required')
            if name == 'customer_summary' and (not isinstance(row.get('customer_status'), str) or row['customer_status'] not in CUSTOMERS):
                errors.append(f'{at}.customer_status: new/existing/unknown required')
            if name == 'path_summary':
                for field in ('source', 'landing_label', 'interest_basis'):
                    if not _text(row.get(field)):
                        errors.append(f'{at}.{field}: nonempty string required')
                for field in ('landing_product', 'interest_product'):
                    if row.get(field) is not None and not _text(row.get(field)):
                        errors.append(f'{at}.{field}: product string or null required')
                if row.get('browse_type') not in ('single_product', 'multi_product', 'no_observed_product'):
                    errors.append(f'{at}.browse_type: invalid value')
                products = row.get('purchased_products')
                if not isinstance(products, list) or not all(_text(p) for p in products):
                    errors.append(f'{at}.purchased_products: array of literal product strings required')
                elif len(products) != len(set(products)):
                    errors.append(f'{at}.purchased_products: duplicate products')
            if name == 'qa_results':
                for field in ('check_id', 'reason'):
                    if not _text(row.get(field)):
                        errors.append(f'{at}.{field}: nonempty string required')
                if row.get('status') not in ('pass', 'warning', 'fail', 'not_run'):
                    errors.append(f'{at}.status: invalid QA status')
                if row.get('severity', 'hard') not in ('hard', 'warning'):
                    errors.append(f'{at}.severity: hard/warning required')
                if row.get('severity', 'hard') == 'hard' and row.get('status') in ('fail', 'not_run'):
                    errors.append(f'{at}: hard QA {row["status"]}; refusing HTML')
                for field in ('actual', 'expected'):
                    val = row.get(field)
                    if not (val is None or isinstance(val, (str, bool)) or _number(val)):
                        errors.append(f'{at}.{field}: scalar string/bool/null or nonnegative finite number required')
    # Do not evaluate arithmetic or keys on malformed structures.
    if len(errors) > structural_errors:
        return errors
    if errors:
        return errors
    summaries = datasets['window_summary']
    windows = {r['window_days']: r for r in summaries}
    if len(windows) != len(summaries):
        errors.append('window_summary: duplicate window')
    fixed = ('total_orders', 'purchase_complete_orders', 'purchase_partial_orders', 'purchase_unknown_orders')
    if len({tuple(r[k] for k in fixed) for r in summaries}) > 1:
        errors.append('window_summary: order cohort and purchase basket counts must be immutable across windows')
    for name in ('window_summary', 'source_summary', 'customer_summary'):
        seen = set()
        for i, r in enumerate(datasets[name]):
            at = f'{name}[{i}]'
            if r['window_days'] not in windows:
                errors.append(f'{at}: unknown window')
            dimension = r.get('source', r.get('customer_status'))
            key = (r['window_days'], dimension)
            if key in seen:
                errors.append(f'{at}: duplicate summary key')
            seen.add(key)
            equations = (
                ('total_orders', ('linked_orders', 'unlinked_orders')),
                ('linked_orders', ('classifiable_orders', 'linked_information_unknown', 'linked_path_incomplete')),
                ('total_orders', ('classifiable_orders', 'unclassified_orders')),
                ('classifiable_orders', ('interest_only', 'interest_plus_other', 'other_only')),
                ('classifiable_orders', ('single_product_orders', 'multi_product_orders')),
                ('total_orders', ('purchase_complete_orders', 'purchase_partial_orders', 'purchase_unknown_orders')),
            )
            for lhs, rhs in equations:
                if r[lhs] != sum(r[k] for k in rhs):
                    errors.append(f'{at}: {lhs} != ' + ' + '.join(rhs))
            if r['classifiable_orders'] > r['purchase_complete_orders']:
                errors.append(f'{at}: classifiable exceeds complete purchase baskets')
        if name != 'window_summary' and datasets[name]:
            for window, total in windows.items():
                rows = [r for r in datasets[name] if r['window_days'] == window]
                if not rows:
                    errors.append(f'{name}: incomplete windows; missing {window}')
                for field in SUMMARY_FIELDS:
                    if sum(r[field] for r in rows) != total[field]:
                        errors.append(f'{name}/{window}: partition sum differs for {field}')
                if name == 'customer_summary' and {r['customer_status'] for r in rows} != set(CUSTOMERS):
                    errors.append(f'{name}/{window}: all new/existing/unknown rows required, including zeros')
        if name == 'customer_summary' and datasets[name]:
            for status in CUSTOMERS:
                if len({tuple(r[k] for k in fixed) for r in datasets[name] if r['customer_status'] == status}) > 1:
                    errors.append(f'customer_summary/{status}: cohort/baskets differ across windows')
    for name in ('path_summary', 'interest_purchase_matrix', 'view_purchase_pairs'):
        rows = datasets[name]
        if rows and {r['window_days'] for r in rows} != set(windows):
            errors.append(f'{name}: incomplete/unknown windows; use [] if unavailable')
    for window, total in windows.items():
        if sum(r['orders'] for r in datasets['path_summary'] if r['window_days'] == window) > total['total_orders']:
            errors.append(f'path_summary/{window}: orders exceed cohort')
        matrix = [r for r in datasets['interest_purchase_matrix'] if r['window_days'] == window]
        columns = defaultdict(int)
        for r in matrix:
            columns[r['product_b']] += r['joint_orders']
        if any(n > total['classifiable_orders'] for n in columns.values()):
            errors.append(f'interest_purchase_matrix/{window}: purchased-product counts exceed classifiable denominator')
        if matrix and sum(r['joint_orders'] for r in matrix) < total['classifiable_orders']:
            errors.append(f'interest_purchase_matrix/{window}: incomplete classifiable population')
    for name in ('interest_purchase_matrix', 'view_purchase_pairs', 'copurchase_pairs'):
        seen, universes, marginal = set(), {}, {}
        for i, r in enumerate(datasets[name]):
            at = f'{name}[{i}]'
            key = (r['window_days'], r['product_a'], r['product_b'])
            if key in seen:
                errors.append(f'{at}: duplicate pair')
            seen.add(key)
            if name == 'interest_purchase_matrix':
                continue
            j, a, b, n = (r[k] for k in ('joint_orders', 'antecedent_orders', 'consequent_orders', 'universe_orders'))
            if not (j <= a <= n and j <= b <= n and j >= a + b - n):
                errors.append(f'{at}: invalid pair denominators/intersection')
            w = r['window_days']
            if w in universes and universes[w] != n:
                errors.append(f'{at}: mixed pair universe within window')
            universes[w] = n
            for role, product, count in (('a', r['product_a'], a), ('b', r['product_b'], b)):
                mkey = (w, 'both' if name == 'copurchase_pairs' else role, product)
                if mkey in marginal and marginal[mkey] != count:
                    errors.append(f'{at}: inconsistent product marginal')
                marginal[mkey] = count
            if name == 'copurchase_pairs':
                if r['product_a'] >= r['product_b']:
                    errors.append(f'{at}: co-purchase requires canonical product_a < product_b')
                if summaries and n != summaries[0]['purchase_complete_orders']:
                    errors.append(f'{at}: co-purchase universe must equal purchase_complete_orders')
            elif w in windows:
                total = windows[w]
                if not (total['classifiable_orders'] <= n <= min(total['linked_orders'], total['purchase_complete_orders'])):
                    errors.append(f'{at}: view-purchase universe outside eligible population bounds')
            expected = {'support': j / n if n else None,
                        'confidence': j / a if a else None,
                        'lift': (j / a) / (b / n) if a and b and n else None}
            for field, value in expected.items():
                actual = r[field]
                if (value is None) != (actual is None) or (value is not None and actual is not None and not math.isclose(actual, value, rel_tol=1e-6, abs_tol=1e-9)):
                    errors.append(f'{at}.{field}: inconsistent ratio or zero denominator (must be null)')
    qa_ids = [r['check_id'] for r in datasets['qa_results']]
    if len(qa_ids) != len(set(qa_ids)):
        errors.append('qa_results: duplicate check_id')
    if not any(r.get('severity', 'hard') == 'hard' and r['status'] == 'pass' for r in datasets['qa_results']):
        errors.append('qa_results: at least one passing hard check required')
    return errors


def esc(value):
    return html.escape(str(value), quote=True) if value is not None else '—'


def fmt(value):
    return f'{value:,}' if value is not None else '—'


def rate(numerator, denominator):
    return f'{100 * numerator / denominator:.1f}%' if denominator else '—'


def table(headers, rows, caption=''):
    head = ''.join(f'<th scope="col">{esc(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{esc(c)}</td>' for c in row) + '</tr>' for row in rows)
    return ('<div class="table-wrap" tabindex="0" role="region" aria-label="' + esc(caption or '集計表') + '">'
            '<table class="tas-table"><caption>' + esc(caption) + '</caption><thead><tr>' + head +
            '</tr></thead><tbody>' + body + '</tbody></table></div>')


def unavailable(label):
    return f'<p class="unavailable">{esc(label)}: 算出不可（集計データ未提供）</p>'


def _summary_table(rows, axis, unit):
    return table([axis, unit, '接続率 / 全対象', '分類カバー率 / 全対象',
                  '関心商品のみ / 分類可能', '関心＋他商品 / 分類可能', '他商品のみ / 分類可能'],
                 [(label, fmt(r['total_orders']), rate(r['linked_orders'], r['total_orders']),
                   rate(r['classifiable_orders'], r['total_orders']),
                   f"{fmt(r['interest_only'])} / {rate(r['interest_only'], r['classifiable_orders'])}",
                   f"{fmt(r['interest_plus_other'])} / {rate(r['interest_plus_other'], r['classifiable_orders'])}",
                   f"{fmt(r['other_only'])} / {rate(r['other_only'], r['classifiable_orders'])}") for label, r in rows])


def _pairs(rows, copurchase, unit):
    if not rows:
        return unavailable('購入併買' if copurchase else '閲覧→購入ペア')
    return table(['商品A（購入）' if copurchase else '閲覧商品', '商品B（購入）', unit,
                  'A母数', 'B母数', '対象母数', '支持率', '信頼度 A→B', 'Lift', '低支持'],
                 [(r['product_a'], r['product_b'], fmt(r['joint_orders']), fmt(r['antecedent_orders']),
                   fmt(r['consequent_orders']), fmt(r['universe_orders']),
                   rate(r['joint_orders'], r['universe_orders']), rate(r['joint_orders'], r['antecedent_orders']),
                   f"{r['lift']:.3f}" if r['lift'] is not None else '—', '低支持' if r['low_support'] else '—') for r in rows])


def _overview(total, ds, window, unit):
    cards = ''.join('<div class="tas-kpi"><div class="tas-kpi-label">' + esc(label) +
                    '</div><div class="tas-kpi-value">' + fmt(total[key]) +
                    '</div><div class="note">' + esc(unit) +
                    ((' · 全対象比 ' + rate(total[key], total['total_orders'])) if key != 'total_orders' else '') +
                    '</div></div>' for label, key in (
                        ('全対象', 'total_orders'), ('Web接続', 'linked_orders'),
                        ('経路分類可能', 'classifiable_orders'), ('未分類', 'unclassified_orders')))
    body = '<div class="tas-kpis">' + cards + '</div><h2>購入3分類</h2>'
    body += table(['購入分類', unit, '構成比 / 分類可能'], [(label, fmt(total[key]), rate(total[key], total['classifiable_orders']))
                  for label, key in [('関心商品のみ', 'interest_only'), ('関心商品＋他商品', 'interest_plus_other'), ('他商品のみ', 'other_only')]])
    body += '<h2>回遊（分類可能な対象内）</h2>' + table(['閲覧商品種類', unit, '構成比 / 分類可能'],
                    [(label, fmt(total[key]), rate(total[key], total['classifiable_orders'])) for label, key in
                     [('単品閲覧', 'single_product_orders'), ('複数商品閲覧', 'multi_product_orders')]])
    body += '<h2>独立した品質軸</h2>' + table(['品質・主理由', unit, '全対象比'],
                     [(label, fmt(total[key]), rate(total[key], total['total_orders'])) for label, key in (
                         ('Web未接続', 'unlinked_orders'), ('接続済み・必須情報不明', 'linked_information_unknown'),
                         ('接続済み・経路不完全', 'linked_path_incomplete'), ('購入商品完全', 'purchase_complete_orders'),
                         ('購入商品部分欠損', 'purchase_partial_orders'), ('購入商品不明', 'purchase_unknown_orders'))])
    sources = [r for r in ds['source_summary'] if r['window_days'] == window]
    body += '<h2>流入別</h2>' + (_summary_table([(r['source'], r) for r in sources], '流入', unit) if sources else unavailable('流入別'))
    paths = [r for r in ds['path_summary'] if r['window_days'] == window]
    body += '<h2>代表経路</h2>'
    if paths:
        # Aggregate the same display pattern before selecting the top five.
        grouped = defaultdict(int)
        for r in paths:
            key = (r['source'], r['landing_label'], r['landing_product'], r['interest_product'],
                   r['interest_basis'], r['browse_type'], tuple(sorted(r['purchased_products'])))
            grouped[key] += r['orders']
        top = sorted(grouped.items(), key=lambda item: (-item[1], repr(item[0])))[:5]
        body += table(['流入', '着地', '着地商品', '期間内の関心商品', '関心根拠', '閲覧区分', '購入商品集合', unit],
                      [(*key[:6], ' / '.join(key[6]) or '—', fmt(n)) for key, n in top])
        body += '<p class="note">上位5表示パターン以外・未提供経路: ' + fmt(total['total_orders'] - sum(n for _, n in top)) + ' ' + esc(unit) + '。着地は期間外の参考情報を含む場合があり、期間内の関心と区別します。商品集合は閲覧順序を示しません。</p>'
    else:
        body += unavailable('経路')
    return body


def _products(total, ds, window, unit):
    matrix = [r for r in ds['interest_purchase_matrix'] if r['window_days'] == window]
    body = '<h2>関心 × 購入</h2><p class="note">母集団は経路分類可能な ' + fmt(total['classifiable_orders']) + ' ' + esc(unit) + '。複数購入は複数セルに入り、セルを合算しません。未提供セルは0とみなしません。</p>'
    if matrix:
        # Sparse exports cannot establish whether absent cells are truly zero.
        labels_a = sorted({r['product_a'] for r in matrix})
        labels_b = sorted({r['product_b'] for r in matrix})
        lookup = {(r['product_a'], r['product_b']): r['joint_orders'] for r in matrix}
        body += table(['関心商品 / 購入商品'] + labels_b,
                      [(a, *(fmt(lookup.get((a, b))) for b in labels_b)) for a in labels_a], '関心商品別の購入商品件数')
    else:
        body += unavailable('関心×購入')
    body += '<h2>閲覧→購入ペア</h2><p class="note">Web接続＋正の既知商品閲覧＋完全な購入バスケットが母集団。購入済み対象内の関連であり、閲覧者全体のCVRではありません。</p>'
    body += _pairs([r for r in ds['view_purchase_pairs'] if r['window_days'] == window], False, unit)
    body += '<h2>購入併買（ウィンドウ非依存）</h2><p class="note">母集団は購入商品完全な ' + fmt(total['purchase_complete_orders']) + ' ' + esc(unit) + '。Web未接続も含みます。window_days=0 固定。参照期間で変わりません。ペアを合算せず、閲覧→購入とは分母が違うため直接比較しません。信頼度だけは表示方向A→Bに依存します。</p>'
    body += _pairs(ds['copurchase_pairs'], True, unit)
    return body


def render(bundle: dict, *, allow_validated: bool = False) -> str:
    """Validate and render a self-contained HTML document; make no network calls."""
    errors = validate_bundle(bundle, allow_validated=allow_validated)
    if errors:
        raise ValueError('Invalid dashboard bundle:\n' + '\n'.join(errors))
    meta, ds = bundle['meta'], bundle['datasets']
    unit = '観測CV' if meta['count_unit'] == 'observed_cv' else '有効注文'
    summaries = sorted(ds['window_summary'], key=lambda r: r['window_days'])
    windows = [r['window_days'] for r in summaries]
    first = 7 if 7 in windows else windows[0]
    notices = ['ローカル集計バンドルから生成。ライブAPI接続・データ取得・外部公開は行いません。']
    if meta['validation_level'] == 'synthetic':
        notices.append('架空データ・実データ未接続 / SYNTHETIC — TD実機検証済みではありません。QA PASSは合成データの検査です。')
    else:
        notices.append('検証レベルはバンドルの申告値です。HTML生成自体はTD実機QAを実行・証明しません。')
    if meta['status'] == 'validated':
        notices.insert(0, '未公開・検証プレビュー / VALIDATED — NOT PUBLISHED')
    panels = {}
    for tab in ('overview', 'products', 'customers'):
        sections = []
        for total in summaries:
            window = total['window_days']
            if tab == 'overview':
                body = _overview(total, ds, window, unit)
            elif tab == 'products':
                body = _products(total, ds, window, unit)
            else:
                rows = [r for r in ds['customer_summary'] if r['window_days'] == window]
                body = '<h2>購入時点の新規・既存</h2><p class="note">履歴が不足する対象は判定不明。過去購入が見つからないだけで新規とは判定しません。構成比の分母は各区分の分類可能対象です。全対象比の接続・分類カバー率を併記します。</p>'
                body += _summary_table([(CUSTOMERS[r['customer_status']], r) for r in rows], '顧客区分', unit) if rows else unavailable('顧客区分')
            sections.append(f'<div data-window-panel="{window}"' + (' hidden' if window != first else '') + '>' + body + '</div>')
        panels[tab] = ''.join(sections)
    metadata = [('購入対象（以上〜未満）', f"{meta['purchase_start']} 〜 {meta['purchase_end']}"),
                ('Timezone', meta['timezone']), ('購入の正', meta['purchase_source_label']), ('入力モード', meta['source_mode']),
                ('集計単位', unit), ('商品粒度', meta['product_grain']), ('データ基準', meta['data_as_of']),
                ('生成日時', meta['generated_at']), ('run_id', meta['run_id']), ('状態', meta['status']),
                ('config digest', meta['config_digest']), ('検証レベル（申告）', meta['validation_level'])]
    qa = table(['Check', 'Severity', 'Status', 'Actual', 'Expected', 'Reason'],
               [(r['check_id'], r.get('severity', 'hard'), r['status'], r['actual'], r['expected'], r['reason']) for r in ds['qa_results']])
    replacements = {
        'META': '<dl class="meta">' + ''.join('<div><dt>' + esc(k) + '</dt><dd>' + esc(v) + '</dd></div>' for k, v in metadata) + '</dl>',
        'NOTICE': '<div class="notice" role="note">' + '<br>'.join(esc(n) for n in notices) + '</div>',
        'BADGE': esc('VALIDATED / 未公開' if meta['status'] == 'validated' else 'LOCAL AGGREGATE / ' + meta['validation_level']),
        'WINDOWS': ''.join(f'<button type="button" data-window="{w}" aria-pressed="{str(w == first).lower()}">{w}日</button>' for w in windows),
        'COHORT': esc(f"同じ {fmt(summaries[0]['total_orders'])} {unit}を比較。購入対象期間は固定、参照期間は合算しません。"),
        'OVERVIEW': panels['overview'], 'PRODUCTS': panels['products'], 'CUSTOMERS': panels['customers'],
        'QA': qa, 'FOOTER': esc(meta['generated_at']),
    }
    template = (ROOT / 'templates/dashboard/template.html').read_text(encoding='utf-8')
    # One-pass substitution: untrusted text containing a template marker must not
    # be re-interpreted as template syntax during later replacements.
    import re
    return re.sub(r'@@([A-Z]+)@@', lambda m: replacements[m.group(1)], template)


def write_dashboard(bundle: dict, out: Path, *, allow_validated: bool = False, overwrite: bool = False):
    """Render before touching output; replace atomically only with explicit opt-in.

    --overwrite is an operator assertion of approval, not a UI approval prompt.
    Callers must obtain user approval before selecting an existing output path.
    """
    out = Path(out)
    document = render(bundle, allow_validated=allow_validated)
    if out.exists() and not overwrite:
        raise FileExistsError(f'{out}: exists; get user approval before using --overwrite')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=out.parent,
                                         prefix=f'.{out.name}.', suffix='.tmp', delete=False) as file:
            temporary = Path(file.name)
            file.write(document)
            file.flush()
            os.fsync(file.fileno())
        if not overwrite:
            # Atomic exclusive reservation closes the exists/replace race. A
            # failed render never creates it; a failed replace removes it.
            descriptor = os.open(out, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(descriptor)
            try:
                os.replace(temporary, out)
            except BaseException:
                out.unlink()
                raise
        else:
            os.replace(temporary, out)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate JSON object key: {key}')
        result[key] = value
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--allow-validated', action='store_true', help='Render a clearly watermarked unpublished preview')
    parser.add_argument('--overwrite', action='store_true', help='Replace existing HTML only after user approval')
    args = parser.parse_args(argv)
    try:
        with args.bundle.open(encoding='utf-8') as file:
            bundle = json.load(file, object_pairs_hook=_unique_object)
        write_dashboard(bundle, args.out, allow_validated=args.allow_validated, overwrite=args.overwrite)
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    print(f'Wrote local aggregate HTML: {args.out} (no data fetched or published)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
