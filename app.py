import asyncio
import sys

sys.path.insert(0, "src")

from buswatch.bot import run  # noqa: E402

if __name__ == "__main__":
    asyncio.run(run())
