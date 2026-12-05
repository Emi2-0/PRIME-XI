@echo off
playwright install chromium
pyinstaller --noconfirm --clean --windowed --name PRIMEXI ^
  --collect-all customtkinter ^
  --collect-all playwright ^
  --collect-all playwright_stealth ^
  --add-data "%LOCALAPPDATA%\ms-playwright;ms-playwright" ^
  main.py