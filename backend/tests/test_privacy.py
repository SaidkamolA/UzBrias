"""Pseudonyms for the public demo (the API-level check is in test_pipeline.py)."""
from bidrig import privacy


def test_pseudonyms_are_stable_and_keyed():
    a, b = privacy.pseudonym("964535352", b"k1"), privacy.pseudonym("964535352", b"k2")
    assert a == privacy.pseudonym("964535352", b"k1") and a != b and a.startswith("F-")
    assert privacy.mask_text("firma 964535352 yutdi", b"k1") == f"firma {a} yutdi"
