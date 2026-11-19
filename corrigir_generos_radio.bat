@echo off
chcp 65001 >nul
cd /d C:\ProjetosClaude\Sonora2
py corrigir_generos_radio.py --aplicar
echo.
echo Pronto. Agora rode atualizar_musicas.ps1 (ou novas_musicas_radio_e_app.bat) e publique o catalogo.
pause
