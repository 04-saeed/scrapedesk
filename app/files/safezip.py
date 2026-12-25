"""ZIP and gzip files, read without trusting them.

A ZIP is never "extracted": nothing is ever written to a path that comes from the archive. The one file the person
chose is copied, with a limit on how much, into a file ScrapeDesk named itself. What is checked before and while:

* the number of entries the archive claims, read from its end-of-directory record BEFORE Python builds a list of
  them (an archive that claims millions of entries would otherwise cost gigabytes just to open);
* entries that overlap (many names that all point at the same packed bytes - the way a "zip quine" or an overlapping
  zip bomb is made), and the same name listed twice;
* names that are a path trick: "..", an absolute path, a drive letter, a backslash, a control character, a link;
* encrypted entries and compression methods Python can't read;
* how big an entry says it is, how much it expands compared with its packed size, and - while copying - how many
  bytes really come out. The declared sizes are never trusted on their own.

gzip (.gz) gets the same size and expansion limits.
"""

from __future__ import annotations

import gzip
import os
import re
import secrets
import struct
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from app.files.errors import FileProblem
from app.files.limits import RATIO_FLOOR, Limits, megabytes

CHUNK = 1024 * 1024
SYMLINK = 0o120000
MAX_DIRECTORY_BYTES = 16 * 1024 * 1024  # the archive's list of entries; a real one is a few hundred KB at most
SUPPORTED_COMPRESSION = {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA}

KINDS = {".csv": "csv", ".tsv": "csv", ".tab": "csv", ".txt": "csv", ".dat": "csv", ".psv": "csv",
         ".xlsx": "xlsx", ".xlsm": "xlsx", ".xls": "xls", ".json": "json", ".geojson": "json", ".jsonl": "jsonl",
         ".ndjson": "jsonl", ".xml": "xml", ".pdf": "pdf", ".zip": "zip", ".gz": "gzip", ".html": "html", ".htm": "html"}


# Endings of files that are never a table. A ZIP holding only these is not offered as "choose a file": it has none.
NOT_DATA = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff", ".webp", ".svg", ".ico", ".heic", ".doc", ".docx",
            ".odt", ".rtf", ".ppt", ".pptx", ".odp", ".ods", ".xls", ".rar", ".7z", ".tar", ".bz2", ".xz", ".tgz", ".exe",
            ".dll", ".msi", ".bat", ".cmd", ".sh", ".js", ".py", ".css", ".mp3", ".mp4", ".mov", ".avi", ".mkv", ".wav",
            ".md", ".html", ".htm", ".log"}


def kind_from_name(name: str) -> str:
    return KINDS.get(PurePosixPath(name.lower()).suffix, "")


def never_data(name: str) -> bool:
    return PurePosixPath(name.lower()).suffix in NOT_DATA


@dataclass
class Member:
    index: int  # position in the archive: the way a member is chosen internally (names can repeat)
    name: str
    size: int  # as declared
    packed: int
    kind: str  # guessed from the name
    problem: str = ""  # why it can't be used; empty if it can

    @property
    def usable(self) -> bool:
        return not self.problem


# ---------------------------------------------------------------- the archive's own directory

def _tail(path: Path, size: int) -> tuple[bytes, int]:
    start = max(0, size - 65_557 - 20)  # the end record, its longest comment, and the 64-bit locator before it
    with open(path, "rb") as handle:
        handle.seek(start)
        return handle.read(), start


def entry_count(path: Path) -> int:
    """How many entries the archive says it has, read from its end record without opening the archive."""
    size = path.stat().st_size
    tail, start = _tail(path, size)
    at = tail.rfind(b"PK\x05\x06")
    if at < 0 or len(tail) - at < 22:
        raise FileProblem("This file looks like a ZIP, but its directory is missing or broken.", "damaged")
    _, _, _, _, total, directory_size, directory_offset, _ = struct.unpack("<4sHHHHIIH", tail[at:at + 22])
    if total == 0xFFFF or directory_offset == 0xFFFFFFFF or directory_size == 0xFFFFFFFF:  # the 64-bit form
        locator = tail[max(0, at - 20):at]
        if len(locator) == 20 and locator[:4] == b"PK\x06\x07":
            record_offset = struct.unpack("<Q", locator[8:16])[0]
            with open(path, "rb") as handle:
                handle.seek(record_offset)
                record = handle.read(56)
            if len(record) == 56 and record[:4] == b"PK\x06\x06":
                total = struct.unpack("<Q", record[32:40])[0]
                directory_size = struct.unpack("<Q", record[40:48])[0]
                directory_offset = struct.unpack("<Q", record[48:56])[0]
    if directory_offset + directory_size > size or directory_size > MAX_DIRECTORY_BYTES:
        raise FileProblem("This ZIP's directory is larger than the file itself, so the file is damaged or was "
                          "built to cause trouble. ScrapeDesk did not open it.", "unsafe")
    return total


def _name_problem(name: str) -> str:
    """Why a name inside an archive is refused ('' if it is fine). Names are only ever shown, never used as paths,
    so this is about not choosing something the person - or another program - would take for a different place."""
    if not name or name.endswith("/"):
        return "folder"
    if len(name) > 1000 or any(len(part) > 255 for part in name.split("/")):
        return "its name is too long"
    if re.search(r"[\x00-\x1f\x7f]", name):
        return "its name has control characters"
    if "\\" in name:
        return "its name uses a backslash (a path that means something else on Windows)"
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        return "its name is an absolute path"
    if ".." in PurePosixPath(name).parts:
        return "its name climbs out of the folder (..)"
    return ""


def _member_problem(info: zipfile.ZipInfo, limits: Limits) -> str:
    # Check the literal directory entry before ZipInfo normalizes Windows
    # separators or truncates a name at a NUL.
    problem = _name_problem(info.orig_filename)
    if problem:
        return problem
    if info.flag_bits & 0x1:
        return "it is password-protected"
    if (info.external_attr >> 16) & 0o170000 == SYMLINK:
        return "it is a link to another file"
    if info.compress_type not in SUPPORTED_COMPRESSION:
        return "it uses a compression method that can't be read"
    if info.file_size > limits.unpacked_bytes:
        return f"it unpacks to more than the limit of {megabytes(limits.unpacked_bytes)} (MAX_UNPACKED_MB)"
    if info.file_size > RATIO_FLOOR and info.file_size > max(info.compress_size, 1) * limits.ratio:
        return f"it expands more than {limits.ratio} times (MAX_COMPRESSION_RATIO): it looks like a zip bomb"
    return ""


def _open(path: Path, limits: Limits) -> zipfile.ZipFile:
    count = entry_count(path)
    if count > limits.archive_members:
        raise FileProblem(f"This ZIP lists {count:,} files, more than the limit of {limits.archive_members:,} "
                          "(MAX_ARCHIVE_MEMBERS). ScrapeDesk did not open it.", "unsafe")
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, NotImplementedError, OSError, ValueError, EOFError, struct.error) as error:
        raise FileProblem(f"This ZIP can't be read: {error}", "damaged") from error


def _check_layout(infos: list[zipfile.ZipInfo]) -> None:
    """Entries that share bytes, or share a name, mean an archive built to trick a reader."""
    ordered = sorted(infos, key=lambda info: info.header_offset)
    for before, after in zip(ordered, ordered[1:]):
        if after.header_offset < before.header_offset + 30 + before.compress_size:
            raise FileProblem("This ZIP's entries overlap (several names share the same stored bytes), which is how "
                              "a zip bomb is built. ScrapeDesk did not open it.", "unsafe")
    seen: set[str] = set()
    for info in infos:
        if info.filename in seen and not info.filename.endswith("/"):
            raise FileProblem(f"This ZIP lists the name '{info.filename}' more than once, so it is unclear which "
                              "file is meant. ScrapeDesk did not open it.", "unsafe")
        seen.add(info.filename)


def list_members(path: Path, limits: Limits | None = None) -> list[Member]:
    """The files in a ZIP, with a reason next to each one that can't be used. Raises for an archive that is
    refused as a whole."""
    limits = limits or Limits.current()
    with _open(path, limits) as archive:
        infos = archive.infolist()
        _check_layout(infos)
        members = []
        for index, info in enumerate(infos):
            if info.filename.endswith("/"):
                continue
            members.append(Member(index, info.orig_filename, info.file_size, info.compress_size,
                                  kind_from_name(info.filename), _member_problem(info, limits)))
        return members


def check_container(path: Path, limits: Limits | None = None) -> list[str]:
    """For files that are ZIPs inside (an Excel workbook): refuse the same tricks, and a workbook that unpacks to
    more than the limit in total. Returns the names of its parts."""
    limits = limits or Limits.current()
    with _open(path, limits) as archive:
        infos = archive.infolist()
        _check_layout(infos)
        total = 0
        for info in infos:
            if info.flag_bits & 0x1:
                raise FileProblem("This file is password-protected. ScrapeDesk can't read protected files; save an "
                                  "unprotected copy.", "password")
            total += info.file_size
            if info.file_size > RATIO_FLOOR and info.file_size > max(info.compress_size, 1) * limits.ratio:
                raise FileProblem(f"A part of this file expands more than {limits.ratio} times (MAX_COMPRESSION_RATIO): "
                                  "it looks like a zip bomb. ScrapeDesk did not read it.", "unsafe")
        if total > limits.unpacked_bytes:
            raise FileProblem(f"This file unpacks to {megabytes(total)}, more than the limit of "
                              f"{megabytes(limits.unpacked_bytes)} (MAX_UNPACKED_MB). ScrapeDesk did not read it.",
                              "too_large")
        return [info.filename for info in infos]


# ---------------------------------------------------------------- copying one thing out, with limits

def _new_file(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"unpacked-{secrets.token_hex(8)}.bin"  # a name ScrapeDesk chose; nothing from the archive


def _copy(source, target: Path, limits: Limits, packed: int, what: str) -> int:
    """Copy `source` into a new file, stopping at the size limit and at an expansion that is too large."""
    total = 0
    try:
        with open(target, "wb") as out:
            while chunk := source.read(CHUNK):
                total += len(chunk)
                if total > limits.unpacked_bytes:
                    raise FileProblem(f"{what} unpacks to more than the limit of {megabytes(limits.unpacked_bytes)} "
                                      "(MAX_UNPACKED_MB). The import was stopped.", "too_large")
                if total > RATIO_FLOOR and total > max(packed, 1) * limits.ratio:
                    raise FileProblem(f"{what} expands more than {limits.ratio} times (MAX_COMPRESSION_RATIO): it "
                                      "looks like a bomb. The import was stopped.", "unsafe")
                out.write(chunk)
    except FileProblem:
        target.unlink(missing_ok=True)
        raise
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, gzip.BadGzipFile, NotImplementedError) as error:
        target.unlink(missing_ok=True)
        raise FileProblem(f"{what} can't be unpacked ({error}). The file is damaged.", "damaged") from error
    return total


def extract_member(path: Path, index: int, folder: Path, limits: Limits | None = None) -> Path:
    """Copy one usable member of a ZIP into `folder` under a name ScrapeDesk makes up. Returns that file."""
    limits = limits or Limits.current()
    with _open(path, limits) as archive:
        infos = archive.infolist()
        _check_layout(infos)
        if not 0 <= index < len(infos):
            raise FileProblem("That file isn't in the ZIP.", "option")
        info = infos[index]
        problem = _member_problem(info, limits)
        if problem:
            raise FileProblem(f"'{info.filename}' can't be used: {problem}.", "unsafe")
        target = _new_file(folder)
        try:
            with archive.open(info) as source:
                _copy(source, target, limits, info.compress_size, f"'{info.filename}'")
        except NotImplementedError as error:
            target.unlink(missing_ok=True)
            raise FileProblem(f"'{info.filename}' uses a compression method that can't be read.", "unsupported") from error
        return target


def gunzip(path: Path, folder: Path, limits: Limits | None = None) -> Path:
    """Unpack a .gz file into `folder`, with the same limits."""
    limits = limits or Limits.current()
    target = _new_file(folder)
    packed = path.stat().st_size
    with gzip.open(path, "rb") as source:
        _copy(source, target, limits, packed, "This compressed file")
    return target


def members_by_kind(members: list[Member], kind: str) -> list[Member]:
    return [member for member in members if member.usable and member.kind == kind]


def remove(path: Path) -> None:
    try:
        os.unlink(path)
    except OSError:
        pass
