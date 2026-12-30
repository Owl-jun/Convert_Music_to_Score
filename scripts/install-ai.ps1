$ErrorActionPreference='Stop'
Set-Location "$PSScriptRoot/.."
python -m pip --python .venv install -r requirements-ai.txt
if ($LASTEXITCODE) { throw 'AI dependencies failed' }
New-Item -ItemType Directory -Force models/whisper-small | Out-Null
$files = @{
 '5c90dfd2-34c22ccb.th'='34C22CCB381C6F9FDBF324F04E1E2FE21AAAF293F5DED163A162697FF9A02DDD'
 'hdemucs.pth'='A004B2790D73FFEAA535DB458A1A79B539DFDBAFBCCC31F275D07E632EBD7816'
 'config.json'='B55496AC7940A7AE47D2C01EAB40EDFD8701FEEC1229D9CCE3B40014383FB828'
 'model.bin'='3E305921506D8872816023E4C273E75D2419FB89B24DA97B4FE7BCE14170D671'
 'tokenizer.json'='FB7B63191E9BB045082C79FD742A3106A12C99513AB30DF4A0D47FA6CB6FD0AB'
 'vocabulary.txt'='34CE3FE1C5041027B3F8D42912270993F986DBC4BB34CF27F951E34A1E453913'
}
foreach ($file in $files.Keys) {
  $url="https://huggingface.co/Systran/faster-whisper-small/resolve/main/$file"
  $path="models/whisper-small/$file"
  if ($file -eq 'hdemucs.pth') {
    $url='https://download.pytorch.org/torchaudio/models/hdemucs_high_trained.pt'
    $path="models/$file"
  }
  if ($file -eq '5c90dfd2-34c22ccb.th') {
    $url="https://dl.fbaipublicfiles.com/demucs/hybrid_transformer/$file"
    $path="models/$file"
  }
  if ((Test-Path $path) -and (Get-FileHash $path).Hash -eq $files[$file]) {continue}
  curl.exe -fLsS --retry 2 $url -o "$path.part"
  if ($LASTEXITCODE -or (Get-FileHash "$path.part").Hash -ne $files[$file]) {throw "Invalid model file $file"}
  Move-Item -LiteralPath "$path.part" -Destination $path -Force
}
if (!(Test-Path models/guitar.onnx) -or (Get-FileHash models/guitar.onnx).Hash -ne '2C3C1D144BFA61AD236E92E169C13535C880469A12A047D4E73451F2C059A0EC') {
  python -m pip download --no-deps --only-binary=:all: basic-pitch==0.4.0 -d models
  if ($LASTEXITCODE) { throw 'Basic Pitch model download failed' }
  python -c "import pathlib,zipfile,hashlib; b=zipfile.ZipFile('models/basic_pitch-0.4.0-py2.py3-none-any.whl').read('basic_pitch/saved_models/icassp_2022/nmp.onnx'); assert hashlib.sha256(b).hexdigest()=='2c3c1d144bfa61ad236e92e169c13535c880469a12a047d4e73451f2c059a0ec'; pathlib.Path('models/guitar.onnx').write_bytes(b)"
  if ($LASTEXITCODE) { throw 'Basic Pitch model verification failed' }
}
