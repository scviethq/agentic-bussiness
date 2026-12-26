import base64

import pytest

from release_signing import (
    InvalidReleaseSignature,
    SignedRelease,
    canonical_json,
    generate_keypair,
    key_id_of,
    sign,
    verify,
)


def test_roundtrip_with_vietnamese_text():
    priv, pub = generate_keypair()
    s = sign({"business": {"name": "Công ty Đức Anh"}, "version": 1}, priv)
    assert verify(s, [pub])["business"]["name"] == "Công ty Đức Anh"


def test_tampered_payload_rejected():
    priv, pub = generate_keypair()
    s = sign({"version": 1}, priv)
    s.payload["version"] = 2
    with pytest.raises(InvalidReleaseSignature):
        verify(s, [pub])


def test_key_rotation():
    old_priv, old_pub = generate_keypair()
    new_priv, new_pub = generate_keypair()
    assert verify(sign({"version": 1}, old_priv), [new_pub, old_pub]) == {"version": 1}
    with pytest.raises(InvalidReleaseSignature):
        verify(sign({"version": 1}, old_priv), [new_pub])


def test_key_id_is_16_hex_of_public_key_hash():
    priv, pub = generate_keypair()
    s = sign({"version": 1}, priv)
    assert s.key_id == key_id_of(pub)
    assert len(s.key_id) == 16 and int(s.key_id, 16) >= 0


def test_garbage_signature_rejected():
    priv, pub = generate_keypair()
    s = sign({"version": 1}, priv)
    bad = SignedRelease(payload=s.payload, signature="không-phải-base64", key_id=s.key_id)
    with pytest.raises(InvalidReleaseSignature):
        verify(bad, [pub])


def test_key_id_cannot_borrow_another_key():
    priv_a, pub_a = generate_keypair()
    priv_b, pub_b = generate_keypair()
    s = sign({"version": 1}, priv_b)
    forged = SignedRelease(payload=s.payload, signature=s.signature, key_id=key_id_of(pub_a))
    with pytest.raises(InvalidReleaseSignature):
        verify(forged, [pub_a, pub_b])


def test_canonical_json_is_reexported_from_blueprint():
    import blueprint

    assert canonical_json is blueprint.canonical_json
    assert canonical_json({"b": 1, "a": "Đ"}) == '{"a":"Đ","b":1}'.encode()


def test_keys_are_raw_32_bytes_base64():
    priv, pub = generate_keypair()
    assert len(base64.b64decode(priv)) == 32 and len(base64.b64decode(pub)) == 32
