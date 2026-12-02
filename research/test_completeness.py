import unittest
from completeness import validate_totals

class CompletenessTests(unittest.TestCase):
    def test_match(self):
        self.assertTrue(validate_totals({'a': ('100.10',), 'b': ('200.20',)}, 2, '300.30'))
    def test_count(self):
        with self.assertRaisesRegex(ValueError, 'count mismatch'):
            validate_totals({'a': ('300',)}, 2, '300')
    def test_turnover(self):
        with self.assertRaisesRegex(ValueError, 'Turnover mismatch'):
            validate_totals({'a': ('300',)}, 1, '300.01')
    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            validate_totals({'a': ('NaN',)}, 1, '300')
    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            validate_totals({}, 0, '300')
