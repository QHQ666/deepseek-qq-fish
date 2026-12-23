"""SQLite 练手场。

这个文件和 bot 没有关系：它自己建一个 练习.db，自己插数据，随便删随便改。
把 main.py 当"成品"看，把这个文件当"草稿纸"用。

用法：
    python sqlite_lab.py                # 看一遍讲解，每段都会说它在演示什么
    python sqlite_lab.py -i             # 交互模式：敲一行 SQL 回车执行，.tables 看表，.quit 退出
    python sqlite_lab.py "SELECT ..."   # 只跑一条 SQL 就退出
    python sqlite_lab.py -i --db memory.db   # 换成去看真实的库（加 --db 即可）

学过一遍之后，最值得改着玩的三处：
    · 第 3 段把 DROP INDEX 换成 CREATE INDEX，看 EXPLAIN QUERY PLAN 变了没
    · 第 4 段把 N 改大，看"每行 commit"要多久
    · 第 6 段把 busy_timeout 改掉，看 database is locked 什么时候出现
"""
import os
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "练习.db")


def title(s):
    print("\n" + "=" * 60)
    print(s)
    print("=" * 60)


def open_db(path=DB):
    """连一个数据库 = 打开一个文件。没有服务要启动，没有账号密码。"""
    if not os.path.exists(path) and os.path.abspath(path) != os.path.abspath(DB):
        print(f"没有这个文件: {path}")
        sys.exit(1)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA journal_mode=WAL")   # 读写不互相堵，bot 里也这么设的
    conn.execute("PRAGMA busy_timeout=5000")  # 别人在写时，等 5 秒而不是立刻报错
    return conn


def show(conn, sql, params=()):
    """跑一条查询再把结果打出来，省得每次自己写循环"""
    cur = conn.execute(sql, params)
    rows = cur.fetchall()
    cols = [d[0] for d in cur.description] if cur.description else []
    print("SQL:", sql)
    print("  ", " | ".join(cols))
    for r in rows:
        print("  ", " | ".join("NULL" if v is None else str(v) for v in r))
    return rows


# ── 1. 建表：先决定"存什么形状" ────────────────────────────────
def sec1_create(conn):
    title("1. 建表：一张表就是一类东西。这里照抄 bot 的两张表")
    conn.executescript("""
        DROP TABLE IF EXISTS messages;
        DROP TABLE IF EXISTS facts;
        CREATE TABLE messages (
            id        INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_key  TEXT    NOT NULL,
            role      TEXT    NOT NULL,
            content   TEXT    NOT NULL,
            ts        INTEGER NOT NULL
        );
        CREATE TABLE facts (
            user_key TEXT    NOT NULL,
            fact     TEXT    NOT NULL,
            ts       INTEGER NOT NULL,
            PRIMARY KEY (user_key, fact)
        );
    """)
    conn.commit()
    print("建好了。看表结构（相当于 .schema）：")
    for name, sql in conn.execute("SELECT name, sql FROM sqlite_master WHERE type='table'"):
        print(f"\n-- {name}\n{sql}")
    print("\n要理解的三件事：")
    print("  · NOT NULL  = 这一列不许空着")
    print("  · PRIMARY KEY = 主键，唯一标识一行；两个列一起当主键也行（facts 就是）")
    print("  · 类型(TEXT/INTEGER) 只是「倾向」，不是铁律，第 5 段会演示")


# ── 2. 增删查改：日常 90% 的 SQL 就这四个动词 ────────────────────
def sec2_crud(conn):
    title("2. 增删查改：INSERT / SELECT / UPDATE / DELETE")

    # 一条一条插
    conn.execute("INSERT INTO messages(chat_key, role, content, ts) VALUES(?,?,?,?)",
                 ("private_10001", "user", "在吗", int(time.time())))
    # 批量插：一次性给一堆，快得多
    now = int(time.time())
    conn.executemany(
        "INSERT INTO messages(chat_key, role, content, ts) VALUES(?,?,?,?)",
        [(f"private_{uid}", "user", f"第{i}句", now - i * 60)
         for i, uid in enumerate([10001, 10002, 10002, 10003] * 3)])
    conn.commit()

    show(conn, "SELECT * FROM messages ORDER BY id DESC LIMIT 5")
    print("\nORDER BY id DESC LIMIT 5 = 最近 5 条。bot 的 db_load 就是这个套路")
    print("（DESC 拿最新的，外面再反转一次，喂给模型时就是时间正序）")

    show(conn, "SELECT chat_key, COUNT(*) AS 条数 FROM messages GROUP BY chat_key")
    print("\nGROUP BY = 按会话分组数条数。想统计「谁聊得多」就靠它")

    show(conn, "SELECT content FROM messages WHERE chat_key=? AND role=?",
         ("private_10002", "user"))
    print("\nWHERE 后面的 ? 是占位符：把值单独传进去，别自己拼字符串（拼了会被 SQL 注入）")

    cur = conn.execute("UPDATE messages SET content='（改过）' WHERE id=1")
    print("\nUPDATE 影响行数:", cur.rowcount)
    show(conn, "SELECT id, content FROM messages WHERE id=1")

    cur = conn.execute("DELETE FROM messages WHERE chat_key=?", ("private_10003",))
    print("\nDELETE 影响行数:", cur.rowcount)
    show(conn, "SELECT COUNT(*) AS 还剩 FROM messages")
    conn.commit()
    print("\n注意：INSERT/UPDATE/DELETE 之后要 commit()，不然只改了内存，关掉就没了")


# ── 3. 索引：为什么查询快 / 为什么它慢 ───────────────────────────
def sec3_index(conn):
    title("3. 索引：EXPLAIN QUERY PLAN 是你唯一需要会看的调优工具")
    # 先塞两万行垃圾，模拟"聊了三个月"的量；表太小的话，扫全表和走索引一样快，看不出差别
    conn.executemany(
        "INSERT INTO messages(chat_key, role, content, ts) VALUES(?,?,?,?)",
        [(f"private_{uid}", "user", "闲聊" * 10, int(time.time())) for uid in range(20000)])
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
    print(f"\n现在表里有 {total} 行。拿它当「聊了三个月」的样子来测")
    sql = ("SELECT role, content FROM messages WHERE chat_key=? ORDER BY id DESC LIMIT 10")
    param = ("private_10001",)

    conn.execute("DROP INDEX IF EXISTS idx_chat")
    conn.commit()
    print("\n[没有索引]")
    for r in conn.execute("EXPLAIN QUERY PLAN " + sql, param):
        print("  ", r)
    t0 = time.perf_counter()
    for _ in range(300):
        conn.execute(sql, param).fetchall()
    no_idx = time.perf_counter() - t0

    conn.execute("CREATE INDEX idx_chat ON messages(chat_key, id)")
    conn.commit()
    print("\n[建了 (chat_key, id) 索引]")
    for r in conn.execute("EXPLAIN QUERY PLAN " + sql, param):
        print("  ", r)
    t0 = time.perf_counter()
    for _ in range(300):
        conn.execute(sql, param).fetchall()
    has_idx = time.perf_counter() - t0

    print(f"\n300 次查询：没索引 {no_idx*1000:.1f} ms，有索引 {has_idx*1000:.1f} ms")
    print("SCAN = 从头扫到尾；SEARCH ... USING INDEX = 直接跳到那几行")
    print("这就是为什么 main.py 里有一句 CREATE INDEX idx_chat：不加，会话一多就越来越慢")
    print("（几百行的时候看不出差别，看 EXPLAIN 也照样是 SCAN，可以等数据多了再管）")
    print("\n代价：索引自己也要占地方、每次写入要顺手更新它。所以别给每个列都加")


# ── 4. 事务：SQLite 慢唯一真正的原因 ────────────────────────────
def sec4_tx(conn):
    title("4. 事务：commit 一次 = 让磁盘确认一次，这才是慢的根源")
    conn.execute("DROP TABLE IF EXISTS bench")
    conn.execute("CREATE TABLE bench(id INTEGER PRIMARY KEY, v TEXT)")
    conn.commit()

    N = 2000
    rows = [(f"第{i}行" * 5,) for i in range(N)]

    t0 = time.perf_counter()
    for v in rows:
        conn.execute("INSERT INTO bench(v) VALUES(?)", v)
        conn.commit()                       # 每行都催一次磁盘
    per_row = time.perf_counter() - t0

    conn.execute("DELETE FROM bench")
    conn.commit()

    t0 = time.perf_counter()
    conn.execute("BEGIN")
    for v in rows:
        conn.execute("INSERT INTO bench(v) VALUES(?)", v)
    conn.commit()                           # 只催一次
    one_tx = time.perf_counter() - t0

    print(f"\n{N} 行，每行 commit  : {per_row:.2f} 秒")
    print(f"{N} 行，一个事务     : {one_tx:.3f} 秒")
    if one_tx > 0:
        print(f"差了 {per_row / one_tx:.0f} 倍。这就是「批量写一定要包在一个事务里」的全部理由")
    print("\n事务还有个用处：中途出错可以 rollback()，要么全成、要么全不成")
    print("bot 的 ask_model 就是靠「先存消息、模型失败就 db_delete」来保证历史里不留半句话")


# ── 5. 类型：SQLite 不强制，只"倾向" ────────────────────────────
def sec5_type(conn):
    title("5. 类型：列写了 INTEGER，你照样能塞进去字符串")
    conn.execute("DROP TABLE IF EXISTS t5")
    conn.execute("CREATE TABLE t5(n INTEGER, s TEXT)")
    conn.execute("INSERT INTO t5 VALUES(?, ?)", (123, 456))
    conn.execute("INSERT INTO t5 VALUES(?, ?)", ("123", "abc"))
    conn.execute("INSERT INTO t5 VALUES(?, ?)", ("12abc", 12.7))
    conn.execute("INSERT INTO t5 VALUES(?, ?)", (None, b"bytes"))
    conn.commit()
    print("存进去                    实际类型")
    for n, s in conn.execute("SELECT n, s FROM t5"):
        r = conn.execute("SELECT typeof(?), typeof(?)", (n, s)).fetchone()
        print(f"  {str(n):<10} {str(s):<12} -> {r}")
    print("\n看第一行：往 INTEGER 列里塞 '123'，它自己转成了整数。塞 '12abc' 就不转了，原样存文本")
    print("所以类型是「尽力而为」。写代码时别指望它替你校验，该在 Python 里判断就判断")
    print("\n时间为什么存 INTEGER：就是一个 unix 时间戳。要变成人话就 datetime()：")
    print("  ", conn.execute("SELECT datetime(?, 'unixepoch', 'localtime')",
                            (int(time.time()),)).fetchone()[0])


# ── 6. 锁：database is locked 到底怎么来的 ──────────────────────
def sec6_lock(conn):
    title("6. 锁：整个文件同一时刻只允许一个人在写")
    other = sqlite3.connect(DB, timeout=0)   # timeout=0 = 一秒都不等
    conn.execute("BEGIN IMMEDIATE")          # 我现在要写了，别人别挤
    conn.execute("INSERT INTO bench(v) VALUES('占着')")
    try:
        other.execute("INSERT INTO bench(v) VALUES('硬挤')")
        other.commit()
        print("\n第二个人写成功了 —— 不该发生")
    except sqlite3.OperationalError as e:
        print(f"\n第二个人写 -> 报错: {e}")
        print("这就是 database is locked。它不是坏了，是有人在写")
    conn.rollback()                          # 我放手
    other.execute("INSERT INTO bench(v) VALUES('现在能写了')")
    other.commit()
    other.close()
    print("第一个人 rollback 之后，第二个人立刻就能写了")
    print("\n真实场景：bot 开着的时候你拿 DB Browser 去改，就可能撞上这个")
    print("解法：连接时设 busy_timeout（等一下），写完就 commit/close，别开着事务发呆")


def tour(path=DB):
    conn = open_db(path)
    print(f"练手用的库: {path}")
    print("它就是一个文件，用记事本打不开（二进制），删掉就等于清空")
    try:
        sec1_create(conn)
        sec2_crud(conn)
        sec3_index(conn)
        sec4_tx(conn)
        sec5_type(conn)
        sec6_lock(conn)
    finally:
        conn.close()
    print("\n练完了。想继续玩：python sqlite_lab.py -i")


def interactive(path=DB):
    conn = open_db(path)
    print(f"进入交互模式（{path}）。一行一条 SQL，要分号；.tables 看表，.quit 退出")
    if os.path.abspath(path) != os.path.abspath(DB):
        print("注意：这是真实的库，DELETE/UPDATE 会真的改掉数据。改之前先 VACUUM INTO 备份")
    buf = ""
    while True:
        try:
            line = input("sqlite> " if not buf else "   ...> ")
        except EOFError:
            break
        s = line.strip()
        if not buf and s in (".quit", ".exit", "q"):
            break
        if not buf and s == ".tables":
            for (n,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                print(n)
            continue
        if not buf and s == ".schema":
            for (n, sql) in conn.execute(
                    "SELECT name, sql FROM sqlite_master WHERE sql IS NOT NULL"):
                print(sql + ";")
            continue
        buf += line
        if buf.strip().endswith(";"):
            sql, buf = buf.strip(), ""
            try:
                cur = conn.execute(sql)
                if cur.description:
                    cols = [d[0] for d in cur.description]
                    print("  ", " | ".join(cols))
                    for r in cur.fetchall():
                        print("  ", " | ".join("NULL" if v is None else str(v) for v in r))
                else:
                    conn.commit()
                    print(f"  ok（影响 {cur.rowcount} 行）")
            except sqlite3.Error as e:
                buf = ""
                print("  出错:", e)
    conn.close()


def main():
    args = sys.argv[1:]
    path = DB
    if "--db" in args:                      # 指定库文件，比如 --db memory.db
        i = args.index("--db")
        if i + 1 >= len(args):
            sys.exit("--db 后面要跟一个文件路径")
        path = args[i + 1]
        args = args[:i] + args[i + 2:]
        if not args:
            sys.exit("指定 --db 时必须提供 -i 或 SQL 语句，不能对外部数据库运行教学流程。")
    if not args:
        tour(path)
    elif args[0] in ("-i", "--interactive"):
        interactive(path)
    else:
        conn = open_db(path)
        try:
            cur = conn.execute(" ".join(args))
            if cur.description:
                cols = [d[0] for d in cur.description]
                print("  ", " | ".join(cols))
                for r in cur.fetchall():
                    print("  ", " | ".join("NULL" if v is None else str(v) for v in r))
            else:
                conn.commit()
                print(f"ok（影响 {cur.rowcount} 行）")
        finally:
            conn.close()


if __name__ == "__main__":
    main()
