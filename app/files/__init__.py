"""Data files: CSV, TSV, Excel (.xlsx), JSON, XML, ZIP, gzip and PDF.

Everything here treats a file as hostile until it has been checked. A file is read in a separate worker
process (see app/engine/worker.py), never in the dashboard's own, and it is read piece by piece wherever the
format allows, so a big file costs time but not memory.

    limits.py    what a file may cost (size, rows, memory, time) - the numbers come from app/config.py
    errors.py    FileProblem: a problem the person can read and act on
    sniff.py     what kind of file this really is (by its content, not only by its name)
    safezip.py   ZIP and gzip without extracting anything by name: zip bombs, path tricks, overlapping entries
    text.py      character encodings
    csvfile.py, xlsxfile.py, jsonfile.py, xmlfile.py, pdffile.py   the readers; each turns a file into rows
    tabular.py   what every reader hands on: named columns and text values
    discover.py  data files linked from a download page (a government open-data page, for example)
    store.py     uploaded files and short-lived downloads on disk
    fetch.py     getting a file from a web address, through app/netguard.py like every other download
    prepare.py   from "an upload or an address" to "a table": download, unpack, read
    importer.py  a table into the run's rows: column choice and renaming, filters, duplicates
"""
