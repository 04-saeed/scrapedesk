"""XML files become rows, and XML tricks are refused (app/files/xmlfile.py)."""

import gc
import tracemalloc

import pytest

from app.files import xmlfile
from app.files.errors import FileProblem
from app.files.limits import Limits

CATALOG = """<?xml version="1.0" encoding="UTF-8"?>
<catalog source="city">
  <book id="1" lang="en"><title>First</title><author><name>Ali</name><born>1970</born></author>
    <price currency="USD">10.5</price><tag>a</tag><tag>b</tag></book>
  <book id="2" lang="ar"><title>الثاني</title><author><name>Sara</name></author><price currency="JOD">7</price></book>
  <book id="3"><title>Third &amp; last</title></book>
</catalog>"""


def table(tmp_path, content, record_path="", limits=None, name="a.xml"):
    path = tmp_path / name
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    layout = xmlfile.analyze(path, record_path)
    opened = xmlfile.open_table(path, layout, limits)
    return opened, list(opened.rows())


def test_the_repeating_element_is_found_and_becomes_the_rows(tmp_path):
    opened, rows = table(tmp_path, CATALOG)
    assert opened.info["record_path"] == "catalog/book" and opened.info["root"] == "catalog"
    assert opened.info["candidates"][0] == {"path": "catalog/book", "count": 3}
    assert opened.columns == ["@id", "@lang", "title", "author.name", "author.born", "price", "price@currency", "tag"]
    assert rows[0] == ["1", "en", "First", "Ali", "1970", "10.5", "USD", "a; b"]
    assert rows[1][:5] == ["2", "ar", "الثاني", "Sara", ""]
    assert rows[2][:3] == ["3", "", "Third & last"]


def test_the_record_can_be_named(tmp_path):
    opened, rows = table(tmp_path, CATALOG, record_path="author")
    assert opened.columns == ["name", "born"] and [r[0] for r in rows] == ["Ali", "Sara"]
    opened, rows = table(tmp_path, CATALOG, record_path="catalog/book")
    assert len(rows) == 3


def test_a_name_that_matches_nothing_is_reported(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, CATALOG, record_path="chapter")
    assert caught.value.code == "missing" and "chapter" in caught.value.message


def test_repeated_children_that_are_not_plain_text_are_kept_as_json(tmp_path):
    xml = ("<r><item><name>a</name><part n='1'>x</part><part n='2'>y</part></item>"
           "<item><name>b</name><part n='3'>z</part></item></r>")
    opened, rows = table(tmp_path, xml)
    assert opened.columns == ["name", "part", "part@n"]
    assert rows[0][1].startswith("[") and '"@n": "1"' in rows[0][1] and '"#text": "x"' in rows[0][1]
    assert rows[1][1:] == ["z", "3"]


def test_elements_that_are_only_text_are_one_column_tables(tmp_path):
    opened, rows = table(tmp_path, "<list><v>1</v><v>2</v><v>3</v></list>")
    assert opened.columns == ["v"] and [r[0] for r in rows] == ["1", "2", "3"]


def test_namespaces_are_dropped_from_the_names(tmp_path):
    xml = ('<f:feed xmlns:f="http://example.org/feed" xmlns:x="http://example.org/x">'
           '<f:entry x:rank="1"><f:title>A</f:title></f:entry><f:entry x:rank="2"><f:title>B</f:title></f:entry></f:feed>')
    opened, rows = table(tmp_path, xml)
    assert opened.columns == ["@rank", "title"] and rows == [["1", "A"], ["2", "B"]]


def test_a_single_record_document_is_one_row(tmp_path):
    opened, rows = table(tmp_path, "<person><name>Solo</name><age>40</age></person>")
    assert opened.columns == ["name", "age"] and rows == [["Solo", "40"]]


def test_a_harmless_doctype_is_allowed(tmp_path):
    xml = '<?xml version="1.0"?><!DOCTYPE r [<!ELEMENT r ANY>]><r><i>1</i><i>2</i></r>'
    opened, rows = table(tmp_path, xml)
    assert len(rows) == 2


def test_the_billion_laughs_is_refused(tmp_path):
    xml = ('<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;&lol;">'
           '<!ENTITY lol3 "&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;&lol2;">'
           '<!ENTITY lol4 "&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;&lol3;">]>'
           '<r><i>&lol4;</i><i>2</i></r>')
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, xml)
    assert caught.value.code == "unsafe" and "entities" in caught.value.message


def test_an_external_entity_never_reads_a_local_file(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP-SECRET-CONTENT")
    xml = f'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY xxe SYSTEM "file://{secret}">]><r><i>&xxe;</i><i>2</i></r>'
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, xml)
    assert caught.value.code == "unsafe" and "TOP-SECRET" not in caught.value.message


def test_an_external_dtd_is_not_fetched(tmp_path):
    xml = '<?xml version="1.0"?><!DOCTYPE r SYSTEM "http://169.254.169.254/evil.dtd"><r><i>1</i><i>2</i></r>'
    opened, rows = table(tmp_path, xml)  # nothing is fetched; the document itself is fine
    assert len(rows) == 2


def test_a_parameter_entity_is_refused(tmp_path):
    xml = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY % remote SYSTEM "http://169.254.169.254/x">%remote;]><r><i>1</i><i>2</i></r>'
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, xml)
    assert caught.value.code == "unsafe"


def test_malformed_xml_is_reported_plainly(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, "<r><i>1</i><i>2</r>")
    assert caught.value.code == "damaged" and "well-formed" in caught.value.message


def test_xml_that_breaks_in_the_middle_of_a_long_file_is_reported(tmp_path):
    body = "<r>" + "".join(f"<i><n>{n}</n></i>" for n in range(5000)) + "<i><n>oops</i></r>"
    path = tmp_path / "late.xml"
    path.write_text(body)
    opened = xmlfile.open_table(path, xmlfile.analyze(path))
    with pytest.raises(FileProblem) as caught:
        list(opened.rows())
    assert caught.value.code == "damaged"


def test_elements_nested_without_end_are_refused(tmp_path):
    with pytest.raises(FileProblem) as caught:
        table(tmp_path, "<a>" * 5000 + "</a>" * 5000)
    assert "nested too deeply" in caught.value.message


def test_a_very_long_value_is_cut(tmp_path):
    opened, rows = table(tmp_path, f"<r><i><t>{'x' * 900}</t></i><i><t>y</t></i></r>", limits=Limits(cell_chars=30))
    assert len(rows[0][0]) == 30 and opened.counts["cut_cells"] == 1


def test_a_big_file_is_read_in_constant_memory(tmp_path):
    path = tmp_path / "big.xml"
    with open(path, "w", encoding="utf-8") as out:
        out.write('<?xml version="1.0"?><data>')
        for number in range(120_000):
            out.write(f'<row id="{number}"><name>name {number}</name><note>{"z" * 60}</note></row>')
        out.write("</data>")
    layout = xmlfile.analyze(path)
    gc.collect()
    tracemalloc.start()
    count, last = 0, None
    for row in xmlfile.open_table(path, layout).rows():
        count += 1
        last = row
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert count == 120_000 and last[0] == "119999"
    assert peak < 20 * 1024 * 1024, f"reading used {peak / 1024 / 1024:.1f} MB: records must not pile up"


def test_stopping_early_closes_the_file(tmp_path):
    path = tmp_path / "a.xml"
    path.write_text("<r>" + "<i><n>1</n></i>" * 500 + "</r>")
    opened = xmlfile.open_table(path, xmlfile.analyze(path))
    assert len(opened.sample(3)) == 3
    gc.collect()
    path.unlink()


def test_a_container_that_only_holds_the_records_is_not_mistaken_for_them(tmp_path):
    xml = ("<root><page><item><a>1</a><b>2</b></item><item><a>3</a><b>4</b></item></page>"
           "<page><item><a>5</a><b>6</b></item></page></root>")
    opened, rows = table(tmp_path, xml)
    assert opened.info["record_path"] == "root/page/item" and len(rows) == 3
    assert opened.columns == ["a", "b"]


def test_the_outer_record_wins_over_a_deeper_one_of_a_similar_size(tmp_path):
    xml = ("<c><book><t>1</t><author><n>x</n><b>1</b></author><author><n>y</n><b>2</b></author></book>"
           "<book><t>2</t><author><n>z</n><b>3</b></author></book><book><t>3</t></book></c>")
    opened, rows = table(tmp_path, xml)
    assert opened.info["record_path"] == "c/book" and len(rows) == 3


def test_a_few_wrappers_around_many_rows_still_find_the_rows(tmp_path):
    rows_xml = "".join(f"<row><id>{n}</id><name>n{n}</name></row>" for n in range(40))
    xml = f"<d><section><title>S</title>{rows_xml}</section><section><title>T</title>{rows_xml}</section></d>"
    opened, rows = table(tmp_path, xml)
    assert opened.info["record_path"] == "d/section/row" and len(rows) == 80


def test_a_record_nested_inside_a_record_of_the_same_name_is_read_once(tmp_path):
    xml = "<r><n><v>1</v><n><v>2</v></n></n><n><v>3</v></n></r>"
    path = tmp_path / "n.xml"
    path.write_text(xml)
    records = list(xmlfile.records(path, "n"))
    assert len(records) == 2 and records[0]["v"] == "1" and records[1]["v"] == "3"


def test_a_name_can_be_given_with_its_parent(tmp_path):
    xml = "<r><a><i><v>1</v></i></a><b><i><v>2</v></i></b></r>"
    path = tmp_path / "p.xml"
    path.write_text(xml)
    assert [r["v"] for r in xmlfile.records(path, "b/i")] == ["2"]
    assert [r["v"] for r in xmlfile.records(path, "i")] == ["1", "2"]
