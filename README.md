# deepseek-qq-fish 🐋

> 一条住在 QQ 里的 DeepSeek 小鲸鱼。

用 [NapCat](https://github.com/NapNeko/NapCatQQ)（OneBot v11）把 QQ 接进来，用 DeepSeek 模型驱动人格。
不只是一个"有问必答"的机器人——它会**记住你**、**像人一样打字**，还会**自己发 QQ 空间说说**。

> 这是一个学习/自用性质的项目，示例人设（`persona.md`）带角色扮演成分，请按需替换成你自己的。

## 特性

- **私聊 / 群聊**：群聊只在自己被 @ 时回复；回复时带上发言人昵称
- **人设**：`persona.md` 即 system prompt，改它就能换性格（重启生效）
- **对话记忆**：最近若干轮存在 SQLite，重启不丢
- **长期记忆**：每聊 5 轮，后台让模型提炼几条"关于这个人的事实"，下次对话自动带上
- **拟人化**
  - 随机打字延迟（字数越多越久，外加随机抖动）
  - 长回复自动拆成多条发
  - 深夜模式：不回模型，只回一句"睡了 明早说"
- **主动发说说**：每隔一阵"想一想"要不要发 QQ 空间说说（随机 + 冷却 + 不重复）
- **只认一个主人**：`.env` 里的 `OWNER_QQ` 才配被叫"主人"
- **断线自动重连**：ws 断开后静默重试，不刷屏

## 架构

```
 QQ 客户端（小号）
      ↑
 NapCat（OneBot v11，正向 WebSocket，127.0.0.1:3001）
      ↑
  main.py → qqfish/
              ├─ app.py      消息处理 + 主循环（重连、并发、锁）
              ├─ onebot.py   协议层：解析消息段 / 发动作 / 等回包
              ├─ llm.py      DeepSeek：主回复、事实抽取、说说生成
              ├─ humanize.py 拟人化：延迟、分片、深夜
              ├─ memory.py   SQLite：messages / facts / moments
              ├─ persona.py  读 persona.md
              └─ config.py   所有可调参数
                          │
                          ▼
                    DeepSeek API
```

### 模块职责

| 文件 | 负责 |
|---|---|
| `qqfish/config.py` | 全部常量与 `.env` 读取（人味参数都在这） |
| `qqfish/persona.py` | 启动时读 `persona.md` |
| `qqfish/memory.py` | SQLite 读写、WAL、线程锁 |
| `qqfish/llm.py` | 拼 system prompt、调模型、抽事实、写说说 |
| `qqfish/humanize.py` | 打字延迟、分条、作息判断 |
| `qqfish/onebot.py` | 消息段解析、`call_action` 等协议细节 |
| `qqfish/app.py` | 事件分发、会话锁、并发、重连主循环 |
| `main.py` | 入口 |

## 目录结构

```
deepseek-qq-fish/
├─ main.py
├─ persona.md            示例人设
├─ .env.example          配置模板
├─ requirements.txt
├─ qqfish/               核心代码
├─ deploy/               systemd 服务模板
├─ examples/             练手用的 sqlite_lab.py（和 bot 无关）
└─ tests/                纯函数单元测试
```

## 快速开始

### 0. 前置条件

| 需要 | 说明 |
|---|---|
| Python 3.10+ | 用 `websockets` 的 `additional_headers` 需要 >=14 |
| 一个 QQ 小号 | 别用主号 |
| NapCat（或其它 OneBot v11 实现） | 本项目只认 **OneBot v11 正向 WebSocket** |
| DeepSeek API Key | <https://platform.deepseek.com/api_keys> |

> 在 [NapCatQQ Desktop](https://github.com/NapNeko/NapCatQQ-Desktop) 里，给机器人配一条
> **WS 正向服务器**：监听 `127.0.0.1`、端口 `3001`、消息上报格式 `Array`、
> 连接角色 `Universal`、填一个 Token。截图和步骤见 NapCat 文档。

### 1. 安装

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

如果官方源慢，可以换国内镜像：

```bash
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/
```

### 2. 配置

```bash
cp .env.example .env
```

编辑 `.env`：

```dotenv
DEEPSEEK_API_KEY=sk-你的key
ONEBOT_WS=ws://127.0.0.1:3001
ONEBOT_TOKEN=和 NapCat 里填的一致
OWNER_QQ=你的QQ号
```

> `OWNER_QQ` 留空 = 谁都不是"主人"；只有这个号会被叫"主人"，其他人不会被叫。

### 3. 人设

编辑 `persona.md`。示例是一个"小鲸鱼"的角色，**换成你自己想写的就行**。
（启动时读一次，改完要重启进程。）

### 4. 运行

```bash
python main.py
```

看到：

```
记忆库：/path/to/memory.db（0 条消息 / 0 个会话）
连接成功
```

然后用手机 QQ 给小号发一条消息。控制台大概会出现：

```
[主人] private 你的QQ说： 在吗
[等待] 3.2 秒后发出
```

## 配置说明

### `.env`

| 变量 | 默认 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | — | 必填 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | 一般不用改 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 也可以换 `deepseek-v4-pro`（更贵更强） |
| `ONEBOT_WS` | `ws://127.0.0.1:3001` | NapCat 正向 WS 地址 |
| `ONEBOT_TOKEN` | 空 | 与 NapCat 里填的 Token 一致 |
| `OWNER_QQ` | 空 | 主人的 QQ 号 |

### `qqfish/config.py` 里的人味参数

| 常量 | 默认 | 作用 |
|---|---|---|
| `MAX_MSGS` | 10 | 每个会话保留的上下文条数（10 条 = 5 轮） |
| `EXTRACT_EVERY` | 5 | 每聊几轮做一次事实抽取 |
| `TEXT_LIMIT` | 500 | 单条消息最大长度，防止有人贴长文烧钱 |
| `TYPING_BASE` / `TYPING_PER_CHAR` / `TYPING_JITTER` / `TYPING_MAX` | 1.2 / 0.12 / 1.5 / 8.0 | 打字延迟模型 |
| `SPLIT_MAX_LEN` / `SPLIT_MAX_PARTS` / `SPLIT_GAP` | 45 / 3 / (1,3) | 长回复拆条 |
| `NIGHT_MODE` / `NIGHT_START` / `NIGHT_END` | True / 23.5 / 7.5 | 深夜模式 |
| `MOMENT_ENABLED` | True | 是否主动发说说 |
| `MOMENT_FIRST_DELAY` / `MOMENT_CHECK_EVERY` | 300 / 1800 | 启动后多久开始考虑 / 之后检查间隔 |
| `MOMENT_MIN_GAP_H` / `MOMENT_CHANCE` | 18 / 0.4 | 最短间隔（小时）/ 触发概率 |
| `MOMENT_UGC_RIGHT` | 4 | 说说可见范围：1 所有人，4 好友，16 部分好友，64 仅自己 |

## 记忆与数据库

`memory.db`（SQLite，WAL 模式）三张表：

| 表 | 内容 |
|---|---|
| `messages` | `chat_key / role / content / ts`，滚动窗口 |
| `facts` | `user_key / fact / ts`，关于人的长期事实 |
| `moments` | `id / content / ts`，发过的说说 |

常用查询（在服务器上直接 `sqlite3 memory.db "..."`）：

```bash
# 最近 10 条消息
sqlite3 -header -column memory.db \
  "select id, chat_key, role, substr(content,1,30), datetime(ts,'unixepoch','localtime') from messages order by id desc limit 10;"

# 它记住了什么
sqlite3 -header -column memory.db "select * from facts;"

# 发出的说说
sqlite3 -header -column memory.db "select id, content, datetime(ts,'unixepoch','localtime') from moments;"
```

> 想用 DB Browser 看，请先做一致性快照再下载：
> `sqlite3 memory.db ".backup /tmp/snapshot.db"`

## 部署（Linux + systemd）

参考 `deploy/deepseek-qq-fish.service`（假设部署在 `/opt/deepseek-qq-fish`）：

```bash
sudo cp deploy/deepseek-qq-fish.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now deepseek-qq-fish
systemctl status deepseek-qq-fish
journalctl -u deepseek-qq-fish -f
```

### 资源与稳定性提示

- **2G 内存够用**：QQ + NapCat 大约 600~800 MB，bot 本身约 60 MB。
- **不要**在 2G 的机器上开 VS Code Remote-SSH 或装重型编辑器服务端——它会把内存榨干，
  导致 SSH 都连不上。编辑请用 `nano` 或 `scp` 上传。
- 服务器重启后，systemd 会把 bot 拉起来，但 **NapCat 是 Desktop 拉起的进程，不会自动起**，
  需要重新用 Desktop 启动一次 QQ。
- 固定 IP + 稳定环境能减少 QQ 异地登录风控；如果弹出人脸验证，按提示做完即可，不会再自动掉线。

### QQ 空间说说

主动发说说调用的是 NapCat 的扩展接口 `send_qzone_msg`（参数 `content`、`ugc_right`）。
如果你的 NapCat 版本不支持，它会记一条失败日志并跳过，不影响聊天。

## 常见问题

**Q：连不上 `ws://127.0.0.1:3001`？**
确认 NapCat 的 OneBot 正向 WS 已启用、Token 一致，服务器上 `ss -tlnp | grep 3001` 能看到监听。

**Q：它怎么不回复群消息？**
群聊只有被 @（文本里出现 `[@我]` 标记）才会响应，这是有意设计的。

**Q：如何只让某个人被叫"主人"？**
`OWNER_QQ` 填那个号即可，其他人自动降级为"他人"语气。

**Q：怎么让说话更像人？**
改 `qqfish/config.py` 里的人味参数，并配合"盲测"：让朋友看 20 条回复猜哪条是 AI。
一次只改一个数字，观察几天。

**Q：说说的可见范围能改吗？**
改 `MOMENT_UGC_RIGHT`（1 所有人，4 好友，16 部分好友，64 仅自己）。

**Q：本地 `.env` / `memory.db` 会不会被提交？**
不会，`.gitignore` 已排除。**千万别手动 `git add -f` 它们。**

## 免责声明

- 通过 NapCat / 非官方协议接入 QQ 存在账号风险，请使用小号并遵守相关平台规则。
- 自动化登录在机房 IP 上更容易触发风控，请合理控制频率。
- 请勿用于骚扰、诈骗、传播违法内容；生成内容需自行负责。
- 示例人设与代码仅作学习交流，不构成任何平台授权。

## License

MIT
