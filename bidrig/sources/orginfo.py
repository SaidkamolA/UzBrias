"""Company cards for every bidder (checks C1, C2, D1, D2), from orginfo.uz.

    python -m bidrig.sources.orginfo            # all firms in data/external/shaffof/bids.csv, winners first
    python -m bidrig.sources.orginfo --limit 500

orginfo.uz is an unofficial copy of the state register: use the official register in production.
A card holds the registration date, charter capital, activity code (OKED), phone, address, director and
founders, so it is personal data: it is written to data/external/orginfo.jsonl only (not in git).
Resumable; one firm every ~2 seconds.
"""
import argparse
import html
import json
import re
import time
import urllib.parse
import urllib.request

import pandas as pd

from . import EXTERNAL, UA
from .shaffof_results import OUT

CARDS = EXTERNAL / "orginfo.jsonl"
LABELS = {
    "Ro'yxatdan o'tgan sana": "registered", "Faollik holati": "status", "STIR": "inn",
    "IFUT": "oked", "Ustav fondi": "charter_capital", "Elektron pochta": "email",
    "Telefon raqami": "phone", "Manzili": "address", "Rahbar": "director",
}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def _lines(page):
    page = re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", page))
    return [x.strip() for x in text.splitlines() if x.strip()]


def parse(lines):
    rec = {}
    for i, x in enumerate(lines):
        if x in LABELS and i + 1 < len(lines) and LABELS[x] not in rec:
            rec[LABELS[x]] = lines[i + 1]
    if "Ta'sischilar" in lines:  # founders: a name line followed by "NN.NN %"
        i, founders = lines.index("Ta'sischilar") + 1, []
        while i + 1 < len(lines) and lines[i + 1].endswith("%"):
            founders.append({"name": lines[i], "share": lines[i + 1]})
            i += 2
        rec["founders"] = founders
    return rec


def card(inn):
    page = _get("https://orginfo.uz/uz/search/all/?q=" + urllib.parse.quote(inn))
    m = re.search(r"/uz/organization/[0-9a-f]+/", page)
    if not m:
        return {"inn": inn, "found": False}
    time.sleep(1)
    rec = parse(_lines(_get("https://orginfo.uz" + m.group(0))))
    rec.update({"inn": inn, "found": True, "url": "https://orginfo.uz" + m.group(0)})
    return rec


def load():
    if not CARDS.exists():
        return {}
    out = {}
    for line in CARDS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[str(r["inn"])] = r
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    bids = pd.read_csv(OUT / "bids.csv", dtype={"company_stir": str})
    bids["is_winner"] = bids.is_winner.astype(str).str.lower().isin(["true", "1"])
    order = (bids.groupby("company_stir").is_winner.agg(["sum", "size"])
             .sort_values(["sum", "size"], ascending=False).index.tolist())
    done = set(load())
    todo = [x for x in order if x not in done][: a.limit]
    print(f"{len(order)} firms, {len(done)} done, {len(todo)} to download", flush=True)
    EXTERNAL.mkdir(parents=True, exist_ok=True)
    with open(CARDS, "a", encoding="utf-8") as f:
        for i, inn in enumerate(todo, 1):
            try:
                f.write(json.dumps(card(inn), ensure_ascii=False) + "\n")
                f.flush()
            except Exception as e:  # keep going; retried on the next run
                print(f"{inn}: {e}", flush=True)
            if i % 50 == 0:
                print(f"{i}/{len(todo)}", flush=True)
            time.sleep(1)


if __name__ == "__main__":
    main()
