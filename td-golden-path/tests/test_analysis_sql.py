"""Execute the actual generated Hive/Trino SELECTs locally, never on TD.

sqlglot transpiles dialect syntax; DuckDB executes the relational logic. This
catches fixture regressions, not TD UDF availability, Hive resource behaviour,
or hosted td> insertion. Optional dependencies cause explicit unittest skips.
"""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
QUERIES = ROOT / 'templates/project/queries'
SPEC = importlib.util.spec_from_file_location('analysis_sql', ROOT / 'scripts/analysis_sql.py')
analysis = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analysis)
try:
    import duckdb
    import sqlglot
except ImportError:
    duckdb = sqlglot = None

DAY = 86400
END = 2_000_000_000
PURCHASE = END - 2 * DAY
TOKENS = {
    'NDB': 'n', 'MDB': 'm', 'STAGE': 'm.s_', 'RUN_ID': "'smoke_run'",
    'END': str(END), 'ANALYSIS_START': str(END - 90 * DAY),
    'WEB_SCAN_START': str(END - 121 * DAY), 'WINDOW_VALUES': 'SELECT 7 AS window_days UNION ALL SELECT 30 AS window_days',
    'LOOKBACK_MAX': '30', 'SESSION_TIMEOUT': '1800', 'LIFETIME_HISTORY': 'false',
    'MEMBER_LINK': 'true', 'ORDER_LINK': 'true', 'SESSION_ENRICH': 'true', 'MIN_SUPPORT': '2',
    'CONFIG_DIGEST': "'digest'", 'PUBLISH': 'false', 'TIMEZONE': "'Asia/Tokyo'",
    'LOGICAL_SESSION': "'2033-05-18T00:00:00+09:00'", 'SOURCE_SNAPSHOT': "'fixture'",
}


class TemplateContractTests(unittest.TestCase):
    def test_all_templates_render_and_hive_markers_are_at_final_select(self):
        for path, stage, engine in analysis.ANALYSIS_STAGES:
            text = analysis.render_template(QUERIES / path, TOKENS)
            self.assertNotIn('{{', text)
            if engine == 'hive':
                self.assertEqual(text.count('-- DIGDAG_INSERT_LINE'), 1, path)
                self.assertTrue(text.split('-- DIGDAG_INSERT_LINE')[1].lstrip().startswith('SELECT '), path)
            else:
                self.assertNotIn('-- DIGDAG_INSERT_LINE', text)
        self.assertNotIn('{{', analysis.render_template(QUERIES / 'control/publish.sql', TOKENS))

    def test_missing_token_fails_closed(self):
        with self.assertRaisesRegex(ValueError, 'RUN_ID'):
            analysis.render_template(QUERIES / 'marts/order_paths.sql', {})

    def test_config_token_builder_and_missing_values(self):
        config = {
            'project': {'normalization_database': 'norm', 'mart_database': 'mart', 'timezone': 'Asia/Tokyo'},
            'run': {'lookback_days': [7, 30], 'analysis_days': 90, 'session_context_days': 1, 'publish': False},
            'identity': {'session_timeout_seconds': 1800, 'member_link': True, 'order_link': False, 'same_session_unique_enrichment': True},
            'history': {'lifetime_purchase_history_confirmed': False}, 'qa': {'minimum_pair_orders': 20},
        }
        values = analysis.build_analysis_values(config)
        self.assertEqual(values['STAGE'], 'mart.gp_s_${session_id}_')
        self.assertEqual(values['TIMEZONE'], "'JST'")
        self.assertEqual(values['LOOKBACK_MAX'], '30')
        self.assertEqual(values['WEB_SCAN_START'], '(CAST(${analysis_start} AS BIGINT) - 2678400)')
        for path, _, _ in analysis.ANALYSIS_STAGES:
            self.assertNotIn('{{', analysis.render_template(QUERIES / path, values))
        del config['qa']['minimum_pair_orders']
        with self.assertRaisesRegex(ValueError, 'qa.minimum_pair_orders'):
            analysis.build_analysis_values(config)

    def test_sequence_encoding_is_lossless_and_ties_are_not_arrows(self):
        key = '商品"\\\n'
        value = json.dumps([{'time': 1, 'products_utf8_hex': [key.encode().hex(), '41'], 'order_known': False}])
        decoded = analysis.decode_sequence(value)
        self.assertEqual(decoded[0]['products'], [key, 'A'])
        self.assertFalse(decoded[0]['order_known'])


@unittest.skipUnless(duckdb and sqlglot, 'Install duckdb and sqlglot for actual generated-SQL smoke tests (not TD verification)')
class GeneratedSqlSmokeTests(unittest.TestCase):
    def setUp(self):
        self.db = duckdb.connect(':memory:')
        self.tokens = dict(TOKENS)
        self.db.execute('CREATE SCHEMA n; CREATE SCHEMA m')
        self.db.execute('''CREATE TABLE n.gp_web_events (
          time BIGINT,event_time BIGINT,event_key VARCHAR,source_namespace VARCHAR,source_partition_time BIGINT,
          source_updated_at BIGINT,browser_key VARCHAR,customer_key VARCHAR,source_session_id VARCHAR,event_kind VARCHAR,
          event_order BIGINT,page_host VARCHAR,page_path VARCHAR,product_key VARCHAR,category_key VARCHAR,
          source VARCHAR,medium VARCHAR,campaign VARCHAR,channel VARCHAR,channel_rule_version VARCHAR,web_order_key VARCHAR,
          identity_quality VARCHAR,product_mapping_status VARCHAR)''')
        self.db.execute('''CREATE TABLE n.gp_orders (
          time BIGINT,purchase_time BIGINT,order_key VARCHAR,source_namespace VARCHAR,customer_key VARCHAR,
          order_key_quality VARCHAR,purchase_source VARCHAR,order_amount DECIMAL(18,2),currency VARCHAR,
          order_status VARCHAR,purchase_completeness VARCHAR,history_complete_before_order BOOLEAN,
          source_updated_at BIGINT,source_partition_time BIGINT,browser_key VARCHAR,purchase_event_key VARCHAR,purchase_event_order BIGINT)''')
        self.db.execute('''CREATE TABLE n.gp_order_items (
          time BIGINT,purchase_time BIGINT,order_key VARCHAR,line_key VARCHAR,product_key VARCHAR,category_key VARCHAR,
          quantity DECIMAL(18,6),line_amount DECIMAL(18,2),product_mapping_status VARCHAR)''')
        self.counter = 0

    def tearDown(self):
        self.db.close()

    def event(self, key, when, product=None, member=None, browser='b1', kind='page_view', order=None,
              event_order=None, session=None, identity='direct', channel='paid', path=None):
        self.db.execute('INSERT INTO n.gp_web_events VALUES (' + ','.join(['?'] * 23) + ')', [
            when, when, key, 'web', when, when, browser, member, session, kind, event_order,
            'example.invalid', path or ('/product/' + product if product else '/'), product, None,
            'search', 'cpc', 'campaign', channel, 'v1', order, identity, 'matched' if product is not None else 'not_applicable'])

    def order(self, key, member=None, products=('A',), when=PURCHASE, amount='10.00', complete='complete',
              lifetime=False, browser=None, purchase_event=None, purchase_order=None, currency='JPY', source='separate_purchase'):
        self.db.execute('INSERT INTO n.gp_orders VALUES (' + ','.join(['?'] * 17) + ')', [
            when, when, key, 'shop', member, 'exact', source, amount, currency, 'effective', complete,
            lifetime, when, when, browser, purchase_event, purchase_order])
        for i, product in enumerate(products):
            self.db.execute('INSERT INTO n.gp_order_items VALUES (?,?,?,?,?,?,?,?,?)', [
                when, when, key, str(i), product, None, '1', '1.00', 'matched' if product is not None else 'unmapped'])

    def sql(self, path, engine):
        rendered = analysis.render_template(QUERIES / path, self.tokens)
        tree = sqlglot.parse_one(rendered, read='hive' if engine == 'hive' else 'trino')
        if engine == 'hive':
            # sqlglot 30.x misses Hive CONCAT_WS(delimiter, array) flattening and
            # emits DuckDB CONCAT_WS(delimiter, array::string). Preserve Hive's
            # documented array overload explicitly; do not alter SQL semantics.
            def hive_array_join(node):
                if isinstance(node, sqlglot.exp.ConcatWs) and len(node.expressions) == 2:
                    separator, value = node.expressions
                    if isinstance(value, (sqlglot.exp.ArraySort, sqlglot.exp.Window)):
                        return sqlglot.exp.ArrayToString(this=value, expression=separator)
                return node
            tree = tree.transform(hive_array_join)
        return tree.sql(dialect='duckdb')

    def build(self, qa=True):
        for path, stage, engine in analysis.ANALYSIS_STAGES:
            if stage == 'qa_release' and not qa:
                break
            self.db.execute(f'CREATE OR REPLACE TABLE m.s_{stage} AS ' + self.sql(path, engine))
            if stage in analysis.OUTPUT_SCHEMAS:
                names = [row[0] for row in self.db.execute(f'DESCRIBE m.s_{stage}').fetchall()]
                self.assertEqual(names, [name for name, _ in analysis.OUTPUT_SCHEMAS[stage]], stage)

    def rows(self, query):
        cursor = self.db.execute(query)
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    def path(self, order, window=7):
        return self.rows(f"SELECT * FROM m.s_paths WHERE order_key='{order}' AND window_days={window}")[0]

    def qa(self):
        self.db.execute('CREATE OR REPLACE TABLE m.s_qa_release AS ' + self.sql('qa/release.sql', 'presto'))
        return {row['check_id']: row for row in self.rows('SELECT * FROM m.s_qa_release')}

    def assert_hard_passes(self):
        failed = self.rows("SELECT check_id, actual, expected FROM m.s_qa_release WHERE severity='hard' AND status<>'pass'")
        self.assertEqual(failed, [])

    def persist(self):
        for stage, global_name in [('paths', 'gp_order_paths'), ('views', 'gp_order_views'), ('summary', 'gp_summary'), ('pairs', 'gp_pairs'), ('qa_release', 'gp_qa')]:
            self.db.execute(f'CREATE OR REPLACE TABLE m.{global_name} AS SELECT * FROM m.s_{stage}')
        self.db.execute('''CREATE TABLE m.gp_runs(time BIGINT,run_id VARCHAR,state_sequence BIGINT,status VARCHAR,
            logical_session VARCHAR,data_end BIGINT,config_digest VARCHAR,source_snapshot VARCHAR,schema_version BIGINT,
            publish_requested BOOLEAN,message VARCHAR)''')

    def test_all_orders_retained_revenue_not_fanned_out_and_partial_unknown_preserved(self):
        self.order('only', 'c1', ('A', 'A'), lifetime=True)
        self.order('plus', 'c2', ('A', 'B'), amount='20.00')
        self.order('other', 'c3', ('B',), currency='USD', amount='5.00')
        self.order('offline', 'c4', ('A',), amount=None)
        self.order('partial', 'c5', ('A', None), complete='partial')
        self.order('unknown', 'c6', (), complete='unknown')
        for i, member in enumerate(['c1', 'c2', 'c3', 'c5', 'c6']):
            self.event('e' + str(i), PURCHASE - 100, 'A', member, 'b' + member)
        self.build()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM m.s_paths').fetchone()[0], 12)
        self.assertEqual([self.path(key)['purchase_outcome'] for key in ['only', 'plus', 'other', 'offline', 'partial', 'unknown']],
                         ['interest_only', 'interest_plus_other', 'other_only', 'unclassified', 'unclassified', 'unclassified'])
        self.assertEqual(self.path('only')['purchase_product_count'], 1)
        self.assertEqual(self.path('offline')['unclassified_reason'], 'no_web_path')
        self.assertEqual(self.path('partial')['unclassified_reason'], 'purchase_partial')
        self.assertEqual(self.path('unknown')['unclassified_reason'], 'purchase_unknown')
        revenue = self.db.execute('SELECT SUM(order_amount_sum) FROM m.s_summary WHERE window_days=7').fetchone()[0]
        self.assertEqual(str(revenue), '55.00')
        self.assertEqual(self.path('only')['customer_status'], 'new')
        self.assert_hard_passes()

    def test_full_sequence_revisits_and_arbitrary_utf8_keys(self):
        unusual = '商品"\\\n'
        self.order('sequence', 'c1', (unusual,))
        for i, product in enumerate([unusual, unusual, 'B', unusual]):
            self.event('e' + str(i), PURCHASE - 100 + i, product, 'c1', event_order=i)
        self.build()
        path = self.path('sequence')
        sequence = analysis.decode_sequence(path['view_product_sequence_json'])
        self.assertEqual([step['products'] for step in sequence], [[unusual], ['B'], [unusual]])
        self.assertEqual(path['sequence_steps'], 3)
        self.assertFalse(path['sequence_has_ties'])
        self.assertEqual(path['distinct_view_products'], 2)
        self.assert_hard_passes()

    def test_first_product_tie_keeps_view_purchase_universe(self):
        self.order('tie', 'c1', ('A', 'B'))
        self.event('a', PURCHASE - 100, 'A', 'c1')
        self.event('b', PURCHASE - 100, 'B', 'c1')
        self.build()
        path = self.path('tie')
        self.assertIsNone(path['interest_product_key'])
        self.assertEqual(path['unclassified_reason'], 'interest_tie')
        self.assertTrue(path['sequence_has_ties'])
        self.assertEqual(analysis.decode_sequence(path['view_product_sequence_json'])[0]['products'], ['A', 'B'])
        self.assertFalse(self.db.execute('SELECT BOOL_OR(first_order_known) FROM m.s_views').fetchone()[0])
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM m.s_pairs WHERE pair_type='view_purchase' AND window_days=7 AND channel='__all__'").fetchone()[0], 4)
        self.assert_hard_passes()

    def test_real_same_second_order_and_multiple_browser_tie(self):
        self.order('ordered', 'c1', ('A',))
        self.event('z', PURCHASE - 100, 'A', 'c1', event_order=1)
        self.event('a', PURCHASE - 100, 'B', 'c1', event_order=2)
        self.order('cross_browser', 'c2', ('A',))
        self.event('m1', PURCHASE - 100, 'A', 'c2', browser='b2', event_order=1)
        self.event('m2', PURCHASE - 100, 'B', 'c2', browser='b3', event_order=2)
        self.build()
        self.assertEqual(self.path('ordered')['interest_product_key'], 'A')
        self.assertEqual([s['products'] for s in analysis.decode_sequence(self.path('ordered')['view_product_sequence_json'])], [['A'], ['B']])
        self.assertTrue(self.path('cross_browser')['interest_tie'])
        self.assert_hard_passes()

    def test_window_boundaries_outside_landing_does_not_pollute_products(self):
        self.order('window', 'c1', ('A',))
        self.event('old', PURCHASE - 7 * DAY - 1, 'B', 'c1', session='verified-session')
        self.event('edge', PURCHASE - 7 * DAY, 'A', 'c1', session='verified-session')
        self.event('after', PURCHASE + 1, 'C', 'c1', session='verified-session')
        self.event('same_unknown', PURCHASE, 'D', 'c1', session='verified-session')
        self.build()
        p7, p30 = self.path('window'), self.path('window', 30)
        self.assertEqual((p7['interest_product_key'], p7['distinct_view_products']), ('A', 1))
        self.assertEqual((p30['interest_product_key'], p30['distinct_view_products']), ('B', 2))
        self.assertTrue(p7['entry_before_window'])
        self.assertEqual(p7['landing_path'], '/product/B')
        self.assertEqual(p7['interest_basis'], 'first_reliable_product')
        self.assert_hard_passes()

    def test_purchase_same_second_requires_real_order_on_cv_browser(self):
        self.order('order', 'c1', ('A',))
        self.event('before', PURCHASE, 'A', 'c1', event_order=1)
        self.event('cv', PURCHASE, member='c1', kind='purchase_signal', order='order', event_order=2)
        self.event('after', PURCHASE, 'B', 'c1', event_order=3)
        self.event('unknown', PURCHASE, 'C', 'c1')
        self.event('other_browser', PURCHASE, 'D', 'c1', browser='b2', event_order=0)
        self.build()
        self.assertEqual(self.path('order')['distinct_view_products'], 1)
        self.assertEqual(self.path('order')['interest_product_key'], 'A')
        self.assert_hard_passes()

    def test_order_id_connects_only_its_session_not_cookie_history(self):
        self.order('order', 'c1', ('A',))
        self.event('past_cookie', PURCHASE - 5 * DAY, 'B')
        self.event('current', PURCHASE - 10, 'A')
        self.event('cv', PURCHASE, kind='purchase_signal', order='order')
        self.event('direct_other_device', PURCHASE - 100, 'C', 'c1', browser='b2')
        self.build()
        path = self.path('order')
        self.assertEqual(path['link_method'], 'order_id')
        self.assertEqual(path['distinct_view_products'], 2)
        products = {r['product_key'] for r in self.rows("SELECT product_key FROM m.s_views WHERE window_days=7")}
        self.assertEqual(products, {'A', 'C'})
        self.assert_hard_passes()

    def test_future_login_does_not_enrich_past_purchase(self):
        self.order('future', 'c1', ('A',))
        self.event('anon', PURCHASE - 10, 'A')
        self.event('future_login', PURCHASE + 10, member='c1', kind='purchase_signal')
        self.build()
        self.assertFalse(self.path('future')['web_linked'])
        self.assertEqual(self.path('future')['unclassified_reason'], 'no_web_path')
        self.assert_hard_passes()

    def test_session_enrichment_is_optional_and_bounded_at_purchase(self):
        self.order('session', 'c1', ('A',))
        self.event('anon', PURCHASE - 10, 'A')
        self.event('login', PURCHASE - 5, member='c1', kind='purchase_signal')
        self.event('later_other_member', PURCHASE + 10, member='c2', kind='purchase_signal')
        self.build()
        self.assertEqual(self.path('session')['link_method'], 'session_unique')
        self.assertEqual(self.path('session')['interest_product_key'], 'A')
        self.tokens['SESSION_ENRICH'] = 'false'
        self.build()
        self.assertFalse(self.path('session')['web_linked'])
        self.assert_hard_passes()

    def test_member_conflict_and_multiple_cv_sessions_are_blocked(self):
        self.order('conflict', 'c1', ('A',))
        self.event('pv', PURCHASE - 10, 'A', 'c1')
        self.event('other_member', PURCHASE - 5, member='c2', kind='purchase_signal')
        self.order('multi_cv', 'c3', ('A',))
        self.event('cv1', PURCHASE, member='c3', browser='b3', kind='purchase_signal', order='multi_cv')
        self.event('cv2', PURCHASE, member='c3', browser='b4', kind='purchase_signal', order='multi_cv')
        self.build()
        for key in ['conflict', 'multi_cv']:
            self.assertTrue(self.path(key)['identity_ambiguous'])
            self.assertFalse(self.path(key)['web_linked'])
            self.assertEqual(self.path(key)['unclassified_reason'], 'identity_ambiguous')
        self.assert_hard_passes()

    def test_web_only_estimated_cv_can_link_own_browser_session(self):
        self.tokens['ORDER_LINK'] = 'false'
        self.tokens['MEMBER_LINK'] = 'false'
        self.order('cv:surrogate', None, (), complete='unknown', source='web', browser='b1', purchase_event='own_cv')
        self.event('anon', PURCHASE - 10, 'A')
        self.event('own_cv', PURCHASE, kind='purchase_signal')
        self.build()
        self.assertTrue(self.path('cv:surrogate')['web_linked'])
        self.assertEqual(self.path('cv:surrogate')['unclassified_reason'], 'purchase_unknown')
        self.assert_hard_passes()

    def test_history_uses_all_orders_and_does_not_invent_lifetime_frequency(self):
        self.order('old', 'c1', when=PURCHASE - 200 * DAY)
        self.order('existing', 'c1')
        self.order('first_unknown', 'c2')
        self.order('first_complete', 'c3', lifetime=True)
        self.order('tie1', 'c4', lifetime=True)
        self.order('tie2', 'c4', lifetime=True)
        self.order('guest', None, lifetime=True)
        self.build()
        self.assertEqual(self.path('existing')['customer_status'], 'existing')
        self.assertEqual(self.path('existing')['observed_order_index'], 2)
        self.assertIsNone(self.path('existing')['order_index'])
        self.assertEqual(self.path('first_unknown')['customer_status'], 'unknown')
        self.assertEqual(self.path('first_complete')['order_index'], 1)
        for key in ['tie1', 'tie2', 'guest']:
            self.assertEqual(self.path(key)['customer_status'], 'unknown')
            self.assertIsNone(self.path(key)['order_index'])
        self.tokens['LIFETIME_HISTORY'] = 'true'
        self.build()
        self.assertEqual(self.path('existing')['order_index'], 2)
        self.assertEqual(self.path('first_unknown')['customer_status'], 'new')
        self.assert_hard_passes()

    def test_estimated_cv_never_proves_real_order_frequency(self):
        self.order('estimated', 'c1', lifetime=True)
        self.order('later', 'c1', lifetime=True, when=PURCHASE + 10)
        self.db.execute("UPDATE n.gp_orders SET order_key_quality='estimated' WHERE order_key='estimated'")
        self.tokens['LIFETIME_HISTORY'] = 'true'
        self.build()
        self.assertIsNone(self.path('estimated')['order_index'])
        self.assertIsNone(self.path('later')['order_index'])
        self.assertEqual(self.path('estimated')['customer_status'], 'unknown')
        self.assertEqual(self.path('later')['customer_status'], 'unknown')
        self.assert_hard_passes()

    def test_pair_support_and_lift_use_different_correct_universes(self):
        self.order('one', 'same_customer', ('X', 'Y', 'X'))
        self.order('two', 'same_customer', ('X',), when=PURCHASE + 100)
        self.order('three', 'c3', ('Y',))
        self.order('offline', 'c4', ('X', 'Y'))
        self.order('partial', 'c5', ('X', None), complete='partial')
        self.order('unknown', 'c6', (), complete='unknown')
        self.order('no_products_viewed', 'c7', ('X',))
        self.event('1a', PURCHASE - 10, 'A', 'same_customer', browser='b1')
        self.event('1b', PURCHASE - 9, 'B', 'same_customer', browser='b1')
        # Same-customer orders legitimately share eligible prior views. For the
        # controlled marginal example, order-ID browser sessions isolate paths.
        self.db.execute("UPDATE n.gp_orders SET customer_key=NULL WHERE order_key IN ('one','two')")
        self.db.execute("UPDATE n.gp_web_events SET customer_key=NULL WHERE event_key IN ('1a','1b')")
        self.event('cv1', PURCHASE, browser='b1', kind='purchase_signal', order='one')
        self.event('2a', PURCHASE + 90, 'A', browser='b2')
        self.event('cv2', PURCHASE + 100, browser='b2', kind='purchase_signal', order='two')
        self.event('3b', PURCHASE - 10, 'B', 'c3', browser='b3')
        self.event('5a', PURCHASE - 10, 'A', 'c5', browser='b5')
        self.event('6a', PURCHASE - 10, 'A', 'c6', browser='b6')
        self.event('7page', PURCHASE - 10, member='c7', browser='b7')
        self.build()
        pair = self.rows("SELECT * FROM m.s_pairs WHERE pair_type='view_purchase' AND window_days=7 AND channel='__all__' AND product_a='A' AND product_b='X'")[0]
        self.assertEqual([pair[c] for c in ['joint_orders','antecedent_orders','consequent_orders','universe_orders']], [2,2,2,3])
        self.assertAlmostEqual(pair['support'], 2/3)
        self.assertAlmostEqual(pair['confidence'], 1)
        self.assertAlmostEqual(pair['lift'], 1.5)
        co = self.rows("SELECT * FROM m.s_pairs WHERE pair_type='co_purchase'")
        self.assertEqual(len(co), 1)
        self.assertEqual([co[0][c] for c in ['joint_orders','antecedent_orders','consequent_orders','universe_orders','window_days']], [2,4,3,5,0])
        self.assertAlmostEqual(co[0]['support'], .4)
        self.assertAlmostEqual(co[0]['lift'], 5/6)
        self.assertEqual(co[0]['customer_status'], '__all__')
        self.assert_hard_passes()

    def test_same_customer_multiple_orders_count_as_orders_not_people(self):
        self.order('first', 'c1', ('A',), when=PURCHASE)
        self.order('second', 'c1', ('A',), when=PURCHASE + 100)
        self.event('pv', PURCHASE - 10, 'A', 'c1')
        self.build()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM m.s_paths WHERE window_days=7').fetchone()[0], 2)
        self.assertEqual(self.db.execute("SELECT joint_orders FROM m.s_pairs WHERE pair_type='view_purchase' AND window_days=7 AND channel='__all__'").fetchone()[0], 2)
        self.assert_hard_passes()

    def test_empty_inputs_are_valid_and_no_zero_denominator_ratios(self):
        self.build()
        self.assert_hard_passes()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM m.s_pairs').fetchone()[0], 0)
        self.persist()
        self.assertEqual([r['status'] for r in self.rows(self.sql('control/publish.sql', 'presto'))], ['validated'])

    def test_release_qa_detects_corruption(self):
        self.order('o', 'c1', ('A','B'))
        self.event('pv', PURCHASE - 10, 'A', 'c1')
        self.build()
        self.assert_hard_passes()
        self.db.execute("UPDATE m.s_pairs SET joint_orders=100 WHERE pair_type='view_purchase'")
        qa = self.qa()
        self.assertEqual(qa['pair_count_bounds']['status'], 'fail')
        self.assertEqual(qa['pair_ratio_consistency']['status'], 'fail')
        self.db.execute('UPDATE m.s_links SET event_time=purchase_time+1 WHERE accepted')
        self.assertEqual(self.qa()['purchase_after_event']['status'], 'fail')
        self.db.execute("UPDATE m.s_summary SET order_amount_sum=999")
        self.assertEqual(self.qa()['summary_reconciliation']['status'], 'fail')
        self.db.execute('INSERT INTO m.s_paths SELECT * FROM m.s_paths LIMIT 1')
        self.assertEqual(self.qa()['duplicate_paths']['status'], 'fail')

    def test_release_qa_detects_missing_pairs_and_wrong_view_keys(self):
        self.order('o', 'c1', ('A','B'))
        self.event('pv', PURCHASE - 10, 'A', 'c1')
        self.build()
        self.db.execute('DELETE FROM m.s_pairs')
        qa = self.qa()
        self.assertEqual(qa['rowcount_gp_pairs']['status'], 'fail')
        self.assertEqual(qa['pair_key_reconciliation']['status'], 'fail')
        self.db.execute("UPDATE m.s_views SET product_key='wrong'")
        self.assertEqual(self.qa()['view_key_reconciliation']['status'], 'fail')

    def test_publish_requires_qa_persisted_artifacts_and_explicit_publish(self):
        self.order('o', 'c1', ('A',))
        self.event('pv', PURCHASE - 10, 'A', 'c1')
        self.build()
        self.persist()
        query = self.sql('control/publish.sql', 'presto')
        self.assertEqual([r['status'] for r in self.rows(query)], ['validated'])
        self.tokens['PUBLISH'] = 'true'
        query = self.sql('control/publish.sql', 'presto')
        self.assertEqual({r['status'] for r in self.rows(query)}, {'validated', 'published'})
        self.db.execute('INSERT INTO m.gp_runs ' + query)
        self.assertEqual(self.rows(query), [])  # sequential retry does not append duplicate commit rows
        self.db.execute('DELETE FROM m.gp_runs')
        self.db.execute("UPDATE m.s_qa_release SET status='fail' WHERE check_id='outcome_partition'")
        self.assertEqual(self.rows(query), [])
        self.db.execute("UPDATE m.s_qa_release SET status='pass' WHERE check_id='outcome_partition'")
        self.db.execute('DELETE FROM m.gp_qa')
        self.assertEqual(self.rows(query), [])

    def test_rerun_is_deterministic_for_same_inputs(self):
        self.order('o', 'c1', ('A','B'))
        self.event('a', PURCHASE - 10, 'A', 'c1')
        self.event('b', PURCHASE - 9, 'B', 'c1')
        self.build()
        before = {stage: self.db.execute(f'SELECT * FROM m.s_{stage} ORDER BY ALL').fetchall()
                  for stage in analysis.OUTPUT_SCHEMAS if stage != 'publish'}
        self.build()
        for stage, rows in before.items():
            self.assertEqual(self.db.execute(f'SELECT * FROM m.s_{stage} ORDER BY ALL').fetchall(), rows, stage)


if __name__ == '__main__':
    unittest.main()
