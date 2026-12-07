"""Official Console/API mapping contracts, no external requests."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
import pbp_model as model
import policy_api as api


class RegionTests(unittest.TestCase):
    def setUp(self):
        self.registry = json.loads((ROOT / 'assets/regions.json').read_text(encoding='utf-8'))
        self.plan = model.load_plan(ROOT / 'examples/sample-plan.json')

    def test_all_official_regions_and_aliases_match_model_and_transport(self):
        expected = {}
        for item in self.registry['regions']:
            expected[item['id']] = item['api_host']
            expected.update({alias: item['api_host'] for alias in item['aliases']})
        self.assertEqual(expected, api.HOSTS)
        self.assertEqual(set(expected), set(model.REGIONS))
        self.assertEqual(len(set(expected.values())), 4)
        self.assertEqual(self.registry['source'], 'https://docs.treasure.ai/apis/endpoints/endpoints#treasure-console-urls')

    def test_console_standard_and_v5_urls(self):
        expected = {
            'us01': ['https://console.us01.treasuredata.com', 'https://console-next.us01.treasuredata.com'],
            'eu01': ['https://console.eu01.treasuredata.com', 'https://console-next.eu01.treasuredata.com'],
            'ap02': ['https://console.ap02.treasuredata.com', 'https://console-next.ap02.treasuredata.com'],
            'ap01': ['https://console.treasuredata.co.jp', 'https://console-next.treasuredata.co.jp'],
        }
        self.assertEqual({item['id']: item['console_urls'] for item in self.registry['regions']}, expected)

    def test_official_japan_notations_have_same_host_but_distinct_plan_digest(self):
        for region in ('ap01', 'co.jp'):
            self.plan['target']['region'] = region
            model.validate_plan(self.plan)
            self.assertEqual(api.preview(self.plan)['api_base'], 'https://api.treasuredata.co.jp')
        alias_digest = model.plan_digest(self.plan)
        self.plan['target']['region'] = 'ap01'
        self.assertNotEqual(alias_digest, model.plan_digest(self.plan))  # never normalize an approved plan silently

    def test_undocumented_regions_and_urls_are_refused_before_network(self):
        with patch('urllib.request.build_opener', side_effect=AssertionError('no network')):
            for value in ('jp01', 'ap03', 'https://console.treasuredata.co.jp', 'attacker.invalid'):
                with self.subTest(region=value):
                    self.plan['target']['region'] = value
                    with self.assertRaises(ValueError):
                        model.validate_plan(self.plan)
                    with self.assertRaises(api.PolicyError):
                        api.APIClient(value)


if __name__ == '__main__':
    unittest.main()
