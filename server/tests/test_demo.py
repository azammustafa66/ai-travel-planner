import tempfile
import unittest
from pathlib import Path

from scripts.demo import walkthrough


class TestDemo(unittest.TestCase):
    def test_walkthrough_uses_real_adapters_and_needs_no_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            stages = walkthrough(Path(directory) / 'demo.db')
            self.assertEqual(
                [v['status'] for v in stages],
                ['choose_destination', 'review', 'complete'],
            )
            result = stages[-1]['report']
            self.assertTrue(result['budget']['within_budget'])
            self.assertEqual(result['budget']['rates'][0]['base'], 'USD')
            self.assertEqual(result['destination'], 'Goa')
            self.assertEqual(len(result['days']), 2)
            self.assertEqual(len(result['sources']), 3)

    def test_visit_references_included_activity(self):
        with tempfile.TemporaryDirectory() as directory:
            report = walkthrough(Path(directory) / 'test.db')[-1]['report']
            for day in report['days']:
                for visit in day['visits']:
                    self.assertTrue(report['activities'][visit['activity']]['name'])
