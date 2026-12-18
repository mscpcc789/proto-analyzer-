@echo off
REM 윈도우용: 더블클릭하거나 작업 스케줄러가 실행. 로그는 output\run_log.txt 에 쌓임
chcp 65001 > nul
cd /d "%~dp0\.."
set PYTHONIOENCODING=utf-8
set PY=python
where py > nul 2> nul && set PY=py
%PY% run_daily.py --no-open >> output\run_log.txt 2>&1
