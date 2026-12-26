"""Nhận bản phát hành đã ký từ control plane và lưu lại."""
import json

import sqlalchemy as sa
from blueprint import READABLE_VERSIONS
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ValidationError
from release_signing import InvalidReleaseSignature, SignedRelease, verify

router = APIRouter()


class ReleasePayload(BaseModel):
    seq: int
    version: int
    instance_id: str
    issued_at: str
    slug: str
    blueprint: dict


@router.post("/internal/release")
def receive_release(body: SignedRelease, request: Request) -> dict:
    settings = request.app.state.settings
    # Thứ tự kiểm: chữ ký, instance_id, phiên bản schema, seq.
    try:
        verify(body, settings.release_public_keys)
    except InvalidReleaseSignature as e:
        raise HTTPException(401, f"Chữ ký bản phát hành không hợp lệ: {e}") from e
    if body.payload.get("instance_id") != settings.instance_id:
        raise HTTPException(403, "Bản phát hành này dành cho bản chạy khác")
    try:
        payload = ReleasePayload.model_validate(body.payload)
    except ValidationError as e:
        raise HTTPException(422, {"message": "Nội dung bản phát hành thiếu hoặc sai trường",
                                  "errors": json.loads(e.json(include_url=False))}) from e
    schema_version = payload.blueprint.get("schema_version")
    if schema_version not in READABLE_VERSIONS:
        raise HTTPException(422, {
            "message": f"Phiên bản schema {schema_version} không đọc được",
            "readable_versions": READABLE_VERSIONS,
        })

    with request.app.state.engine.begin() as c:
        # Khóa bảng để hai lần gửi đồng thời không cùng vượt qua phép so seq.
        c.execute(sa.text("LOCK TABLE design.release IN SHARE ROW EXCLUSIVE MODE"))
        # So nội dung chứ không so chữ ký: cùng nội dung có thể được ký lại sau khi đổi khóa.
        same = c.execute(sa.text("SELECT payload = CAST(:payload AS jsonb) FROM design.release WHERE seq = :seq"),
                         {"seq": payload.seq, "payload": json.dumps(body.payload, ensure_ascii=False)},
                         ).scalar_one_or_none()
        if same is not None:
            if same:
                return {"version": payload.version}
            raise HTTPException(409, f"seq {payload.seq} đã nhận với nội dung khác")
        current = c.execute(sa.text("SELECT max(seq) FROM design.release")).scalar_one()
        if current is not None and payload.seq < current:
            raise HTTPException(409, f"seq {payload.seq} cũ hơn seq đang giữ {current}")
        c.execute(
            sa.text("INSERT INTO design.release (seq, version, payload, signature, key_id) "
                    "VALUES (:seq, :version, CAST(:payload AS jsonb), :signature, :key_id)"),
            {"seq": payload.seq, "version": payload.version, "payload": json.dumps(body.payload, ensure_ascii=False),
             "signature": body.signature, "key_id": body.key_id},
        )
    return {"version": payload.version}
