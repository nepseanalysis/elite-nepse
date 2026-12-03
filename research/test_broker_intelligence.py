import unittest
from io import StringIO
from broker_intelligence import aggregate, signal, rank_flows
D=["2026-11-25","2026-11-26","2026-11-27"]
def files(duplicate=False):
    return {d:StringIO("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"+(f"{d},1,{d.replace('-', '')}{i},TEST,41,16,10,100,1000\n"*(2 if duplicate else 1))) for i,d in enumerate(D)}
class BrokerTests(unittest.TestCase):
    def test_net_and_duplicates(self):
        a=aggregate(files(True),D,True)
        self.assertEqual(sum(x["net_quantity"] for x in a),0)
        self.assertEqual(sum(x["buy_quantity"] for x in a),30)
        self.assertEqual(a[1]["positive_days"],3)
        self.assertIsNone(signal(a[1],list(range(100,121))))
        self.assertEqual(signal(dict(a[1],identity_complete=True),list(range(100,121))),"BUY_CANDIDATE")
        self.assertIsNone(signal(a[0],list(range(121,100,-1))))
        self.assertEqual(signal(dict(a[0],identity_complete=True),list(range(121,100,-1))),"SELL_CANDIDATE")
    def test_unconfirmed(self):
        with self.assertRaises(ValueError): aggregate(files(),D)
    def test_missing(self):
        f=files();del f[D[1]]
        with self.assertRaises(ValueError): aggregate(f,D,True)
    def test_insufficient_history(self):
        self.assertIsNone(signal({"net_quantity":30,"positive_days":3},[100]))
    def test_weighted_prices(self):
        f=files()
        f[D[1]]=StringIO("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"+f"{D[1]},1,202611261,TEST,41,16,20,130,2600\n")
        a=aggregate(f,D,True)
        self.assertEqual(a[1]["average_buy_price"],"115")
        self.assertEqual(a[0]["average_sell_price"],"115")
        self.assertIsNone(a[1]["average_sell_price"])
        self.assertEqual(a[1]["net_quantity"],40)
    def test_empty_session(self):
        f=files()
        f[D[1]]=StringIO("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n")
        with self.assertRaisesRegex(ValueError,"Empty trading session"):
            aggregate(f,D,True)
    def test_contract_date(self):
        f=files()
        f[D[1]]=StringIO("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"+f"{D[1]},1,202611251,TEST,41,16,10,100,1000\n")
        with self.assertRaisesRegex(ValueError,"Contract date mismatch"):
            aggregate(f,D,True)
    def test_identity_quarantine(self):
        f=files()
        for day in D:
            f[day]=StringIO(f[day].getvalue().replace("amount\n","amount,security_id\n").replace("1000\n","1000,2827\n"))
        coverage={}
        self.assertEqual(aggregate(f,D,True,{2827:"TEST"},coverage),[])
        self.assertEqual(coverage["excluded_contracts"],3)
        self.assertEqual(coverage["excluded_turnover_fraction"],"1")
        self.assertFalse(coverage["identity_complete"])
    def test_verified_rankings(self):
        f=files(True)
        for day in D:
            f[day]=StringIO(f[day].getvalue().replace("amount\n","amount,security_id\n").replace("1000\n","1000,579\n"))
        rows=aggregate(f,D,True,{579:"TEST"})
        ranked=rank_flows(rows)
        self.assertEqual([(r["broker"],r["direction"],r["rank"]) for r in ranked],[("41","accumulation",1),("16","distribution",1)])
        self.assertEqual(ranked[0]["average_buy_price"],"100")
        self.assertEqual(ranked[1]["average_sell_price"],"100")
        self.assertEqual(rank_flows([dict(rows[0],identity_complete=False),rows[1]]),[])
        with self.assertRaises(ValueError): rank_flows(rows[:1])
        with self.assertRaises(ValueError): rank_flows(rows+rows)
    def test_rankings_unchecked(self):
        self.assertEqual(rank_flows(aggregate(files(),D,True)),[])
if __name__=="__main__": unittest.main()
