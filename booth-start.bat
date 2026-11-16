@echo off
chcp 65001 > nul
cd /d "%~dp0"
if not exist venv\Scripts\python.exe (
  echo [오류] venv 폴더가 없습니다. python -m venv venv 후 pip install -r requirements.txt 를 먼저 하세요.
  pause
  exit /b 1
)
echo === DB 확인 ===
venv\Scripts\python.exe manage.py migrate --noinput
echo.
echo === 카페 코드 bokbuk-cafe (기존 마커) ===
venv\Scripts\python.exe manage.py booth_demo --marker-width 0.2
echo.
echo === 새 카페 코드 middlespace (새 마커 v2) ===
venv\Scripts\python.exe manage.py booth_store --marker-width 0.2
echo.
echo === 이 노트북 IP ===
ipconfig | findstr /i "IPv4"
echo 모바일 핫스팟을 켰다면 192.168.137.1 이 보여야 합니다. (앱 서버 주소: http://192.168.137.1:8000/api)
echo 방화벽 허용 창이 뜨면 "개인/공용 네트워크 모두 허용"을 누르세요.
echo.
venv\Scripts\python.exe manage.py runserver 0.0.0.0:8000
pause
