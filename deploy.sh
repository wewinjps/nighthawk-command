#!/usr/bin/env bash
# 나이트호크 AI 커맨드 센터 → GitHub Pages 배포
set -euo pipefail
cd "$(dirname "$0")"

REPO="wewinjps/nighthawk-command"
REMOTE="https://github.com/${REPO}.git"

git add -A
git -c user.email="wewinjps@users.noreply.github.com" -c user.name="wewinjps" commit -m "${1:-나이트호크 AI 커맨드 센터 — 배포}" || true

if ! git remote get-url origin >/dev/null 2>&1; then
  git remote add origin "$REMOTE"
fi
git branch -M main
git push -u origin main --force

gh api -X POST "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || gh api -X PUT "repos/${REPO}/pages" -f "source[branch]=main" -f "source[path]=/" >/dev/null 2>&1 \
  || true

echo "푸시 완료 → https://wewinjps.github.io/nighthawk-command/"
