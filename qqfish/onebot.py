"""OneBot v11 协议层：解析消息段、发动作、等回包。"""
import asyncio
import json
import random
import re
import time

CQ_RE = re.compile(r"\[CQ:([A-Za-z0-9_.-]+)((?:,[^\]]*)?)\]")

_pending: dict[str, asyncio.Future] = {}   # {echo: Future}


def cq_to_segs(raw: str) -> list[dict]:
    """把 CQ 码字符串格式的 message 转成消息段数组。"""
    segs, pos = [], 0
    for m in CQ_RE.finditer(raw):
        if m.start() > pos:
            segs.append({"type": "text", "data": {"text": raw[pos:m.start()]}})
        data = {}
        for kv in m.group(2).lstrip(",").split(","):
            if not kv:
                continue
            k, _, v = kv.partition("=")
            data[k] = v.replace("&#91;", "[").replace("&#93;", "]").replace("&amp;", "&")
        segs.append({"type": m.group(1), "data": data})
        pos = m.end()
    if pos < len(raw):
        segs.append({"type": "text", "data": {"text": raw[pos:]}})
    return segs


def build_text(segs, self_id: str) -> str:
    """把消息段数组拼成给模型看的纯文本。"""
    out = []
    for seg in segs:
        t = seg.get("type")
        d = seg.get("data", {})
        if t == "text":
            out.append(d.get("text", ""))
        elif t == "at":
            qq = str(d.get("qq", ""))
            out.append("[@我]" if qq == self_id else f"@{qq}")
        elif t == "image":
            out.append("[图片]")
    return "".join(out)


async def call_action(websocket, action: str, **params):
    """发一个 OneBot 动作并等它的回包（靠 echo 配对）。"""
    echo = f"req_{int(time.time() * 1000)}_{random.randint(100, 999)}"
    fut = asyncio.get_running_loop().create_future()
    _pending[echo] = fut
    try:
        await websocket.send(json.dumps(
            {"action": action, "params": params, "echo": echo}, ensure_ascii=False))
        return await asyncio.wait_for(fut, timeout=15)
    finally:
        _pending.pop(echo, None)


def take_pending(payload: dict) -> bool:
    """如果 payload 是某个待回包动作的响应，交给对应的 Future。"""
    echo = payload.get("echo")
    fut = _pending.get(echo) if echo else None
    if fut is None:
        return False
    if not fut.done():
        fut.set_result(payload)
    return True
