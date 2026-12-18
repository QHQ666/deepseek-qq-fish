"""deepseek-qq-fish 入口。

用法：
    python main.py
"""
import asyncio

from qqfish.app import main

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
