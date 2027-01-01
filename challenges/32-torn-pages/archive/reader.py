"""Reads the surviving files of a PostgreSQL 17 database and answers the questions.

It is written from the documented storage format and knows nothing about the plan.
"build.py" uses it to make sure that the evidence can be solved.
"""
import hashlib
import struct
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

PAGE = 8192
PG_TYPE, PG_ATTRIBUTE, PG_CLASS = 1247, 1249, 1259
NORMAL = 1  # state of a line pointer
# Flags of a row version
HAS_NULL, KEY_LOCK, EXCL_LOCK, LOCK_ONLY, MULTI = 0x0001, 0x0010, 0x0040, 0x0080, 0x1000
XMIN_COMMITTED, XMIN_INVALID, XMAX_COMMITTED, XMAX_INVALID = 0x0100, 0x0200, 0x0400, 0x0800
ALIGN = {"c": 1, "s": 2, "i": 4, "d": 8}
FIXED = {16: "?", 20: "<q", 21: "<h", 23: "<i", 26: "<I", 700: "<f", 701: "<d", 1082: "<i", 1184: "<q"}


class Row:
    """One version of a row with its header."""

    def __init__(self, page, slot, data):
        self.place, self.data = (page, slot), data
        self.xmin, self.xmax, _, high, low, item, self.flags2, self.flags, self.start = struct.unpack_from("<IIIHHHHHB", data)
        self.next = (high << 16 | low, item)
        self.count = self.flags2 & 0x07FF

    @property
    def frozen(self):
        return self.flags & 0x0300 == 0x0300


class Column:
    def __init__(self, name, type_, length, align, dropped=False, missing=None):
        self.name, self.type, self.length, self.align = name, type_, length, align
        self.dropped, self.missing = dropped, missing


def decompress(data, size):
    """pglz: a control byte describes the next eight items, literal bytes or references."""
    result, position = bytearray(), 0
    while position < len(data) and len(result) < size:
        control, position = data[position], position + 1
        for bit in range(8):
            if position >= len(data) or len(result) >= size:
                break
            if control >> bit & 1:
                length = (data[position] & 0x0F) + 3
                offset = (data[position] & 0xF0) << 4 | data[position + 1]
                position += 2
                if length == 18:
                    length, position = length + data[position], position + 1
                for _ in range(length):
                    result.append(result[-offset])
            else:
                result.append(data[position])
                position += 1
    assert len(result) == size
    return bytes(result)


def numeric(data):
    header = struct.unpack_from("<H", data)[0]
    assert header & 0xC000 == 0x8000, "only the short format is expected"
    weight = header & 0x003F
    weight = weight - 64 if header & 0x0040 else weight
    digits = struct.unpack(f"<{(len(data) - 2) // 2}H", data[2:])
    value = sum((Decimal(digit) * Decimal(10000) ** (weight - index) for index, digit in enumerate(digits)), Decimal(0))
    return (-value if header & 0x2000 else value).quantize(Decimal(1).scaleb(-(header >> 7 & 0x3F)))


class Database:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.base = next(path for path in (self.folder / "base").iterdir())
        magic, count = struct.unpack_from("<ii", (self.base / "pg_filenode.map").read_bytes())
        assert magic == 0x592717
        entries = struct.unpack_from(f"<{2 * count}I", (self.base / "pg_filenode.map").read_bytes(), 8)
        self.mapped = dict(zip(entries[::2], entries[1::2]))
        self.columns = {}
        self.bootstrap()

    # Transactions

    def status(self, xid):
        """0 in progress, 1 committed, 2 aborted, 3 part of another transaction"""
        if xid < 3:
            return 1 if xid else 2
        segment, offset = divmod(xid, PAGE * 32 * 4)
        with open(self.folder / f"pg_xact/{segment:04X}", "rb") as file:
            file.seek(offset // 4)
            return file.read(1)[0] >> offset % 4 * 2 & 3

    def committed(self, xid):
        return self.status(xid) == 1

    def created(self, row):
        return row.frozen or self.committed(row.xmin)

    def deleted(self, row):
        if row.flags & XMAX_INVALID or not row.xmax or row.flags & LOCK_ONLY:
            return False
        assert not row.flags & MULTI, "pg_multixact would be necessary"
        return self.committed(row.xmax)

    def visible(self, row):
        return self.created(row) and not self.deleted(row)

    # Files

    def rows(self, number):
        """All row versions of a file, whether visible or not."""
        data = (self.base / str(number)).read_bytes()
        assert len(data) % PAGE == 0
        for page in range(len(data) // PAGE):
            block = data[page * PAGE:(page + 1) * PAGE]
            lower = struct.unpack_from("<H", block, 12)[0]
            for slot in range(max(0, lower - 24) // 4):
                pointer = struct.unpack_from("<I", block, 24 + 4 * slot)[0]
                offset, state, length = pointer & 0x7FFF, pointer >> 15 & 3, pointer >> 17
                if state == NORMAL:
                    yield Row(page, slot + 1, block[offset:offset + length])

    def values(self, row, columns):
        """Returns {name: raw value}, where short headers are removed and long values stay as they are."""
        result, position = {}, row.start
        for index, column in enumerate(columns):
            if index >= row.count:
                value = column.missing
            elif row.flags & HAS_NULL and not row.data[23 + index // 8] >> index % 8 & 1:
                value = None
            else:
                if column.length != -1 or row.data[position] == 0:
                    position = -(-position // ALIGN[column.align]) * ALIGN[column.align]
                value, position = self.raw(row.data, position, column.length)
            if not column.dropped:
                result[column.name] = value
        return result

    @staticmethod
    def raw(data, position, length):
        if length > 0:
            return data[position:position + length], position + length
        assert length == -1
        first = data[position]
        if first == 1:  # a pointer to the TOAST table
            return ("toast", data[position + 2:position + 18]), position + 18
        if first & 1:
            return data[position + 1:position + (first >> 1)], position + (first >> 1)
        header = struct.unpack_from("<I", data, position)[0]
        size = header >> 2
        content = data[position + 4:position + size]
        if header & 3 == 2:
            info = struct.unpack_from("<I", content)[0]
            assert info >> 30 == 0, "not pglz"
            content = decompress(content[4:], info & 0x3FFFFFFF)
        return content, position + size

    def value(self, raw, column):
        if raw is None:
            return None
        if isinstance(raw, tuple):
            raw = self.toast(raw[1])
        if column.type in FIXED:
            number = struct.unpack(FIXED[column.type], raw)[0]
            return date(2000, 1, 1) + timedelta(days=number) if column.type == 1082 else number
        if column.type == 1700:
            return numeric(raw)
        return raw.rstrip(b"\0").decode() if column.type in (18, 19) else raw.decode() if column.type in (25, 1043) else raw

    def toast(self, pointer):
        size, info, number, table = struct.unpack("<iIII", pointer)
        length, method = info & 0x3FFFFFFF, info >> 30
        relation = next(row for row in self.relations if row["oid"] == table)
        parts = {}
        for row in self.rows(relation["relfilenode"]):
            chunk = self.values(row, self.columns_of(table))
            if struct.unpack("<I", chunk["chunk_id"])[0] == number and self.created(row):
                part = struct.unpack("<i", chunk["chunk_seq"])[0]
                assert part not in parts
                parts[part] = chunk["chunk_data"]
        self.parts = list(parts)  # in the order of the file
        data = b"".join(parts[index] for index in range(len(parts)))
        assert len(data) == length
        if length >= size - 4:
            return data
        assert method == 0, "not pglz"
        assert struct.unpack_from("<I", data)[0] == size - 4
        return decompress(data[4:], size - 4)

    # Catalogs

    def bootstrap(self):
        """The start of pg_attribute has a fixed layout. With it, the catalogs describe themselves."""
        described = {}
        for row in self.rows(self.mapped[PG_ATTRIBUTE]):
            if not self.visible(row):
                continue
            data = row.data[row.start:]
            table, name, type_, length, number = struct.unpack_from("<I64sIhh", data)
            described.setdefault(table, {})[number] = Column(
                name.rstrip(b"\0").decode(), type_, length, chr(data[87]), data[95] != 0)
        self.columns = {table: [columns[number] for number in sorted(columns) if number > 0]
                        for table, columns in described.items()}
        for row in self.rows(self.mapped[PG_ATTRIBUTE]):
            if self.visible(row):
                values = self.values(row, self.columns[PG_ATTRIBUTE])
                if values["atthasmissing"] != b"\0":
                    table, number = struct.unpack("<I", values["attrelid"])[0], struct.unpack("<h", values["attnum"])[0]
                    column = self.columns[table][number - 1]
                    # An array with one element: dimensions, offset, type, length and lower bound come first.
                    column.missing = self.raw(values["attmissingval"], 20, column.length)[0]
        self.all_relations = [(row, {column.name: self.value(raw, column) for column, raw in
                                     zip(self.columns_of(PG_CLASS), self.values(row, self.columns_of(PG_CLASS)).values())})
                              for row in self.rows(self.mapped[PG_CLASS])]
        self.relations = [values for row, values in self.all_relations if self.visible(row)]

    def columns_of(self, table):
        return self.columns[table]

    def table(self, name):
        found = [row for row in self.relations if row["relname"] == name and row["relnamespace"] == 2200]
        assert len(found) == 1
        return found[0]

    def versions(self, name, key=None):
        """All versions of the rows of a table, or only of the row with this number."""
        relation = self.table(name)
        columns = self.columns_of(relation["oid"])
        kept = [column for column in columns if not column.dropped]
        for row in self.rows(relation["relfilenode"]):
            raw = self.values(row, columns)
            if key is None or struct.unpack("<i", raw["id"])[0] == key:
                yield row, raw, {column.name: column for column in kept}


def user_files(database):
    """The files of the three catalogs, the tables in the schema public and their TOAST tables."""
    tables = [row for row in database.relations if row["relnamespace"] == 2200 and row["relkind"] == "r"]
    toast = {row["reltoastrelid"] for row in tables}
    return [database.mapped[number] for number in (PG_CLASS, PG_ATTRIBUTE, PG_TYPE)] + [
        row["relfilenode"] for row in tables + [row for row in database.relations if row["oid"] in toast]]


def solve(database, subject):
    """"subject" has the numbers that the questions name."""
    result = {"table": next(row["relname"] for row in database.relations if row["relfilenode"] == subject["file"])}

    history = [(row, database.value(raw["shelf"], columns["shelf"]))
               for row, raw, columns in database.versions("holdings", subject["holding"]) if database.created(row)]
    current, = (row for row, _ in history if not database.deleted(row))
    result["shelf"], = (value for row, value in history if row.next == current.place and row is not current)

    result["amount"], = (str(database.value(raw["amount"], columns["amount"]))
                         for row, raw, columns in database.versions("payments", subject["payment"])
                         if not row.frozen and database.status(row.xmin) == 2)

    body, = (database.value(raw["body"], columns["body"])
             for row, raw, columns in database.versions("documents", subject["document"]) if database.visible(row))
    result["digest"] = hashlib.sha256(body.encode()).hexdigest()

    fees = [database.value(raw["fee"], columns["fee"])
            for row, raw, columns in database.versions("loans") if database.visible(row)]
    result["rows"], result["fees"] = str(len(fees)), str(sum(fees))
    return result


def check_difficulty(database, subject):
    """Makes sure that the traps exist. The server could have removed or marked the decisive versions."""
    def marked(row):
        return row.flags & (XMIN_COMMITTED | XMIN_INVALID)

    names = [(row, values["relname"]) for row, values in database.all_relations if values["relfilenode"] == subject["file"]]
    assert len({name for _, name in names}) == 3, "a former name is missing"
    assert not any(marked(row) for row, _ in names if not database.created(row)), "the wrong name is marked"

    holding = [(row, database.value(raw["shelf"], columns["shelf"]))
               for row, raw, columns in database.versions("holdings", subject["holding"])]
    assert len(holding) == 5, "a version of the holding is missing"
    undone, = (row for row, _ in holding if not database.created(row))
    current, = (row for row, _ in holding if database.visible(row))
    assert not marked(undone) and current.xmax == undone.xmin and not current.flags & XMAX_INVALID, "the holding is marked"
    assert current.xmin < max(row.xmin for row, _ in holding if database.created(row)), "the last change has the highest ID"

    payment = [row for row, _, _ in database.versions("payments", subject["payment"])]
    assert len(payment) == 4, "a version of the payment is missing"
    assert sum(not marked(row) and row.flags & XMAX_INVALID and not row.xmax for row in payment) == 2, "the payment is marked"

    pointers = [raw["body"] for _, raw, _ in database.versions("documents", subject["document"])]
    assert len(pointers) == 4 and len(set(pointers)) == 3, "a version of the document is missing"
    assert all(pointer[0] == "toast" for pointer in pointers), "a version of the document is not stored in parts"

    loans = [row for row, _, _ in database.versions("loans")]
    visible = sum(map(database.visible, loans))
    wrong = {
        "all versions": len(loans),
        "no xmax": sum(not row.xmax for row in loans),
        "only the marks": sum(not row.flags & XMIN_INVALID and (not row.xmax or bool(row.flags & XMAX_INVALID)) for row in loans),
        "only the marks, deleted if marked": sum(not (not row.frozen and row.flags & XMIN_INVALID)
                                                 and not row.flags & XMAX_COMMITTED for row in loans),
        "locks count as deletions": sum(database.created(row) and not (row.xmax and database.committed(row.xmax))
                                        for row in loans),
        "without pg_xact for new rows": sum(not database.deleted(row) for row in loans),
    }
    assert visible not in wrong.values(), f"a wrong count works: {wrong}"
