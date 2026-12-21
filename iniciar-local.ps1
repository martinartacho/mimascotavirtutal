# Arranca Mascotas 2 en local: http://127.0.0.1:8001/
$env:MASCOTAS2_SECRET = -join ((1..32) | ForEach-Object { '{0:x}' -f (Get-Random -Maximum 16) })
if (-not $env:MASCOTAS2_DB_URL) { $env:MASCOTAS2_DB_URL = "mysql+pymysql://root@127.0.0.1:3306/mascotas2" }
$env:MASCOTAS2_REMINDERS = "0"   # en local no se mandan avisos por correo
$env:MASCOTAS2_DEV_TOOLS = "1"   # solo local: entrar sin contraseña, avanzar el reloj, empezar de cero
Set-Location $PSScriptRoot
& .\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8001
