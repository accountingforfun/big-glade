@echo off
rem Builds dist\BigGlade.exe (needs: pip install pyinstaller)
cd /d "%~dp0"
python -m PyInstaller --noconfirm --onefile --windowed --name BigGlade ^
  --add-data "%~dp0bigglade\data;bigglade\data" ^
  --distpath dist --workpath build --specpath build BigGlade.pyw
