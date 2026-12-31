"""Trợ lý thiết kế giả: chỉ hiểu một kiểu câu, đổi một tham số thành con số có trong câu. Đủ để đi trọn đường hỏi, xem khác biệt, nhận."""

from __future__ import annotations

import json
import re

NUMBER = re.compile(r"(\d+(?:[.,]\d+)*)\s*(tỷ|tỉ|triệu|nghìn|ngàn)?")
TIMES = {"tỷ": 10**9, "tỉ": 10**9, "triệu": 10**6, "nghìn": 10**3, "ngàn": 10**3}
HELP = "Tôi là AI giả nên chỉ hiểu câu đổi một con số, ví dụ: đổi mức chiết khấu tự duyệt thành 4%."


def _number(question: str) -> float | None:
    """Số cuối cùng trong câu: "từ 5% xuống 4%" thì lấy 4."""
    found = NUMBER.findall(question)
    if not found:
        return None
    text, unit = found[-1]
    text = text.replace(".", "") if re.fullmatch(r"\d{1,3}(\.\d{3})+", text) else text.replace(",", ".")
    try:
        value = float(text) * TIMES.get(unit, 1)
    except ValueError:
        return None
    return int(value) if value == int(value) else value


def ask(tools: list[dict], messages: list[dict], words, text, say, use) -> dict:
    tool = {t["name"]: t for t in tools}
    asked = max(i for i, m in enumerate(messages) if m["role"] == "user" and text(m))
    question, last = text(messages[asked]), messages[-1]
    if asked == len(messages) - 1:
        return use(tool["doc_ban_nhap"], {"section": "params"}) if _number(question) is not None else say(HELP)
    result, used = last["content"][0], messages[-2]["content"][0]
    if used["name"] == "gui_de_xuat":
        if result.get("is_error"):
            return say(f"Tôi chưa đề xuất được: {result['content']}")
        return say("Tôi đã viết đề xuất. Bạn xem các chỗ đổi bên dưới rồi bấm Nhận hoặc Bỏ.")
    params = json.loads(result["content"])
    ranked = [(len(words(question) & words(p["label"])), k) for k, p in params.items() if p["type"] in ("percent", "money", "number")]
    score, key = max(ranked, default=(0, ""))
    if score < 2:
        return say(HELP)
    value = {**params[key], "default": _number(question)}
    return use(tool["gui_de_xuat"], {"edits": [{"section": "params", "key": key, "value": value}], "reason": f"Đổi “{value['label']}” theo yêu cầu. Quy tắc dùng tham số này nên không phải sửa quy tắc."})
