"""Loaders for public procurement sources. Downloads go to data/Uzbek_BRIAS_Data/data/external (not in git)."""
import json
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXTERNAL = ROOT / "data/Uzbek_BRIAS_Data/data/external"
# Some portals reject non-browser clients; no personal data is sent.
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def call(url, body=None, origin=None, tries=4, timeout=120):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET")
    req.add_header("User-Agent", UA)
    req.add_header("Accept", "application/json")
    if origin:
        req.add_header("Origin", origin)
        req.add_header("Referer", origin + "/")
    if body is not None:
        req.add_header("Content-Type", "application/json")
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))
