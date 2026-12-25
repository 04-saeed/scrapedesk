"""Character encodings: find out how a text file is written, and read it that way."""

from __future__ import annotations

import codecs
import io
from dataclasses import dataclass
from pathlib import Path

from app.files.errors import FileProblem

CHUNK = 4 * 1024 * 1024
SAMPLE = 256 * 1024

# What the dashboard offers in its list of encodings (anything else Python knows can be typed in).
COMMON = [("utf-8", "UTF-8"), ("cp1252", "Windows-1252 (Western European)"), ("cp1256", "Windows-1256 (Arabic)"),
          ("iso8859_6", "ISO-8859-6 (Arabic)"), ("cp1251", "Windows-1251 (Cyrillic)"),
          ("cp1250", "Windows-1250 (Central European)"), ("cp1253", "Windows-1253 (Greek)"),
          ("cp1254", "Windows-1254 (Turkish)"), ("latin-1", "ISO-8859-1 (Latin-1)"), ("utf-16", "UTF-16"),
          ("gb18030", "GB18030 (Chinese)"), ("big5", "Big5 (Chinese)"), ("shift_jis", "Shift JIS (Japanese)"),
          ("euc_kr", "EUC-KR (Korean)")]

_BOMS = [(codecs.BOM_UTF32_LE, "utf-32"), (codecs.BOM_UTF32_BE, "utf-32"), (codecs.BOM_UTF8, "utf-8-sig"),
         (codecs.BOM_UTF16_LE, "utf-16"), (codecs.BOM_UTF16_BE, "utf-16")]  # the 32-bit marks start like the 16-bit ones


@dataclass(frozen=True)
class Encoding:
    name: str  # a name Python's open() accepts
    how: str  # why: "chosen", "byte order mark", "valid UTF-8", "plain ASCII", "guessed", "fallback"

    @property
    def label(self) -> str:
        shown = dict(COMMON).get(self.name, self.name)
        return {"chosen": f"{shown} (your choice)", "byte order mark": f"{shown} (marked in the file)",
                "valid UTF-8": "UTF-8", "plain ASCII": "plain text (ASCII)", "guessed": f"{shown} (a guess)",
                "fallback": f"{shown} (a guess: nothing else fit)"}.get(self.how, shown)


def check_name(name: str) -> str:
    """The Python codec name for a name the person typed, or FileProblem if it is not a text encoding."""
    try:
        info = codecs.lookup(name.strip())
    except LookupError:
        raise FileProblem(f"'{name}' is not an encoding ScrapeDesk knows. Choose one from the list, for example "
                          "UTF-8 or Windows-1256.", "option") from None
    if not getattr(info, "_is_text_encoding", True):
        raise FileProblem(f"'{name}' is not a text encoding.", "option")
    return info.name


def chosen(name: str) -> Encoding:
    return Encoding(check_name(name), "chosen")


def utf8_error_at(path: Path) -> int | None:
    """Where the first byte is that UTF-8 can't read, or None if the whole file is valid UTF-8."""
    decoder = codecs.getincrementaldecoder("utf-8")("strict")
    offset = 0
    with open(path, "rb") as handle:
        while chunk := handle.read(CHUNK):
            try:
                decoder.decode(chunk)
            except UnicodeDecodeError as error:
                return offset + error.start
            offset += len(chunk)
    try:
        decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        return max(offset - 3, 0)
    return None


def _window(path: Path, around: int) -> bytes:
    """A sample that includes the first bytes and the place where UTF-8 failed (the first screenful may be
    plain ASCII while the accented letters come later)."""
    with open(path, "rb") as handle:
        head = handle.read(SAMPLE)
        handle.seek(max(around - SAMPLE // 2, 0))
        middle = handle.read(SAMPLE)
    return head + b"\n" + middle


def detect(path: Path) -> Encoding:
    with open(path, "rb") as handle:
        head = handle.read(64)
    for mark, name in _BOMS:
        if head.startswith(mark):
            return Encoding(name, "byte order mark")
    if len(head) >= 8 and (head[1::2].count(0) >= len(head) // 4 or head[0::2].count(0) >= len(head) // 4):
        return Encoding("utf-16-le" if head[1::2].count(0) > head[0::2].count(0) else "utf-16-be", "guessed")
    bad = utf8_error_at(path)
    if bad is None:
        with open(path, "rb") as handle:
            ascii_only = handle.read(SAMPLE).isascii()
        return Encoding("utf-8", "plain ASCII" if ascii_only and path.stat().st_size <= SAMPLE else "valid UTF-8")
    return _guess(_window(path, bad))


# Single-byte encodings for Latin letters. A guess cannot tell them apart reliably (they share almost every letter), so
# a guess inside this family becomes Windows-1252 - the common one - unless the bytes can't be Windows-1252. The person
# can always choose another encoding, and the dashboard says that it was a guess.
LATIN_FAMILY = {"cp1250", "cp1252", "iso8859-1", "iso8859-2", "iso8859-15", "mac-roman"}
_UNDEFINED_IN_CP1252 = bytes([0x81, 0x8D, 0x8F, 0x90, 0x9D])


def _fits_cp1252(sample: bytes) -> bool:
    return not any(byte in sample for byte in _UNDEFINED_IN_CP1252)


def _guess(sample: bytes) -> Encoding:
    try:
        from charset_normalizer import from_bytes

        best = from_bytes(sample, cp_isolation=None).best()
        found = best.encoding if best else None
    except Exception:  # a guess that fails is no reason to stop
        found = None
    if found:
        try:
            name = codecs.lookup(found).name
        except LookupError:
            name = ""
        if name in ("ascii", "utf-8"):
            name = ""  # the file is not valid UTF-8, so this can't be it
        elif name in LATIN_FAMILY and _fits_cp1252(sample):
            name = "cp1252"  # these differ in a handful of letters; Windows-1252 is what most programs write
        if name:
            return Encoding(name, "guessed")
    return Encoding("cp1252", "fallback")


def open_text(path: Path, encoding: Encoding | str) -> io.TextIOWrapper:
    """The file as text. Bytes that don't fit the encoding become the replacement character instead of stopping."""
    name = encoding.name if isinstance(encoding, Encoding) else check_name(encoding)
    return io.TextIOWrapper(open(path, "rb"), encoding=name, errors="replace", newline="")


def read_sample(path: Path, encoding: Encoding | str, max_bytes: int = SAMPLE) -> str:
    """The start of the file as text (cut at a whole line, so a row is never half-read)."""
    name = encoding.name if isinstance(encoding, Encoding) else check_name(encoding)
    with open(path, "rb") as handle:
        raw = handle.read(max_bytes)
    text = codecs.getincrementaldecoder(name)("replace").decode(raw, final=False)
    if text.startswith("\ufeff"):
        text = text[1:]
    if len(raw) == max_bytes and "\n" in text:
        text = text[: text.rfind("\n") + 1]
    return text
