"""SQLite-only logical tests for feed intervals, not TD runtime/DST conversion."""
from pathlib import Path
import sqlite3
import unittest

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / 'assets' / 'evaluation-template'


class PeriodTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.db.row_factory = sqlite3.Row
        self.db.execute("ATTACH DATABASE ':memory:' AS measurement")
        self.db.executescript('''
        CREATE TABLE measurement.feed_applied_intervals (
          scope_key TEXT, deployment_id TEXT, feed_state_id TEXT,
          effective_from BIGINT, effective_to BIGINT, confirmed BOOLEAN);
        CREATE TABLE measurement.paid_touch_events (event_id TEXT, scope_key TEXT, paid_touch_time BIGINT);
        CREATE TABLE measurement.ad_product_daily (
          report_row_id TEXT, scope_key TEXT, report_day_start_utc BIGINT,
          report_day_end_utc BIGINT, cost_micros BIGINT);
        ''')

    def tearDown(self):
        self.db.close()

    def interval(self, dep='d1', state='s1', start=100, end=200, confirmed=True, scope='gads-market1'):
        self.db.execute('INSERT INTO measurement.feed_applied_intervals VALUES (?,?,?,?,?,?)', (scope, dep, state, start, end, confirmed))

    def query(self, filename):
        text = (SQL / filename).read_text().replace('${measurement_database}', 'measurement')
        return [dict(row) for row in self.db.execute(text)]

    def violations(self):
        rows = self.query('validate_intervals.sql')
        self.assertEqual(len(rows), 1)
        return rows[0]['violation_count']

    def touch(self, time, scope='gads-market1'):
        self.db.execute('INSERT INTO measurement.paid_touch_events VALUES (?,?,?)', ('e1', scope, time))
        return self.query('assign_web_touch.sql')[0]

    def day(self, start, end, scope='gads-market1'):
        self.db.execute('INSERT INTO measurement.ad_product_daily VALUES (?,?,?,?,?)', ('r1', scope, start, end, 12000000))
        return self.query('assign_api_day.sql')[0]

    def test_empty_history_stops(self):
        self.assertGreater(self.violations(), 0)

    def test_valid_adjacent_intervals_allow_exact_boundary(self):
        self.interval()
        self.interval('d2', 's2', 200, None)
        self.assertEqual(self.violations(), 0)
        self.assertEqual(self.touch(200)['feed_state_id'], 's2')

    def test_overlapping_intervals_stop(self):
        self.interval()
        self.interval('d2', 's2', 199, 300)
        self.assertGreater(self.violations(), 0)

    def test_duplicate_deployment_stops(self):
        self.interval()
        self.interval()
        self.assertGreater(self.violations(), 0)

    def test_null_blank_or_reversed_stops(self):
        for patch in ({'scope': ''}, {'dep': None}, {'state': ' '}, {'start': None}, {'start': 200, 'end': 200}, {'confirmed': None}):
            with self.subTest(patch=patch):
                self.db.execute('DELETE FROM measurement.feed_applied_intervals')
                self.interval(**patch)
                self.assertGreater(self.violations(), 0)

    def test_scopes_do_not_overlap(self):
        self.interval()
        self.interval('d2', 's2', 100, 200, scope='gads-market2')
        self.assertEqual(self.violations(), 0)
        self.assertEqual(self.touch(150, scope='gads-market2')['feed_state_id'], 's2')

    def test_start_is_inclusive(self):
        self.interval()
        self.assertEqual(self.touch(100)['deployment_id'], 'd1')

    def test_end_is_exclusive(self):
        self.interval()
        self.assertEqual(self.touch(200)['feed_period_status'], 'unknown')

    def test_unconfirmed_is_not_imputed(self):
        self.interval(confirmed=False)
        self.assertEqual(self.violations(), 0)
        self.assertEqual(self.touch(150)['feed_period_status'], 'unknown')

    def test_gap_remains_unknown(self):
        self.interval()
        self.interval('d2', 's2', 300, None)
        self.assertEqual(self.touch(250)['feed_period_status'], 'unknown')

    def test_daily_full_interval_assigns_once(self):
        self.interval()
        got = self.day(100, 200)
        self.assertEqual(got['feed_state_id'], 's1')
        self.assertEqual(got['feed_period_status'], 'confirmed_full_day')
        self.assertEqual(got['cost_micros'], 12000000)

    def test_daily_mid_period_switch_is_not_prorated(self):
        self.interval()
        self.interval('d2', 's2', 200, None)
        got = self.day(150, 250)
        self.assertEqual(got['feed_period_status'], 'mixed_or_unknown')
        self.assertIsNone(got['feed_state_id'])
        self.assertEqual(got['cost_micros'], 12000000)

    def test_daily_unknown_partial_gap_is_not_assigned(self):
        self.interval()
        self.assertEqual(self.day(99, 200)['feed_period_status'], 'mixed_or_unknown')

    def test_variable_day_length_uses_supplied_boundaries(self):
        # Boundary conversion is upstream. A 23-hour day is deliberately supplied.
        self.interval(start=1000, end=1000 + 23 * 3600)
        self.assertEqual(self.day(1000, 1000 + 23 * 3600)['feed_period_status'], 'confirmed_full_day')

    def test_touch_assignment_does_not_use_conversion_timestamp(self):
        sql = (SQL / 'assign_web_touch.sql').read_text()
        self.assertIn('e.paid_touch_time >= d.effective_from', sql)
        self.assertNotIn('e.conversion_time', sql)

    def test_search_term_queries_do_not_select_product_id_or_keyword_segments(self):
        root = ROOT / 'assets' / 'google-ads-import' / 'queries'
        for filename in ('shopping_terms_daily.gaql', 'pmax_terms_daily.gaql'):
            query = (root / filename).read_text()
            self.assertNotIn('product_item_id', query)
            self.assertNotIn('segments.keyword', query)
        self.assertIn('product_item_id', (root / 'product_daily.gaql').read_text())


if __name__ == '__main__':
    unittest.main()
