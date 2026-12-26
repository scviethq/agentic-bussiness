import pytest

from blueprint import CURRENT_VERSION, READABLE_VERSIONS, CannotUpgrade, upgrade, validate


def test_upgrade_1_2_draft(minimal_doc):  # Điểm soát 8
    old = minimal_doc(schema_version="1.2")
    new = upgrade(old)
    assert old["schema_version"] == "1.2" and new["schema_version"] == "1.3" and validate(new) == []


def test_every_old_version_has_a_path(minimal_doc):
    for v in READABLE_VERSIONS:
        assert upgrade(minimal_doc(schema_version=v))["schema_version"] == CURRENT_VERSION


def test_upgrade_to_same_version_returns_copy(minimal_doc):
    doc = minimal_doc()
    out = upgrade(doc)
    assert out == doc and out is not doc


def test_downgrade_refused(minimal_doc):
    with pytest.raises(CannotUpgrade):
        upgrade(minimal_doc(schema_version="1.3"), to="1.2")


def test_unknown_version_refused(minimal_doc):
    with pytest.raises(CannotUpgrade):
        upgrade(minimal_doc(schema_version="0.9"))
