@echo off
color 0A
echo ========================================================
echo        SMART ATTENDANCE - AUTOMATIC SETUP FIX
echo ========================================================
echo.
echo Phase 1 : Installation de Python 3.11...
winget install Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements

echo.
echo Phase 2 : Creation de l'environnement virtuel...
py -3.11 -m venv venv

echo.
echo Phase 3 : Activation et installation des dependances (IA)...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install cmake
python -m pip install dlib face_recognition opencv-python flask pandas pyzbar ultralytics

echo.
echo Phase 4 : Lancement de l'entrainement facial...
python scripts\train_faces.py

echo.
echo ========================================================
echo TOUT EST TERMINE. Appuie sur n'importe quelle touche pour fermer.
pause
