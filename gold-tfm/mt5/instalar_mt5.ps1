# Gold TFM - instalador para o MetaTrader 5 (Windows PowerShell 5.1 ou mais novo)
#
# O que faz:
#   1. Encontra o MetaTrader 5 (de preferencia o da ActivTrades).
#   2. Se ele estiver aberto, pede licenca e fecha o programa (as posicoes continuam abertas na corretora).
#   3. Copia e compila o robo OURO_StopAlvo (stop e alvo automaticos), o script OURO_Remover_Marcacoes e o robo
#      de scalp OURO_Scalper8 (so Testador de Estrategia e conta demo; fica instalado, mas desligado).
#   4. Tira as marcacoes do Gold TFM dos graficos e modelos salvos, com copia de seguranca da pasta Profiles.
#   5. Abre o MetaTrader 5 com o Algo Trading ligado e o robo de stop e alvo num grafico do ouro.
# O que nao faz: nao envia ordens, nao abre nem fecha posicoes, nao pede nem le senha.
param(
    [string]$Simbolo = 'GOLD',        # nome do ouro na ActivTrades
    [string]$Periodo = 'M5',
    [switch]$SemPerguntas,            # responde "sim" a tudo (testes)
    [string]$PastaTerminais = '',     # outra pasta no lugar de %APPDATA%\MetaQuotes\Terminal (testes)
    [switch]$NaoAbrirMT5
)

$ErrorActionPreference = 'Stop'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$noWindows = ($PSVersionTable.PSEdition -eq 'Desktop') -or $IsWindows

function Titulo([string]$t) { Write-Host ''; Write-Host $t -ForegroundColor Cyan }
function Ok([string]$t) { Write-Host "  OK  $t" -ForegroundColor Green }
function Aviso([string]$t) { Write-Host "  !!  $t" -ForegroundColor Yellow }
function Falha([string]$t) { Write-Host "  XX  $t" -ForegroundColor Red }

function Perguntar([string]$pergunta) {
    if ($SemPerguntas) { return $true }
    $r = Read-Host "$pergunta (S/N)"
    return ($r -match '^\s*[sSyY]')
}

# Arquivos do MetaTrader 5 costumam ser UTF-16 com BOM. Le e devolve o texto e a codificacao, para gravar igual.
function LerTexto([string]$caminho) {
    $bytes = [IO.File]::ReadAllBytes($caminho)
    if ($bytes.Length -ge 2 -and $bytes[0] -eq 0xFF -and $bytes[1] -eq 0xFE) {
        return @{ Texto = [Text.Encoding]::Unicode.GetString($bytes, 2, $bytes.Length - 2); Codificacao = 'unicode' }
    }
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        return @{ Texto = [Text.Encoding]::UTF8.GetString($bytes, 3, $bytes.Length - 3); Codificacao = 'utf8bom' }
    }
    $zeros = 0
    $limite = [Math]::Min(200, $bytes.Length)
    for ($i = 0; $i -lt $limite; $i++) { if ($bytes[$i] -eq 0) { $zeros++ } }
    if ($zeros -gt ($limite / 4)) {
        return @{ Texto = [Text.Encoding]::Unicode.GetString($bytes); Codificacao = 'unicode-sem-bom' }
    }
    return @{ Texto = [Text.Encoding]::Default.GetString($bytes); Codificacao = 'ansi' }
}

function GravarTexto([string]$caminho, [string]$texto, [string]$codificacao) {
    switch ($codificacao) {
        'unicode'         { [IO.File]::WriteAllText($caminho, $texto, (New-Object Text.UnicodeEncoding($false, $true))) }
        'unicode-sem-bom' { [IO.File]::WriteAllBytes($caminho, [Text.Encoding]::Unicode.GetBytes($texto)) }
        'utf8bom'         { [IO.File]::WriteAllText($caminho, $texto, (New-Object Text.UTF8Encoding($true))) }
        default           { [IO.File]::WriteAllText($caminho, $texto, [Text.Encoding]::Default) }
    }
}

function EncontrarTerminais {
    $raiz = $PastaTerminais
    if (-not $raiz) { $raiz = Join-Path (Join-Path $env:APPDATA 'MetaQuotes') 'Terminal' }
    $lista = @()
    if (-not (Test-Path -LiteralPath $raiz)) { return $lista }
    foreach ($d in Get-ChildItem -LiteralPath $raiz -Directory) {
        $origin = Join-Path $d.FullName 'origin.txt'
        $mql5 = Join-Path $d.FullName 'MQL5'
        if (-not (Test-Path -LiteralPath $origin) -or -not (Test-Path -LiteralPath $mql5)) { continue }
        $instalacao = ((LerTexto $origin).Texto -replace "`0", '').Trim()
        if (-not $instalacao) { continue }
        $terminal = Join-Path $instalacao 'terminal64.exe'
        if (-not (Test-Path -LiteralPath $terminal)) { continue }
        $lista += [pscustomobject]@{
            Dados      = $d.FullName
            MQL5       = $mql5
            Instalacao = $instalacao
            Terminal   = $terminal
            Editor     = (Join-Path $instalacao 'metaeditor64.exe')
        }
    }
    return $lista
}

# Processos deste MetaTrader 5. Sem acesso ao caminho do processo, conta como "talvez seja este".
function ProcessosDoTerminal([string]$exe) {
    return @(Get-Process -Name 'terminal64' -ErrorAction SilentlyContinue |
             Where-Object { (-not $_.Path) -or ($_.Path -ieq $exe) })
}

function EhDesenhoDasMarcacoes([string]$nome) {
    $s = $nome.ToLowerInvariant()
    return ($s.Contains('gtfm') -or $s.Contains('gold tfm') -or $s.Contains('marcac') -or $s.StartsWith('ouro_'))
}

$log = Join-Path $aqui 'instalar_mt5.log'
try { Start-Transcript -Path $log -Force | Out-Null } catch { }
$codigoSaida = 0
try {
    Write-Host '=================================================================' -ForegroundColor Cyan
    Write-Host ' Gold TFM - instalacao no MetaTrader 5' -ForegroundColor Cyan
    Write-Host ' Stop e alvo automaticos (US$ 15) e graficos sem as marcacoes' -ForegroundColor Cyan
    Write-Host '=================================================================' -ForegroundColor Cyan

    # ------------------------------------------------------------------ 1. arquivos e MetaTrader 5
    Titulo '1. Conferindo os arquivos e procurando o MetaTrader 5'
    $fontes = [ordered]@{ 'OURO_StopAlvo.mq5' = 'Experts'; 'OURO_Remover_Marcacoes.mq5' = 'Scripts'; 'OURO_Scalper8.mq5' = 'Experts' }
    foreach ($nome in $fontes.Keys) {
        if (-not (Test-Path -LiteralPath (Join-Path $aqui $nome))) {
            throw "Falta o arquivo $nome ao lado do instalador. Extraia o .zip inteiro (botao direito > Extrair tudo) e rode o INSTALAR_NO_MT5.bat de dentro da pasta extraida."
        }
    }
    $terminais = @(EncontrarTerminais)
    if ($terminais.Count -eq 0) {
        throw 'Nao encontrei o MetaTrader 5 neste computador. Abra o MetaTrader 5 pelo menos uma vez e rode o instalador de novo.'
    }
    $escolhido = $terminais | Where-Object { $_.Instalacao -match 'activ' } | Select-Object -First 1
    if (-not $escolhido) {
        if ($terminais.Count -eq 1 -or $SemPerguntas) {
            $escolhido = $terminais[0]
        } else {
            Write-Host '  Encontrei mais de um MetaTrader 5:'
            for ($i = 0; $i -lt $terminais.Count; $i++) { Write-Host ("   {0}) {1}" -f ($i + 1), $terminais[$i].Instalacao) }
            $n = 0
            while ($n -lt 1 -or $n -gt $terminais.Count) { [int]::TryParse((Read-Host '  Numero do MetaTrader 5 da sua conta'), [ref]$n) | Out-Null }
            $escolhido = $terminais[$n - 1]
        }
    }
    Ok ("MetaTrader 5: {0}" -f $escolhido.Instalacao)

    # ------------------------------------------------------------------ 2. fechar o MetaTrader 5
    Titulo '2. Fechando o MetaTrader 5 (as suas posicoes continuam abertas na corretora)'
    $abertos = ProcessosDoTerminal $escolhido.Terminal
    if ($abertos.Count -gt 0) {
        if (-not (Perguntar '  O MetaTrader 5 esta aberto. Posso fechar o programa agora para instalar?')) {
            throw 'Instalacao cancelada: feche o MetaTrader 5 e rode o instalador de novo.'
        }
        foreach ($p in $abertos) { try { [void]$p.CloseMainWindow() } catch { } }
        $fim = (Get-Date).AddSeconds(60)
        while ((ProcessosDoTerminal $escolhido.Terminal).Count -gt 0 -and (Get-Date) -lt $fim) { Start-Sleep -Seconds 1 }
        if ((ProcessosDoTerminal $escolhido.Terminal).Count -gt 0) {
            throw 'O MetaTrader 5 nao fechou (talvez haja uma janela esperando resposta). Feche o programa e rode o instalador de novo.'
        }
        Ok 'MetaTrader 5 fechado.'
    } else {
        Ok 'O MetaTrader 5 ja estava fechado.'
    }

    # ------------------------------------------------------------------ 3. copiar e compilar
    Titulo '3. Copiando e compilando os robos e o script'
    $compilarAMao = @()
    foreach ($nome in $fontes.Keys) {
        $pasta = Join-Path $escolhido.MQL5 $fontes[$nome]
        New-Item -ItemType Directory -Force -Path $pasta | Out-Null
        $destino = Join-Path $pasta $nome
        Copy-Item -LiteralPath (Join-Path $aqui $nome) -Destination $destino -Force
        $ex5 = [IO.Path]::ChangeExtension($destino, '.ex5')
        $logCompilacao = [IO.Path]::ChangeExtension($destino, '.log')
        foreach ($velho in @($ex5, $logCompilacao)) {
            if (Test-Path -LiteralPath $velho) { Remove-Item -LiteralPath $velho -Force }
        }
        if (Test-Path -LiteralPath $escolhido.Editor) {
            $argumentos = @(('/compile:"{0}"' -f $destino), ('/inc:"{0}"' -f $escolhido.MQL5), '/log')
            $opcoes = @{ FilePath = $escolhido.Editor; ArgumentList = $argumentos; Wait = $true; PassThru = $true }
            if ($noWindows) { $opcoes['WindowStyle'] = 'Hidden' }
            $null = Start-Process @opcoes
        }
        if (Test-Path -LiteralPath $ex5) {
            Ok "$nome instalado e compilado."
        } else {
            Aviso "$nome foi copiado, mas nao consegui compilar sozinho."
            if (Test-Path -LiteralPath $logCompilacao) {
                ((LerTexto $logCompilacao).Texto -split "`r?`n") | Where-Object { $_ -match 'error|erro' } |
                    Select-Object -First 8 | ForEach-Object { Write-Host "      $_" }
            }
            $compilarAMao += $nome
        }
    }

    # ------------------------------------------------------------------ 4. tirar as marcacoes
    Titulo '4. Tirando as marcacoes do Gold TFM dos graficos e modelos'
    $profiles = Join-Path $escolhido.MQL5 'Profiles'
    $indicadores = 0
    $desenhos = 0
    $alterados = 0
    $jaTemRobo = $false
    if (Test-Path -LiteralPath $profiles) {
        $copia = Join-Path $escolhido.MQL5 ('Profiles-copia-GoldTFM-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
        Copy-Item -LiteralPath $profiles -Destination $copia -Recurse -Force
        Ok "Copia de seguranca dos graficos e modelos: $copia"
        $reIndicador = '(?is)<indicator>(?:(?!</?indicator>).)*?ouro_marcac(?:(?!</?indicator>).)*?</indicator>[ \t]*(?:\r?\n)?'
        $reObjeto = '(?is)<object>(?:(?!</?object>).)*?</object>[ \t]*(?:\r?\n)?'
        $arquivos = @(Get-ChildItem -LiteralPath $profiles -Recurse -File | Where-Object { $_.Extension -in @('.chr', '.tpl') })
        foreach ($arq in $arquivos) {
            $lido = LerTexto $arq.FullName
            $texto = $lido.Texto
            if ($arq.Extension -eq '.chr' -and $texto -match 'OURO_StopAlvo') { $jaTemRobo = $true }
            $script:contaIndicadores = 0
            $script:contaDesenhos = 0
            $novo = [regex]::Replace($texto, $reIndicador, [Text.RegularExpressions.MatchEvaluator]{
                param($m)
                $script:contaIndicadores++
                return ''
            })
            $novo = [regex]::Replace($novo, $reObjeto, [Text.RegularExpressions.MatchEvaluator]{
                param($m)
                $nomeObjeto = [regex]::Match($m.Value, '(?im)^\s*name=(.*?)\s*$').Groups[1].Value
                if ($nomeObjeto -and (EhDesenhoDasMarcacoes $nomeObjeto)) {
                    $script:contaDesenhos++
                    return ''
                }
                return $m.Value
            })
            if ($novo -ne $texto) {
                GravarTexto $arq.FullName $novo $lido.Codificacao
                $alterados++
                $indicadores += $script:contaIndicadores
                $desenhos += $script:contaDesenhos
            }
        }
        if ($indicadores -gt 0 -or $desenhos -gt 0) {
            Ok ("Marcacoes retiradas: {0} indicador(es) e {1} desenho(s), em {2} arquivo(s)." -f $indicadores, $desenhos, $alterados)
        } else {
            Aviso 'Nao encontrei marcacoes nos graficos salvos. Se ainda aparecer alguma, arraste o script OURO_Remover_Marcacoes (Navegador > Scripts) para um grafico.'
        }
    } else {
        Aviso 'Nao encontrei a pasta de graficos (Profiles). Se aparecer alguma marcacao, use o script OURO_Remover_Marcacoes.'
    }

    # ------------------------------------------------------------------ 5. abrir o MetaTrader 5 com o robo
    Titulo '5. Abrindo o MetaTrader 5 com o robo ligado'
    $linhas = @('[Experts]', 'AllowLiveTrading=1', 'Enabled=1')
    $roboNoGrafico = $false
    if ($compilarAMao -contains 'OURO_StopAlvo.mq5') {
        Aviso 'O robo nao foi compilado, entao nao da para coloca-lo no grafico agora (veja o passo a passo no fim).'
    } elseif ($jaTemRobo) {
        Ok 'O robo OURO_StopAlvo ja estava num grafico: nao vou abrir outro.'
    } else {
        $linhas += @('[StartUp]', 'Expert=OURO_StopAlvo', "Symbol=$Simbolo", "Period=$Periodo")
        $roboNoGrafico = $true
    }
    $ini = Join-Path $escolhido.Dados 'GoldTFM-inicio.ini'
    GravarTexto $ini (($linhas -join "`r`n") + "`r`n") 'unicode'
    if ($NaoAbrirMT5) {
        Aviso "MetaTrader 5 nao foi aberto (opcao NaoAbrirMT5). Configuracao: $ini"
    } else {
        $null = Start-Process -FilePath $escolhido.Terminal -ArgumentList @(('/config:"{0}"' -f $ini))
        if ($roboNoGrafico) {
            Ok "MetaTrader 5 aberto com o Algo Trading ligado e o robo num grafico $Simbolo $Periodo."
        } else {
            Ok 'MetaTrader 5 aberto com o Algo Trading ligado.'
        }
    }

    # ------------------------------------------------------------------ resumo
    Titulo 'Pronto'
    if ($roboNoGrafico -or $jaTemRobo) {
        Write-Host '  - No grafico do ouro, no canto de cima a direita, deve aparecer "OURO_StopAlvo" com um chapeu azul.'
        Write-Host '    Se o chapeu estiver cinza, ligue o botao Algo Trading na barra de cima.'
        Write-Host '  - Toda posicao nova no ouro recebe stop e alvo de US$ 15 no preco, em cerca de 1 segundo.'
        Write-Host '  - Faca o primeiro teste com 0,01 lote. Em Ferramentas > Experts aparece o que o robo fez.'
    }
    if ($compilarAMao -notcontains 'OURO_Scalper8.mq5') {
        Write-Host '  - O robo de scalp OURO_Scalper8 foi instalado DESLIGADO: ele so funciona no Testador de Estrategia'
        Write-Host '    (Ctrl+R) e em conta demo; em conta real ele nao abre nada. Veja o LEIA-ME-MT5.txt.'
    }
    if ($compilarAMao.Count -gt 0) {
        Aviso ('Compile a mao: aperte F4 no MetaTrader 5, abra {0} e aperte F7.' -f ($compilarAMao -join ' e '))
        if ($compilarAMao -contains 'OURO_StopAlvo.mq5') {
            Write-Host '    Depois arraste o robo OURO_StopAlvo para o grafico do ouro.'
        }
    }
    Write-Host '  - O CONFIGURAR_MT5.bat do Gold TFM 1.10 ou mais novo nao coloca marcacoes; o das versoes anteriores colocava.'
    Write-Host "  - Se algo der errado, mande o arquivo instalar_mt5.log (nesta pasta)."
}
catch {
    Falha $_.Exception.Message
    Write-Host '  Se precisar de ajuda, mande o arquivo instalar_mt5.log (nesta pasta).'
    $codigoSaida = 1
}
finally {
    try { Stop-Transcript | Out-Null } catch { }
}
exit $codigoSaida
