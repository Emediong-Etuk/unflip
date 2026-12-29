"""File reading with limits. The content decides the format, never the file name alone."""
import csv
import io
import json
import tarfile
import zlib

import polars as pl

MAX_BYTES = 20 * 1024 * 1024
MAX_UNPACKED = 200 * 1024 * 1024
MAX_ROWS = 10_000
MAX_COLUMNS = 200


class BadFile(ValueError):
    """The message is shown to the user, so it says what happened and what to do next."""


def _decode(data):
    for bom, enc in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if data.startswith(bom):
            try:
                return data.decode(enc)
            except UnicodeDecodeError:
                break
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise BadFile("This file is not saved as UTF-8 text, so some letters would be damaged. Save it again as UTF-8 and try once more.")


def _cell(v):
    if v is None:
        return v
    if isinstance(v, str):
        # A database cannot store NUL, and half an emoji is not valid text.
        return v if v.isascii() and "\0" not in v else v.replace("\0", "").encode("utf-8", "replace").decode("utf-8")
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bytes):
        return v.decode("utf-8", "replace")
    if isinstance(v, bool):
        return "true" if v else "false"
    return str(v)


def _check_rows(rows):
    if not rows:
        raise BadFile("This file has no rows. Check that the export finished, then download it again.")
    if len(rows) > MAX_ROWS:
        raise BadFile(f"This file has more than {MAX_ROWS:,} rows, the limit on the public site. Split it, or run Unflip on your own computer.")
    names = dict.fromkeys(k for r in rows for k in r)
    if len(names) > MAX_COLUMNS:
        raise BadFile(f"This file has more than {MAX_COLUMNS} columns. Keep the prompt and answer columns and try again.")
    return [{k: _cell(r.get(k)) for k in names} for r in rows]


def _json_rows(text):
    # Numbers stay exactly as written: 1.50 must not become 1.5 before the check.
    load = lambda s: json.loads(s, parse_float=str, parse_int=str)
    try:
        if text.lstrip().startswith("["):
            rows = load(text)
        else:
            rows = []
            for i, line in enumerate(text.split("\n"), 1):
                if line.strip():
                    try:
                        rows.append(load(line))
                    except ValueError:
                        if i == 1:
                            raise
                        raise BadFile(f"Line {i} of this file is not complete JSON. The download may have been cut off. Download it again.")
    except RecursionError:
        raise BadFile("This file is nested too deeply to read.")
    except BadFile:
        raise
    except ValueError:
        try:
            obj = load(text)
            rows = next(v for v in obj.values() if isinstance(v, list))
        except (ValueError, AttributeError, StopIteration):
            raise BadFile("This looks like JSON, but it could not be read. Download the export again and try once more.")
    if len(rows) == 1 and isinstance(rows[0], dict):  # {"rows": [...]} on one line
        inner = [v for v in rows[0].values() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
        if len(inner) == 1 and len(rows[0]) <= 3:
            rows = inner[0]
    if not all(isinstance(r, dict) for r in rows):
        raise BadFile("Each row must have named columns, for example prompt and completion.")
    return rows


def _csv_rows(text):
    csv.field_size_limit(MAX_BYTES)
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|") if "," not in text.split("\n", 1)[0] else csv.excel
        reader = csv.reader(io.StringIO(text, newline=""), dialect, strict=True)
        header = next(reader)
        rows = []
        for r in reader:
            if any(r):
                if len(r) > len(header):
                    raise BadFile(f"Row {reader.line_num} has more cells than the header. Export it as JSONL, which cannot break this way.")
                rows.append(dict(zip(header, r + [None] * (len(header) - len(r)))))
                if len(rows) > MAX_ROWS:
                    break
    except (csv.Error, StopIteration):
        raise BadFile("This does not look like a CSV, JSON, JSONL or Parquet export. Download it from Adaption again and try once more.")
    if len(set(header)) != len(header):
        raise BadFile("Two columns in this file have the same name. Rename one and try again.")
    if len(header) < 2:
        raise BadFile("Only one column was found. An export needs at least the original answer and the new one.")
    return rows


def _parquet_rows(data):
    try:
        lazy = pl.scan_parquet(io.BytesIO(data))
        if lazy.select(pl.len()).collect().item() > MAX_ROWS:
            raise BadFile(f"This file has more than {MAX_ROWS:,} rows, the limit on the public site. Split it, or run Unflip on your own computer.")
        frame = lazy.collect()
        if frame.estimated_size() > MAX_UNPACKED:
            raise BadFile("This file is too large once unpacked.")
        return frame.to_dicts()
    except BadFile:
        raise
    except Exception:
        raise BadFile("This Parquet file is damaged or not complete. Download it again.")


def _gunzip(data):
    d = zlib.decompressobj(31)
    try:
        out = d.decompress(data, MAX_UNPACKED + 1)
    except zlib.error:
        raise BadFile("This archive is damaged. Download it again.")
    if len(out) > MAX_UNPACKED or d.unconsumed_tail:
        raise BadFile("This archive is too large once unpacked, so it was not opened.")
    if not d.eof:
        raise BadFile("This archive is cut off. Download it again.")
    return out


def _tar_rows(data):
    rows = []
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
            members = []
            for m in tar:
                members.append(m)
                if len(members) > 500:
                    raise BadFile("This archive holds too many files.")
            for m in members:
                if m.isdir():
                    continue
                parts = m.name.replace("\\", "/").split("/")
                if not m.isreg() or m.name.startswith("/") or ".." in parts or ":" in m.name:
                    raise BadFile("This archive contains a link or an unsafe path, so it was not opened. Use the file exactly as Adaption gave it.")
            for m in sorted((m for m in members if m.isreg() and m.name.endswith(".parquet") and not m.name.split("/")[-1].startswith("._")),
                            key=lambda m: m.name):
                rows += _parquet_rows(tar.extractfile(m).read())  # read in memory; nothing is written to disk
                if len(rows) > MAX_ROWS:
                    break
    except tarfile.TarError:
        raise BadFile("This archive could not be opened. Download it again.")
    if not rows:
        raise BadFile("No Parquet files with rows were found in this archive.")
    return rows


def read_table(data: bytes):
    if not data.strip():
        raise BadFile("This file is empty. Check that the export finished, then download it again.")
    if len(data) > MAX_BYTES:
        raise BadFile("This file is over 20 MB, the limit on the public site. Split it, or run Unflip on your own computer.")
    if data[:2] == b"\x1f\x8b":
        data = _gunzip(data)
        if data[257:262] == b"ustar":
            return _check_rows(_tar_rows(data))
    elif data[257:262] == b"ustar":
        return _check_rows(_tar_rows(data))
    if data[:4] == b"PAR1":
        return _check_rows(_parquet_rows(data))
    if data[:4] == b"PK\x03\x04":
        raise BadFile("Zip and Excel files are not supported. Use the CSV, JSONL or Parquet export.")
    text = _decode(data)
    if "\0" in text:
        raise BadFile("This is not a text or Parquet file. Use the CSV, JSON, JSONL or Parquet export.")
    return _check_rows(_json_rows(text) if text.lstrip()[:1] in "[{" else _csv_rows(text))
