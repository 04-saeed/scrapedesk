"""ZIP and gzip files are read without trusting them (app/files/safezip.py)."""

import gzip
import zipfile

import pytest
from filesupport import (claim_entries, make_odd_zip, make_overlapping_zip, make_zero_bomb, make_zip,
                         set_encrypted_flag, xlsx_bytes)

from app.files import safezip
from app.files.errors import FileProblem
from app.files.limits import MEGABYTE, Limits

SMALL = Limits(unpacked_bytes=20 * MEGABYTE, archive_members=50, ratio=250)


def test_a_zip_lists_its_files_and_only_its_files(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"permits.csv": b"a,b\n1,2\n", "docs/readme.txt": b"hello",
                                           "data/نتائج.csv": "x\n1\n".encode()})
    members = safezip.list_members(archive, SMALL)
    assert [(m.name, m.kind, m.usable) for m in members] == [
        ("permits.csv", "csv", True), ("docs/readme.txt", "csv", True), ("data/نتائج.csv", "csv", True)]
    assert members[0].size == 8


def test_folders_are_not_listed(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"folder/": b"", "folder/a.csv": b"x\n1\n"})
    assert [m.name for m in safezip.list_members(archive, SMALL)] == ["folder/a.csv"]


@pytest.mark.parametrize("name", ["../evil.csv", "a/../../evil.csv", "/etc/passwd", "C:/windows/x.csv", "c:evil.csv",
                                  "dir\\evil.csv", "a/\x07bell.csv", "a" * 300 + ".csv"])
def test_path_tricks_are_listed_but_cannot_be_chosen(tmp_path, name):
    archive = make_odd_zip(tmp_path / "t.zip", [("good.csv", b"x\n1\n"), (name, b"x\n9\n")])
    members = {m.name: m for m in safezip.list_members(archive, SMALL)}
    assert members["good.csv"].usable
    assert not members[name].usable and members[name].problem
    with pytest.raises(FileProblem) as caught:
        safezip.extract_member(archive, members[name].index, tmp_path / "out", SMALL)
    assert caught.value.code == "unsafe"


def test_nothing_is_ever_written_under_the_archives_names(tmp_path):
    archive = make_odd_zip(tmp_path / "t.zip", [("../escaped.csv", b"x\n9\n"), ("fine.csv", b"x\n1\n")])
    folder = tmp_path / "work" / "out"
    members = safezip.list_members(archive, SMALL)
    target = safezip.extract_member(archive, [m.index for m in members if m.name == "fine.csv"][0], folder, SMALL)
    assert target.parent == folder and target.name.startswith("unpacked-") and target.read_bytes() == b"x\n1\n"
    assert not (tmp_path / "work" / "escaped.csv").exists() and not (tmp_path / "escaped.csv").exists()
    assert sorted(p.name for p in folder.iterdir()) == [target.name]


def test_a_link_inside_a_zip_cannot_be_chosen(tmp_path):
    archive = make_odd_zip(tmp_path / "t.zip", [("link.csv", b"/etc/passwd", "symlink"), ("ok.csv", b"x\n1\n")])
    members = {m.name: m for m in safezip.list_members(archive, SMALL)}
    assert "link" in members["link.csv"].problem and members["ok.csv"].usable


def test_a_password_protected_member_cannot_be_chosen(tmp_path):
    archive = set_encrypted_flag(make_zip(tmp_path / "t.zip", {"secret.csv": b"x\n1\n"}))
    [member] = safezip.list_members(archive, SMALL)
    assert "password" in member.problem


def test_the_same_name_twice_refuses_the_archive(tmp_path):
    archive = tmp_path / "dup.zip"
    with zipfile.ZipFile(archive, "w") as z, pytest.warns(UserWarning):
        z.writestr("same.csv", b"x\n1\n")
        z.writestr("same.csv", b"x\n2\n")
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(archive, SMALL)
    assert caught.value.code == "unsafe" and "more than once" in caught.value.message


def test_overlapping_entries_refuse_the_archive(tmp_path):
    archive = make_overlapping_zip(tmp_path / "o.zip")
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(archive, SMALL)
    assert caught.value.code == "unsafe" and "overlap" in caught.value.message
    with pytest.raises(FileProblem):
        safezip.extract_member(archive, 0, tmp_path / "out", SMALL)
    assert not (tmp_path / "out").exists() or not list((tmp_path / "out").iterdir())


def test_too_many_entries_refuses_the_archive_before_it_is_opened(tmp_path, monkeypatch):
    archive = make_zip(tmp_path / "many.zip", {f"f{n}.csv": b"x\n" for n in range(60)})
    opened = []
    real = zipfile.ZipFile
    monkeypatch.setattr(safezip.zipfile, "ZipFile", lambda *a, **k: opened.append(a) or real(*a, **k))
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(archive, SMALL)
    assert caught.value.code == "unsafe" and "60" in caught.value.message and "MAX_ARCHIVE_MEMBERS" in caught.value.message
    assert not opened, "the archive must be refused from its end record, without building a list of its entries"


def test_a_false_entry_count_in_the_end_record_is_enough_to_refuse(tmp_path):
    archive = claim_entries(make_zip(tmp_path / "a.zip", {"a.csv": b"x\n1\n"}), 65_000)
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(archive, SMALL)
    assert "65,000" in caught.value.message


def test_a_directory_bigger_than_the_file_is_refused(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"a.csv": b"x\n1\n"})
    data = bytearray(archive.read_bytes())
    end = data.rfind(b"PK\x05\x06")
    data[end + 12:end + 16] = (2**31).to_bytes(4, "little")
    archive.write_bytes(bytes(data))
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(archive, SMALL)
    assert caught.value.code == "unsafe"


def test_a_file_that_is_not_a_zip_is_reported_plainly(tmp_path):
    path = tmp_path / "x.zip"
    path.write_bytes(b"PK\x03\x04 this is not really a zip" + bytes(100))
    with pytest.raises(FileProblem) as caught:
        safezip.list_members(path, SMALL)
    assert caught.value.code == "damaged"


def test_a_zip_bomb_is_refused_by_its_declared_size(tmp_path):
    archive = make_zero_bomb(tmp_path / "bomb.zip", "huge.csv", 64 * MEGABYTE)
    [member] = safezip.list_members(archive, SMALL)
    assert not member.usable and "MAX_UNPACKED_MB" in member.problem
    with pytest.raises(FileProblem) as caught:
        safezip.extract_member(archive, member.index, tmp_path / "out", SMALL)
    assert caught.value.code == "unsafe"
    assert not list((tmp_path / "out").glob("*")) if (tmp_path / "out").exists() else True


def test_a_zip_bomb_under_the_size_limit_is_refused_by_how_much_it_expands(tmp_path):
    limits = Limits(unpacked_bytes=200 * MEGABYTE, archive_members=50, ratio=250)
    archive = make_zero_bomb(tmp_path / "bomb.zip", "zeros.csv", 100 * MEGABYTE)
    [member] = safezip.list_members(archive, limits)
    assert not member.usable and "zip bomb" in member.problem
    with pytest.raises(FileProblem):
        safezip.extract_member(archive, member.index, tmp_path / "out", limits)


def test_the_copy_stops_at_the_limit_whatever_the_header_says(tmp_path, monkeypatch):
    """Even when the directory understates the size, only `unpacked_bytes` are ever written."""
    archive = make_zero_bomb(tmp_path / "bomb.zip", "zeros.csv", 40 * MEGABYTE)
    limits = Limits(unpacked_bytes=8 * MEGABYTE, archive_members=50, ratio=100_000)
    monkeypatch.setattr(safezip, "_member_problem", lambda info, limits: "")  # as if the header had said "small"
    out = tmp_path / "out"
    with pytest.raises(FileProblem) as caught:
        safezip.extract_member(archive, 0, out, limits)
    assert caught.value.code == "too_large"
    assert sum(p.stat().st_size for p in out.glob("*")) == 0, "a partial file must not be left behind"


def test_a_damaged_member_is_reported_plainly(tmp_path):
    archive = make_zip(tmp_path / "a.zip", {"a.csv": b"x,y\n" + b"1,2\n" * 5000})
    data = bytearray(archive.read_bytes())
    data[60] ^= 0xFF  # a flipped byte inside the packed data
    archive.write_bytes(bytes(data))
    with pytest.raises(FileProblem) as caught:
        safezip.extract_member(archive, 0, tmp_path / "out", SMALL)
    assert caught.value.code == "damaged"


def test_extracting_gives_exactly_the_bytes_that_were_stored(tmp_path):
    payload = bytes(range(256)) * 4000
    archive = make_zip(tmp_path / "a.zip", {"bin.dat": payload, "other.csv": b"x\n"})
    target = safezip.extract_member(archive, 0, tmp_path / "out", SMALL)
    assert target.read_bytes() == payload


def test_bzip2_and_lzma_members_can_be_read(tmp_path):
    for method in (zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA, zipfile.ZIP_STORED):
        archive = make_zip(tmp_path / f"m{method}.zip", {"a.csv": b"x,y\n1,2\n"}, compression=method)
        assert safezip.extract_member(archive, 0, tmp_path / f"o{method}", SMALL).read_bytes() == b"x,y\n1,2\n"


def test_an_excel_workbook_passes_the_container_check(tmp_path):
    path = tmp_path / "book.xlsx"
    path.write_bytes(xlsx_bytes({"One": [["a", "b"], [1, 2]]}))
    names = safezip.check_container(path, SMALL)
    assert "xl/workbook.xml" in names


def test_a_workbook_that_unpacks_to_too_much_is_refused(tmp_path):
    archive = make_zero_bomb(tmp_path / "book.xlsx", "xl/worksheets/sheet1.xml", 64 * MEGABYTE)
    with pytest.raises(FileProblem) as caught:
        safezip.check_container(archive, SMALL)
    assert caught.value.code in ("too_large", "unsafe")


def test_a_protected_workbook_is_refused_with_advice(tmp_path):
    archive = set_encrypted_flag(make_zip(tmp_path / "book.xlsx", {"xl/workbook.xml": b"<x/>"}))
    with pytest.raises(FileProblem) as caught:
        safezip.check_container(archive, SMALL)
    assert caught.value.code == "password"


def test_gzip_is_unpacked_with_the_same_limits(tmp_path):
    path = tmp_path / "data.csv.gz"
    path.write_bytes(gzip.compress(b"a,b\n1,2\n" * 1000))
    target = safezip.gunzip(path, tmp_path / "out", SMALL)
    assert target.read_bytes() == b"a,b\n1,2\n" * 1000


def test_a_gzip_bomb_is_stopped_early(tmp_path):
    path = tmp_path / "bomb.gz"
    with gzip.open(path, "wb", compresslevel=9) as out:
        block = bytes(MEGABYTE)
        for _ in range(100):
            out.write(block)
    with pytest.raises(FileProblem) as caught:
        safezip.gunzip(path, tmp_path / "out", Limits(unpacked_bytes=500 * MEGABYTE, ratio=250))
    assert caught.value.code == "unsafe" and "bomb" in caught.value.message
    assert not list((tmp_path / "out").glob("*"))


def test_a_gzip_over_the_size_limit_is_stopped(tmp_path):
    path = tmp_path / "big.gz"
    path.write_bytes(gzip.compress(bytes(range(256)) * 100_000))  # 25 MB, compresses badly enough to pass the ratio
    with pytest.raises(FileProblem) as caught:
        safezip.gunzip(path, tmp_path / "out", Limits(unpacked_bytes=4 * MEGABYTE, ratio=10_000))
    assert caught.value.code == "too_large"


def test_a_truncated_gzip_is_reported_plainly(tmp_path):
    path = tmp_path / "cut.gz"
    packed = gzip.compress(bytes(range(256)) * 200)
    path.write_bytes(packed[: len(packed) // 2])
    with pytest.raises(FileProblem) as caught:
        safezip.gunzip(path, tmp_path / "out", SMALL)
    assert caught.value.code == "damaged"


def test_names_decide_the_kind_only_as_a_hint():
    assert [safezip.kind_from_name(n) for n in ("A.CSV", "x.tsv", "y.XLSX", "z.json", "r.pdf", "q.zip", "w.bin")] == [
        "csv", "csv", "xlsx", "json", "pdf", "zip", ""]
