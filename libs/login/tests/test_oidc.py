"""Giấy tờ thật, ký bằng khóa thật, chỉ có đường mạng là giả."""
import base64
import hashlib
import json
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from login.oidc import GOOGLE, Claimed, Oidc, Provider, SsoDown, SsoRefused

TENANT = "11111111-2222-3333-4444-555555555555"
BACK = "https://viec.example.vn/api/sso/callback"
OTHER = Provider("other", "ung-dung", "khoa", url="https://id.example.vn")
GOOGLE_P = Provider("google", "ung-dung", "khoa", domain="example.vn")
MICROSOFT = Provider("microsoft", "ung-dung", "khoa", tenant=TENANT)


class Idp:
    """Bên giữ tài khoản. `said` là những gì nó xác nhận ở lần đăng nhập kế tiếp."""

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    stranger = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def __init__(self, provider, **said):
        self.p, self.calls = provider, []
        now = int(time.time())
        self.said = {"iss": provider.issuer, "aud": "ung-dung", "sub": "ma-1", "iat": now, "exp": now + 300, **said}
        self.about = {"issuer": provider.issuer, "authorization_endpoint": "https://id.example.vn/vao?tenant=a", "token_endpoint": "https://id.example.vn/token",
                      "jwks_uri": "https://id.example.vn/keys", "token_endpoint_auth_methods_supported": ["client_secret_post"]}
        self.sign_with, self.algorithm, self.kid = self.key, "RS256", "k1"
        self.token_answer = None

    def __call__(self, request):
        self.calls.append(request)
        path = request.url.path
        if path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, json=self.about)
        if path == "/keys":
            return httpx.Response(200, json={"keys": [{**json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key())), "kid": "k1", "use": "sig"}]})
        if self.token_answer:
            return self.token_answer
        return httpx.Response(200, json={"access_token": "khong-dung", "id_token": jwt.encode(self.said, self.sign_with, self.algorithm, headers={"kid": self.kid})})

    def enter(self, **change):
        oidc = Oidc(httpx.Client(transport=httpx.MockTransport(self)))
        url, memo = oidc.start(self.p, BACK)
        self.asked = {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}
        self.said = {"nonce": memo["nonce"], **self.said, **change}
        self.memo = memo
        return oidc.finish(self.p, BACK, memo, "ma-mot-lan")


def test_the_whole_way():
    idp = Idp(OTHER, email=" An@Example.VN ")
    assert idp.enter() == Claimed("ma-1", "an@example.vn")
    assert idp.asked["tenant"] == "a" and idp.asked["redirect_uri"] == BACK and idp.asked["scope"] == "openid email profile"
    sent = {k: v[0] for k, v in parse_qs(idp.calls[1].content.decode()).items()}
    assert sent["code"] == "ma-mot-lan" and sent["client_secret"] == "khoa"
    digest = base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest()).rstrip(b"=").decode()
    assert digest == idp.asked["code_challenge"] and idp.asked["code_challenge_method"] == "S256"
    assert idp.memo["verifier"] not in json.dumps(idp.asked)
    assert "khoa" not in repr(OTHER)


def test_basic_when_that_is_all_the_other_side_takes():
    idp = Idp(OTHER, email="an@example.vn")
    del idp.about["token_endpoint_auth_methods_supported"]
    idp.enter()
    assert idp.calls[1].headers["authorization"] == "Basic " + base64.b64encode(b"ung-dung:khoa").decode()
    assert b"client_secret" not in idp.calls[1].content


@pytest.mark.parametrize("change", [
    {"iss": "https://khac.example.vn"}, {"aud": "ung-dung-khac"}, {"exp": int(time.time()) - 3600}, {"nonce": "cua-lan-khac"}, {"nonce": None},
    {"aud": ["ung-dung", "khac"]}, {"aud": ["ung-dung", "khac"], "azp": "khac"}, {"iat": int(time.time()) + 3600},
], ids=["bên phát", "ứng dụng", "quá hạn", "nonce", "thiếu nonce", "nhiều ứng dụng", "azp", "chưa tới giờ"])
def test_papers_that_do_not_hold(change):
    with pytest.raises(SsoRefused):
        Idp(OTHER, email="an@example.vn").enter(**change)


def test_signature_must_be_theirs():
    idp = Idp(OTHER, email="an@example.vn")
    idp.sign_with = idp.stranger
    with pytest.raises(SsoRefused, match="không hợp lệ"):
        idp.enter()
    idp = Idp(OTHER, email="an@example.vn")
    idp.kid = "k2"
    with pytest.raises(SsoRefused, match="khóa lạ"):
        idp.enter()


@pytest.mark.parametrize("algorithm, key", [("none", None), ("HS256", "khoa-cong-khai-lam-mat-khau-chung-32")])
def test_weak_algorithms_are_refused(algorithm, key):
    idp = Idp(OTHER, email="an@example.vn")
    idp.algorithm, idp.sign_with = algorithm, key
    with pytest.raises(SsoRefused, match="không hợp lệ"):
        idp.enter()


def test_google_only_takes_accounts_the_company_manages():
    good = {"email": "an@example.vn", "email_verified": True, "hd": "example.vn"}
    idp = Idp(GOOGLE_P, **good)
    assert idp.enter() == Claimed("ma-1", "an@example.vn") and idp.asked["hd"] == "example.vn"
    for bad in ({"hd": None}, {"hd": "khac.vn"}, {"email_verified": False}, {"email_verified": "true"}):
        with pytest.raises(SsoRefused, match="không thuộc công ty"):
            Idp(GOOGLE_P, **good | bad).enter()


def test_microsoft_ignores_the_email_the_user_can_edit():
    idp = Idp(MICROSOFT, email="giam-doc@example.vn", preferred_username="an@example.vn")
    assert idp.enter().email == "an@example.vn"
    with pytest.raises(SsoRefused):
        Idp(MICROSOFT, preferred_username="an@example.vn", iss="https://login.microsoftonline.com/99999999-2222-3333-4444-555555555555/v2.0").enter()


@pytest.mark.parametrize("said", [{"email": "an@example.vn", "email_verified": False}, {"email": "an@example.vn", "email_verified": "false"}, {}, {"email": "an"}],
                         ids=["chưa xác nhận", "chưa xác nhận, chữ", "thiếu", "không phải email"])
def test_other_providers_need_a_usable_email(said):
    with pytest.raises(SsoRefused):
        Idp(OTHER, **said).enter()


def test_declaration_must_match_the_address():
    idp = Idp(OTHER, email="an@example.vn")
    idp.about["issuer"] = "https://khac.example.vn"
    with pytest.raises(SsoRefused, match="không khớp"):
        idp.enter()
    idp.about = {**idp.about, "issuer": OTHER.url, "token_endpoint": "http://id.example.vn/token"}
    with pytest.raises(SsoRefused, match="https"):
        idp.enter()


def test_what_the_admin_is_told():
    idp = Idp(OTHER, email="an@example.vn")
    for answer, error, said in ((httpx.Response(401, json={"error": "invalid_client"}), SsoRefused, "khóa ứng dụng"), (httpx.Response(400, json={"error": "invalid_grant"}), SsoRefused, "không nhận"),
                                (httpx.Response(503, text="bận"), SsoDown, "503"), (httpx.Response(200, text="<html>"), SsoRefused, "không đúng chuẩn"),
                                (httpx.Response(200, json=["x"]), SsoRefused, "không đúng chuẩn"), (httpx.Response(200, content=b"1" * 1_100_000), SsoRefused, "quá dài")):
        idp.token_answer = answer
        with pytest.raises(error, match=said):
            idp.enter()


def test_declaration_is_kept_for_a_while():
    now = [0.0]
    idp = Idp(OTHER)
    oidc = Oidc(httpx.Client(transport=httpx.MockTransport(idp)), clock=lambda: now[0])
    oidc.start(OTHER, BACK), oidc.start(OTHER, BACK)
    assert len(idp.calls) == 1
    now[0] = 601
    oidc.start(OTHER, BACK)
    assert len(idp.calls) == 2


def test_choosing_another_account():
    idp = Idp(GOOGLE_P)
    oidc = Oidc(httpx.Client(transport=httpx.MockTransport(idp)))
    assert "prompt=select_account" in oidc.start(GOOGLE_P, BACK, choose=True)[0]
    assert "prompt" not in oidc.start(GOOGLE_P, BACK)[0]
    assert GOOGLE == GOOGLE_P.issuer
