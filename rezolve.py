"""Rezolve Labs integration: managed knowledge base + semantic product search.

Setup (once):
    export REZOLVE_API_KEY=...
    python rezolve.py setup            # creates the knowledge base, uploads catalogue.csv,
                                       # waits until ready, writes rezolve_config.json
    python rezolve.py search "black running shoes" category="running shoes" size=9 price_lte=4000

Run the agent on Rezolve instead of the local search:
    AGENTX_BACKEND=rezolve python evaluate.py --agent agent.py

Every call made here is counted with tools.record_search() by the agent, as the README asks.
Standard library only. Written against the API described in the starter-kit README;
NOT yet run against the live API from this workspace (no network): run `setup` and
`search` once and check the field names in a real response before the demo.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

API = os.environ.get("REZOLVE_API", "https://api.rezolvelabs.com/api/v1")
CONFIG = Path(__file__).with_name("rezolve_config.json")
FIELDS = ("product_id", "title", "brand", "category", "colour", "size", "price", "description")


def _key():
    key = os.environ.get("REZOLVE_API_KEY")
    if not key:
        sys.exit("set REZOLVE_API_KEY")
    return key


def _call(method, path, body=None, files=None):
    url = API + path
    headers = {"X-API-KEY": _key()}
    data = None
    if files:
        boundary = "----agentx" + str(int(time.time() * 1000))
        name, payload = files
        data = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                f"Content-Type: text/csv\r\n\r\n").encode() + payload + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def setup():
    kb = _call("POST", "/developer-platform/knowledge-bases", {"name": "AgentX PS1 catalogue"})["data"]["id"]
    csv_bytes = Path(__file__).with_name("catalogue.csv").read_bytes()
    doc = _call("POST", f"/developer-platform/knowledge-bases/{kb}/documents",
                files=("catalogue.csv", csv_bytes))["data"]["id"]
    for _ in range(60):
        st = _call("GET", f"/developer-platform/knowledge-bases/{kb}/documents/{doc}")["data"]
        if st.get("status") == "ready":
            break
        time.sleep(2)
    CONFIG.write_text(json.dumps({"knowledgeBaseId": kb, "documentId": doc,
                                  "availableFilters": st.get("availableFilters")}, indent=1))
    print("ready:", CONFIG.read_text())


def _normalise(hit):
    """Flatten a search hit into the same dict shape search.py returns."""
    flat = dict(hit)
    for nest in ("metadata", "attributes", "fields", "data"):
        if isinstance(hit.get(nest), dict):
            flat.update(hit[nest])
    p = {f: flat.get(f, "") for f in FIELDS}
    p["product_id"] = flat.get("product_id") or flat.get("id")
    try:
        p["price"] = int(float(p["price"]))
    except (TypeError, ValueError):
        p["price"] = 10 ** 9
    p["size"] = str(p["size"] or "")
    return p


class RezolveSearch:
    """Drop-in search backend for Agent: same call shape as tools.search."""

    def __init__(self, kb=None):
        self.kb = kb or json.loads(CONFIG.read_text())["knowledgeBaseId"]

    def search(self, filters, query="", k=200):
        f = {}
        for key, v in (filters or {}).items():
            if v is None:
                continue
            f["price_lte" if key == "max_price" else key] = v
        body = {"knowledgeBaseId": self.kb, "query": query or " ".join(str(v) for v in f.values()),
                "filters": f, "limit": k}
        data = _call("POST", "/product-discovery/search", body)
        payload = data.get("data", data)
        hits = payload.get("results") or payload.get("hits") or payload.get("items") or []
        out = [_normalise(h) for h in hits]
        self.has_more = bool(payload.get("hasMore"))
        return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "setup":
        setup()
    elif len(sys.argv) > 2 and sys.argv[1] == "search":
        filt = dict(a.split("=", 1) for a in sys.argv[3:])
        if "price_lte" in filt:
            filt["max_price"] = int(filt.pop("price_lte"))
        rs = RezolveSearch()
        for p in rs.search(filt, sys.argv[2], k=10):
            print(p["product_id"], p["price"], p["size"], p["title"])
        print("hasMore:", rs.has_more)
    else:
        print(__doc__)
