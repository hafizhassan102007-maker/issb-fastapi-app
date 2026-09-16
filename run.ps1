# PowerShell run script
if (Test-Path .env) {
  Get-Content .env | ForEach-Object {
    if ($_ -and $_ -notmatch '^#') {
      $parts = $_ -split '='; Set-Item -Path Env:$($parts[0]) -Value $parts[1].Trim('"')
    }
  }
}

if (-Not (Test-Path .venv)) {
  python -m venv .venv
  .\.venv\Scripts\pip.exe install -r requirements.txt
}

. .\.venv\Scripts\Activate.ps1
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
