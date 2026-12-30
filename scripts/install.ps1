$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot/.."
python -m venv --without-pip .venv
if ($LASTEXITCODE) { throw 'venv failed' }
python -m pip --python .venv install -r requirements.txt
if ($LASTEXITCODE) { throw 'pip failed' }
npm.cmd ci
if ($LASTEXITCODE) { throw 'npm failed' }
