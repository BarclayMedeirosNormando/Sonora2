@echo off
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d C:\ProjetosClaude\Sonora2
echo ============================================================
echo  Aplicando as correcoes de genero (K-Pop) no catalogo do app
echo ============================================================
powershell -NoProfile -ExecutionPolicy Bypass -File "C:\ProjetosClaude\Sonora2\atualizar_musicas.ps1" -SoCorrecoes
echo.
echo ============================================================
echo  FALTA SO: no painel do Sonora, card "Catalogo de musicas",
echo  clique em Publicar catalogo (e no app: Atualizar agora).
echo ============================================================
pause
