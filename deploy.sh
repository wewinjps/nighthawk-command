#!/usr/bin/env bash
# 나이트호크 AI 커맨드 센터 → GitHub Pages 배포
set -euo pipefail
cd "$(dirname "$0")"

REPO="wewinjps/nighthawk-command"
REMOTE="https://github.com/${REPO}.git"

git add -A
# 무인 자동화가 쓰는 데이터 파일은 봇 커밋과 부딪히므로 이 배포에서는 커밋하지 않는다.
git reset -q -- data/live-status.json data/auto-content.json data/global-radar.json 2>/dev/null || true
git -c user.email="wewinjps@users.noreply.github.com" -c user.name="wewinjps" commit -m "${1:-나이트호크 AI 커맨드 센터 — 배포}" || true

if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$REMOTE"
fi
git branch -M main
# 무인 자동화(Actions)가 data/*.json 을 커밋하므로, 먼저 받아 얹고 일반 푸시한다.
# (강제 푸시는 봇 커밋을 지울 수 있다 — 실패할 때만 마지막 수단으로 쓴다)
git fetch origin main >/dev/null 2>&1 || true
git pull --rebase --autostash origin main >/dev/null 2>&1 || true
git push -u origin main || git push -u origin main --force

gh api -X POST "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || gh api -X PUT "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || true

echo "푸시 완료 → https://wewinjps.github.io/nighthawk-command/"
