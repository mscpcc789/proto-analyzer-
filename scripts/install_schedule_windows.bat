@echo off
REM 윈도우 작업 스케줄러에 하루 두 번 자동 실행 등록
REM  - 08:30 : NBA 경기(한국 오전) 전. NBA 심판 배정은 보통 전날 밤(한국시간) 발표
REM  - 13:30 : KBL 경기 전. KBL 심판 배정을 다시 확인 (발표 시각은 확인 필요)
chcp 65001 > nul
schtasks /Create /F /SC DAILY /ST 08:30 /TN "ProtoAnalyzerMorning" /TR "\"%~dp0run_daily.bat\""
schtasks /Create /F /SC DAILY /ST 13:30 /TN "ProtoAnalyzerAfternoon" /TR "\"%~dp0run_daily.bat\""
schtasks /Delete /TN "ProtoAnalyzerDaily" /F > nul 2> nul
echo.
echo 등록 완료: 매일 08:30, 13:30 에 자동 실행됩니다.
echo 해제: schtasks /Delete /TN ProtoAnalyzerMorning /F  그리고  schtasks /Delete /TN ProtoAnalyzerAfternoon /F
pause
