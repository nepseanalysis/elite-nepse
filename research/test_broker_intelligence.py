import unittest
from io import StringIO
from broker_intelligence import aggregate, signal
D=["2026-11-25","2026-11-26","2026-11-27"]
def files(duplicate=False):
    return {d:StringIO("date,sn,contract_no,stock_symbol,buyer,seller,quantity,rate,amount\n"+(f"{d},1,{i},TEST,41,16,10,100,1000\n"*(2 if duplicate else 1))) for i,d in enumerate(D)}
class BrokerTests(unittest.TestCase):
    def test_net_and_duplicates(self):
        a=aggregate(files(True),D,True)
        self.assertEqual(sum(x["net_quantity"] for x in a),0)
        self.assertEqual(sum(x["buy_quantity"] for x in a),30)
        self.assertEqual(a[1]["positive_days"],3)
        self.assertEqual(signal(a[1],list(range(100,121))),"BUY_CANDIDATE")
        self.assertEqual(signal(a[0],list(range(121,100,-1))),"SELL_CANDIDATE")
    def test_unconfirmed(self):
        with self.assertRaises(ValueError): aggregate(files(),D)
    def test_missing(self):
        f=files();del f[D[1]]
        with self.assertRaises(ValueError): aggregate(f,D,True)
    def test_insufficient_history(self):
        self.assertIsNone(signal({"net_quantity":30,"positive_days":3},[100]))
if __name__=="__main__": unittest.main()
