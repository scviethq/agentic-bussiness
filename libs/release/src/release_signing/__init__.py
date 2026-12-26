"""Ký và kiểm bản phát hành bằng Ed25519 trên canonical JSON của payload."""
import base64
import binascii
import hashlib

from blueprint import canonical_json
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat
from pydantic import BaseModel

__all__ = [
    "InvalidReleaseSignature",
    "SignedRelease",
    "canonical_json",
    "generate_keypair",
    "key_id_of",
    "sign",
    "verify",
]


class InvalidReleaseSignature(ValueError):
    """Chữ ký sai, hỏng, hoặc không có khóa công khai nào khớp key_id."""


class SignedRelease(BaseModel):
    payload: dict
    signature: str
    key_id: str


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.b64decode(text, validate=True)


def generate_keypair() -> tuple[str, str]:
    key = Ed25519PrivateKey.generate()
    priv = key.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return _b64(priv), _b64(pub)


def key_id_of(public_b64: str) -> str:
    return hashlib.sha256(_unb64(public_b64)).hexdigest()[:16]


def sign(payload: dict, private_b64: str) -> SignedRelease:
    key = Ed25519PrivateKey.from_private_bytes(_unb64(private_b64))
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return SignedRelease(
        payload=payload,
        signature=_b64(key.sign(canonical_json(payload))),
        key_id=key_id_of(_b64(pub)),
    )


def verify(signed: SignedRelease, public_keys: list[str]) -> dict:
    matching = [k for k in public_keys if key_id_of(k) == signed.key_id]
    if not matching:
        raise InvalidReleaseSignature(f"Không có khóa công khai nào khớp key_id {signed.key_id}")
    try:
        signature = _unb64(signed.signature)
    except (binascii.Error, ValueError) as e:
        raise InvalidReleaseSignature("Chữ ký không phải base64 hợp lệ") from e
    message = canonical_json(signed.payload)
    for k in matching:
        try:
            Ed25519PublicKey.from_public_bytes(_unb64(k)).verify(signature, message)
            return signed.payload
        except InvalidSignature:
            continue
    raise InvalidReleaseSignature("Chữ ký không khớp nội dung")
