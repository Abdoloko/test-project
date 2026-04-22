@echo off
color 0B
echo ========================================================
echo        SMART ATTENDANCE - SYSTEM LAUNCHER
echo ========================================================
echo.

if not exist venv\Scripts\activate.bat (
    echo [ERREUR] L'environnement 'venv' n'existe pas. 
    echo Assure-toi d'avoir lance setup_fix.bat avant !
    pause
    exit /b
)

echo Activation de l'environnement Python...
call venv\Scripts\activate.bat

echo.
echo ========================================================
echo MENU DE TEST
echo 1 - Tester la camera simple (Quitter avec 'q')
echo 2 - Lancer le vrai Systeme (Dashboard + Face Recognition)
echo ========================================================
echo.

set /p choice=Tape 1 ou 2, et appuie sur Entree : 

if "%choice%"=="1" (
    echo Lancement du test camera...
    python scripts\test_camera.py
) else if "%choice%"=="2" (
    echo Lancement du systeme et du serveur Web...
    python run.py
) else (
    echo Choix invalide.
)

pause
