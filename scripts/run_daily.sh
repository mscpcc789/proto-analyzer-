#!/bin/bash
# 맥/리눅스용: cron 이 실행. 로그는 output/run_log.txt 에 쌓임
cd "$(dirname "$0")/.." || exit 1
PY=python3; [ -x .venv/bin/python ] && PY=.venv/bin/python
"$PY" run_daily.py --no-open >> output/run_log.txt 2>&1
