import io,json
from pathlib import Path
import pyarrow.parquet as pq
from rolling_market import read
URL="https://huggingface.co/datasets/AnkitSanjyal/nepse-market-data/resolve/main/floorsheet/business_date=2026-11-30/part-0.parquet"
def main():
    out={}
    try:
        f=pq.ParquetFile(io.BytesIO(read(URL)))
        out=dict(rows=f.metadata.num_rows,columns=[dict(name=x.name,type=str(x.type)) for x in f.schema_arrow],sample=next(f.iter_batches(batch_size=2)).to_pylist())
    except Exception as e: out={"error":str(e)}
    Path("parquet-schema.json").write_text(json.dumps(out,default=str,indent=2))
if __name__=="__main__": main()
