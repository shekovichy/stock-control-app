@echo off
cd /d "C:\Users\lenovo\.gemini\antigravity\scratch\Stock Control App"
echo Starting Stock Control App...
echo.
python -m streamlit run app.py --server.port 8171
pause
