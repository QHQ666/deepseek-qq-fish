"""人设：从仓库根目录的 persona.md 读入，作为 system prompt 的基础。"""
from .config import PERSONA_PATH


def load_persona() -> str:
    if not PERSONA_PATH.exists():
        raise FileNotFoundError(
            f"找不到人设文件 {PERSONA_PATH}。"
            "请先写一份 persona.md（可以参考仓库里的示例）。"
        )
    return PERSONA_PATH.read_text(encoding="utf-8")


# 启动时读一次；改完 persona.md 需要重启进程才生效
PERSONA = load_persona()
