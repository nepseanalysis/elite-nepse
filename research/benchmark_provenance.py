import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit
from decimal import Decimal

def verify_evidence(source, registry, root):
    provider=registry.get(source.get("origin"))
    if not isinstance(provider,dict) or provider.get("approved") is not True or not provider.get("permission_reference"):
        raise ValueError("Provider not approved")
    if urlsplit(source["url"]).hostname != provider.get("hostname"):
        raise ValueError("Provider host mismatch")
    root=Path(root).resolve()
    path=(root/source["evidence_file"]).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Evidence path outside archive")
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=source.get("sha256"):
        raise ValueError("Evidence hash mismatch")
    item=json.loads(raw,parse_float=Decimal)
    for key in ("date","scope","contract_count"):
        if item.get(key)!=source.get(key):
            raise ValueError("Evidence field mismatch: "+key)
    if Decimal(str(item["turnover"]))!=Decimal(str(source["turnover"])):
        raise ValueError("Evidence turnover mismatch")
    return True
