import pytest

from blueprint import CURRENT_VERSION, READABLE_VERSIONS, content_hash, validate


@pytest.mark.parametrize("name", ["minh-phat.json", "cua-hang-nho.json"])
def test_examples_valid(name, example):
    assert validate(example(name)) == []


def test_schema_level_invalid_cases(schema_case):
    assert validate(schema_case) != []


def test_minimal_docs_of_every_readable_version_are_valid(minimal_doc):
    for v in READABLE_VERSIONS:
        assert validate(minimal_doc(v)) == [], v


def test_unknown_version_is_a_problem_not_a_crash(minimal_doc):
    problems = validate(minimal_doc(schema_version="9.9"))
    assert len(problems) == 1 and "9.9" in problems[0].message


def test_missing_version_is_a_problem(minimal_doc):
    doc = minimal_doc()
    del doc["schema_version"]
    assert validate(doc) != []


def test_problem_has_path_and_message(minimal_doc):
    doc = minimal_doc()
    doc["business"]["name"] = ""
    [p] = validate(doc)
    assert p.path == "business.name" and p.message


def test_versions():
    assert CURRENT_VERSION == "1.3" and READABLE_VERSIONS == ["1.2", "1.3"]


def test_content_hash_ignores_key_order_and_keeps_vietnamese():
    a = {"b": 1, "a": "Đức Anh"}
    b = {"a": "Đức Anh", "b": 1}
    assert content_hash(a) == content_hash(b) and len(content_hash(a)) == 64
    assert content_hash(a) != content_hash({"a": "Duc Anh", "b": 1})
