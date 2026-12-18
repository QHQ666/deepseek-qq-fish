"""DeepSeek 模型调用：主回复、事实抽取、说说生成。"""
from openai import OpenAI

from . import config, memory
from .persona import PERSONA

_client: OpenAI | None = None


def get_client() -> OpenAI:
    """懒加载客户端：import 这个模块时不需要 API Key 已经配好。"""
    global _client
    if _client is None:
        _client = OpenAI(api_key=config.DEEPSEEK_API_KEY,
                         base_url=config.DEEPSEEK_BASE_URL)
    return _client


def _system_prompt(is_owner: bool, user_key: str) -> str:
    if is_owner:
        prompt = PERSONA + (
            "\n\n## 当前对话对象\n现在和你说话的是主人。"
            "可以叫他一声「主人」，但别每句都叫，隔几句叫一次就行。"
        )
    else:
        prompt = PERSONA + (
            "\n\n## 当前对话对象\n现在和你说话的不是主人，是别人。"
            "不要叫他主人，也不要对他撒娇、吃醋、说黏人的话；正常说话就行。"
        )

    # 长期记忆：关于这个人的事实，接在 system 后面（固定部分在前，缓存才命得中）
    known = memory.load_facts(user_key)
    if known:
        prompt += "\n\n## 你记得关于他的事\n" + "\n".join(f"- {f}" for f in known)
    return prompt


def ask_model(text: str, chat_key: str, is_owner: bool, user_key: str) -> str:
    """主回复：存下用户这句 → 带上历史请求模型 → 存下回答。"""
    sys_prompt = _system_prompt(is_owner, user_key)

    mid = memory.save_message(chat_key, "user", text)
    try:
        hist = memory.load_history(chat_key, config.MAX_MSGS)   # 刚存的那条也在里面
        resp = get_client().chat.completions.create(
            model=config.DEEPSEEK_MODEL,
            messages=[{"role": "system", "content": sys_prompt}] + hist,
            extra_body={"thinking": {"type": "disabled"}},
        )
    except Exception:
        memory.delete_message(mid)          # 回滚：别在历史里留下一条没人回答的问话
        raise

    answer = resp.choices[0].message.content or "……我刚刚走神了"
    memory.save_message(chat_key, "assistant", answer)
    memory.trim_history(chat_key, config.MAX_MSGS)
    return answer


EXTRACT_PROMPT = (
    "从下面的聊天记录里，提取关于「对方」的、以后还值得记住的事实："
    "身份、喜好、正在做的事、经历、身边的人和宠物。\n"
    "要求：每条一行；每条不超过 15 个字；最多 3 条；只写事实，不写评价。\n"
    "如果没什么值得记的，就只输出一个「无」。不要输出任何别的内容。"
)


def extract_facts(chat_key: str, user_key: str) -> int:
    """让模型从最近几轮对话里总结出"关于这个人的事实"，存进 facts 表。"""
    hist = memory.load_history(chat_key, 8)
    if not hist:
        return 0
    convo = "\n".join(f"{h['role']}：{h['content']}" for h in hist)
    resp = get_client().chat.completions.create(
        model=config.DEEPSEEK_MODEL,
        messages=[{"role": "system", "content": EXTRACT_PROMPT},
                  {"role": "user", "content": convo}],
        extra_body={"thinking": {"type": "disabled"}},
    )
    out = (resp.choices[0].message.content or "").strip()
    if not out or out == "无":
        return 0
    facts = [line.strip(" -•·　\t") for line in out.splitlines() if line.strip()]
    return memory.save_facts(user_key, facts[:3])


MOMENT_PROMPT = (
    "你在自己的 QQ 空间发一条说说。\n"
    "要求：15~40 字；像真人随手发的；有情绪、没道理、甚至只有半句话；"
    "不总结、不升华、不讲道理；不加话题标签；句尾不加 emoji；"
    "不要提任何具体的人、不要提聊天内容、不要提 AI。\n"
    "只输出说说正文，不要引号，不要任何解释。"
)


def compose_moment() -> str:
    """生成一条说说。只用人设，不掺任何人的隐私。"""
    recent = memory.recent_moments(5)
    avoid = ""
    if recent:
        avoid = "\n别和这几条已经发过的重复或近似：\n" + "\n".join(f"- {r}" for r in recent)
    resp = get_client().chat.completions.create(
        model=config.DEEPSEEK_MODEL,
        messages=[{"role": "system", "content": PERSONA + "\n" + MOMENT_PROMPT},
                  {"role": "user", "content": "写一条。" + avoid}],
        extra_body={"thinking": {"type": "disabled"}},
    )
    return (resp.choices[0].message.content or "").strip().strip('"“”')[:80]
