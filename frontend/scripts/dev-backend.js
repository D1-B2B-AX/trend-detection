const { spawn } = require('child_process');
const path = require('path');

const isWin = process.platform === 'win32';
const backendDir = path.join(__dirname, '..', '..', 'backend');
const py = isWin
  ? path.join(backendDir, '.venv', 'Scripts', 'python.exe')
  : path.join(backendDir, '.venv', 'bin', 'python');

const child = spawn(
  py,
  ['-m', 'uvicorn', 'main:app', '--reload', '--port', '8000', '--log-level', 'info'],
  { cwd: backendDir, stdio: 'inherit' }
);

child.on('exit', (code) => process.exit(code ?? 0));
