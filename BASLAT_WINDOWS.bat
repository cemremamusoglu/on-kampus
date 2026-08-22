@echo off
chcp 65001 > nul
if not exist .venv (
  py -3.11 -m venv .venv
  .venv\Scripts\python.exe -m pip install -r requirements.txt
)
if not exist .env copy .env.example .env > nul
echo On Kampüs başlatılıyor: http://127.0.0.1:8000
.venv\Scripts\python.exe start.py
pause

