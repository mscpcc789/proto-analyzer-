#!/bin/bash
# 맥/리눅스: crontab 에 하루 두 번 자동 실행 등록 (이미 있으면 교체)
#  - 08:30 : NBA 경기(한국 오전) 전 / 13:30 : KBL 경기 전 (심판 배정 다시 확인)
DIR="$(cd "$(dirname "$0")" && pwd)"
chmod +x "$DIR/run_daily.sh"
( crontab -l 2>/dev/null | grep -v "proto-analyzer-daily" ;
  echo "30 8 * * * \"$DIR/run_daily.sh\" # proto-analyzer-daily" ;
  echo "30 13 * * * \"$DIR/run_daily.sh\" # proto-analyzer-daily" ) | crontab -
echo "등록 완료: 매일 08:30, 13:30 자동 실행 (해제: crontab -e 에서 proto-analyzer-daily 줄 삭제)"
