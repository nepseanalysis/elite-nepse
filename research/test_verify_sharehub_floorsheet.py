import json
import unittest
from unittest.mock import patch

from verify_sharehub_floorsheet import cross_check, fetch_contracts


DAY = "2026-12-03"
SYMBOL = "ICFCD89"
CONTRACT = "2026120301000001"
TRADE = {
    "contractId": int(CONTRACT), "symbol": SYMBOL, "businessDate": DAY + "T00:00:00Z",
    "buyerMemberId": "41", "sellerMemberId": "16", "contractQuantity": 10,
    "contractRate": "100.01", "contractAmount": "1000.10", "tradeTime": DAY + "T14:00:00Z",
}
RECOVERED = {
    "contract_no": CONTRACT, "date": DAY, "security_id": "9327", "buyer": "41",
    "seller": "16", "quantity": "10", "rate": "100.01", "amount_npr": "1000.10",
    "symbol_approved": "False",
}


def response(content, *, page=1, total=1, more=False):
    return json.dumps({
        "success": True,
        "data": {"pageIndex": page, "totalItems": total, "content": content, "hasNext": more},
    }).encode()


class ShareHubVerificationTests(unittest.TestCase):
    @patch("verify_sharehub_floorsheet.subprocess.check_output")
    def test_matches_exact_trade_without_approving_identity(self, request):
        request.return_value = response([TRADE])
        matches = cross_check([RECOVERED], {"9327": SYMBOL}, max_pages=1)
        self.assertEqual(matches[0]["sharehub_symbol"], SYMBOL)
        self.assertEqual(matches[0]["symbol_approved"], "False")
        self.assertIn(f"date={DAY}&symbol={SYMBOL}", request.call_args.args[0][-1])

    @patch("verify_sharehub_floorsheet.subprocess.check_output")
    def test_rejects_wrong_session_and_amount(self, request):
        request.return_value = response([{**TRADE, "businessDate": "2026-12-04T00:00:00Z"}])
        with self.assertRaisesRegex(ValueError, "Unexpected contract"):
            cross_check([RECOVERED], {"9327": SYMBOL}, max_pages=1)
        request.return_value = response([{**TRADE, "contractAmount": "1000.09"}])
        with self.assertRaisesRegex(ValueError, "differs in amount_npr"):
            cross_check([RECOVERED], {"9327": SYMBOL}, max_pages=1)

    @patch("verify_sharehub_floorsheet.subprocess.check_output")
    def test_pagination_checks_completeness_and_uniqueness(self, request):
        second = {**TRADE, "contractId": int(CONTRACT) + 1}
        first_page = response([TRADE], total=2, more=True)
        request.side_effect = [first_page, response([second], page=2, total=2)]
        self.assertEqual(len(fetch_contracts(DAY, SYMBOL, max_pages=2)), 2)
        request.side_effect = [first_page, response([TRADE], page=2, total=2)]
        with self.assertRaisesRegex(ValueError, "Unexpected contract"):
            fetch_contracts(DAY, SYMBOL, max_pages=2)
        request.side_effect = [response([TRADE], total=2)]
        with self.assertRaisesRegex(ValueError, "Incomplete rows"):
            fetch_contracts(DAY, SYMBOL, max_pages=2)
