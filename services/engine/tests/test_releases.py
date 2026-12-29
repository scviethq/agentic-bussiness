import pytest
import sqlalchemy as sa

from core.catalog import load_catalog
from core.compiler import CompileError, compile_blueprint
from engine import releases, trace


def test_new_release_is_seen_without_restart(engine, publish, minh_phat):
    publish(minh_phat)
    first = releases.current(engine)
    minh_phat["params"]["self_approve_max"]["default"] = 7
    publish(minh_phat)
    second = releases.current(engine)
    assert (first.seq, first.program.params["self_approve_max"]) == (1, 5)
    assert (second.seq, second.program.params["self_approve_max"]) == (2, 7)
    assert releases.at(engine, 1).program.params["self_approve_max"] == 5


def test_release_is_compiled_once(engine, publish, minh_phat):
    publish(minh_phat)
    assert releases.current(engine) is releases.current(engine) is releases.at(engine, 1)


def test_no_release_yet(engine):
    with pytest.raises(releases.NoRelease, match="chưa nhận bản phát hành"):
        releases.current(engine)


def test_accepted_release_is_not_checked_again(engine, publish, minh_phat):
    """Bản chạy đã nhận bản này rồi. Bộ kiểm tra mới hơn thấy lỗi thì cũng không được làm đứng doanh nghiệp."""
    minh_phat["systems"]["sys_1"]["name"] = ""
    seq = publish(minh_phat)
    with pytest.raises(CompileError, match="K16"):
        compile_blueprint(minh_phat, load_catalog())
    assert releases.at(engine, seq).program.rules == minh_phat["rules"]


@pytest.mark.parametrize("sql", ["UPDATE audit.entry SET actor = 'x'", "DELETE FROM audit.entry", "TRUNCATE audit.entry"])
def test_audit_cannot_be_changed(engine, sql):
    with engine.begin() as c:
        trace.audit(c, "u_sale", "test", x=1)
    with pytest.raises(sa.exc.DBAPIError, match="chỉ được thêm"), engine.begin() as c:
        c.execute(sa.text(sql))
