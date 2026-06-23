// cloudflared 무료 터널로 추적 서버(5050)를 공개 — ngrok과 달리 경고 페이지 없음.
// 받은 공개 URL을 coldmail-send/tunnel_url.txt 에 기록 → 백엔드가 발송 시 자동 사용.
const { spawn, spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');

const sendDir = path.join(__dirname, '..', '..', 'backend', 'coldmail-send');
const urlFile = path.join(sendDir, 'tunnel_url.txt');
const PORT = process.env.TRACKING_PORT || '5050';

try {
  fs.mkdirSync(sendDir, { recursive: true });
  fs.unlinkSync(urlFile); // 이전 URL 제거(매번 새로 발급)
} catch {}

const installed = spawnSync('cloudflared', ['--version'], { stdio: 'ignore' }).status === 0;
if (!installed) {
  console.log('[tunnel] cloudflared 미설치 — `brew install cloudflared` 후 재시작. (없어도 나머지는 동작, 실인박스 추적만 불가)');
  setInterval(() => {}, 1 << 30); // -k 가 스택을 죽이지 않게 살아있기
  return;
}

console.log(`[tunnel] cloudflared 터널 시작 → http://localhost:${PORT}`);
const child = spawn('cloudflared', ['tunnel', '--url', `http://localhost:${PORT}`], {
  stdio: ['ignore', 'pipe', 'pipe'],
});
const re = /https:\/\/[a-z0-9-]+\.trycloudflare\.com/;
let saved = false;
function scan(buf) {
  const s = buf.toString();
  process.stdout.write(s);
  const m = s.match(re);
  if (m && !saved) {
    saved = true;
    fs.writeFileSync(urlFile, m[0]);
    console.log(`[tunnel] 공개 URL: ${m[0]}  (tunnel_url.txt 저장 — 4단계 추적 URL 비워도 자동 사용)`);
  }
}
child.stdout.on('data', scan);
child.stderr.on('data', scan); // cloudflared는 URL을 stderr로 출력
child.on('exit', (code) => process.exit(code ?? 0));
