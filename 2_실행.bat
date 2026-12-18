@echo off
chcp 65001 > nul
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PY=python
where py > nul 2> nul && set PY=py
%PY% run_daily.py
echo.
echo 리포트가 브라우저에 열렸습니다. (output 폴더에도 저장됨)
pause
