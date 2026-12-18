"""集中配置。

敏感项（API Key、Token、主人 QQ）从仓库根目录的 .env 读取；
其余常量是"人味参数"和功能开关，按注释改即可。
"""
import os
from pathlib import Path

from dotenv import load_dotenv

# 仓库根目录（本文件在 qqfish/ 下）
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")

# ── 环境变量（.env）──────────────────────────────────────────
ONEBOT_WS = os.getenv("ONEBOT_WS", "ws://127.0.0.1:3001")
ONEBOT_TOKEN = os.getenv("ONEBOT_TOKEN", "")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
OWNER_QQ = os.getenv("OWNER_QQ", "").strip()   # 只有这个 QQ 号才配被叫"主人"

# ── 数据文件 ─────────────────────────────────────────────────
PERSONA_PATH = BASE_DIR / "persona.md"
DB_PATH = BASE_DIR / "memory.db"

# ── 上下文与记忆 ─────────────────────────────────────────────
MAX_MSGS = 10          # 每个会话最多保留多少条消息（10 条 = 5 轮问答）
EXTRACT_EVERY = 5      # 每聊几轮，后台总结一次"关于这个人的事实"
TEXT_LIMIT = 500       # 单条消息最多截多少字，防止有人贴长文烧钱

# ── 主动行为：自己发 QQ 空间说说 ──────────────────────────────
MOMENT_ENABLED = True      # 总开关
MOMENT_FIRST_DELAY = 300   # 启动后等多久才第一次考虑发（秒）
MOMENT_CHECK_EVERY = 1800  # 之后每隔多久考虑一次（秒）
MOMENT_MIN_GAP_H = 18      # 两条说说之间至少隔几小时
MOMENT_CHANCE = 0.4        # 条件满足时真的发的概率（不是每次都发）
MOMENT_UGC_RIGHT = 4       # 可见范围：1所有人 4好友 16部分好友 64仅自己

# ── 人味参数：调这几个数字，就是在调"像不像人" ────────────────
TYPING_BASE = 1.2        # 打字基础延迟（秒）
TYPING_PER_CHAR = 0.12   # 每多一个字再加多少秒
TYPING_JITTER = 1.5      # 额外随机 0~N 秒（每次都不一样，这个最关键）
TYPING_MAX = 8.0         # 单次延迟上限
SPLIT_MAX_LEN = 45       # 超过这个长度才拆成多条发
SPLIT_MAX_PARTS = 3      # 最多拆几条
SPLIT_GAP = (1.0, 3.0)   # 多条之间的间隔（秒）
NIGHT_MODE = True        # 深夜模式开关
NIGHT_START = 23.5       # 几点开始"睡了"（23:30）
NIGHT_END = 7.5          # 几点醒（07:30）
NIGHT_REPLIES = ["睡了 明早说", "这个点我都睡了", "困 明早聊", "明早说 我先睡"]
