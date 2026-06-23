// backend/.env 를 파싱해 객체로 반환 (DATABASE_URL 등을 추적서버/시드 프로세스에 전달용).
// 단일 소스 = backend/.env. 없으면 빈 객체(=fallback: sqlite/JSON).
const fs = require('fs');
const path = require('path');

module.exports = function loadEnv() {
  const p = path.join(__dirname, '..', '..', 'backend', '.env');
  const out = {};
  if (!fs.existsSync(p)) return out;
  for (const line of fs.readFileSync(p, 'utf8').split(/\r?\n/)) {
    const t = line.trim();
    if (!t || t.startsWith('#')) continue;
    const i = t.indexOf('=');
    if (i < 0) continue;
    const k = t.slice(0, i).trim();
    let v = t.slice(i + 1).trim();
    if ((v.startsWith('"') && v.endsWith('"')) || (v.startsWith("'") && v.endsWith("'"))) {
      v = v.slice(1, -1);
    }
    out[k] = v;
  }
  return out;
};
