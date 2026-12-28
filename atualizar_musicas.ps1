# Atualiza o catalogo do Sonora com as musicas novas, em um comando so:
#   powershell -ExecutionPolicy Bypass -File .\atualizar_musicas.ps1
# Uso: .\atualizar_musicas.ps1            (normal)
#      .\atualizar_musicas.ps1 -RefazerFotos   (tenta de novo artistas sem foto, se a rede falhou)
#      .\atualizar_musicas.ps1 -SoCorrecoes    (nao le o Drive; so aplica o correcoes.csv no cache atual - usado pelo painel)
param([switch]$RefazerFotos, [switch]$SoCorrecoes)
$ErrorActionPreference = 'Stop'
$extra = @()
if ($RefazerFotos) { $extra = @('--refazer-falhas') }
$raiz = $PSScriptRoot
. (Join-Path $raiz 'config_local.ps1')
$base = 'https://sonora-backend-99445390129.us-central1.run.app'
$pasta = Join-Path $raiz 'etapa1_nomes'

# Pasta do Drive usada para os dois PCs trocarem artistas.json e fotos (nao vao pelo Git).
# Pode ser definida em config_local.ps1 ($PastaTroca); se nao, usa ...\Musicas\Transferencia ao lado de $PastaDrive.
if (-not $PastaTroca -and $PastaDrive) { $PastaTroca = Join-Path (Split-Path $PastaDrive -Parent) 'Transferencia' }
function Sincronizar($de, $para, $rotulo) {
    # copia so o que e mais novo (/XO); nunca apaga nada
    $o = @('/XO', '/R:1', '/W:1', '/NFL', '/NDL', '/NJH', '/NJS', '/NP')
    robocopy $de $para 'artistas.json' @o | Out-Null
    if (Test-Path (Join-Path $de 'fotos')) { robocopy (Join-Path $de 'fotos') (Join-Path $para 'fotos') /E /MT:8 @o | Out-Null }
    Write-Host "    $rotulo concluido."
    $global:LASTEXITCODE = 0
}
$saidaLocal = Join-Path $pasta 'saida'
$trocaOk = $PastaTroca -and (Test-Path $PastaTroca)

if ($SoCorrecoes) {
    Write-Host '1-2/5 Pulando a leitura do Drive (usando o cache atual)...'
    if (-not (Test-Path (Join-Path $pasta 'cache.json'))) { throw 'Nao existe etapa1_nomes\cache.json; rode .\atualizar_musicas.ps1 sem -SoCorrecoes uma vez.' }
} else {
Write-Host '1/5 Lendo a biblioteca no Drive (gerar cache)...'
try {
    $r = Invoke-RestMethod "$base/gerar-cache?chave=$ChaveGerarCache" -TimeoutSec 1800
} catch {
    throw "Nao consegui gerar o cache. Chave errada em config_local.ps1? ($($_.Exception.Message))"
}
if (-not $r.ok) { throw "gerar-cache respondeu erro: $($r | ConvertTo-Json -Compress)" }
Write-Host ("    {0} albuns, {1} faixas" -f $r.totalAlbuns, $r.totalFaixas)

if (-not $ChavePainelServidor) { throw 'Falta $ChavePainelServidor (PAINEL_CHAVE do servidor Cloud Run) no config_local.ps1.' }
Write-Host '2/5 Baixando o cache...'
$novo = Join-Path $pasta 'cache_novo.json'
# Com login obrigatorio o /cache nao aceita mais appId; a rota de administrador usa a chave do painel (config_local.ps1).
Invoke-WebRequest "$base/api/admin/cache" -Headers @{ "X-Painel-Chave" = $ChavePainelServidor } -OutFile $novo -UseBasicParsing -TimeoutSec 600
$cab = (Get-Content $novo -TotalCount 1 -Encoding UTF8)
if ($cab.Length -gt 400) { $cab = $cab.Substring(0, 400) }
if ($cab -notmatch '"geradoEm"') { throw 'O arquivo baixado nao parece um cache valido (ChavePainelServidor correta em config_local.ps1?).' }
$atual = Join-Path $pasta 'cache.json'
if (Test-Path $atual) { Copy-Item $atual (Join-Path $pasta 'cache_anterior.json') -Force }
Move-Item $novo $atual -Force
}

if ($trocaOk) {
    Write-Host 'Recebendo artistas.json e fotos mais novos da pasta de troca do Drive...'
    New-Item -ItemType Directory -Force -Path $saidaLocal | Out-Null
    Sincronizar $PastaTroca $saidaLocal 'Recebimento'
} elseif ($PastaTroca) {
    Write-Host "AVISO: pasta de troca nao encontrada ($PastaTroca); pulando a sincronizacao de artistas.json/fotos."
}

Set-Location $pasta
Write-Host '3/5 Identificando artistas, generos e fotos (precisa de internet)...'
py atualizar.py cache.json --max-artistas 1000 @extra
if ($LASTEXITCODE -ne 0) { throw 'atualizar.py falhou' }

if (-not $SoCorrecoes) {
    Write-Host '    Mais tocadas de cada artista (no maximo 4 minutos por vez)...'
    py buscar_populares.py --max-minutos 4
    if ($LASTEXITCODE -ne 0) { Write-Host '    AVISO: nao deu para buscar as mais tocadas agora; o catalogo segue sem elas.' }
}

Write-Host '4/5 Gerando o catalogo...'
py exportar.py
if ($LASTEXITCODE -ne 0) { throw 'exportar.py falhou' }

# Copia o catalogo para dentro do app (usado no proximo APK; sem isso o APK novo nasce sem catalogo)
$assets = Join-Path $raiz 'app\assets\catalogo'
New-Item -ItemType Directory -Force -Path (Join-Path $assets 'artistas') | Out-Null
Copy-Item (Join-Path $pasta 'saida\app\*') $assets -Recurse -Force

if ($trocaOk) {
    Write-Host 'Enviando artistas.json e fotos para a pasta de troca do Drive...'
    Sincronizar $saidaLocal $PastaTroca 'Envio'
}

Write-Host '5/5 Guardando o catalogo.zip...'
$zip = Join-Path $pasta 'saida\catalogo.zip'
$versao = Get-Date -Format 'yyyy-MM-dd_HHmm'
$hist = Join-Path $raiz 'catalogos'
New-Item -ItemType Directory -Force -Path $hist | Out-Null
Copy-Item $zip (Join-Path $hist "catalogo-$versao.zip") -Force
if ($PastaDrive -and (Test-Path $PastaDrive)) {
    Copy-Item $zip (Join-Path $PastaDrive 'catalogo.zip') -Force
    Write-Host ''
    Write-Host "PRONTO. catalogo.zip copiado para $PastaDrive (o Drive sobe sozinho)."
    Write-Host 'Os aparelhos recebem o catalogo novo ao abrir o app, se o painel estiver em versao automatica.'
} else {
    Write-Host ''
    Write-Host "PRONTO. Suba este arquivo no Drive (substituindo o catalogo.zip, via Gerenciar versoes):"
    Write-Host "  $hist\catalogo-$versao.zip"
    explorer.exe $hist
}
