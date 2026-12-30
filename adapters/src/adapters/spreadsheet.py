"""File Excel và CSV làm phần mềm nguồn, chỉ đọc.

File được đọc thành các dòng theo tên chuẩn rồi giữ trong CSDL của bản chạy (`mirror`); file gốc không được lưu. Chỗ nào
hiểu được hai cách thì báo lỗi, không đoán: một số tiền đọc nhầm sẽ thành một đơn được giao sai.
"""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections.abc import Iterator
from copy import copy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

import sqlalchemy as sa
from openpyxl import load_workbook

from .base import equals, narrow

MAX_BYTES, MAX_ROWS, MAX_COLUMNS = 5_000_000, 50_000, 200
MAX_UNZIPPED, MAX_TEXTS = 100_000_000, 25_000_000  # phần chữ dùng chung nằm trọn trong bộ nhớ nên giới hạn chặt hơn
MAX_STRINGS, MAX_CELLS = 250_000, 600_000  # mỗi chuỗi, mỗi ô tốn vài chục byte dù trong file chỉ là một chữ
LAST_ROW = 1_048_576  # dòng cuối của Excel; file ghi số dòng lớn hơn là file hỏng
MAX_NUMBER = 10**15  # Excel chỉ giữ đúng 15 chữ số
HEADER_WITHIN = 20
MAX_ERRORS = 50
LOCAL = timezone(timedelta(hours=7))


class BadFile(Exception):
    """File hay cách ghép cột không dùng được, với câu tiếng Việt cho người nạp. Không bao giờ nhắc lại nội dung ô."""


class _Mark:
    """Ô không có giá trị dùng được. `reason` là câu báo lỗi."""

    def __init__(self, reason: str):
        self.reason = reason


NO_RESULT = _Mark("công thức chưa có kết quả, hãy mở file bằng Excel rồi lưu lại")
BROKEN = _Mark("ô đang báo lỗi trong Excel")


@dataclass(frozen=True)
class Table:
    sheet: str | None
    columns: list[str]
    rows: list[tuple[int, list[Any]]]  # (số dòng trong file, các ô)


@dataclass(frozen=True)
class RowError:
    line: int
    column: str
    reason: str


@dataclass(frozen=True)
class Converted:
    rows: list[dict]
    errors: list[RowError] = field(default_factory=list)  # những lỗi đầu tiên
    error_count: int = 0


# ---- đọc file


def read_file(name: str, data: bytes) -> Table:
    if len(data) > MAX_BYTES:
        raise BadFile("File lớn hơn 5 MB")
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise BadFile("File đang có mật khẩu, hoặc là file .xls kiểu cũ. Hãy bỏ mật khẩu và lưu lại dạng .xlsx")
    kind = name.rpartition(".")[2].lower()
    if kind == "csv":
        sheet, lines = None, _csv_lines(data)
    elif kind == "xlsx":
        sheet, lines = _xlsx_lines(data)
    else:
        raise BadFile("Chỉ nhận file .xlsx và .csv")
    return _table(sheet, lines)


def _csv_lines(data: bytes) -> Iterator[tuple[int, list[Any]]]:
    import csv

    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise BadFile("File CSV không phải dạng UTF-8. Hãy lưu lại bằng “CSV UTF-8”, hoặc nạp file .xlsx") from None
    first = text.split("\n", 1)[0]
    reader = csv.reader(io.StringIO(text), delimiter=max(",;\t", key=first.count))
    try:
        for cells in reader:
            yield reader.line_num, [c.strip() or None for c in cells[:MAX_COLUMNS]]
    except csv.Error:
        raise BadFile("File CSV không đọc được") from None


def _xlsx_lines(data: bytes) -> tuple[str, Iterator[tuple[int, list[Any]]]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            sizes = {i.filename: i.file_size for i in z.infolist()}
            texts = [n for n in sizes if n.lower().endswith("sharedstrings.xml")]
            if sum(sizes.values()) > MAX_UNZIPPED or any(sizes[n] > MAX_TEXTS or _strings(z, n) > MAX_STRINGS for n in texts):
                raise BadFile("Nội dung file quá lớn. Hãy xóa bớt các sheet không cần rồi nạp lại")
        values = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet = next((s.title for s in values.worksheets if s.sheet_state == "visible" and _has_rows(s)), None)
    except BadFile:
        raise
    except Exception:  # openpyxl ném đủ loại lỗi với file hỏng
        raise BadFile("File .xlsx không đọc được, có thể bị hỏng") from None
    if sheet is None:
        raise BadFile("File không có dòng tiêu đề")
    # Đọc lại chính sheet đó dưới dạng công thức, dùng chung bảng chữ: mở file lần hai thì tốn gấp đôi bộ nhớ.
    formulas, raw = copy(values), copy(values[sheet])
    formulas._data_only, raw.parent = False, formulas
    return sheet, _cells(values[sheet], raw)


def _strings(z: zipfile.ZipFile, name: str) -> int:
    count, tail = 0, b""
    with z.open(name) as f:
        while part := f.read(1 << 20):
            text = tail + part
            whole = text.rfind(b"<") if len(part) == 1 << 20 else len(text)
            count += len(re.findall(rb"<(?:\w+:)?si[\s/>]", text[:whole]))
            tail = text[whole:][-100:]
    return count


def _has_rows(sheet) -> bool:
    sheet.reset_dimensions()  # kích thước ghi trong file hay sai, tin nó thì mất dòng
    return sum(any(v is not None for v in r) for r in sheet.iter_rows(values_only=True, max_row=HEADER_WITHIN)) > 1


def _cells(values, formulas) -> Iterator[tuple[int, list[Any]]]:
    values.reset_dimensions(), formulas.reset_dimensions()
    last = None
    try:
        for n, (row, raw) in enumerate(zip(values.iter_rows(max_col=MAX_COLUMNS), formulas.iter_rows(max_col=MAX_COLUMNS)), 1):
            if n > LAST_ROW:
                raise BadFile("File có quá nhiều dòng. Hãy xóa các dòng trống ở cuối rồi nạp lại")
            if row is last:
                continue  # khoảng trống giữa hai dòng có dữ liệu: openpyxl trả lại đúng một dòng trống, có khi cả triệu lần
            last = row
            yield n, [_cell(c, f) for c, f in zip(row, raw)]
    except BadFile:
        raise
    except Exception:
        raise BadFile("File .xlsx không đọc được, có thể bị hỏng") from None


def _cell(cell, raw) -> Any:
    v = cell.value
    if v is None:
        return NO_RESULT if raw.value is not None else None
    if cell.data_type == "e":
        return BROKEN
    if isinstance(v, str):
        return v.strip() or None
    # Ô số hiện "00123" nhờ định dạng 00000: người nhìn thấy số 0 ở đầu, nên giữ như họ thấy.
    if isinstance(v, int) and not isinstance(v, bool):
        style = re.sub(r"_.$", "", (cell.number_format or "").split(";")[0])
        if re.fullmatch("0{2,}", style) and v >= 0:
            return _Padded(v, str(v).zfill(len(style)))
        if re.search(r'"|\\|00|0-0', style.split(".")[0]):
            return _Padded(v, None)
    return v


class _Padded(int):
    """Số nguyên hiện khác giá trị của nó. `shown` trống là không chắc người xem thấy gì."""

    def __new__(cls, value: int, shown: str | None):
        made = super().__new__(cls, value)
        made.shown = shown
        return made


def _table(sheet: str | None, lines: Iterator[tuple[int, list[Any]]]) -> Table:
    top, rows, count = [], [], 0
    for n, cells in lines:
        count += sum(c is not None for c in cells)
        if count > MAX_CELLS:
            raise BadFile("File có quá nhiều ô. Hãy chỉ giữ các cột cần dùng rồi nạp lại")
        if n <= HEADER_WITHIN:
            top.append((n, cells))
        elif any(c is not None for c in cells):
            rows.append((n, cells))
        if len(rows) > MAX_ROWS:
            raise BadFile("File có hơn 50.000 dòng")
    # Trên bảng thường có vài dòng tên báo cáo: dòng tiêu đề là dòng có nhiều ô chữ nhất.
    header = max(top, key=lambda x: (sum(isinstance(c, str) and any(ch.isalpha() for ch in c) for c in x[1]), -x[0]), default=None)
    if header is None or not any(isinstance(c, str) for c in header[1]):
        raise BadFile("File không có dòng tiêu đề")
    rows = [(n, cells) for n, cells in top if n > header[0] and any(c is not None for c in cells)] + rows
    if not rows:
        raise BadFile("File không có dòng dữ liệu nào")
    if len(rows) > MAX_ROWS:
        raise BadFile("File có hơn 50.000 dòng")
    width = max(len(header[1]), *(len(c) for _, c in rows))
    names: list[str] = []
    for i in range(width):
        cell = header[1][i] if i < len(header[1]) else None
        name = " ".join(CONTROL.sub("", str(cell)).split()) if cell is not None and not isinstance(cell, _Mark) else ""
        if not name and all(i >= len(c) or c[i] is None for _, c in rows):
            name = None
        names.append(name if name is None else _unique(name or f"Cột {_letter(i)}", names))
    keep = [i for i, name in enumerate(names) if name is not None]
    return Table(sheet, [names[i] for i in keep], [(n, [c[i] if i < len(c) else None for i in keep]) for n, c in rows])


def _unique(name: str, seen: list[str]) -> str:
    n, out = 1, name
    while out in seen:
        n += 1
        out = f"{name} ({n})"
    return out


def _letter(i: int) -> str:
    return (chr(64 + i // 26) if i >= 26 else "") + chr(65 + i % 26)


# ---- ghép cột


def _plain(text: str) -> str:
    """Bỏ dấu, chữ thường, chỉ giữ chữ và số."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if not unicodedata.combining(c))).split())


def guess(columns: list[str], fields: dict[str, dict], remembered: dict[str, str] | None = None) -> dict[str, str]:
    """Trường → cột. Theo lần nạp trước, rồi theo tên giống hệt, rồi tên này nằm trong tên kia."""
    out = {f: c for f, c in (remembered or {}).items() if c in columns and f in fields}
    named = {c: _plain(c) for c in columns}
    for same in (lambda a, b: a == b, lambda a, b: len(min(a, b, key=len)) > 4 and (f" {a} " in f" {b} " or f" {b} " in f" {a} ")):
        for f, spec in fields.items():
            if f in out:
                continue
            wanted = [_plain(spec.get("label", f)), _plain(f)]
            if hit := next((c for c in columns if c not in out.values() and any(same(named[c], w) for w in wanted)), None):
                out[f] = hit
    return {f: out[f] for f in fields if f in out}


def convert(table: Table, mapping: dict[str, str], fields: dict[str, dict]) -> Converted:
    """Các dòng theo tên chuẩn. Sai một dòng là cả file chưa dùng được; cột không ghép thì bỏ."""
    label = lambda f: fields[f].get("label", f)
    for f, column in mapping.items():
        if f not in fields:
            raise BadFile(f"Loại dữ liệu này không có trường {f}")
        if column not in table.columns:
            raise BadFile(f"File không có cột “{column}”")
    if len(set(mapping.values())) < len(mapping):
        raise BadFile("Một cột được chọn hai lần")
    if missing := [label(f) for f, spec in fields.items() if spec.get("required") and f not in mapping]:
        raise BadFile(f"Chưa chọn cột cho {', '.join(missing)}")
    at = {f: table.columns.index(c) for f, c in mapping.items()}
    style = {f: _separator(cells[i] for _, cells in table.rows) for f, i in at.items()}
    rows, errors, count = [], [], 0
    for line, cells in table.rows:
        row = {}
        for f, i in at.items():
            try:
                row[f] = _value(cells[i], fields[f], style[f])
            except ValueError as e:
                count += 1
                if len(errors) < MAX_ERRORS:
                    errors.append(RowError(line, mapping[f], str(e)))
        rows.append(row)
    return Converted([] if count else rows, errors, count)


def _value(v: Any, spec: dict, sep: str | None) -> Any:
    if isinstance(v, _Mark):
        raise ValueError(v.reason)
    if v is None:
        if spec.get("required"):
            raise ValueError("đang trống")
        return None
    return {"money": _number, "number": _number, "date": _date, "datetime": _date, "boolean": _yes}.get(spec["type"], _text)(v, spec["type"], sep)


def _text(v: Any, kind: str, sep: str | None) -> str:
    if isinstance(v, _Padded):
        if v.shown is None:
            raise ValueError("số trong ô khác với chữ đang hiện, hãy đổi cột này sang dạng Text")
        return v.shown
    if isinstance(v, str):
        if CONTROL.search(v):
            raise ValueError("có ký tự không đọc được, hãy gõ lại ô này")
        return v
    if isinstance(v, bool) or isinstance(v, float) and not v.is_integer():
        raise ValueError("phải là chữ hoặc số nguyên")
    if isinstance(v, (int, float)):
        return str(int(v))
    raise ValueError("phải là chữ, đang là ngày giờ")


CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _yes(v: Any, kind: str, sep: str | None) -> bool:
    if isinstance(v, bool):
        return v
    raise ValueError("phải là đúng hoặc sai")


CURRENCY = re.compile(r"(?:đ|₫|đồng|vnđ|vnd)\.?$", re.IGNORECASE)


def _bare(v: str) -> str:
    """Bỏ khoảng trắng và chữ đồng ở cuối; số âm viết trong ngoặc đổi thành dấu trừ."""
    text = re.sub(r"\s", "", v)
    text = CURRENCY.sub("", text)
    return f"-{text[1:-1]}" if re.fullmatch(r"\([^()]*\)", text) else text


def _separator(cells: Iterator[Any]) -> str | None:
    """Dấu ngăn hàng nghìn của cả cột, khi có ít nhất một số viết rõ, như 1.200.000."""
    found = {m[1] for c in cells if isinstance(c, str) and (m := re.match(r"-?[0-9]{1,3}([.,])[0-9]{3}\1[0-9]{3}", _bare(c)))}
    return found.pop() if len(found) == 1 else None


def _number(v: Any, kind: str, sep: str | None) -> int | float:
    what = "số tiền" if kind == "money" else "con số"
    if isinstance(v, (int, float)) and not abs(v) < MAX_NUMBER or isinstance(v, str) and len(v) > 40:
        raise ValueError(f"{what} quá lớn")
    got = _read_number(v, kind, sep, what)
    if abs(got) >= MAX_NUMBER:
        raise ValueError(f"{what} quá lớn")
    return got


def _read_number(v: Any, kind: str, sep: str | None, what: str) -> int | float:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        raise ValueError(f"không phải {what}")
    if not isinstance(v, str):
        return int(v) if v == int(v) else round(v, 4)
    text = _bare(v)
    if re.fullmatch(r"-?[0-9]+", text):
        return int(text)
    if m := re.fullmatch(r"(-?[0-9]{1,3}(?:([.,])[0-9]{3})(?:\2[0-9]{3})*)(?:([.,])([0-9]{1,2}))?", text):
        whole, group, point, rest = m.groups()
        clear = whole.count(group) > 1 or point not in (None, group) or group == sep
        if clear and point != group and not whole.lstrip("-").startswith("0"):
            digits = whole.replace(group, "")
            return float(f"{digits}.{rest}") if rest else int(digits)
        raise ValueError(f"{what} viết không rõ dấu chấm, dấu phẩy là hàng nghìn hay phần lẻ")
    if kind == "number" and (m := re.fullmatch(r"(-?[0-9]+)[.,]([0-9]{1,2}|[0-9]{4,})", text)):
        return float(f"{m[1]}.{m[2]}")
    raise ValueError(f"không phải {what}, hoặc viết không rõ")


def _date(v: Any, kind: str, sep: str | None) -> str:
    if isinstance(v, str):
        for f in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M"):
            try:
                v = datetime.strptime(v, f)
                break
            except ValueError:
                pass
    if isinstance(v, date) and not isinstance(v, datetime):
        v = datetime(v.year, v.month, v.day)
    if not isinstance(v, datetime):
        raise ValueError("không phải ngày, hãy viết như 05/01/2027")
    return v.date().isoformat() if kind == "date" else v.replace(tzinfo=LOCAL).isoformat()


# ---- nguồn dữ liệu cho bộ máy


class SpreadsheetAdapter:
    """Đọc lần nạp đang dùng. File là của khách nên không bao giờ ghi ngược."""

    can_find_by_key = False

    def refuses_to_write(self, entity: str, by: str | None = None) -> str | None:
        return "Bảng tính chỉ đọc được"

    def __init__(self, engine: sa.Engine, system_id: str):
        self.engine, self.system_id = engine, system_id

    def read(self, entity: str, **where) -> list[dict]:
        import json

        match = json.dumps(equals(where), ensure_ascii=False)
        with self.engine.connect() as c:
            return narrow(c.execute(sa.text(
                "SELECT r.data FROM mirror.row r JOIN mirror.load l ON l.id = r.load_id "
                "WHERE l.system_id = :s AND l.entity = :e AND l.status = 'current' AND r.data @> CAST(:m AS jsonb)"),
                {"s": self.system_id, "e": entity, "m": match}).scalars(), where)

    def loaded_at(self, entity: str) -> datetime | None:
        """Lúc file đang dùng được nạp. None là chưa nạp lần nào."""
        with self.engine.connect() as c:
            return c.execute(sa.text("SELECT loaded_at FROM mirror.load WHERE system_id = :s AND entity = :e AND status = 'current'"),
                             {"s": self.system_id, "e": entity}).scalar()

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        raise NotImplementedError("bảng tính chỉ đọc")

    def find_by_key(self, entity: str, key: str) -> dict | None:
        raise NotImplementedError("bảng tính chỉ đọc")
