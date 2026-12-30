"""Đọc file Excel, CSV của kế toán. Mọi số liệu ở đây là bịa."""
import io
import zipfile
from datetime import date, datetime

import pytest
from openpyxl import Workbook

from adapters.spreadsheet import BadFile, Table, convert, guess, read_file

FIELDS = {"customer_id": {"type": "string", "label": "Mã khách", "required": True}, "amount": {"type": "money", "label": "Số tiền còn nợ", "required": True},
          "due_date": {"type": "date", "label": "Hạn thanh toán"}, "credit_limit": {"type": "money", "label": "Hạn mức nợ"}}
HEAD = ["Mã khách", "Số tiền còn nợ", "Hạn mức nợ"]
MAP = {"customer_id": "Mã khách", "amount": "Số tiền còn nợ", "credit_limit": "Hạn mức nợ"}


def xlsx(*rows, formats=None, book=None):
    wb = book or Workbook()
    for r in rows:
        wb.active.append(r)
    for cell, f in (formats or {}).items():
        wb.active[cell].number_format = f
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def load(*rows, head=HEAD, mapping=MAP, fields=FIELDS, **kw):
    return convert(read_file("cong-no.xlsx", xlsx(head, *rows, **kw)), mapping, fields)


def amount(*values):
    got = load(*([f"KH-{i}", v, 1] for i, v in enumerate(values)))
    return [r["amount"] for r in got.rows] if not got.errors else [(e.line, e.reason) for e in got.errors]


@pytest.mark.parametrize("value, want", [
    ("1.200.000", 1_200_000), ("1,200,000", 1_200_000), (1200000.0, 1_200_000), ("1.200.000 đ", 1_200_000), ("1 200 000 VND", 1_200_000),
    ("1200000", 1_200_000), ("-1.200.000", -1_200_000), ("(1.200.000)", -1_200_000), ("1.200.000,50", 1_200_000.5), (0, 0), ("0", 0)])
def test_money_written_the_vietnamese_way(value, want):
    [got] = amount(value)
    assert got == want and type(got) is type(want)


@pytest.mark.parametrize("value", ["1.200", "12,5", "1.200,000", "1,200.000", "#N/A", date(2026, 12, 1), True, "chưa rõ", "1.20.000", "-", "", None, "1e6", "٣"])
def test_unclear_money_is_an_error(value):
    [(line, reason)] = amount(value)
    assert line == 2 and reason


def test_one_group_is_clear_when_the_column_shows_the_style():
    """"950.000" đứng một mình thì mơ hồ; cả cột viết kiểu 1.200.000 thì rõ."""
    assert amount("1.200.000", "950.000") == [1_200_000, 950_000]
    assert amount("1.200.000", "950,000")[0][0] == 3


def test_customer_code_keeps_its_zeros():
    got = load(["00123", 1, 1], [123, 1, 1], [456, 1, 1], ["KH 7 ", 1, 1], formats={"A3": "00000"})
    assert [r["customer_id"] for r in got.rows] == ["00123", "00123", "456", "KH 7"]


@pytest.mark.parametrize("shown_as, want", [("00000;-00000", "00123"), ("00000_)", "00123"), ('"KH"00000', None), ("0000-0000", None), ("#,##0", "123"), ("0", "123")])
def test_customer_code_shown_another_way(shown_as, want):
    """Ô chứa 123 nhưng người xem thấy chữ khác: đọc đúng như thấy, hoặc báo dòng đó."""
    got = load([123, 1, 1], formats={"A2": shown_as})
    assert [r["customer_id"] for r in got.rows] == ([want] if want else [])
    assert want or "Text" in got.errors[0].reason


@pytest.mark.parametrize("value", ["9" * 5000, "9" * 16, 1e300, float("inf")])
def test_absurd_number_is_an_error_not_a_crash(value):
    fields = {"amount": {"type": "money"}}
    table = Table(None, ["Nợ"], [(2, [value])])
    [error] = convert(table, {"amount": "Nợ"}, fields).errors
    assert "số tiền" in error.reason


def test_control_characters_are_refused():
    got = convert(read_file("a.csv", "Mã khách,Số tiền còn nợ,Hạn mức nợ\nK\x001BIMAT,1,1\n".encode()), MAP, FIELDS)
    assert "ký tự" in got.errors[0].reason and "BIMAT" not in got.errors[0].reason
    assert read_file("a.csv", "Mã\x00 khách,Nợ\n1,1\n".encode()).columns == ["Mã khách", "Nợ"]


def test_formula_cell_uses_its_saved_value():
    [error] = load(["KH-1", "=1+1", 1]).errors  # openpyxl không tính công thức, như một file chưa mở bằng Excel
    assert error.line == 2 and error.column == "Số tiền còn nợ" and "công thức" in error.reason


def test_columns_are_matched_by_vietnamese_name():
    assert guess(["STT", "ma khach", "SỐ TIỀN CÒN NỢ", "Hạn mức nợ (đồng)"], FIELDS) == {
        "customer_id": "ma khach", "amount": "SỐ TIỀN CÒN NỢ", "credit_limit": "Hạn mức nợ (đồng)"}
    assert guess(["KH", "Dư nợ"], FIELDS, {"customer_id": "KH", "amount": "Dư nợ", "credit_limit": "Cột đã bỏ"}) == {"customer_id": "KH", "amount": "Dư nợ"}
    assert guess(["customer_id", "amount"], FIELDS) == {"customer_id": "customer_id", "amount": "amount"}


def test_unmapped_columns_are_dropped():
    got = load(["KH-1", "Đại lý Một", "0900000000", 5, 9], head=["Mã khách", "Tên khách", "Điện thoại", "Số tiền còn nợ", "Hạn mức nợ"])
    assert got.rows == [{"customer_id": "KH-1", "amount": 5, "credit_limit": 9}]


def test_title_rows_above_the_header():
    table = read_file("x.xlsx", xlsx(["BÁO CÁO CÔNG NỢ"], [], ["Tháng 12"], HEAD, ["KH-1", 5, 9], [None, None, None], ["KH-2", 6, None]))
    got = convert(table, MAP, FIELDS)
    assert table.columns == HEAD and [r["customer_id"] for r in got.rows] == ["KH-1", "KH-2"] and got.rows[1]["credit_limit"] is None


def test_total_row_is_an_error():
    """Dòng cộng ở cuối mà lọt vào thì thành một khách không tên nợ gấp đôi."""
    [error] = load(["KH-1", 5, 9], ["", 5, 9]).errors
    assert (error.line, error.column, error.reason) == (3, "Mã khách", "đang trống")


def test_errors_never_repeat_the_cell():
    got = load(["KH-1", "bí mật 123", 1])
    assert "bí mật" not in str(got.errors)


def test_only_the_first_errors():
    got = load(*([f"KH-{i}", "x", 1] for i in range(80)))
    assert len(got.errors) == 50 and got.error_count == 80


@pytest.mark.parametrize("mapping, why", [({"customer_id": "Mã khách"}, "Số tiền còn nợ"), ({**MAP, "due_date": "Không có"}, "Không có"),
                                         ({**MAP, "la": "Mã khách"}, "la"), ({**MAP, "due_date": "Mã khách"}, "hai lần")])
def test_wrong_mapping(mapping, why):
    with pytest.raises(BadFile, match=why):
        load(["KH-1", 5, 9], mapping=mapping)


@pytest.mark.parametrize("value, want", [(datetime(2027, 1, 5), "2027-01-05"), ("05/01/2027", "2027-01-05"), ("5-1-2027", "2027-01-05"),
                                        ("2027-01-05", "2027-01-05"), (None, None), ("31/02/2027", "error"), (45000, "error"), ("01/2027", "error")])
def test_dates(value, want):
    got = load(["KH-1", 5, value], head=["Mã khách", "Số tiền còn nợ", "Hạn"], mapping={"customer_id": "Mã khách", "amount": "Số tiền còn nợ", "due_date": "Hạn"})
    assert [e.column for e in got.errors] == ["Hạn"] if want == "error" else got.rows[0]["due_date"] == want


def test_csv_header_with_a_repeated_name():
    """Dòng tiêu đề có hai cột trùng tên không được thua dòng dữ liệu."""
    table = read_file("a.csv", "Mã,Tiền,Tiền\nKH-1,Một,Hai\nKH-2,Ba,Bốn\n".encode())
    assert table.columns == ["Mã", "Tiền", "Tiền (2)"] and len(table.rows) == 2


def test_same_column_name_twice():
    assert read_file("x.xlsx", xlsx(["Mã khách", "Số tiền", "Số tiền", None, "Ghi chú"], ["a", 1, 2, 3, 4])).columns == ["Mã khách", "Số tiền", "Số tiền (2)", "Cột D", "Ghi chú"]


@pytest.mark.parametrize("sep", [",", ";", "\t"])
def test_csv(sep):
    text = "\ufeff" + "\r\n".join([sep.join(HEAD), sep.join(["00123", "1200000", "9000000"])])
    assert convert(read_file("a.csv", text.encode()), MAP, FIELDS).rows == [{"customer_id": "00123", "amount": 1_200_000, "credit_limit": 9_000_000}]


def bomb():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", b"0" * 101_000_000)
    return out.getvalue()


def many_strings():
    """File nhỏ nhưng có hơn một triệu chuỗi, mỗi chuỗi tốn vài chục byte bộ nhớ."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/sharedStrings.xml", b"<sst>" + b"<si><t>a</t></si>" * 1_200_000 + b"</sst>")
    return out.getvalue()


def far_row():
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(xlsx(HEAD, ["a", 1, 1], ["b", 1, 1]))) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for i in old.infolist():
            z.writestr(i, old.read(i).replace(b'<row r="3"', b'<row r="99999999999"'))
    return out.getvalue()


@pytest.mark.parametrize("name, data, why", [
    ("a.xlsx", many_strings, "quá lớn"), ("a.xlsx", far_row, "quá nhiều dòng"), ("a.csv", ("a,b\n" + ",".join("12" for _ in range(200)) + "\n").encode() + (",".join("1" for _ in range(200)) + "\n").encode() * 6000, "quá nhiều ô"),
    ("a.xlsx", b"x" * 5_000_001, "5 MB"), ("a.xlsx", bomb, "quá lớn"), ("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "mật khẩu"),
    ("a.xlsx", b"PK\x03\x04hong", "không đọc được"), ("a.xlsx", b"", "không đọc được"), ("a.csv", b"M\xe3,N\xf3\n1,2", "UTF-8"),
    ("a.pdf", b"%PDF", "xlsx"), ("a.csv", b"", "tiêu đề"), ("a.csv", "Mã khách,Nợ\n".encode(), "không có dòng"),
    ("a.csv", ("Mã khách,Nợ\n" + "a,1\n" * 50_001).encode(), "50.000")])
def test_huge_or_broken_file_is_refused(name, data, why):
    with pytest.raises(BadFile, match=why):
        read_file(name, data() if callable(data) else data)


def test_first_visible_sheet_with_data():
    wb = Workbook()
    wb.active.title = "An"
    wb.active.append(HEAD)
    wb.create_sheet("Trống")
    wb.create_sheet("Công nợ").append(HEAD)
    wb["Công nợ"].append(["KH-1", 5, 9])
    wb["An"].sheet_state = "hidden"
    wb.active = 1
    out = io.BytesIO()
    wb.save(out)
    table = read_file("x.xlsx", out.getvalue())
    assert table.sheet == "Công nợ" and len(table.rows) == 1
