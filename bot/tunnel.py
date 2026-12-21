"""Безкоштовний HTTPS-тунель Cloudflare (trycloudflare.com) без реєстрації.

Запускає `cloudflared tunnel --url http://127.0.0.1:PORT` і дістає з його виводу
адресу на кшталт https://random-words.trycloudflare.com. Адреса змінюється при кожному запуску,
тому бот сам оновлює кнопку меню в Telegram.
"""
import asyncio
import logging
import re
import shutil
from pathlib import Path

log = logging.getLogger(__name__)
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def find_cloudflared(path: str) -> str:
    """Шукає cloudflared у PATH або поруч із ботом (cloudflared.exe у папці проєкту)."""
    found = shutil.which(path)
    if found:
        return found
    root = Path(__file__).resolve().parent.parent
    for name in ("cloudflared.exe", "cloudflared", "cloudflared-windows-amd64.exe"):
        if (root / name).is_file():
            return str(root / name)
    raise FileNotFoundError(path)


async def start_cloudflared(path: str, port: int, timeout: float = 60) -> tuple[asyncio.subprocess.Process, str]:
    exe = find_cloudflared(path)
    proc = await asyncio.create_subprocess_exec(
        exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}",
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )

    async def find_url() -> str:
        while True:
            line = await proc.stderr.readline()
            if not line:
                raise RuntimeError("cloudflared завершився, не видавши адресу")
            m = URL_RE.search(line.decode(errors="replace"))
            if m:
                return m.group(0)

    try:
        url = await asyncio.wait_for(find_url(), timeout)
    except BaseException:
        proc.kill()
        raise

    async def drain():  # читаємо далі, інакше буфер заповниться і cloudflared зависне
        while await proc.stderr.readline():
            pass

    asyncio.create_task(drain())
    return proc, url
