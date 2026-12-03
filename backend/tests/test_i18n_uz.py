"""The Uzbek UI dictionary uses the new Latin alphabet draft: ş ç ó ğ instead of sh ch o‘ g‘."""
import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "frontend" / "src"
FILES = [WEB / "i18n" / "uz.ts", WEB / "lib" / "datatext.ts"]


def test_uz_new_latin_alphabet():
    bad = []
    for f in FILES:
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if line.lstrip().startswith(("*", "//", "/*")):
                continue
            for m in re.finditer(r"[OoGg][‘ʻ`'](?=[a-z])", line):
                bad.append(f"{f.name}:{i}: {m.group(0)!r}")
    assert not bad, "\n".join(bad)
    uz = FILES[0].read_text(encoding="utf-8")
    assert all(ch in uz for ch in "şçóğ")


def test_uz_dictionary_has_every_key():
    ru = (WEB / "i18n" / "ru.ts").read_text(encoding="utf-8")
    uz = (WEB / "i18n" / "uz.ts").read_text(encoding="utf-8")
    keys = lambda s: set(re.findall(r"^\s*'([a-z0-9_.]+)':", s, flags=re.M))  # noqa: E731
    assert keys(ru) == keys(uz)
