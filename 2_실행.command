#!/bin/bash
# 맥: 더블클릭하면 오늘 분석을 실행하고 리포트를 엽니다
cd "$(dirname "$0")" || exit 1
python3 run_daily.py
read -r -p "엔터를 누르면 창이 닫힙니다..."
