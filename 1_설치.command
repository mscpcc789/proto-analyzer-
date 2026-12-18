#!/bin/bash
# 맥: 더블클릭하면 필요한 프로그램을 설치합니다 (처음 한 번만)
cd "$(dirname "$0")" || exit 1
python3 -m pip install -r requirements.txt && echo "설치 완료! 이제 '2_실행.command' 를 더블클릭하세요." \
  || echo "설치 실패: https://www.python.org/downloads 에서 파이썬을 먼저 설치하세요."
read -r -p "엔터를 누르면 창이 닫힙니다..."
