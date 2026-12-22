# Publica a versao web (GitHub Pages) com o catalogo que esta em app\assets\catalogo.
# Rode DEPOIS de atualizar_musicas.ps1 (ele coloca o catalogo novo nessa pasta) ou de qualquer mudanca no app.
#   .\publicar_web.ps1
#   .\publicar_web.ps1 -Mensagem "Web: catalogo novo"
param([string]$Mensagem = '')
$ErrorActionPreference = 'Stop'
$raiz = $PSScriptRoot
$app = Join-Path $raiz 'app'
if (-not (Test-Path (Join-Path $app 'assets\catalogo\indice.json'))) {
    throw 'Falta o catalogo dentro do app. Rode primeiro: .\atualizar_musicas.ps1'
}
$linha = Select-String -Path (Join-Path $app 'pubspec.yaml') -Pattern '^version:\s*(\S+)' | Select-Object -First 1
$versao = $linha.Matches[0].Groups[1].Value
if (-not $Mensagem) { $Mensagem = "Web: publicacao $versao $(Get-Date -Format 'dd/MM/yyyy HH:mm')" }

Push-Location $app
try {
    flutter build web --release --base-href /Sonora2/app/
    if ($LASTEXITCODE -ne 0) { throw 'flutter build web falhou' }
} finally { Pop-Location }

$destino = Join-Path $raiz 'docs\app'
if (Test-Path $destino) { Remove-Item -Recurse -Force $destino }
Copy-Item -Recurse (Join-Path $app 'build\web') $destino

Push-Location $raiz
try {
    git add docs/app
    git commit -m $Mensagem
    git push
} finally { Pop-Location }
Write-Host "PUBLICADO na web: versao $versao. Em ~2 minutos o site atualiza (feche e abra o app 2 vezes para ver)."
