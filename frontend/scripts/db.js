// DB 마이그레이션/시드 — backend/.env 의 DATABASE_URL 로 실행.
//   npm run db:migrate   # alembic upgrade head (테이블 생성)
//   npm run db:seed      # people/orgs JSON → Postgres
//   npm run db:setup     # migrate + seed 한 번에
const { spawnSync } = require('child_process');
const path = require('path');
const loadEnv = require('./load-env');

const backendDir = path.join(__dirname, '..', '..', 'backend');
const isWin = process.platform === 'win32';
const py = isWin
  ? path.join(backendDir, '.venv', 'Scripts', 'python.exe')
  : path.join(backendDir, '.venv', 'bin', 'python');

const env = { ...process.env, ...loadEnv() };
if (!env.DATABASE_URL) {
  console.error('DATABASE_URL 없음 — backend/.env 에 설정하세요. (로컬은 `docker compose up -d` 후)');
  process.exit(1);
}

const CMDS = {
  migrate: [['-m', 'alembic', 'upgrade', 'head']],
  seed: [['-m', 'db.seed']],
  setup: [['-m', 'alembic', 'upgrade', 'head'], ['-m', 'db.seed']],
};
const steps = CMDS[process.argv[2] || 'setup'];
if (!steps) {
  console.error('usage: node scripts/db.js migrate|seed|setup');
  process.exit(1);
}
for (const args of steps) {
  const r = spawnSync(py, args, { cwd: backendDir, stdio: 'inherit', env });
  if (r.status !== 0) process.exit(r.status ?? 1);
}
