@echo off
chcp 65001 >nul
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Confidence bot.lnk')); $s.TargetPath='%~dp0start.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%SystemRoot%\System32\shell32.dll,137'; $s.Save()"
if errorlevel 1 (echo [!] Не получилось создать ярлык & pause & exit /b 1)
echo Готово: на рабочем столе появился ярлык "Confidence bot". Двойной клик - и бот запущен.
pause
