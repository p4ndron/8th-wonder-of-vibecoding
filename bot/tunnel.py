"""Безкоштовний HTTPS-тунель Cloudflare (trycloudflare.com) без реєстрації.

Запускає `cloudflared tunnel --url http://127.0.0.1:PORT` і дістає з його виводу
адресу на кшталт https://random-words.trycloudflare.com. Адреса змінюється при кожному запуску,
тому бот сам оновлює кнопку меню в Telegram.

Важливо: cloudflared друкує адресу ще ДО того, як реально підключився до Cloudflare.
Якщо підключення не вдалося (наприклад, фаєрвол чи провайдер блокує UDP/QUIC),
адреса відкривається з помилкою Cloudflare 1033. Тому:
  * за замовчуванням використовуємо протокол http2 (звичайний TCP 443, працює майже всюди);
  * адресу повертаємо лише після рядка «Registered tunnel connection».
"""
import asyncio
import logging
import re
import shutil
from pathlib import Path

log = logging.getLogger(__name__)
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")
CONNECTED_RE = re.compile(r"Registered tunnel connection|Connection [0-9a-f-]+ registered", re.I)
ERROR_RE = re.compile(r"\b(ERR|error)\b", re.I)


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


async def start_cloudflared(path: str, port: int, protocol: str = "http2",
                            timeout: float = 60) -> tuple[asyncio.subprocess.Process, str]:
    exe = find_cloudflared(path)
    args = [exe, "tunnel", "--no-autoupdate"]
    if protocol and protocol != "auto":
        args += ["--protocol", protocol]
    args += ["--url", f"http://127.0.0.1:{port}"]
    proc = await asyncio.create_subprocess_exec(
        *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    last_errors: list[str] = []

    async def wait_ready() -> str:
        url = None
        while True:
            raw = await proc.stderr.readline()
            if not raw:
                why = "; ".join(last_errors[-3:]) or "без пояснень"
                raise RuntimeError(f"cloudflared завершився ({why})")
            line = raw.decode(errors="replace").strip()
            if ERROR_RE.search(line):
                last_errors.append(line[-200:])
                log.warning("cloudflared: %s", line[-200:])
            m = URL_RE.search(line)
            if m and not url:
                url = m.group(0)
            if url and CONNECTED_RE.search(line):
                return url

    try:
        url = await asyncio.wait_for(wait_ready(), timeout)
    except asyncio.TimeoutError:
        proc.kill()
        why = "; ".join(last_errors[-3:])
        raise RuntimeError(
            f"cloudflared не зміг підключитися до Cloudflare за {int(timeout)} с"
            + (f" ({why})" if why else "")
        ) from None
    except BaseException:
        proc.kill()
        raise

    async def drain():  # читаємо далі, інакше буфер заповниться і cloudflared зависне
        while True:
            raw = await proc.stderr.readline()
            if not raw:
                break
            line = raw.decode(errors="replace").strip()
            if ERROR_RE.search(line):
                log.warning("cloudflared: %s", line[-200:])

    asyncio.create_task(drain())
    return proc, url
