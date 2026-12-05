from decimal import Decimal

def validate_totals(rows, expected_count, expected_turnover):
    if type(expected_count) is not int or expected_count <= 0:
        raise ValueError('Invalid expected contract count')
    expected = Decimal(str(expected_turnover))
    if not expected.is_finite() or expected <= 0:
        raise ValueError('Invalid expected turnover')
    if len(rows) != expected_count:
        raise ValueError('Contract count mismatch')
    amounts = [Decimal(str(row[-1])) for row in rows.values()]
    if any(not a.is_finite() or a <= 0 for a in amounts):
        raise ValueError('Invalid contract amount')
    if sum(amounts, Decimal(0)) != expected:
        raise ValueError('Turnover mismatch')
    return True
