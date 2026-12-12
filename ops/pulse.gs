/**
 * 나이트호크 펄스 — 0원 외부 크론 (Google Apps Script)
 *
 * 왜 필요한가
 *   GitHub Actions 의 무료 schedule cron 은 부하 시간대에 30~70분 늦게 뜬다.
 *   이 스크립트는 Apps Script 시간 트리거(10분)로 `workflow_dispatch` 를 정확히 때려
 *   회차 간격을 실제로 지키게 한다. 비용 0원, 카드 등록 0건.
 *
 * 보안
 *   토큰은 **이 코드에 없다.** Apps Script → 프로젝트 설정 → 스크립트 속성(NH_PAT)에만 둔다.
 *   토큰은 최소권한 fine-grained PAT(저장소 1개 · Actions 읽기/쓰기)다.
 *
 * 설치
 *   1) 이 파일 내용을 script.google.com 새 프로젝트 Code.gs 에 붙여넣고 저장
 *   2) 프로젝트 설정 → 스크립트 속성 → NH_PAT = (PAT)
 *   3) installTrigger() 한 번 실행(권한 승인) → 10분마다 pulse() 가 돈다
 */
function pulse() {
  var t = PropertiesService.getScriptProperties().getProperty('NH_PAT');
  if (!t) { Logger.log('NH_PAT 없음 — 스크립트 속성에 넣어 주세요'); return; }
  var u = 'https://api.github.com/repos/wewinjps/nighthawk-command/actions/workflows/autopilot.yml/dispatches';
  var r = UrlFetchApp.fetch(u, {
    method: 'post',
    contentType: 'application/json',
    headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json' },
    payload: JSON.stringify({ ref: 'main', inputs: { speed_mode: 'turbo', max_parallel: '8' } }),
    muteHttpExceptions: true
  });
  Logger.log('dispatch ' + r.getResponseCode() + ' ' + r.getContentText().slice(0, 120));
}

function installTrigger() {
  var ts = ScriptApp.getProjectTriggers();
  for (var i = 0; i < ts.length; i++) { ScriptApp.deleteTrigger(ts[i]); }
  ScriptApp.newTrigger('pulse').timeBased().everyMinutes(10).create();
  Logger.log('10분 트리거 설치 완료');
}
