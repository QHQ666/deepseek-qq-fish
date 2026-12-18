"""拟人化：打字延迟、分条发送、作息。"""
import random
import re
from datetime import datetime

from . import config

_SENT_RE = re.compile(r"(?<=[。！？!?…~])")


def typing_delay(text: str) -> float:
    """模拟"看到消息 → 开始打字 → 发出去"这段时间。"""
    d = (config.TYPING_BASE
         + len(text) * config.TYPING_PER_CHAR
         + random.uniform(0, config.TYPING_JITTER))
    return min(config.TYPING_MAX, max(1.0, d))


def split_reply(text: str, max_len: int | None = None,
                max_parts: int | None = None) -> list[str]:
    """长回复按句号切开，模拟真人一条条发。"""
    max_len = config.SPLIT_MAX_LEN if max_len is None else max_len
    max_parts = config.SPLIT_MAX_PARTS if max_parts is None else max_parts

    text = text.strip()
    if len(text) <= max_len:
        return [text]

    parts, buf = [], ""
    for seg in _SENT_RE.split(text):
        if not seg:
            continue
        if len(buf) + len(seg) > max_len and buf:
            parts.append(buf)
            buf = seg
        else:
            buf += seg
    if buf:
        parts.append(buf)

    # 整句没有标点可分时，按字数硬切
    if len(parts) == 1 and len(parts[0]) > max_len:
        long_text = parts[0]
        parts = [long_text[i:i + max_len] for i in range(0, len(long_text), max_len)]

    parts = parts[:max_parts]
    if len(parts) == max_parts and sum(len(p) for p in parts) < len(text):
        parts[-1] += "…"          # 明确说没说完，别假装讲完了
    return parts


def is_night(now: datetime | None = None) -> bool:
    """现在是不是深夜（深夜只回一句固定的，不调模型）。"""
    now = now or datetime.now()
    h = now.hour + now.minute / 60
    return config.NIGHT_MODE and (h >= config.NIGHT_START or h < config.NIGHT_END)


def night_reply() -> str:
    return random.choice(config.NIGHT_REPLIES)
