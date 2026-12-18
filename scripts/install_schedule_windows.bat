@echo off
REM 윈도우 작업 스케줄러에 "매일 오전 10시 자동 실행" 등록. 시간을 바꾸려면 /ST 값을 수정.
chcp 65001 > nul
schtasks /Create /F /SC DAILY /ST 10:00 /TN "ProtoAnalyzerDaily" /TR "\"%~dp0run_daily.bat\""
echo.
echo 등록 완료: 매일 10:00 에 자동 실행됩니다. (해제: schtasks /Delete /TN ProtoAnalyzerDaily /F)
pause
