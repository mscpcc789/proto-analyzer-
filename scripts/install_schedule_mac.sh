#!/bin/bash
# 맥/리눅스: crontab 에 "매일 오전 10시 자동 실행" 등록 (이미 있으면 교체)
DIR="$(cd "$(dirname "$0")" && pwd)"
chmod +x "$DIR/run_daily.sh"
( crontab -l 2>/dev/null | grep -v "proto-analyzer-daily" ; echo "0 10 * * * \"$DIR/run_daily.sh\" # proto-analyzer-daily" ) | crontab -
echo "등록 완료: 매일 10:00 자동 실행 (해제: crontab -e 에서 proto-analyzer-daily 줄 삭제)"
