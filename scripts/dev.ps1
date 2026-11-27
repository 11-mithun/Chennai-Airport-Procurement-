# Starts API and web in two windows (Windows).
Start-Process powershell -ArgumentList "-NoExit","-Command","cd api; .\.venv\Scripts\python wsgi.py"
Start-Process powershell -ArgumentList "-NoExit","-Command","cd web; npm run dev"
