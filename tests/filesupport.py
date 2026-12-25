"""Builders for the data files the file-import tests read: ordinary ones, and ones made to cause trouble."""

import io
import struct
import zipfile
from pathlib import Path


def make_zip(path: Path, members: dict, compression=zipfile.ZIP_DEFLATED) -> Path:
    with zipfile.ZipFile(path, "w", compression) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return path


def make_odd_zip(path: Path, entries: list) -> Path:
    """Entries given as (name, data, options): names that ZipFile would not normally let through unchanged."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data, *options in entries:
            info = zipfile.ZipInfo(name)
            # Windows normalizes backslashes when constructing ZipInfo. Write
            # the actual adversarial name so the reader sees identical test bytes.
            info.filename = name
            info.compress_type = zipfile.ZIP_DEFLATED
            if options and options[0] == "symlink":
                info.external_attr = (0o120777 << 16)
            archive.writestr(info, data)
    return path


def make_zero_bomb(path: Path, name: str, size: int) -> Path:
    """One member of `size` zero bytes: a few KB on disk however large it is (deflate packs ~1000:1)."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        with archive.open(name, "w", force_zip64=size > 2**31) as member:
            block = bytes(1024 * 1024)
            for _ in range(size // len(block)):
                member.write(block)
    return path


def set_encrypted_flag(path: Path) -> Path:
    """Mark every entry as password-protected in the directory (the bytes stay as they were)."""
    data = bytearray(path.read_bytes())
    at = 0
    while (at := data.find(b"PK\x01\x02", at)) >= 0:
        flags = struct.unpack_from("<H", data, at + 8)[0] | 0x1
        struct.pack_into("<H", data, at + 8, flags)
        at += 4
    path.write_bytes(bytes(data))
    return path


def make_overlapping_zip(path: Path, copies: int = 3) -> Path:
    """A real archive whose directory lists the first entry `copies` times under other names. Every name points at
    the same stored bytes, which is how an overlapping zip bomb is built."""
    data = bytearray(make_zip(path, {"aaaa.csv": b"a,b\n1,2\n" * 50}).read_bytes())
    start = data.rfind(b"PK\x01\x02")
    end = data.rfind(b"PK\x05\x06")
    record = bytes(data[start:end])
    name_length = struct.unpack_from("<H", record, 28)[0]
    extra = b""
    for number in range(copies):
        clone = bytearray(record)
        clone[46:46 + name_length] = f"{chr(98 + number) * name_length}"[:name_length].encode()
        extra += bytes(clone)
    eocd = bytearray(data[end:end + 22])
    total = struct.unpack_from("<H", eocd, 10)[0] + copies
    struct.pack_into("<H", eocd, 8, total)
    struct.pack_into("<H", eocd, 10, total)
    size = struct.unpack_from("<I", eocd, 12)[0] + len(extra)
    struct.pack_into("<I", eocd, 12, size)
    path.write_bytes(bytes(data[:end]) + extra + bytes(eocd) + bytes(data[end + 22:]))
    return path


def claim_entries(path: Path, count: int) -> Path:
    """Change the number of entries the archive claims to have (the directory itself stays as it is)."""
    data = bytearray(path.read_bytes())
    end = data.rfind(b"PK\x05\x06")
    struct.pack_into("<H", data, end + 8, count)
    struct.pack_into("<H", data, end + 10, count)
    path.write_bytes(bytes(data))
    return path


def xlsx_bytes(sheets: dict, hidden: tuple = ()) -> bytes:
    """A workbook with the given sheets: {name: [[cell, ...], ...]}."""
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets.items():
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(row)
        if name in hidden:
            sheet.sheet_state = "hidden"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def shared_strings_xlsx(rows: list, sheet_name: str = "Data") -> bytes:
    """A minimal workbook laid out the way Excel writes one: text in xl/sharedStrings.xml, numbers in the sheet."""
    strings: list[str] = []
    cells = []
    for r, row in enumerate(rows, start=1):
        line = []
        for c, value in enumerate(row):
            ref = f"{chr(65 + c)}{r}"
            if isinstance(value, str):
                strings.append(value)
                line.append(f'<c r="{ref}" t="s"><v>{len(strings) - 1}</v></c>')
            elif value is not None:
                line.append(f'<c r="{ref}"><v>{value}</v></c>')
        cells.append(f'<row r="{r}">{"".join(line)}</row>')
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    parts = {
        "[Content_Types].xml": '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0"?><workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": f'<?xml version="1.0"?><worksheet xmlns="{ns}"><sheetData>{"".join(cells)}</sheetData></worksheet>',
        "xl/sharedStrings.xml": f'<?xml version="1.0"?><sst xmlns="{ns}" count="{len(strings)}" uniqueCount="{len(strings)}">'
            + "".join(f"<si><t>{s}</t></si>" for s in strings) + "</sst>",
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)
    return buffer.getvalue()


# ---------------------------------------------------------------- PDF files (reportlab and Pillow are test-only)

SAMPLE_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def permit_rows(count: int = 120) -> list[list[str]]:
    return [["Permit", "Address", "Value", "Status"]] + [
        [f"P-{n:04d}", f"{n} Main Street, Unit {n % 7}", f"{n * 137.5:,.2f}", "Open" if n % 3 else "Closed"]
        for n in range(1, count + 1)]


def pdf_table(path, rows, ruled=True, title="City permits report", extra=None, right_align=()):
    """A PDF with one long table that runs over several pages, its header repeated at the top of each page."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    styles = getSampleStyleSheet()
    table = Table(rows, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]
    if ruled:
        style.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
    for column in right_align:
        style.append(("ALIGN", (column, 0), (column, -1), "RIGHT"))
    table.setStyle(TableStyle(style))
    story = []
    if title:
        story += [Paragraph(title, styles["Title"]), Spacer(1, 12)]
    story.append(table)
    for item in extra or []:
        story += [Spacer(1, 18), item]
    SimpleDocTemplate(str(path), pagesize=letter).build(story)
    return path


def pdf_lines(path, pages):
    """A PDF whose pages are plain lines of text (a list of lists of strings)."""
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=letter)
    for lines in pages:
        height = letter[1] - 72
        for line in lines:
            pdf.drawString(72, height, line)
            height -= 16
        pdf.showPage()
    pdf.save()
    return path


def scanned_pdf(path, pages, language_font=SAMPLE_FONT, size=44, right_to_left=False):
    """A PDF whose pages are pictures of text (no text layer), like a scan."""
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype(language_font, size)
    except OSError:
        if language_font != SAMPLE_FONT:
            raise
        try:
            font = ImageFont.truetype("arial.ttf", size)
        except OSError:
            if right_to_left:
                raise
            font = ImageFont.load_default(size=size)
    images = []
    for lines in pages:
        picture = Image.new("RGB", (1700, 2200), "white")
        draw = ImageDraw.Draw(picture)
        y = 150
        for line in lines:
            if right_to_left:
                draw.text((1550, y), line, font=font, fill="black", anchor="ra", direction="rtl", language="ar")
            else:
                draw.text((150, y), line, font=font, fill="black")
            y += size * 2
        images.append(picture)
    images[0].save(str(path), "PDF", resolution=200.0, save_all=True, append_images=images[1:])
    return path


def encrypted_pdf(path, password="secret"):
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.pdfgen import canvas

    pdf = canvas.Canvas(str(path), pagesize=letter, encrypt=StandardEncryption(password, canPrint=0))
    pdf.drawString(72, 700, "Secret text that needs a password " * 3)
    pdf.save()
    return path


def remove_file_scrapers_and_uploads(server) -> None:
    """The test server is shared by the whole session: a test that made uploads or file scrapers puts the server back."""
    for scraper in server.client.get("/api/scrapers").json():
        if scraper["config"]["mode"] == "file":
            server.client.delete(f"/api/scrapers/{scraper['id']}")
    for record in server.client.get("/api/files").json():
        server.client.delete(f"/api/files/{record['id']}")
