@echo off
chcp 65001 > nul
cd /d "%~dp0"
set PY=python
where py > nul 2> nul && set PY=py
echo [1/1] 필요한 프로그램 설치 중... (처음 한 번만, 몇 분 걸릴 수 있어요)
%PY% -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo 설치 실패: 파이썬이 설치되어 있는지 확인하세요. https://www.python.org/downloads
  echo 설치할 때 "Add Python to PATH" 를 꼭 체크하세요.
) else (
  echo.
  echo 설치 완료! 이제 "2_실행.bat" 을 더블클릭하세요.
)
pause
