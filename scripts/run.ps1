Set-Location "$PSScriptRoot/.."
$python = '.\.venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Run scripts/install.ps1 first' }
& $python -c "from backend.notation import edge_path; import shutil, subprocess, sys; sys.exit(0 if edge_path() or (shutil.which('node') and subprocess.call(['node','-e','require(process.argv[1])','playwright'])==0) else 1)"
if ($LASTEXITCODE) { throw 'Check Python dependencies and install Microsoft Edge or Node.js with npm ci' }
& $python app.py
