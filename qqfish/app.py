"""消息处理与进程主循环。"""
import asyncio
import json
import random
import time
import traceback

import websockets

from . import config, humanize, llm, memory, onebot

_locks: dict[str, asyncio.Lock] = {}
_tasks: set[asyncio.Task] = set()
_turns: dict[str, int] = {}          # {会话key: 已经聊了多少轮}


async def maybe_extract(chat_key: str, user_key: str):
    """每 EXTRACT_EVERY 轮，在后台把最近对话压成几条长期事实。"""
    n = _turns.get(chat_key, 0) + 1
    _turns[chat_key] = n
    if n % config.EXTRACT_EVERY != 0:
        return
    try:
        added = await asyncio.to_thread(llm.extract_facts, chat_key, user_key)
        if added:
            print(f"[记忆] 新增 {added} 条，现在记得：{memory.load_facts(user_key)}")
    except Exception:
        print("[记忆] 抽取失败（不影响回复）")
        traceback.print_exc()


async def post_moment(websocket, reason: str = "") -> bool:
    """让模型写一条说说，然后真的发到 QQ 空间。"""
    try:
        content = await asyncio.to_thread(llm.compose_moment)
    except Exception:
        traceback.print_exc()
        return False
    if not content:
        return False

    try:
        resp = await onebot.call_action(
            websocket, "send_qzone_msg",
            content=content, ugc_right=config.MOMENT_UGC_RIGHT)
    except Exception:
        traceback.print_exc()
        print("[说说] 发送失败（这个 NapCat 版本可能不支持 send_qzone_msg）")
        return False

    if resp.get("retcode") != 0:
        print(f"[说说] 失败：{resp}")
        return False

    memory.save_moment(content)
    print(f"[说说] 已发布（{reason}）：{content}")
    return True


async def moment_loop(websocket):
    """不是定时发，是隔一阵"想一想"要不要发。"""
    if not config.MOMENT_ENABLED:
        return
    await asyncio.sleep(config.MOMENT_FIRST_DELAY)
    while True:
        try:
            gap_h = (time.time() - memory.last_moment_ts()) / 3600
            if (not humanize.is_night()
                    and gap_h >= config.MOMENT_MIN_GAP_H
                    and random.random() < config.MOMENT_CHANCE):
                await post_moment(websocket, "到点了")
        except asyncio.CancelledError:
            raise
        except Exception:
            traceback.print_exc()
        await asyncio.sleep(config.MOMENT_CHECK_EVERY)


async def handle_event(websocket, ev: dict):
    self_id = str(ev.get("self_id"))
    if self_id == str(ev.get("user_id")):
        return

    segs = ev.get("message") or []
    if isinstance(segs, str):
        segs = onebot.cq_to_segs(segs)

    text = onebot.build_text(segs, self_id)
    if not text.strip():
        return

    is_group = ev.get("message_type") == "group"

    # 群聊只在被 @ 时才说话
    if is_group and "[@我]" not in text:
        return

    # 群聊带上发言人，否则模型分不清是谁在说话
    if is_group:
        sender = ev.get("sender") or {}
        name = sender.get("card") or sender.get("nickname") or str(ev.get("user_id"))
        text = f"{name}：{text}"

    text = text[:config.TEXT_LIMIT].strip()
    if not text:
        return

    # 只有 .env 里的 OWNER_QQ 才算"主人"，其他人一律不算
    is_owner = bool(config.OWNER_QQ) and str(ev.get("user_id")) == str(config.OWNER_QQ)
    who = "主人" if is_owner else "他人"
    print(f"[{who}] {ev.get('message_type')} {ev.get('user_id')}说： {text}")

    if is_group:
        key = f"group_{ev.get('group_id')}"
        action = "send_group_msg"
        params = {"group_id": ev.get("group_id")}
    else:
        key = f"private_{ev.get('user_id')}"
        action = "send_private_msg"
        params = {"user_id": ev.get("user_id")}

    # 主人说"发条说说" → 立刻发一条（顺便当手动测试的入口）
    if is_owner and "说说" in text and any(k in text for k in ("发", "写", "来")):
        ok = await post_moment(websocket, "主人让发")
        params["message"] = "发好了" if ok else "没发出去 你看下控制台"
        await websocket.send(json.dumps({"action": action, "params": params, "echo": "1"},
                                        ensure_ascii=False))
        return

    # 同一个会话加锁：两条消息同时改历史会乱；不同会话之间互不影响
    user_key = f"user_{ev.get('user_id')}"
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        if humanize.is_night():
            # 深夜不叫模型，回一句短的就去睡（省钱，也更像人）
            reply = humanize.night_reply()
            print(f"[深夜] 只回一句：{reply}")
        else:
            try:
                reply = await asyncio.to_thread(llm.ask_model, text, key, is_owner, user_key)
            except Exception:
                traceback.print_exc()
                reply = "我这儿卡了一下，等我缓缓"

        # 模拟打字时间（随机，不是固定值）
        delay = humanize.typing_delay(reply)
        print(f"[等待] {delay:.1f} 秒后发出")
        await asyncio.sleep(delay)

        # 长回复拆成多条，一条条发
        parts = humanize.split_reply(reply)
        for i, part in enumerate(parts):
            if i:
                await asyncio.sleep(random.uniform(*config.SPLIT_GAP))
            params["message"] = part
            payload = {"action": action, "params": params, "echo": "1"}
            await websocket.send(json.dumps(payload, ensure_ascii=False))

    # 说完了，顺手在后台总结一下"关于这个人的事实"
    if not humanize.is_night():
        _spawn(maybe_extract(key, user_key))


def _spawn(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def safe_handle(websocket, ev: dict):
    """后台任务里没人 await 它，异常必须自己接住，否则会被静默吞掉。"""
    try:
        await handle_event(websocket, ev)
    except websockets.ConnectionClosed:
        print("连接已关闭，这条消息没发出去")
    except Exception:
        traceback.print_exc()
        print("这条消息处理失败，已跳过")


def _headers() -> dict:
    if config.ONEBOT_TOKEN:
        return {"Authorization": f"Bearer {config.ONEBOT_TOKEN}"}
    return {}


async def run_once():
    async with websockets.connect(config.ONEBOT_WS,
                                  additional_headers=_headers(),
                                  ping_interval=20) as websocket:
        print("连接成功")
        moment_task = asyncio.create_task(moment_loop(websocket))
        try:
            async for raw in websocket:
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    print(f"收到无法解析的消息：{raw[:200]}")
                    continue

                # 这是"我发出去的动作"的回包，交给等它的那个 Future
                if onebot.take_pending(data):
                    continue

                # 事件丢到后台处理，让循环立刻回去收下一条
                _spawn(safe_handle(websocket, data))
        finally:
            moment_task.cancel()


async def main():
    total, chats = memory.stats()
    print(f"记忆库：{config.DB_PATH}（{total} 条消息 / {chats} 个会话）")
    down = False
    while True:
        try:
            await run_once()
            print("连接已关闭")
            down = False
        except asyncio.CancelledError:
            raise
        except (OSError, websockets.ConnectionClosed) as e:
            # 断线是常态：只在第一次断开时打一行，之后静默重试，别刷屏
            if not down:
                print(f"[断开] {type(e).__name__}: {e}（之后每 5 秒静默重试）")
                down = True
        except Exception:
            traceback.print_exc()
            print("连接断开，5 秒后重连")
        await asyncio.sleep(5)
