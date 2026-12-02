# IndirilenlerTakip.exe derleme betiği
# Kullanım: proje klasöründe  powershell -ExecutionPolicy Bypass -File derle.ps1
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# 1) Simge (simge.ico) - uygulama.py içindeki çizimden üretilir
python -c "import uygulama as u; im=u.simge_resmi(256); im.save('simge.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])"

# 2) Tek dosyalık, konsolsuz exe
python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --name IndirilenlerTakip --icon "$PSScriptRoot\simge.ico" `
  --add-data "$PSScriptRoot\kurallar.json;." --add-data "$PSScriptRoot\simge.ico;." --add-data "$PSScriptRoot\BENIOKU.md;." `
  --hidden-import pystray._win32 `
  --exclude-module numpy --exclude-module pandas --exclude-module matplotlib --exclude-module scipy `
  --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module PySide6 --exclude-module torch `
  --exclude-module IPython --exclude-module jupyter --exclude-module cv2 --exclude-module sklearn `
  --exclude-module cryptography --exclude-module lxml --exclude-module sqlalchemy --exclude-module pytest `
  --distpath . --workpath build --specpath build `
  uygulama.py

Write-Host "Hazır: $PSScriptRoot\IndirilenlerTakip.exe"
