import csv
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from fairness_frontier import trace_frontier
from lane_study import run_study
from model import read_data
from verification import OBJECTIVE_TOLERANCE


class DecisionStudies(unittest.TestCase):
    def check_archive(self, filename, rows):
        with (ROOT/'evidence'/filename).open(encoding='utf-8', newline='') as stream:
            archive = list(csv.DictReader(stream))
        self.assertEqual(len(archive), len(rows))
        for saved, row in zip(archive, rows):
            self.assertEqual(saved.keys(), row.keys())
            for key, value in row.items():
                if isinstance(value, float):
                    self.assertAlmostEqual(float(saved[key]), value, delta=1e-6, msg=key)
                else:
                    self.assertEqual(saved[key], str(value))

    def test_outages_cover_each_lane_once_and_match_c(self):
        data = read_data(ROOT/'data')
        with TemporaryDirectory() as path:
            rows = run_study(Path(path))
        self.assertCountEqual([(r['source_id'], r['user_id']) for r in rows],
                              [(r['source_id'], r['user_id']) for r in data['lanes']])
        self.assertEqual(len(rows), 82)
        self.assertTrue(all(r['verified'] and abs(r['shortfall_m3']) < 1e-5 for r in rows))
        self.assertTrue(all((r['base_flow_m3'] > 1e-5) == (r['delta_cost'] > OBJECTIVE_TOLERANCE)
                            for r in rows))
        self.assertEqual(sum(r['delta_cost'] > OBJECTIVE_TOLERANCE for r in rows), 27)
        self.assertEqual([i for i, r in enumerate(rows) if r['case_c']], [1])
        self.assertAlmostEqual(rows[1]['delta_cost'], 102.407353, places=5)
        self.check_archive('lane_outages.csv', rows)

    def test_cap_feasibility_convexity_and_endpoints(self):
        with TemporaryDirectory() as path:
            rows = trace_frontier(Path(path))
        archive = json.loads((ROOT/'evidence/fairness_study.json').read_text(encoding='utf-8'))
        self.assertEqual(len(rows), 85)
        self.assertAlmostEqual(rows[0]['cap'], archive['minimum_worst_shortfall_rate'])
        self.assertAlmostEqual(rows[0]['cost_total'], archive['balanced']['cost_total'])
        self.assertAlmostEqual(rows[-1]['cost_total'], archive['baseline']['cost_total'])
        self.assertTrue(all(r['verified'] and abs(r['worst_rate']-r['cap']) < 1e-8 and
                            abs(r['total_shortfall_m3']-137.475) < 1e-5 for r in rows))
        slopes = np.diff([r['cost_total'] for r in rows]) / np.diff([r['cap'] for r in rows])
        self.assertTrue(np.all(slopes < 0))
        self.assertTrue(np.all(np.diff(slopes) >= -1e-5))
        self.check_archive('fairness_frontier.csv', rows)

    def test_reconstructed_faults_include_controls_and_hidden_changes(self):
        from fault_replay import replay
        rows = replay()
        self.assertEqual([r['number'] for r in rows if not r['business_passed']], [1, 3, 5])
        self.assertEqual([r['number'] for r in rows if not r['detected_rows']], [2, 6])
        archive = json.loads((ROOT/'evidence/fault_replay.json').read_text(encoding='utf-8'))
        for row, saved in zip(rows, archive, strict=True):
            self.assertEqual(row['detected_rows'], ['quality:'+row['injected']] if row['injected'] else [])
            self.assertAlmostEqual(row['delta_cost'], saved['delta_cost'], places=6)
            self.assertAlmostEqual(row['max_quality_violation_mg_l'], saved['max_quality_violation_mg_l'], places=6)
        self.assertGreater(rows[-1]['delta_cost'], 0)
