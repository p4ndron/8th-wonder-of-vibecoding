@echo off
chcp 65001 >nul
title Confidence bot
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8

if not exist ".env" (
  echo [!] Нет файла .env с ключами. Скопируй .env.example в .env и впиши BOT_TOKEN и GEMINI_API_KEY.
  pause
  exit /b 1
)
if not exist "cloudflared.exe" (
  echo [!] Нет cloudflared.exe рядом с этим файлом - кнопка "Прогрес" не заработает.
  echo     Скачай cloudflared-windows-amd64.exe: https://github.com/cloudflare/cloudflared/releases/latest
  echo     и переименуй в cloudflared.exe. Бот всё равно запустится.
  echo.
)

rem .venv нельзя переносить между папками: если он создан в другом месте, создаём заново
if exist ".venv\pyvenv.cfg" (
  findstr /i /c:"%~dp0.venv" ".venv\pyvenv.cfg" >nul || (
    echo .venv был создан в другой папке - пересоздаю его здесь ...
    rmdir /s /q ".venv"
  )
)
if not exist ".venv\Scripts\python.exe" (
  echo Создаю .venv ...
  python -m venv .venv || (echo [!] Не найден Python. Установи его с python.org & pause & exit /b 1)
)
call ".venv\Scripts\activate.bat"

python -c "import aiogram, fastapi, uvicorn, google.genai, dotenv" 2>nul || (
  echo Устанавливаю библиотеки, это один раз ...
  python -m pip install -r requirements.txt || (pause & exit /b 1)
)

:run
echo.
echo Запускаю бота. Не закрывай это окно. Остановить: Ctrl+C
echo.
python -m bot.main
echo.
echo Бот остановлен.
choice /c RQ /n /m "R - запустить снова, Q - выйти: "
if errorlevel 2 exit /b 0
goto run
