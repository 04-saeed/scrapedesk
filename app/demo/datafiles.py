"""Practice data files: the same small table of city permits in every format ScrapeDesk can read, so each reader can
be tried (and tested) on a real address. Like the rest of the practice site, it only serves made-up data."""

import csv
import datetime as dt
import gzip
import io
import json
import zipfile
from functools import lru_cache
from xml.sax.saxutils import escape as xml_escape
from xml.sax.saxutils import quoteattr

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

router = APIRouter(include_in_schema=False)
DATA_KEY = "demo-secret-key"  # the same practice key as the practice API

CITIES = ["Amman", "Irbid", "Zarqa", "Aqaba", "Salt"]
STATUSES = ["Open", "Closed", "Pending"]
OWNERS_MIXED = ["Ahmad Ali", "أحمد علي", "Sara Khalil", "سارة محمد", "Noor Haddad", 'Omar "Abu Ali" Saleh', "Lina, Jr."]
OWNERS_LATIN = ["José Müller", "Zoë Ångström", "François Dupré", "Søren Ørsted", "Renée Chaîne"]
OWNERS_ARABIC = ["أحمد علي", "سارة محمد", "ليلى حداد", "عمر صالح"]
COLUMNS = ["permit_id", "address", "city", "zip", "owner", "value", "issued", "status", "note"]


def permits(count: int = 40, owners: list[str] | None = None) -> list[dict]:
    """Rows of the table. Every value is text, as every reader hands it over."""
    owners = owners or OWNERS_MIXED
    rows = []
    for n in range(1, count + 1):
        note = {5: "=SUM(A1:A9)", 6: "first line\nsecond line", 7: "", 8: "-1 refund"}.get(n, f"inspection {n % 4}")
        rows.append({"permit_id": f"P-{n:04d}", "address": f"{n} Main Street, Unit {n % 7}", "city": CITIES[n % 5],
                     "zip": f"{(n * 37) % 100000:05d}", "owner": owners[n % len(owners)], "value": f"{n * 137.5:,.2f}",
                     "issued": (dt.date(2026, 1, 1) + dt.timedelta(days=n * 3)).isoformat(),
                     "status": STATUSES[n % 3], "note": note})
    return rows


def _csv_text(rows: list[dict], delimiter: str = ",") -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for row in rows:
        writer.writerow([row[c] for c in COLUMNS])
    return buffer.getvalue()


@lru_cache(maxsize=None)
def csv_bytes() -> bytes:
    return b"\xef\xbb\xbf" + _csv_text(permits()).encode("utf-8")  # UTF-8 with the byte-order mark Excel writes


@lru_cache(maxsize=None)
def tsv_bytes() -> bytes:
    return _csv_text(permits(), "\t").encode("utf-8")


@lru_cache(maxsize=None)
def latin1_bytes() -> bytes:
    return _csv_text(permits(owners=OWNERS_LATIN), ";").encode("cp1252")


@lru_cache(maxsize=None)
def arabic_bytes() -> bytes:
    return _csv_text(permits(owners=OWNERS_ARABIC)).encode("cp1256")


@lru_cache(maxsize=None)
def xlsx_bytes() -> bytes:
    from openpyxl import Workbook

    book = Workbook()
    sheet = book.active
    sheet.title = "Permits"
    sheet.append(["City permits report"])
    sheet.append(["Generated for practice"])
    sheet.append([])
    sheet.append(COLUMNS)
    for row in permits():
        sheet.append([row["permit_id"], row["address"], row["city"], row["zip"], row["owner"],
                      float(row["value"].replace(",", "")), dt.date.fromisoformat(row["issued"]), row["status"],
                      row["note"]])
    notes = book.create_sheet("Notes")
    notes.append(["topic", "text"])
    notes.append(["source", "made-up practice data"])
    hidden = book.create_sheet("Hidden")
    hidden.append(["secret"])
    hidden.sheet_state = "hidden"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def _nested(row: dict) -> dict:
    return {"permit_id": row["permit_id"], "address": {"street": row["address"], "city": row["city"], "zip": row["zip"]},
            "owner": row["owner"], "value": float(row["value"].replace(",", "")), "issued": row["issued"],
            "status": row["status"], "tags": ["inspected", row["status"].lower()], "approved": row["status"] != "Pending"}


@lru_cache(maxsize=None)
def json_bytes() -> bytes:
    document = {"meta": {"source": "practice permits", "count": 40}, "results": [_nested(r) for r in permits()]}
    return json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")


@lru_cache(maxsize=None)
def jsonl_bytes() -> bytes:
    return "\n".join(json.dumps(_nested(r), ensure_ascii=False) for r in permits()).encode("utf-8")


@lru_cache(maxsize=None)
def xml_bytes() -> bytes:
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', '<permits generated="2026-12-17">']
    for row in permits():
        parts.append(f"  <permit id={quoteattr(row['permit_id'])}><address><street>{xml_escape(row['address'])}</street>"
                     f"<city>{xml_escape(row['city'])}</city></address><zip>{row['zip']}</zip>"
                     f"<owner>{xml_escape(row['owner'])}</owner><value currency=\"JOD\">{row['value'].replace(',', '')}</value>"
                     f"<status>{row['status']}</status></permit>")
    parts.append("</permits>")
    return "\n".join(parts).encode("utf-8")


def _zip(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


@lru_cache(maxsize=None)
def zip_bytes() -> bytes:
    return _zip({"permits.csv": csv_bytes()})


@lru_cache(maxsize=None)
def multi_zip_bytes() -> bytes:
    return _zip({"permits-2025.csv": _csv_text(permits(10)).encode(), "permits-2026.csv": csv_bytes(),
                 "__MACOSX/._permits-2026.csv": b"\x00\x05\x16\x07", "notes.txt": b"hello"})


@lru_cache(maxsize=None)
def gzip_bytes() -> bytes:
    return gzip.compress(csv_bytes(), mtime=0)


# ---------------------------------------------------------------- a PDF made by hand (no PDF library needed)

def _pdf_text(text: str) -> bytes:
    return text.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def build_pdf(pages: list[bytes]) -> bytes:
    """A PDF from page content streams: the two standard fonts only, so nothing has to be embedded."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica "
               b"/Encoding /WinAnsiEncoding >>", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
               b"/Encoding /WinAnsiEncoding >>"]
    kids = []
    for stream in pages:
        page_id, content_id = len(objects) + 1, len(objects) + 2
        kids.append(f"{page_id} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {content_id} 0 R "
                       f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> >>".encode())
        objects.append(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>".encode()
    output = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(output))
        output += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    start = len(output)
    output += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        output += f"{offset:010d} 00000 n \n".encode()
    output += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode()
    return bytes(output)


def _table_page(header: list[str], rows: list[list[str]], widths: list[int], title: str) -> bytes:
    left, top, height = 36, 740, 18
    xs = [left]
    for width in widths:
        xs.append(xs[-1] + width)
    lines = [b"BT /F2 14 Tf %d %d Td (%s) Tj ET" % (left, top + 22, _pdf_text(title))]
    cells = [header, *rows]
    for line_number, cell_row in enumerate(cells):
        y = top - line_number * height
        font = b"/F2 9 Tf" if line_number == 0 else b"/F1 9 Tf"
        for x, text in zip(xs, cell_row):
            lines.append(b"BT %s %d %d Td (%s) Tj ET" % (font, x + 4, y - 13, _pdf_text(text)))
    bottom = top - len(cells) * height
    for line_number in range(len(cells) + 1):
        y = top - line_number * height
        lines.append(b"%d %d m %d %d l S" % (xs[0], y, xs[-1], y))
    for x in xs:
        lines.append(b"%d %d m %d %d l S" % (x, top, x, bottom))
    return b"\n".join(lines)


@lru_cache(maxsize=None)
def pdf_bytes() -> bytes:
    rows = [[r["permit_id"], r["address"], r["city"], r["value"], r["status"]] for r in permits(100, OWNERS_LATIN)]
    pages = [_table_page(["Permit", "Address", "City", "Value", "Status"], rows[start:start + 38],
                         [60, 190, 80, 80, 80], "City permits report") for start in range(0, len(rows), 38)]
    return build_pdf(pages)


@lru_cache(maxsize=None)
def scan_pdf_bytes() -> bytes:
    """A PDF that is only a picture of text, like a scan."""
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=44)
    picture = Image.new("RGB", (1700, 2200), "white")
    draw = ImageDraw.Draw(picture)
    for number, line in enumerate(["PERMIT 4471 APPROVED", "OWNER ALI HASSAN", "VALUE 2500 JOD"]):
        draw.text((150, 150 + number * 90), line, font=font, fill="black")
    buffer = io.BytesIO()
    picture.save(buffer, "PDF", resolution=200.0)
    return buffer.getvalue()


# ---------------------------------------------------------------- routes

def served(content: bytes, media_type: str, name: str = "", inline: bool = False) -> Response:
    headers = {}
    if name:
        headers["Content-Disposition"] = f'{"inline" if inline else "attachment"}; filename="{name}"'
    return Response(content, media_type=media_type, headers=headers)


@router.get("/demo/data")
@router.get("/demo/data/")
def portal():
    """An open-data page, the way a city portal presents downloads: a dataset description, plain links, and a button whose
    address has no file ending at all."""
    description = json.dumps({
        "@context": "https://schema.org", "@type": "Dataset", "name": "City permits",
        "distribution": [{"@type": "DataDownload", "encodingFormat": "text/csv", "name": "Permits (CSV)",
                          "contentUrl": "/demo/data/permits.csv"},
                         {"@type": "DataDownload", "encodingFormat": "application/json", "name": "Permits (JSON)",
                          "contentUrl": "/demo/data/permits.json"}]})
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Open data portal</title>
<script type="application/ld+json">{description}</script></head><body><main><h1>Open data portal</h1>
<p>City permits, in every format.</p><ul>
<li><a href="/demo/data/permits.xlsx">Permits workbook</a></li>
<li><a href="/demo/data/permits.zip">Permits (zipped)</a></li>
<li><a href="/demo/data/permits.xml">Permits (XML)</a></li>
<li><a href="/demo/data/permits.pdf">Permits report (PDF)</a></li>
<li><a href="/demo/data/get?id=7">Download the latest export</a></li>
<li><a href="/demo/shop">An ordinary page, not data</a></li></ul></main></body></html>""")


@router.get("/demo/data/permits.csv")
def permits_csv():
    return served(csv_bytes(), "text/csv; charset=utf-8", "permits.csv")


@router.get("/demo/data/permits.tsv")
def permits_tsv():
    return served(tsv_bytes(), "text/tab-separated-values", "permits.tsv")


@router.get("/demo/data/permits-latin1.csv")
def permits_latin1():
    return served(latin1_bytes(), "text/csv", "permits-latin1.csv")  # no charset: the file does not say how it is written


@router.get("/demo/data/permits-arabic.csv")
def permits_arabic():
    return served(arabic_bytes(), "text/csv", "permits-arabic.csv")


@router.get("/demo/data/permits.xlsx")
def permits_xlsx():
    return served(xlsx_bytes(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "permits.xlsx")


@router.get("/demo/data/permits.json")
def permits_json():
    return served(json_bytes(), "application/json", "permits.json")


@router.get("/demo/data/permits.jsonl")
def permits_jsonl():
    return served(jsonl_bytes(), "application/x-ndjson", "permits.jsonl")


@router.get("/demo/data/permits.xml")
def permits_xml():
    return served(xml_bytes(), "application/xml", "permits.xml")


@router.get("/demo/data/permits.zip")
def permits_zip():
    return served(zip_bytes(), "application/zip", "permits.zip")


@router.get("/demo/data/multi.zip")
def multi_zip():
    return served(multi_zip_bytes(), "application/zip", "multi.zip")


@router.get("/demo/data/permits.csv.gz")
def permits_gzip():
    return served(gzip_bytes(), "application/gzip", "permits.csv.gz")


@router.get("/demo/data/permits.pdf")
def permits_pdf():
    return served(pdf_bytes(), "application/pdf", "permits.pdf")


@router.get("/demo/data/scan.pdf")
def scan_pdf():
    return served(scan_pdf_bytes(), "application/pdf", "scan.pdf")


@router.get("/demo/data/get")
def download_without_ending(id: int = 0):
    """A download whose address says nothing about the file: the server names it, and calls it a stream of bytes."""
    return served(csv_bytes(), "application/octet-stream", "permit-export.csv")


@router.get("/demo/data/needs-key.csv")
def needs_key(request: Request):
    if request.headers.get("x-demo-key") != DATA_KEY and request.query_params.get("api_key") != DATA_KEY:
        return JSONResponse({"error": "Unauthorized. Send X-Demo-Key or ?api_key="}, status_code=401)
    return served(csv_bytes(), "text/csv", "permits.csv")


@router.get("/demo/data/forbidden.csv")
def forbidden():
    return Response("no", status_code=403)


@router.get("/demo/data/redirect.csv")
def redirect_to_csv():
    return RedirectResponse("/demo/data/permits.csv", status_code=302)


@router.get("/demo/data/redirect-away.csv")
def redirect_away():
    return RedirectResponse("/api/stats", status_code=302)  # not a practice page: the network guard must refuse it


@router.get("/demo/data/private/secret.csv")
def private_csv():
    return served(csv_bytes(), "text/csv", "secret.csv")  # robots.txt asks programs to stay away


@router.get("/demo/data/big.csv")
def big_csv(rows: int = 1000, width: int = 40):
    """Rows made up as they are sent: any size, no memory. For checking limits and speed."""
    rows, width = max(0, min(rows, 5_000_000)), max(1, min(width, 5000))

    def generate():
        yield b"id,name,amount,note\r\n"
        padding = "x" * width
        for n in range(rows):
            yield f"{n},name {n},{(n * 37) % 1000}.{n % 100:02d},{padding}\r\n".encode()

    return StreamingResponse(generate(), media_type="text/csv")


@router.get("/demo/data/bomb.zip")
def bomb_zip():
    """A small ZIP of an enormous file of zeros: the safe reader must refuse it before unpacking anything."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        with archive.open("zeros.csv", "w", force_zip64=True) as member:
            block = b"0," * 524_288
            for _ in range(320):  # 320 MB of "0,0,0,..." that packs to well under a megabyte
                member.write(block)
    return served(buffer.getvalue(), "application/zip", "bomb.zip")
