import base64

import pytest

from login import Box, new_secret, qr_rows, setup_uri, used_step
from login.second_step import code_at

RFC = base64.b32encode(b"12345678901234567890").decode()


@pytest.mark.parametrize("at,code", [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")])
def test_same_codes_as_the_standard(at, code):
    assert code_at(RFC, at // 30) == code
    assert used_step(RFC, f"{code[:3]} {code[3:]}", None, at) == at // 30


def test_a_code_works_once():
    step = used_step(RFC, "287082", None, 59)
    assert used_step(RFC, "287082", step, 59) is None


def test_clock_may_be_one_beat_off_but_not_two():
    code = code_at(RFC, 100)
    assert [used_step(RFC, code, None, 30 * s) for s in (98, 99, 100, 101, 102)] == [None, 100, 100, 100, None]


@pytest.mark.parametrize("typed", ["", "28708", "2870822", "abcdef", "２８７０８２"])
def test_not_a_code(typed):
    assert used_step(RFC, typed, None, 59) is None


def test_setup_uri_and_qr():
    secret = new_secret()
    uri = setup_uri(secret, "lan@example.vn", "Công ty: Đức Anh")
    assert uri.startswith("otpauth://totp/C%C3%B4ng%20ty%20%20%C4%90") and f"secret={secret}" in uri
    rows = qr_rows(uri)
    assert len({len(r) for r in rows} | {len(rows)}) == 1 and set("".join(rows)) == {"0", "1"}


def test_box():
    key = Box.new_key()
    sealed = Box(key).seal("bí mật", "người 1")
    assert Box(key).open(sealed, "người 1") == "bí mật" and "bí mật" not in sealed
    assert Box(key).open(sealed, "người 2") is None and Box(Box.new_key()).open(sealed, "người 1") is None
