# Gold TFM - abre o painel no celular pelo Tailscale (so os seus aparelhos acessam)
#
# O Tailscale liga o celular a este computador por uma rede privada e criptografada. Este script usa o
# "tailscale serve": o painel, que continua escutando so neste computador (127.0.0.1), fica disponivel para os
# SEUS aparelhos no endereco https://<nome-deste-pc>.<sua-rede>.ts.net. Nada fica aberto na internet.
#
#   CELULAR_LIGAR.bat     liga (uma vez basta: continua ligado depois de reiniciar o computador)
#   CELULAR_DESLIGAR.bat  desliga
param(
    [switch]$Desligar,
    [int]$Porta = 8765,
    [string]$Tailscale = ''      # caminho do tailscale.exe (testes)
)

$ErrorActionPreference = 'Stop'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path

function Ok([string]$t) { Write-Host "  OK  $t" -ForegroundColor Green }
function Aviso([string]$t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Falha([string]$t) { Write-Host "  XX  $t" -ForegroundColor Red }

function AcharTailscale {
    if ($Tailscale) {
        if (Test-Path -LiteralPath $Tailscale) { return $Tailscale }
        return $null
    }
    $lugares = @()
    if ($env:ProgramFiles) { $lugares += (Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe') }
    if (${env:ProgramFiles(x86)}) { $lugares += (Join-Path ${env:ProgramFiles(x86)} 'Tailscale\tailscale.exe') }
    foreach ($p in $lugares) {
        if (Test-Path -LiteralPath $p) { return $p }
    }
    $c = Get-Command 'tailscale' -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    return $null
}

$codigo = 0
try {
    Write-Host '=================================================================' -ForegroundColor Cyan
    Write-Host ' Gold TFM no celular (pelo Tailscale: so os seus aparelhos acessam)' -ForegroundColor Cyan
    Write-Host '=================================================================' -ForegroundColor Cyan
    $ts = AcharTailscale
    if (-not $ts) {
        throw 'O Tailscale nao esta instalado neste computador. Instale em https://tailscale.com/download, entre com a sua conta e rode este atalho de novo. No celular, instale o app Tailscale e entre com a MESMA conta.'
    }
    $texto = (& $ts status --json 2>$null) -join "`n"
    $status = $null
    try { $status = $texto | ConvertFrom-Json } catch { }
    if (-not $status -or $status.BackendState -ne 'Running') {
        throw 'O Tailscale esta instalado, mas nao esta conectado. Abra o Tailscale (icone perto do relogio), entre com a sua conta e rode este atalho de novo.'
    }
    $nome = ''
    if ($status.Self -and $status.Self.DNSName) { $nome = ([string]$status.Self.DNSName).TrimEnd('.') }
    if (-not $nome) {
        throw 'O Tailscale nao informou o nome deste computador. Ative o MagicDNS em https://login.tailscale.com/admin/dns e rode de novo.'
    }
    $arquivo = Join-Path $aqui 'endereco_celular.txt'

    if ($Desligar) {
        & $ts serve reset | Out-Host
        if ($LASTEXITCODE -ne 0) { throw 'O Tailscale nao conseguiu desligar o acesso (veja a mensagem acima).' }
        if (Test-Path -LiteralPath $arquivo) { Remove-Item -LiteralPath $arquivo -Force }
        Ok 'Acesso pelo celular desligado. O painel continua funcionando normalmente neste computador.'
    } else {
        $painel = $false
        try {
            $r = Invoke-WebRequest -Uri ('http://127.0.0.1:{0}/api/status' -f $Porta) -UseBasicParsing -TimeoutSec 5
            $painel = ($r.StatusCode -eq 200)
        } catch { }
        if ($painel) {
            Ok 'Gold TFM aberto neste computador.'
        } else {
            Aviso 'O Gold TFM nao esta aberto agora. O endereco abaixo funciona assim que voce abrir o atalho Gold TFM.'
        }
        Write-Host '  Ligando o acesso. Se o Tailscale pedir para ativar "Serve" ou "HTTPS", abra o link que ele mostrar e confirme.'
        & $ts serve --bg $Porta | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw 'O Tailscale nao conseguiu ligar o acesso (veja a mensagem acima). Se ele mostrou um link, abra, confirme e rode este atalho de novo.'
        }
        $url = 'https://' + $nome
        Set-Content -LiteralPath $arquivo -Value $url -Encoding ASCII
        Write-Host ''
        Ok 'Pronto. No celular, com o app Tailscale ligado, abra:'
        Write-Host ''
        Write-Host ('      ' + $url) -ForegroundColor Cyan
        Write-Host ''
        Write-Host '  - Dica: mande esse endereco para voce mesmo (WhatsApp ou e-mail) e toque nele no celular.'
        Write-Host '  - No navegador do celular, use "Adicionar a tela inicial": o painel vira um icone, como um app.'
        Write-Host '  - So os aparelhos da sua conta Tailscale abrem esse endereco. Nada fica aberto na internet.'
        Write-Host '  - Continua ligado depois de reiniciar o computador. Para desligar: CELULAR_DESLIGAR.bat.'
        Write-Host '  - O computador precisa estar ligado, com o Gold TFM e o MetaTrader 5 abertos.'
    }
}
catch {
    Falha $_.Exception.Message
    $codigo = 1
}
exit $codigo
