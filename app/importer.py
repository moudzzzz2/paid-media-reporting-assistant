"""CSV validation and import. Nothing is written unless the whole file is valid."""
import csv
import io
import re
from datetime import date

from app import database

HEADER = ("date,platform,account_id,campaign_id,campaign_name,currency,"
          "spend,impressions,clicks,purchases,revenue").split(",")
COLUMNS = ("date,platform,account_id,campaign_id,campaign_name,currency,"
           "spend_cents,impressions,clicks,purchases,revenue_cents").split(",")
KEY = ("platform", "account_id", "campaign_id", "date")
PLATFORMS = ("Meta Ads", "Google Ads")
MAX_BYTES = 5_000_000
MAX_ERRORS = 20


class ImportFailed(Exception):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def _date(value):
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value, re.ASCII):
        try:
            date.fromisoformat(value)
            return value
        except ValueError:
            pass
    raise ValueError("must be a date as YYYY-MM-DD")


def _required(value):
    if value:
        return value
    raise ValueError("is required")


def _one_of(*allowed):
    def check(value):
        if value in allowed:
            return value
        raise ValueError("must be " + " or ".join(allowed))
    return check


def _cents(value):
    # Digits only: rejects signs, exponents, NaN and Infinity. Integer math, so nothing rounds.
    match = re.fullmatch(r"(\d+)(?:\.(\d+))?", value, re.ASCII)
    if not match:
        raise ValueError("cannot be negative" if value.startswith("-") else "must be a number")
    dollars, fraction = match[1], (match[2] or "").rstrip("0")
    if len(fraction) > 2:
        raise ValueError("cannot have more than 2 decimal places")
    if len(dollars) > 12:
        raise ValueError("is too large")
    return int(dollars) * 100 + int(fraction.ljust(2, "0"))


def _count(value):
    if re.fullmatch(r"\d{1,15}", value, re.ASCII):
        return int(value)
    raise ValueError("must be a whole number, 0 or more")


CHECKS = (_date, _one_of(*PLATFORMS), _required, _required, _required, _one_of("USD"),
          _cents, _count, _count, _count, _cents)


def parse(data):
    """Return validated rows as tuples in COLUMNS order, or raise ImportFailed."""
    if len(data) > MAX_BYTES:
        raise ImportFailed(["File is larger than 5 MB"])
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ImportFailed(["File must be a UTF-8 CSV"]) from None

    reader = csv.reader(io.StringIO(text, newline=""), strict=True, skipinitialspace=True)
    rows, errors, seen = [], [], {}
    try:
        header = [name.strip() for name in next(reader, [])]
        if header != HEADER:
            raise ImportFailed(["Line 1: header must be " + ",".join(HEADER)])
        end = reader.line_num
        for fields in reader:
            line, end = end + 1, reader.line_num  # first line of a multi-line record
            fields = [field.strip() for field in fields]
            if not any(fields):
                continue
            if len(fields) != len(HEADER):
                errors.append(f"Line {line}: expected {len(HEADER)} values; found {len(fields)}")
                continue
            row, valid = [], True
            for name, check, value in zip(HEADER, CHECKS, fields):
                try:
                    row.append(check(value))
                except ValueError as problem:
                    errors.append(f'Line {line}: {name} {problem}; received "{value[:40]}"')
                    valid = False
            if not valid:
                continue
            key = tuple(row[COLUMNS.index(k)] for k in KEY)
            if key in seen:
                errors.append(f"Line {line}: duplicates line {seen[key]} "
                              "(same platform, account_id, campaign_id and date)")
            seen.setdefault(key, line)
            rows.append(tuple(row))
    except csv.Error as problem:
        raise ImportFailed([f"Line {reader.line_num}: malformed CSV ({problem})"]) from None

    if errors:
        extra = len(errors) - MAX_ERRORS
        raise ImportFailed(errors[:MAX_ERRORS] + ([f"…and {extra} more"] if extra > 0 else []))
    if not rows:
        raise ImportFailed(["File has no data rows"])
    return rows


def import_csv(data):
    """Import CSV bytes in one transaction and count added, updated and identical rows."""
    rows = parse(data)
    counts = {"added": 0, "updated": 0, "identical": 0}
    where = " AND ".join(f"{k} = ?" for k in KEY)
    upsert = (f"INSERT OR REPLACE INTO campaign_daily ({','.join(COLUMNS)}) "
              f"VALUES ({','.join('?' * len(COLUMNS))})")
    with database.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")  # counts stay true if two imports overlap
        for row in rows:
            old = conn.execute(
                f"SELECT {','.join(COLUMNS)} FROM campaign_daily WHERE {where}",
                [row[COLUMNS.index(k)] for k in KEY]).fetchone()
            if old == row:
                counts["identical"] += 1
                continue
            counts["updated" if old else "added"] += 1
            conn.execute(upsert, row)
    return counts
