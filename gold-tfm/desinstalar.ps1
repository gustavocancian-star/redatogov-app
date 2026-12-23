# Desinstalador do Gold TFM (Windows PowerShell 5.1 ou superior). Dois cliques no DESINSTALAR.bat, no atalho do menu Iniciar ou
# em Configurações > Aplicativos > Gold TFM > Desinstalar.
#
# Tira os atalhos que o instalador criou, o registro em Aplicativos instalados e os arquivos do programa. Só apaga o que está na
# lista do pacote (arquivos.txt) e o que o próprio programa cria: outro arquivo que você tenha posto na pasta fica.
# Pergunta antes de apagar o que é seu (histórico e configurações), antes de mexer no MetaTrader 5 e antes de apagar o modelo de
# previsão. Não fecha nenhum programa à força.

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'atalhos.ps1')

function Etapa([string]$msg) { Write-Host ''; Write-Host $msg -ForegroundColor Cyan }
function Ok([string]$msg)   { Write-Host "      $msg" -ForegroundColor Green }
function Warn([string]$msg) { Write-Host "      $msg" -ForegroundColor Yellow }

function Pergunta([string]$texto, [bool]$padrao) {
    # S ou N; Enter = a resposta que não apaga nada a mais
    while ($true) {
        $r = ([string](Read-Host $texto)).Trim().ToLowerInvariant()
        if (-not $r) { return $padrao }
        if (@('s', 'sim', 'y', 'yes') -contains $r) { return $true }
        if (@('n', 'nao', 'não', 'no') -contains $r) { return $false }
        Write-Host '      Responda S (sim) ou N (não).'
    }
}

function Find-Instalado {
    # a pasta do Gold TFM instalado: a deste script ou, se ele foi aberto do pacote, a do seu usuário. $null = não achei
    foreach ($p in @($PSScriptRoot, (Join-Path $env:USERPROFILE 'GoldTFM'))) {
        if ((Test-Path -LiteralPath (Join-Path $p '.venv')) -and (Test-Path -LiteralPath (Join-Path $p 'app.py')) -and (Test-Path -LiteralPath (Join-Path $p 'arquivos.txt')) -and
            -not (Test-Path -LiteralPath (Join-Path $p '.git'))) { return $p }
    }
    return $null
}

function Get-PastaModelo {
    # onde o modelo de previsão foi baixado (pasta padrão do Hugging Face)
    $base = $env:HF_HOME
    if (-not $base) { $base = Join-Path $env:USERPROFILE '.cache\huggingface' }
    $p = Join-Path $base 'hub\models--google--timesfm-2.5-200m-pytorch'
    if (Test-Path -LiteralPath $p) { return $p }
    return $null
}

function Test-NoMetaTrader {
    # há alguma peça do Gold TFM em um MetaTrader 5 deste computador?
    $raiz = Join-Path $env:APPDATA 'MetaQuotes\Terminal'
    if (-not (Test-Path -LiteralPath $raiz)) { return $false }
    foreach ($d in @(Get-ChildItem -LiteralPath $raiz -Directory -ErrorAction SilentlyContinue)) {
        foreach ($f in @('MQL5\Indicators\GoldTFM', 'MQL5\Scripts\GoldTFM', 'MQL5\Experts\OURO_StopAlvo.ex5', 'MQL5\Experts\OURO_Scalper8.ex5')) {
            if (Test-Path -LiteralPath (Join-Path $d.FullName $f)) { return $true }
        }
    }
    return $false
}

function Remove-Item2([string]$caminho) {
    # apaga e confere. Devolve o caminho se não conseguiu (arquivo em uso, por exemplo)
    if (-not (Test-Path -LiteralPath $caminho)) { return }
    try { Remove-Item -LiteralPath $caminho -Recurse -Force -ErrorAction Stop } catch { }
    if (Test-Path -LiteralPath $caminho) { return $caminho }
}

function Remove-Programa([string]$pasta, [bool]$guardar) {
    # apaga o programa. Devolve o que não conseguiu apagar
    $lista = @(Get-ListaDeArquivos $pasta)
    foreach ($x in $script:Gerados) { Remove-Item2 (Join-Path $pasta $x) }
    if (-not $guardar) { foreach ($x in $script:Seus) { Remove-Item2 (Join-Path $pasta $x) } }
    foreach ($x in $lista) {
        if ($script:Seus -contains ($x -split '[\\/]')[0]) { continue }
        Remove-Item2 (Join-Path $pasta $x)
    }
    foreach ($d in @(Get-ChildItem -LiteralPath $pasta -Recurse -Directory -Force | Where-Object { $_.Name -eq '__pycache__' })) { Remove-Item2 $d.FullName }
    foreach ($d in @(Get-ChildItem -LiteralPath $pasta -Recurse -Directory -Force | Sort-Object { $_.FullName.Length } -Descending)) {
        if (@(Get-ChildItem -LiteralPath $d.FullName -Force).Count -eq 0) { Remove-Item2 $d.FullName }
    }
    if (@(Get-ChildItem -LiteralPath $pasta -Force).Count -eq 0) { Remove-Item2 $pasta }
}

function Invoke-Desinstalador {
    $script:Codigo = 1
    Write-Host ''
    Write-Host '  CANCIAN  Gold TFM - desinstalador' -ForegroundColor Yellow
    $pasta = Find-Instalado
    if (-not $pasta) {
        Write-Host '  Não encontrei o Gold TFM instalado neste computador: não apaguei nada.'
        return
    }
    Write-Host "  Pasta do programa: $pasta" -ForegroundColor Gray
    Write-Host '  Saem os arquivos do programa e os atalhos da Área de Trabalho e do menu Iniciar.'
    Write-Host '  O MetaTrader 5, a sua conta e as suas posições não são tocados sem você mandar.'
    Write-Host ''
    if (-not (Pergunta '  Tirar o Gold TFM deste computador? (S/N; Enter = não)' $false)) { Write-Host '  Tudo bem: não apaguei nada.'; return }

    # todas as perguntas primeiro; depois, o trabalho sem parar
    Write-Host ''
    Write-Host '  O histórico da IA, dos alertas e das comunicações e as suas configurações podem ficar guardados nesta pasta.'
    Write-Host '  Se você instalar o Gold TFM de novo, ele continua de onde parou.'
    $guardar = Pergunta '  Guardar o histórico e as configurações? (S/N; Enter = sim)' $true
    if (-not $guardar) {
        $r = ([string](Read-Host '  Isso apaga tudo para sempre. Para confirmar, escreva APAGAR (qualquer outra coisa guarda)')).Trim()
        if ($r -cne 'APAGAR') { $guardar = $true; Write-Host '  Combinado: o histórico e as configurações ficam guardados.' }
    }
    $mt5 = $false
    if (Test-NoMetaTrader) {
        Write-Host ''
        Write-Host '  No MetaTrader 5 estão o indicador das marcações, os scripts e os robôs do Gold TFM.'
        Write-Host '  ATENÇÃO: sem o robô de stop e alvo, as ordens novas que você abrir ficam SEM stop e alvo automáticos.'
        $mt5 = Pergunta '  Tirar também do MetaTrader 5? (S/N; Enter = não mexer nele)' $false
    }
    $modelo = Get-PastaModelo
    $tirarModelo = $false
    if ($modelo) {
        Write-Host ''
        $tirarModelo = Pergunta '  Apagar também o modelo de previsão TimesFM, de uns 900 MB? Outro programa pode usar o mesmo. (S/N; Enter = não)' $false
    }

    Etapa '[1/4] Fechando o Gold TFM'
    Wait-GoldTfmFechado 'desinstalar'
    if (Test-Path -LiteralPath (Join-Path $pasta 'endereco_celular.txt')) {
        # o painel estava aberto para o celular: desliga o endereço, que não teria mais nada atrás dele
        try { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $pasta 'celular.ps1') -Desligar } catch { Warn "Não consegui desligar o acesso pelo celular ($($_.Exception.Message))." }
    }
    Ok 'Fechado'

    Etapa '[2/4] MetaTrader 5'
    if ($mt5) {
        & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $pasta 'mt5\instalar_mt5.ps1') -Remover -SemPerguntas
        if ($LASTEXITCODE -ne 0) { Warn 'O MetaTrader 5 ficou com alguma peça do Gold TFM (veja as mensagens acima).' }
    } else { Ok 'Não mexi nele' }

    Etapa '[3/4] Tirando os atalhos e o registro'
    try { $n = @(Remove-Atalhos $pasta).Count; Ok "$n atalhos retirados" } catch { Warn "Não consegui tirar todos os atalhos ($($_.Exception.Message)). Apague os que sobrarem com o botão direito > Excluir." }
    try { Remove-RegistroWindows; Ok 'Saiu de Aplicativos instalados' } catch { Warn "Não consegui tirar o registro ($($_.Exception.Message))." }

    Etapa '[4/4] Apagando os arquivos do programa (pode levar um minuto)'
    $presos = @(Remove-Programa $pasta $guardar)
    if ($tirarModelo) { $presos += @(Remove-Item2 $modelo) }
    $presos = @($presos | Where-Object { $_ })
    if ($presos.Count -eq 0) { Ok 'Arquivos do programa apagados'; $script:Codigo = 0 }
    else {
        Warn ('Não consegui apagar ' + $presos.Count + ' itens (algum programa ainda usa a pasta?). Reinicie o computador e apague à mão:')
        foreach ($x in @($presos | Select-Object -First 5)) { Write-Host "        $x" }
    }

    Write-Host ''
    Write-Host '  Pronto.' -ForegroundColor Green
    if (Test-Path -LiteralPath $pasta) {
        $ficou = @(Get-ChildItem -LiteralPath $pasta -Force | ForEach-Object { $_.Name })
        Write-Host "  Ficou em ${pasta}: $($ficou -join ', ')"
    }
    Write-Host '  Não tirei o Python, que outros programas podem usar (Configurações > Aplicativos > Python).'
    Write-Host '  As cópias de segurança continuam em Documentos. Se você fixou o Gold TFM na barra de tarefas, clique nele com o'
    Write-Host '  botão direito > Desafixar da barra de tarefas.'
}

if ($MyInvocation.InvocationName -ne '.') {
    if ($env:TEMP) { Set-Location -LiteralPath $env:TEMP }        # a pasta do programa não pode estar em uso por esta janela
    try { Invoke-Desinstalador } catch {
        Write-Host ''
        Write-Host "  ERRO: $($_.Exception.Message)" -ForegroundColor Red
        Write-Host '  Tire um print desta janela e envie para o Claude, que eu ajudo a resolver.' -ForegroundColor Yellow
        $script:Codigo = 1
    }
    Write-Host ''
    Read-Host '  Aperte Enter para fechar esta janela' | Out-Null
    exit $script:Codigo
}
