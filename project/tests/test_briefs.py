import hashlib
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from briefs import make_brief, read


class Briefs(unittest.TestCase):
    def test_briefs_are_reproducible_and_link_to_evidence(self):
        for case, expected in {
            'B': ('137.475', 'u06', 'u11', '2474.5500'),
            'C': ('src4 → u06', '6113.9522', '+102.4074'),
            'D1': ('u03', 'minimum_service_rate', '1.2'),
            'D2': ('u03', '683.82', '0.00'),
            'E': ('46.6814', 'quality:u12:tds', '7 项', 'after/verification.json')
        }.items():
            with self.subTest(case=case):
                out = ROOT/'outputs'/case
                log, checks = read(out/'run_log.json'), read(out/'verification.json')
                diagnosis = read(out/'diagnosis.json') if case == 'E' else None
                text = make_brief(case, log, checks, diagnosis)
                self.assertEqual(hashlib.sha256(text.encode()).hexdigest(),read(ROOT/'evidence/brief_digests.json')[case])
                self.assertEqual([s for s in text.splitlines() if s.startswith('# ')],
                                 ['# 场景与结论', '# 数值或失败证据', '# 处置与复验'])
                for snippet in (*expected, 'verification.json', 'run_log.json'):
                    self.assertIn(snippet, text)
                self.assertNotIn('```json', text)

    def test_unresolved_does_not_report_old_patch(self):
        out = ROOT/'outputs/E'
        log = read(out/'run_log.json')
        log.update(status='unresolved', diagnostic_errors=[{'error_type': 'ValueError'}])
        first = read(out/'before/verification.json')
        text = make_brief('E', log, {'before': first})
        self.assertIn('尚未修复', text)
        self.assertNotIn('after/', text)
        self.assertNotIn('7 项', text)

    def test_solver_failure_has_no_spurious_conclusion(self):
        log = read(ROOT/'outputs/B/run_log.json')
        log['status'] = 'verification_failed'
        text = make_brief('B', log, {'ipm': {'passed': False, 'status': 'solver_failed'}})
        self.assertIn('solver_failed', text)
        self.assertNotIn('均达标', text)
