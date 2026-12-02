import io,json
from pathlib import Path
import pyarrow.parquet as pq
from rolling_market import read
from recover_floorsheet import parquet_csv, normalize, reconcile
from audit_floorsheet import BASE
from decimal import Decimal
URL="https://huggingface.co/datasets/AnkitSanjyal/nepse-market-data/resolve/main/floorsheet/business_date=2026-11-30/part-0.parquet"
def main():
    out={}
    try:
        f=pq.ParquetFile(io.BytesIO(read(URL)))
        out=dict(rows=f.metadata.num_rows,columns=[dict(name=x.name,type=str(x.type)) for x in f.schema_arrow],sample=next(f.iter_batches(batch_size=2)).to_pylist())
        day="2026-11-30"
        alt=normalize(parquet_csv(read(URL),day),day)
        primary=normalize(read(BASE+"data/floorsheet/floorsheet_2026-12-01.csv"),day,True)
        def totals(rows):
            return dict(contracts=len(rows),quantity=sum(int(v[5]) for v in rows.values()),turnover=str(sum(Decimal(v[7]) for v in rows.values())))
        out["reconciliation"]=dict(secondary=totals(alt),primary=totals(primary),missing_from_primary=len(alt.keys()-primary.keys()),missing_from_secondary=len(primary.keys()-alt.keys()),conflicting=sum(alt[k]!=primary[k] for k in alt.keys()&primary.keys()),exact_match=alt==primary,officially_verified=False)
    except Exception as e: out["error"]=str(e)
    Path("parquet-schema.json").write_text(json.dumps(out,default=str,indent=2))
if __name__=="__main__": main()
