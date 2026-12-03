"""Stable pseudonyms for firms when the public demo shows risk scores.

The repository is public. Procurement records are public too, but a real company name next to
"cartel group" is an accusation without proof. With UZBRIAS_PUBLIC_DEMO=1 the app replaces every
firm tax ID and name by a pseudonym such as F-3K9Q2A, consistently across lots, bids, groups and texts.

The key lives in UZBRIAS_PSEUDONYM_KEY or in .pseudonym_key (git-ignored); without the key the
pseudonyms cannot be reversed by guessing tax IDs.
"""
import base64
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KEY_FILE = ROOT / ".pseudonym_key"
STIR = re.compile(r"\b[2-9]\d{8}\b")  # tax ID (9 digits); 8xx / 9xx are the synthetic set's buyers and firms


def enabled():
    return os.environ.get("UZBRIAS_PUBLIC_DEMO", "").lower() in ("1", "true", "yes")


def _key():
    env = os.environ.get("UZBRIAS_PSEUDONYM_KEY")
    if env:
        return env.encode()
    if not KEY_FILE.exists():
        KEY_FILE.write_text(secrets.token_hex(32), encoding="utf-8")
    return KEY_FILE.read_text(encoding="utf-8").strip().encode()


def pseudonym(stir, key=None):
    if stir is None or str(stir) in ("", "nan", "None"):
        return stir
    digest = hmac.new(key or _key(), str(stir).strip().encode(), hashlib.sha256).digest()
    return "F-" + base64.b32encode(digest)[:6].decode()


def mask_text(text, key=None, names=None):
    """Replace tax IDs and known firm names inside free text."""
    if not isinstance(text, str):
        return text
    key = key or _key()
    for name, stir in (names or {}).items():
        if name and len(name) > 3:
            text = text.replace(name, pseudonym(stir, key))
    return STIR.sub(lambda m: pseudonym(m.group(0), key), text)
