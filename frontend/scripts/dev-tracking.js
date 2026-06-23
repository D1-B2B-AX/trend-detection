// 추적 서버(coldmail-send/tracking_server.py)를 dev 스택과 함께 구동.
// flask는 coldmail-send 전용 venv(coldmail-send/.venv)에 설치한다 —
// 백엔드 venv를 건드리면 uvicorn --reload 가 .venv 변경을 감지해 백엔드를
// 무한 리로드하므로, 추적 서버 의존성은 별도 venv로 격리한다.
const { spawn, spawnSync } = require('child_process');
const path = require('path');
const fs = require('fs');
const loadEnv = require('./load-env');

const isWin = process.platform === 'win32';
const backendDir = path.join(__dirname, '..', '..', 'backend');
const sendDir = path.join(__dirname, '..', '..', 'backend', 'coldmail-send');
const basePy = isWin
  ? path.join(backendDir, '.venv', 'Scripts', 'python.exe')
  : path.join(backendDir, '.venv', 'bin', 'python');

const trackVenv = path.join(sendDir, '.venv');
const trackPy = isWin
  ? path.join(trackVenv, 'Scripts', 'python.exe')
  : path.join(trackVenv, 'bin', 'python');
const PORT = process.env.TRACKING_PORT || '5050';
// backend/.env(DATABASE_URL 등)를 추적 서버 프로세스에도 전달 — 단일 소스
const childEnv = { ...process.env, ...loadEnv(), TRACKING_PORT: PORT };
const usePg = !!childEnv.DATABASE_URL;

// 1) coldmail-send 전용 venv 생성 (없으면)
if (!fs.existsSync(trackPy)) {
  console.log('[track] coldmail-send 전용 venv 생성...');
  spawnSync(basePy, ['-m', 'venv', trackVenv], { stdio: 'inherit' });
}

// 2) flask 보장 (전용 venv에)
const hasFlask = spawnSync(trackPy, ['-c', 'import flask'], { stdio: 'ignore' }).status === 0;
if (!hasFlask) {
  console.log('[track] flask 설치 중 (coldmail-send/.venv)...');
  spawnSync(trackPy, ['-m', 'pip', 'install', '-q', 'flask'], { stdio: 'inherit' });
}

// 2b) DATABASE_URL 있으면 Postgres 드라이버 보장 (없으면 store.py가 sqlite로 fallback)
if (usePg) {
  const hasPg = spawnSync(trackPy, ['-c', 'import sqlalchemy, psycopg'], { stdio: 'ignore' }).status === 0;
  if (!hasPg) {
    console.log('[track] DATABASE_URL 감지 → sqlalchemy/psycopg 설치 (coldmail-send/.venv)...');
    spawnSync(trackPy, ['-m', 'pip', 'install', '-q', 'sqlalchemy>=2.0', 'psycopg[binary]>=3.2'], { stdio: 'inherit' });
  }
}

// 3) (sqlite 모드에서만) 로그 DB 보장. PG 모드는 npm run db:setup 으로 테이블 생성.
if (!usePg && !fs.existsSync(path.join(sendDir, 'tracking_log.db'))) {
  console.log('[track] tracking_log.db 초기화');
  spawnSync(trackPy, ['init_db.py'], { cwd: sendDir, stdio: 'inherit' });
}

// 4) 추적 서버 구동 (기본 5050 — macOS 5000=AirPlay 회피)
console.log(`[track] 추적 저장소: ${usePg ? 'Postgres(DATABASE_URL)' : 'sqlite(tracking_log.db)'}`);
const child = spawn(trackPy, ['tracking_server.py'], {
  cwd: sendDir,
  stdio: 'inherit',
  env: childEnv,
});
child.on('exit', (code) => process.exit(code ?? 0));
