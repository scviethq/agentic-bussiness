"""Bộ chuyển đổi dữ liệu cá nhân: giá trị thật thành mã trước khi gửi cho AI, và ngược lại.

BA khai trường nào của bảng nào phải chuyển (`data_objects`). Không khai thì giữ nguyên. Giá trị được bọc ngay lúc đọc ở
nguồn, nên tool vẫn tính và tìm trên tên thật; tới lúc trả cho AI mới lấy mã ra. Trường đã khai mà ra tới đó không còn bọc
thì giữ lại, không gửi.
"""

from __future__ import annotations

import re
import secrets
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import sqlalchemy as sa
from core.checks.common import PII, source_of
from core.compiler import Program
from login import Box

PREFIX = {"employee": "emp", "customer": "cus", "contact": "con", "unknown": "per"}
PARTS = ("name", "phone", "email", "address", "id_number", "tax_code", "bank_account", "birth_date", "vehicle_plate", "other")
LETTERS = "23456789abcdefghjkmnpqrstvwxyz"
CODE = re.compile(rf"\b(?:{'|'.join(PREFIX.values())})_[{LETTERS}]{{8}}\b(?:\.(?:{'|'.join(PARTS)})\b)?")
LIKE_CODE = re.compile(rf"\b(?:{'|'.join(PREFIX.values())})_\w+(?:\.(?:{'|'.join(PARTS)})\b)?")
LINK = re.compile(r"\[[^\]]*\]\([^)]*\)|(?:https?://|www\.|mailto:)\S+|<[^>]*>")
LONGEST = 14  # tên dài nhất, tính theo tiếng
UNKNOWN = "(không xác định)"
KEPT = "(không gửi được)"


def _check(body: str) -> str:
    return LETTERS[sum((i + 2) * LETTERS.index(x) for i, x in enumerate(body)) % len(LETTERS)]


def new_code(kind: str) -> str:
    body = "".join(secrets.choice(LETTERS) for _ in range(7))
    return f"{PREFIX.get(kind, 'per')}_{body}{_check(body)}"


def good_code(code: str) -> bool:
    body = code.partition(".")[0].rpartition("_")[2]
    return _check(body[:-1]) == body[-1]


# ---- chuẩn hóa để tra


def _plain(word: str) -> str:
    text = unicodedata.normalize("NFD", word.casefold().replace("đ", "d"))
    return "".join(x for x in text if not unicodedata.combining(x))


def _digits(text: str) -> str:
    got = re.sub(r"\D", "", text)
    return "0" + got[2:] if got.startswith("84") and len(got) == 11 else got


def _form(words: list[str]) -> str:
    """Tên một tiếng thì phải đúng cả dấu lẫn chữ hoa, nếu không chữ “an” nào cũng thành chị An."""
    return "w:" + " ".join(map(_plain, words)) if len(words) > 1 else "1:" + unicodedata.normalize("NFC", words[0])


def normal(part: str, value: str) -> str:
    if part == "email":
        return "e:" + value.strip().casefold()
    if part in ("phone", "id_number", "bank_account", "tax_code"):
        return "d:" + (_digits(value) or value.strip().casefold())
    if part == "birth_date":
        return "b:" + value.strip()  # ngày có ở khắp nơi, không dò trong văn bản
    words = re.findall(r"\w+", value)
    return _form(words) if words else "x:" + value


class Veiled(str):
    """Giá trị thật mà AI không được thấy. `shown` là thứ AI thấy thay vào, None là không thấy gì."""

    shown: str | None

    def __new__(cls, real: Any, shown: str | None) -> Veiled:
        made = super().__new__(cls, real.isoformat() if isinstance(real, (date, datetime)) else real)
        made.shown = shown
        return made


@dataclass
class Scanned:
    text: str
    codes: set[str] = field(default_factory=set)
    unsure: list[tuple[str, list[str]]] = field(default_factory=list)  # (chữ đã gõ, các người có thể là)


class Dictionary:
    """Từ điển của một bản chạy. `world`: real hoặc sample."""

    def __init__(self, engine: sa.Engine, box: Box, world: str):
        self.engine, self.box, self.world = engine, box, world

    # ---- thật sang mã

    def people(self, who: Iterable[tuple[str, str, str]]) -> dict[tuple[str, str, str], str]:
        """(hệ thống, loại người, mã ở nguồn) → mã thay thế. Người chưa gặp thì cấp mã mới."""
        who = list(dict.fromkeys(who))
        if not who:
            return {}
        ask = sa.text("SELECT system_id, kind, source_id, code FROM privacy.link WHERE world = :w AND (system_id, kind, source_id) IN "
                      "(SELECT * FROM unnest(CAST(:s AS text[]), CAST(:k AS text[]), CAST(:i AS text[])))")
        given = {"w": self.world, "s": [x[0] for x in who], "k": [x[1] for x in who], "i": [x[2] for x in who]}
        with self.engine.begin() as c:
            known = {(s, k, i): code for s, k, i, code in c.execute(ask, given)}
            fresh = [x for x in who if x not in known]
            if fresh:
                made = {x: self._subject(c, x[1]) for x in fresh}
                c.execute(sa.text("INSERT INTO privacy.link VALUES (:w, :s, :k, :i, :c) ON CONFLICT DO NOTHING"),
                          [{"w": self.world, "s": s, "k": k, "i": i, "c": made[s, k, i]} for s, k, i in sorted(fresh)])
                known = {(s, k, i): code for s, k, i, code in c.execute(ask, given)}  # hai lượt cùng cấp thì lấy mã tới trước
        return known

    def _subject(self, c: sa.Connection, kind: str) -> str:
        while True:
            code = new_code(kind)
            if c.execute(sa.text("INSERT INTO privacy.subject (code, kind, world) VALUES (:c, :k, :w) ON CONFLICT DO NOTHING RETURNING code"),
                         {"c": code, "k": kind, "w": self.world}).first():
                return code

    def remember(self, values: Iterable[tuple[str, str, str]]) -> None:
        """(mã, phần, giá trị). Nguồn đổi tên thì tên mới thành tên hiện, tên cũ vẫn nhận ra được."""
        rows = {(code, part, self.box.mark(normal(part, value))): value for code, part, value in values}
        if not rows:
            return
        with self.engine.begin() as c:
            now = {(r.code, r.part): r.lookup for r in c.execute(
                sa.text("SELECT DISTINCT ON (code, part) code, part, lookup FROM privacy.entry WHERE code = ANY(:c) ORDER BY code, part, seen_at DESC"),
                {"c": sorted({k[0] for k in rows})})}
            fresh = [{"c": code, "p": part, "l": mark, "s": self.box.seal(value, f"{code}.{part}")}
                     for (code, part, mark), value in sorted(rows.items()) if now.get((code, part)) != mark]
            if fresh:
                c.execute(sa.text("INSERT INTO privacy.entry (code, part, lookup, sealed) VALUES (:c, :p, :l, :s) "
                                  "ON CONFLICT (code, part, lookup) DO UPDATE SET sealed = excluded.sealed, seen_at = clock_timestamp()"), fresh)

    def _known(self, forms: Iterable[str]) -> dict[str, list[str]]:
        """Dạng chuẩn hóa → các mã có phần đó. Đã biết là ai thì bỏ các mã tạm."""
        marks = {self.box.mark(f): f for f in forms}
        out: dict[str, set[str]] = {}
        if marks:
            with self.engine.connect() as c:
                for mark, code, part in c.execute(sa.text("SELECT e.lookup, e.code, e.part FROM privacy.entry e JOIN privacy.subject s USING (code) "
                                                          "WHERE e.lookup = ANY(:l) AND s.world = :w"), {"l": list(marks), "w": self.world}):
                    out.setdefault(marks[mark], set()).add(code if part == "name" else f"{code}.{part}")
        return {f: sorted({x for x in got if not x.startswith("per_")} or got) for f, got in out.items()}

    def _stranger(self, part: str, value: str) -> str:
        if known := self._known([normal(part, value)]).get(normal(part, value)):
            return known[0]
        with self.engine.begin() as c:
            code = self._subject(c, "unknown")
        self.remember([(code, part, value)])
        return code if part == "name" else f"{code}.{part}"

    def scan(self, text: str) -> Scanned:
        """Thay các giá trị đã biết trong một đoạn chữ, và mọi thứ có dạng điện thoại, email, CCCD. Tên chưa gặp bao giờ thì
        không nhận ra được, nên chữ tự do không cam kết sạch tuyệt đối."""
        spans: list[tuple[int, int, str, str | None]] = []  # (từ, đến, dạng chuẩn hóa, phần nếu là mẫu cố định)
        for part, name in (("email", "email"), ("phone", "số điện thoại"), ("id_number", "số CCCD")):
            spans += [(m.start(), m.end(), normal(part, m[0]), part) for m in re.finditer(PII[name], text)]
        spans += [(m.start(), m.end(), "d:" + _digits(m[0]), None) for m in re.finditer(r"(?<!\d)\d(?:[ .-]?\d){7,18}(?!\d)", text)]
        words = [(m.start(), m.end()) for m in re.finditer(r"\w+", text)]
        for i in range(len(words)):
            for n in range(1, min(LONGEST, len(words) - i) + 1):
                a, b = words[i][0], words[i + n - 1][1]
                spans.append((a, b, _form([text[x:y] for x, y in words[i:i + n]]), None))
        known = self._known({s[2] for s in spans})
        spans = [s for s in spans if s[2] in known or s[3]]
        out, at, got = [], 0, Scanned("")
        taken = [(m.start(), m.end()) for m in LIKE_CODE.finditer(text)]
        for a, b, form, part in sorted(spans, key=lambda s: (s[0], -s[1])):
            if a < at or any(a < y and b > x for x, y in taken):
                continue
            codes = known.get(form, [])
            if len(codes) == 1:
                code = codes[0]
            else:
                if codes:
                    got.unsure.append((text[a:b], codes))
                code = self._stranger(part or "name", text[a:b]) if not codes else self._mixed(text[a:b])
            out += [text[at:a], code]
            got.codes.add(code.partition(".")[0])
            at = b
        got.text = "".join(out) + text[at:]
        return got

    def _mixed(self, value: str) -> str:
        """Nhiều người cùng tên mà chưa rõ là ai: một mã tạm, không đoán."""
        with self.engine.begin() as c:
            code = self._subject(c, "unknown")
        self.remember([(code, "name", value)])
        return code

    # ---- mã sang thật

    def shown_in(self, place: str, codes: Iterable[str]) -> None:
        rows = [{"p": place, "c": x} for x in sorted({x.partition(".")[0] for x in codes})]
        if rows:
            with self.engine.begin() as c:
                c.execute(sa.text("INSERT INTO privacy.shown VALUES (:p, :c) ON CONFLICT DO NOTHING"), rows)

    def values(self, place: str, codes: Iterable[str]) -> dict[str, str]:
        """Mã → giá trị thật, chỉ những mã đúng dạng và đã xuất hiện ở hội thoại hay hồ sơ này."""
        wanted = {x: (x.partition(".")[0], x.partition(".")[2] or "name") for x in codes if CODE.fullmatch(x) and good_code(x)}
        if not wanted:
            return {}
        with self.engine.connect() as c:
            rows = c.execute(sa.text("SELECT DISTINCT ON (e.code, e.part) e.code, e.part, e.sealed FROM privacy.entry e JOIN privacy.subject s USING (code) "
                                     "JOIN privacy.shown h ON h.code = e.code AND h.place = :p "
                                     "WHERE e.code = ANY(:c) AND s.world = :w ORDER BY e.code, e.part, e.seen_at DESC"),
                             {"p": place, "c": sorted({c for c, _ in wanted.values()}), "w": self.world}).all()
        have = {(r.code, r.part): self.box.open(r.sealed, f"{r.code}.{r.part}") for r in rows}
        return {x: have[k] for x, k in wanted.items() if have.get(k) is not None}

    def reveal(self, text: str, place: str, user_id: str | None) -> str:
        """Dịch lại một đoạn chữ của AI cho người xem. Mã nằm trong đường dẫn thì giữ nguyên, để tên không theo link ra ngoài."""
        links = [(m.start(), m.end()) for m in LINK.finditer(text)]
        free = lambda m: not any(a <= m.start() < b for a, b in links)
        real = self.values(place, {m[0] for m in LIKE_CODE.finditer(text) if free(m)})
        self._log(place, user_id, real)
        return LIKE_CODE.sub(lambda m: real.get(m[0], UNKNOWN) if free(m) else m[0], text)

    def reveal_in(self, value: Any, place: str, user_id: str | None) -> Any:
        """Như trên, cho cả một cấu trúc."""
        if isinstance(value, str):
            return self.reveal(value, place, user_id) if LIKE_CODE.search(value) else value
        if isinstance(value, dict):
            return {k: self.reveal_in(v, place, user_id) for k, v in value.items()}
        return [self.reveal_in(v, place, user_id) for v in value] if isinstance(value, (list, tuple)) else value

    def source_ids(self, place: str, system_id: str, codes: Iterable[str]) -> dict[str, str]:
        """Mã → mã ở phần mềm nguồn, cho tham số kiểu mã khách."""
        wanted = [x for x in codes if CODE.fullmatch(x) and good_code(x)]
        with self.engine.connect() as c:
            return {code: at for code, at in c.execute(sa.text("SELECT l.code, l.source_id FROM privacy.link l JOIN privacy.shown h ON h.code = l.code AND h.place = :p "
                                          "WHERE l.code = ANY(:c) AND l.world = :w AND l.system_id = :s"),
                                  {"p": place, "c": wanted, "w": self.world, "s": system_id})}

    def _log(self, place: str, user_id: str | None, real: dict[str, str]) -> None:
        if real:
            with self.engine.begin() as c:
                c.execute(sa.text("INSERT INTO privacy.reveal_log (user_id, place, codes) VALUES (:u, :p, :c)"), {"u": user_id, "p": place, "c": sorted(real)})

    def forget(self, code: str) -> None:
        """Người này yêu cầu xóa: hội thoại cũ không dịch lại được nữa."""
        with self.engine.begin() as c:
            c.execute(sa.text("DELETE FROM privacy.entry WHERE code = :c"), {"c": code})
            c.execute(sa.text("DELETE FROM privacy.link WHERE code = :c"), {"c": code})


class BadCode(Exception):
    """AI đưa một mã không có ở đây: bịa, chép sai, hoặc của nơi khác."""


class Veil:
    """Bọc một lần gọi tool của AI: tham số đi vào thì dịch lại, dữ liệu đọc ra thì chuyển đi."""

    def __init__(self, dictionary: Dictionary, place: str):
        self.dictionary, self.place = dictionary, place

    def args(self, args: dict, system_of: Callable[[str], str | None]) -> dict:
        """`system_of(tham số)`: phần mềm giữ mã này, None khi tham số không phải mã."""
        return {k: self._arg(v, system_of(k)) for k, v in args.items()}

    def _arg(self, value: Any, system: str | None) -> Any:
        if isinstance(value, dict):
            return {k: self._arg(v, system) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [self._arg(v, system) for v in value]
        if not isinstance(value, str) or not (codes := set(LIKE_CODE.findall(value))):
            return value
        real = self.dictionary.source_ids(self.place, system, codes) if system else self.dictionary.values(self.place, codes)
        if lost := codes - set(real):
            raise BadCode(f"Không có mã {', '.join(sorted(lost))} trong hội thoại này")
        self.dictionary._log(self.place, None, real)
        return LIKE_CODE.sub(lambda m: real[m[0]], value)

    def rows(self, program: Program, holder: str, entity: str, rows: list[dict]) -> list[dict]:
        """Bọc các trường đã khai của những dòng vừa đọc."""
        plan = _plan(program, holder, entity)
        if not plan or not rows:
            return rows
        system = source_of(program.doc, program.catalog.adapters, holder, entity)[0]
        who = lambda row, decl: str(row[decl["key"]]) if decl["key"] and row.get(decl["key"]) is not None else None
        people = self.dictionary.people((system, d["kind"], who(r, d)) for r in rows for f, d in plan.items()
                                        if d["ai"] == "token" and r.get(f) not in (None, "") and who(r, d) is not None)
        out, told = [], []
        for r in rows:
            r = dict(r)
            for f, d in plan.items():
                v = r.get(f)
                if v is None or v == "":
                    continue
                if d["ai"] == "hide":
                    r[f] = Veiled(v, None)
                elif d["ai"] == "scan":
                    r[f] = Veiled(v, self._scan(str(v)))
                elif (code := people.get((system, d["kind"], who(r, d)))) is None:  # nguồn không cho biết là ai
                    r[f] = Veiled(v, self._seen(self.dictionary._stranger(d["part"], str(Veiled(v, None)))))
                else:
                    r[f] = Veiled(v, code if d["part"] == "name" else f"{code}.{d['part']}")
                    told.append((code, d["part"], str(r[f])))
            out.append(r)
        self.dictionary.remember(told)
        self.dictionary.shown_in(self.place, {t[0] for t in told})
        return out

    def _scan(self, text: str) -> str:
        got = self.dictionary.scan(text)
        self.dictionary.shown_in(self.place, got.codes)
        return got.text

    def _seen(self, code: str) -> str:
        self.dictionary.shown_in(self.place, [code])
        return code

    def result(self, program: Program, holder_of: Callable[[str], str | None], tool: str, data: Any) -> tuple[Any, list[str]]:
        """Kết quả tool dưới dạng AI được thấy, và các trường bị giữ lại vì không biết chắc đã chuyển chưa."""
        kept: list[str] = []
        spec = program.catalog.tools[tool]
        origins = {**spec["output"], **spec.get("rows", {})}

        def field_out(name: str, value: Any) -> Any:
            if isinstance(value, Veiled) or value is None:
                return _shown(value)
            if isinstance(value, list) and any(isinstance(x, dict) for x in value) and (name == "rows" or "computed" in origins.get(name, {})):  # danh sách dòng: xét từng trường
                return [{k: field_out(k, v) for k, v in x.items()} if isinstance(x, dict) else _shown(x) for x in value]
            origin = origins.get(name)
            if origin is None or not self._may_pass(program, holder_of, origin):
                if name not in kept:
                    kept.append(name)
                return KEPT
            return _shown(value)

        if isinstance(data, dict):
            return {k: field_out(k, v) for k, v in data.items()}, kept
        return [{k: field_out(k, v) for k, v in row.items()} for row in data], kept

    @staticmethod
    def _may_pass(program: Program, holder_of: Callable[[str], str | None], origin: dict) -> bool:
        if "entity" not in origin:
            return True  # số tính ra
        holder = holder_of(origin["entity"])
        if holder is None:
            return False
        _, adapter, where = source_of(program.doc, program.catalog.adapters, holder, origin["entity"], origin["field"])
        if adapter is None or where is None:
            return False
        return origin["field"] not in _plan(program, holder, origin["entity"])


def _shown(value: Any) -> Any:
    if isinstance(value, Veiled):
        return value.shown
    if isinstance(value, dict):
        return {k: _shown(v) for k, v in value.items()}
    return [_shown(v) for v in value] if isinstance(value, (list, tuple)) else value


def _plan(program: Program, holder: str, entity: str) -> dict[str, dict]:
    """Trường chuẩn → cách chuyển, kèm trường chuẩn cho biết là người nào."""
    doc, adapters = program.doc, program.catalog.adapters
    where = {f: source_of(doc, adapters, holder, entity, f) for f in program.catalog.entities[entity]["fields"]}
    out: dict[str, dict] = {}
    for obj in doc.get("data_objects", {}).values():
        system = doc["module_instances"][obj["module_instance_id"]]["system_id"]
        here = {f: w["field"] for f, (sid, _, w) in where.items() if w and sid == system and w["table"] == obj["table"]}
        for f, column in here.items():
            if decl := obj["fields"].get(column):
                person = obj.get("people", {}).get(decl.get("person"), {})
                out[f] = {"ai": decl["ai"], "part": decl.get("part", "name"), "kind": person.get("kind", "unknown"),
                          "key": next((k for k, col in here.items() if col == person.get("key")), None)}
    return out
