@echo off
cd /d "%~dp0"
if not exist .env (
  copy .env.example .env >nul
  echo 已生成 .env 文件，请先用记事本打开 .env，填入你的 DeepSeek 密钥，再重新双击本脚本。
  notepad .env
  pause
  exit /b
)
python run.py
pause
