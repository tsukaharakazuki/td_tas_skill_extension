"""Configuration and identifier validation. Offline only; no account/profile changes."""
import hashlib
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

IDENTIFIER = re.compile(r'^[a-z][a-z0-9_]{0,127}$')
TABLE = re.compile(r'^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$')
ROOT = Path(__file__).resolve().parents[1]


def config_digest(config):
    return hashlib.sha256(json.dumps(config, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def validate(config):
    """Return actionable generation errors, not an assertion of operational readiness."""
    errors = []
    if config.get('schema_version') != 1:
        errors.append('schema_version must be 1')
    if config.get('source_mode') not in ('web_only', 'purchase_join'):
        errors.append('source_mode must be web_only or purchase_join')
    project = config.get('project', {})
    for field in ('slug', 'normalization_database', 'mart_database'):
        value = project.get(field, '')
        if not isinstance(value, str) or not IDENTIFIER.fullmatch(value):
            errors.append(f'project.{field}: set a lowercase TD identifier')
    if project.get('normalization_database') == project.get('mart_database'):
        errors.append('Use separate normalization_database and mart_database')
    try:
        ZoneInfo(project.get('timezone', ''))
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        errors.append('project.timezone: valid IANA timezone required')
    web = config.get('web', {})
    for name, source in [('web', web)] + ([('purchase', config.get('purchase', {}))] if config.get('source_mode') == 'purchase_join' else []):
        if not TABLE.fullmatch(source.get('table', '')):
            errors.append(f'{name}.table: database.table required')
        field = 'event_time' if name == 'web' else 'purchase_time'
        if source.get(field + '_verified') is not True:
            errors.append(f'{name}.{field}_verified must be confirmed, not guessed from TD time')
        if source.get('partition_time_role') != 'business_time':
            errors.append(f'{name}.partition_time_role must be business_time; ingestion-time partitions need an adapter (v1)')
        if source.get('snapshot_kind') not in ('append_only', 'latest_snapshot'):
            errors.append(f'{name}: v1 supports append_only/latest_snapshot; CDC needs an adapter')
    if not web.get('internal_hosts'):
        errors.append('web.internal_hosts is required')
    for host in web.get('internal_hosts', []) + web.get('excluded_referrer_hosts', []):
        if not isinstance(host, str) or not re.fullmatch(r'[a-z0-9.-]+', host):
            errors.append('Use lowercase exact host names, not URL/regex, in host lists')
    needed = [('web', web, ['event_time_expr', 'event_id_expr', 'browser_id_expr', 'pageview_condition', 'valid_condition', 'url_expr'])]
    if config.get('source_mode') == 'web_only':
        needed.append(('web.cv', web.get('cv', {}), ['condition', 'order_id_expr', 'order_namespace']))
    else:
        p = config.get('purchase', {})
        needed.append(('purchase', p, ['purchase_time_expr', 'order_id_expr', 'order_namespace', 'line_id_expr', 'product_id_expr', 'valid_order_condition', 'valid_line_condition', 'currency']))
        if p.get('layout') not in ('line_rows', 'order_rows'):
            errors.append('purchase.layout=item_array: use a confirmed line_rows adapter in v1')
        if p.get('layout') == 'line_rows' and not p.get('line_id_expr'):
            errors.append('purchase.line_id_expr required: identical legitimate lines must not be collapsed')
        if p.get('return_handling') != 'effective_snapshot':
            errors.append('purchase.return_handling: confirm effective_snapshot or prepare a returns adapter')
        if p.get('order_amount_policy') not in ('sum_line_amount', 'repeated_order_total', 'header_amount', 'unavailable'):
            errors.append('Confirm purchase.order_amount_policy')
        if p.get('order_amount_policy') == 'sum_line_amount' and not p.get('line_amount_expr'):
            errors.append('sum_line_amount requires line_amount_expr')
        if p.get('order_amount_policy') in ('header_amount', 'repeated_order_total') and not p.get('order_amount_expr'):
            errors.append('Order amount policy requires order_amount_expr')
    for prefix, obj, fields in needed:
        for field in fields:
            if not obj.get(field) or '__SET_ME__' in str(obj.get(field)):
                errors.append(f'{prefix}.{field}: required mapping is unresolved')
    product = config.get('product', {})
    if product.get('key_mapping') not in ('identity', 'adapter'):
        errors.append('product.key_mapping: use already reconciled identity/adapter keys in v1')
    if product.get('mapping_table') or product.get('master_table'):
        errors.append('v1 expects product mapping/name enrichment in source adapter expressions; master JOIN not generated')
    if config.get('identity', {}).get('cross_session_cookie_stitching'):
        errors.append('Cross-session Cookie stitching is not supported')
    if config.get('history', {}).get('confirmed_prior_order_count_expr'):
        errors.append('Prior-order offsets require a separately verified history adapter in v1')
    run = config.get('run', {})
    for field in ('refresh_days', 'analysis_days'):
        if type(run.get(field)) is not int or run[field] <= 0:
            errors.append(f'run.{field} must be a positive integer')
    windows = run.get('lookback_days', [])
    if not windows or any(type(x) is not int or x <= 0 for x in windows) or len(set(windows)) != len(windows):
        errors.append('run.lookback_days must contain unique positive integers')
    if run.get('mode') not in ('initial', 'daily', 'rebuild'):
        errors.append('run.mode must be initial/daily/rebuild')
    if run.get('mode') in ('initial', 'rebuild') and (not run.get('rebuild_start') or not run.get('rebuild_end')):
        errors.append('initial/rebuild requires explicit run.rebuild_start and run.rebuild_end (YYYY-MM-DD)')
    # Expressions are administrator-authored mappings, not a user-input execution API.
    def walk(obj, prefix=''):
        if isinstance(obj, dict):
            for key, value in obj.items():
                path = prefix + '.' + key
                if (key.endswith('_expr') or key.endswith('_condition') or key == 'condition') and isinstance(value, str):
                    if any(token in value for token in (';', '${', '--', '/*', '*/')):
                        errors.append(f'{path}: multi-statement/template/comment syntax is not allowed in mapping expressions')
                walk(value, path)
    walk(config)
    cv = web.get('cv', {})
    if cv.get('items_json_expr'):
        for field in ('item_id_path', 'item_quantity_path', 'item_line_amount_path'):
            path = cv.get(field)
            if path is not None and not re.fullmatch(r'\$\.[a-z_][a-z0-9_]*', path):
                errors.append(f'web.cv.{field}: v1 accepts simple $.field; nested keys need an adapter')
        if not cv.get('item_id_path'):
            errors.append('web.cv.item_id_path required for JSON items')
    return errors


def load_config(path):
    config = json.loads(Path(path).read_text())
    errors = validate(config)
    if errors:
        raise ValueError('\n'.join(errors))
    return config
