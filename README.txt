# Roulette Live Scanner (Windows prototype)

## What it does
- Opens a small always-on-top floating window.
- Lets you drag-select the Last 500 roulette number grid on your screen.
- Captures that selected region locally every 1–5 seconds.
- Uses Tesseract OCR to display candidate numbers and basic descriptive counts.
- Does not place bets, click the game, or send screen data to a server.

## Important prototype limitation
This is a first OCR prototype, not a validated roulette-history parser. It shows the OCR text and candidate numbers so you can compare them with Stake. It does **not** yet infer the exact spin order or automatically append each new spin. OCR may confuse digits, so verify readings before relying on the statistics. Roulette history is descriptive, not predictive.

## Install on Windows 10/11
1. Install Python 3.11+ from https://www.python.org/downloads/ (enable "Add Python to PATH").
2. Install Tesseract OCR for Windows. A commonly used installer is available from the UB Mannheim Tesseract builds:
   https://github.com/UB-Mannheim/tesseract/wiki
3. Open Command Prompt in this folder and run:
   `py -m pip install -r requirements.txt`
4. Run:
   `py roulette_live_scanner.py`

If Tesseract is installed but not found, add its install folder to Windows PATH. Typical location:
`C:\Program Files\Tesseract-OCR`

## Use
1. Keep Stake Roulette open with Statistics > LAST 500 visible.
2. Start the app and click "Select Last 500 area".
3. Drag around only the number grid, not the title or other UI.
4. Click "Start scanning".
5. Compare the OCR preview against the visible grid. Adjust the selected region if needed.

The overlay can be minimized and restored from the taskbar. It is movable like a normal window.
