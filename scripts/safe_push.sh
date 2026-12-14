#!/usr/bin/env bash
# 회차 데이터 커밋·푸시 — 다른 회차와 겹쳐도 멈추지 않는다 (2026-12-15)
#
# 왜 필요한가
#   autopilot finalize 의 푸시 단계에서 `git pull --rebase` 가 data/*.json 충돌로 실패해
#   5회 재시도 끝에 회차가 'failure' 로 끝나는 일이 있었다(2026-12-14 20:09Z 런 실패).
#   data/*.json 은 **회차가 만들 때마다 새로 쓰는 파일**이라, 충돌 시 남의 회차 값과 섞는 것보다
#   '방금 만든 이번 회차 결과'를 남기는 편이 맞다.
#
# 쓰는 법 (워크플로 '커밋 · 푸시' 스텝에서)
#   bash scripts/safe_push.sh
#
# 주의: .github/workflows 를 바꾸려면 GitHub App 에 'Workflows' 권한이 필요하다.
#   그래서 이 로직은 YAML 대신 이 스크립트에 두었다(권한 없이도 동작).
set -u
BRANCH="${1:-${GITHUB_REF_NAME:-main}}"

git config user.name  "${GIT_AUTHOR_NAME:-nighthawk-autopilot}"
git config user.email "${GIT_AUTHOR_EMAIL:-41898282+github-actions[bot]@users.noreply.github.com}"
git add -A data || true
if git diff --cached --quiet; then
  echo "바뀐 데이터가 없습니다."
else
  git commit -m "chore(autopilot): 병렬 회차 $(date -u +%Y-%m-%dT%H:%MZ)" || true
fi
# 이미 만들어진 커밋이 있으면(스크립트 밖에서 커밋한 경우) 그대로 푸시한다.
#   2026-12-15 수정: 전에는 바뀐 데이터가 없으면 곧바로 exit 0 이라, 커밋만 되고 푸시가
#   안 된 상태로 남았다(내용은 있는데 원격에 없음).

resolve_data_conflicts() {
  local n
  n=$(git diff --name-only --diff-filter=U | grep -c '^data/' || true)
  if [ "${n:-0}" -eq 0 ]; then return 1; fi
  git diff --name-only --diff-filter=U | grep '^data/' | while read -r f; do
    git checkout --theirs -- "$f" 2>/dev/null && git add "$f" || true
  done
  return 0
}

for i in 1 2 3 4 5; do
  if git pull --rebase --autostash origin "$BRANCH"; then
    if git push origin "HEAD:$BRANCH"; then echo "푸시 성공 (시도 ${i})"; exit 0; fi
  else
    if resolve_data_conflicts; then
      echo "데이터 충돌 ${i}회차 — 이번 회차 결과로 해소"
      if GIT_EDITOR=true git rebase --continue && git push origin "HEAD:$BRANCH"; then
        echo "푸시 성공 (충돌 해소 후, 시도 ${i})"; exit 0
      fi
    fi
    echo "rebase 실패 — ${i}회차 재시도"
    git rebase --abort 2>/dev/null || true
  fi
  sleep $((i * 3))
done
echo "::error::5회 재시도에도 푸시하지 못했습니다"
exit 1
