# Monta os gráficos do ouro no MetaTrader 5 (somente visualização). Rodado pelo CONFIGURAR_GRAFICOS.bat.
#
# O que faz, sempre mostrando na tela:
#   1. acha o MetaTrader 5 aberto e a pasta de dados dele;
#   2. copia o script OURO_Configurar e o indicador OURO_Medias para essa pasta e os compila com o
#      MetaEditor que vem junto com o próprio MetaTrader 5;
#   3. pede a sua licença para fechar e reabrir o MetaTrader 5;
#   4. fecha o MetaTrader 5 (como um clique no X) e o reabre num perfil novo, "OURO - MONITORAMENTO E
#      ANALISE", mandando rodar o script. O script abre os gráficos M1, M5, M15, H1 e H4 do ouro com
#      médias de 20, 50 e 200, RSI 14, ATR 14 e volume, e salva os modelos OURO-ANALISE e OURO-LIMPO;
#   5. fecha e reabre o MetaTrader 5 do jeito normal, já no perfil novo, e diz o que sobrou (Alt+R).
#
# NÃO envia ordens, NÃO abre nem fecha posições, NÃO lê saldo, NÃO pede a senha da conta, NÃO liga o
# Algo Trading, NÃO mexe nas configurações da conta e NUNCA encerra o MetaTrader 5 à força. Os gráficos
# que você já tinha continuam guardados no perfil em que estavam.
#
# Como o MetaTrader 5 é mandado rodar o script: pelo arquivo de configuração de inicialização documentado
# pela MetaQuotes (terminal64.exe /config:arquivo, seção [StartUp], chave Script).
#
# Compatível com o Windows PowerShell 5.1 (o que já vem no Windows 10 e 11).

$ErrorActionPreference = 'Stop'

$script:Pasta = $PSScriptRoot
$script:Perfil = 'OURO - MONITORAMENTO E ANALISE'       # sem acento de propósito: vai num arquivo de texto simples
$script:ScriptMt5 = 'GoldTFM\OURO_Configurar'           # relativo a MQL5\Scripts (sintaxe do MetaTrader 5)
$script:PeriodoProvisorio = 'M2'                        # gráfico provisório em que o script roda (o script o fecha)
$script:Relatorio = [IO.Path]::Combine($PSScriptRoot, 'configuracao_graficos.txt')
$script:EsperaResultado = 150
$script:EsperaFechar = 45
$script:EsperaManual = 300
$script:NaoOuro = @('EUR', 'AUD', 'GBP', 'CHF', 'JPY', 'CNH', 'SGD', 'TRY', 'XAG', 'SILVER', 'MINER', 'ETF')
$script:Manual = 'no MetaTrader 5, abra o Navegador (Ctrl+N), depois Scripts, depois GoldTFM, e dê dois cliques em ' +
                 'OURO_Configurar. Ele abre os cinco gráficos do ouro. Em seguida aperte Alt+R e use Arquivo > Perfis > ' +
                 'Salvar como, com o nome OURO - MONITORAMENTO E ANALISE.'
$script:Linhas = New-Object System.Collections.Generic.List[string]
$script:Extra = New-Object System.Collections.Generic.List[string]

# ------------------------------------------------------------------------------ tela e relatório

function Say([string]$texto = '') { Write-Host $texto; [void]$script:Linhas.Add($texto) }
function Ok([string]$texto) { Write-Host ('  [ok] ' + $texto) -ForegroundColor Green; [void]$script:Linhas.Add('  [ok] ' + $texto) }
function Warn([string]$texto) { Write-Host ('  [!]  ' + $texto) -ForegroundColor Yellow; [void]$script:Linhas.Add('  [!]  ' + $texto) }
function Bad([string]$texto) { Write-Host ('  [X]  ' + $texto) -ForegroundColor Red; [void]$script:Linhas.Add('  [X]  ' + $texto) }

function Save-Report {
    try {
        $todas = @($script:Linhas) + @('') + @($script:Extra)
        [IO.File]::WriteAllText($script:Relatorio, ($todas -join "`r`n") + "`r`n", (New-Object System.Text.UTF8Encoding($true)))
        Write-Host ''
        Write-Host ('Relatório salvo em ' + $script:Relatorio)
    } catch { }
}

# ------------------------------------------------------------------------------ o que toca o Windows
# (os testes trocam estas funções por imitações)

function Get-Terminais {
    foreach ($p in @(Get-Process -Name 'terminal64' -ErrorAction SilentlyContinue)) {
        $caminho = $null
        try { $caminho = $p.Path } catch { $caminho = $null }
        [pscustomobject]@{ Id = $p.Id; Path = $caminho }
    }
}

function Request-Close([int]$id) {
    # pede para a janela fechar, como um clique no X: o MetaTrader 5 salva tudo e sai. Nunca força.
    $p = Get-Process -Id $id -ErrorAction SilentlyContinue
    if (-not $p) { return $true }
    try { return [bool]$p.CloseMainWindow() } catch { return $false }
}

function Test-Running([int]$id) { return [bool](Get-Process -Id $id -ErrorAction SilentlyContinue) }

function Start-Terminal([string]$exe, [string[]]$argumentos) {
    $dir = Split-Path -Parent $exe
    if ($argumentos -and $argumentos.Count -gt 0) {
        Start-Process -FilePath $exe -ArgumentList $argumentos -WorkingDirectory $dir | Out-Null
    } else {
        Start-Process -FilePath $exe -WorkingDirectory $dir | Out-Null
    }
}

function Invoke-MetaEditor([string]$editor, [string]$fonte) {
    # formato da documentação do MetaEditor: metaeditor64.exe /compile:"arquivo" /log
    $p = Start-Process -FilePath $editor -ArgumentList @(('/compile:"' + $fonte + '"'), '/log') -PassThru -WindowStyle Hidden
    return [bool]$p.WaitForExit(180000)
}

function Ask([string]$pergunta) { return [string](Read-Host $pergunta) }

function Wait-Seconds([double]$segundos) { Start-Sleep -Milliseconds ([int]($segundos * 1000)) }

function Get-Now { return [double][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }

# ------------------------------------------------------------------------------ funções sem efeito no sistema

function Read-Text([string]$arquivo) {
    # arquivos do MetaTrader 5 vêm em UTF-16 (com ou sem marca), UTF-8 ou ANSI
    $b = [IO.File]::ReadAllBytes($arquivo)
    if ($b.Length -ge 2 -and $b[0] -eq 0xFF -and $b[1] -eq 0xFE) { return [Text.Encoding]::Unicode.GetString($b, 2, $b.Length - 2) }
    if ($b.Length -ge 2 -and $b[0] -eq 0xFE -and $b[1] -eq 0xFF) { return [Text.Encoding]::BigEndianUnicode.GetString($b, 2, $b.Length - 2) }
    if ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF) { return [Text.Encoding]::UTF8.GetString($b, 3, $b.Length - 3) }
    if ($b.Length -ge 2 -and $b[1] -eq 0) { return [Text.Encoding]::Unicode.GetString($b) }
    return [Text.Encoding]::Default.GetString($b)
}

function Same-Path([string]$a, [string]$b) {
    if (-not $a -or -not $b) { return $false }
    $x = $a.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
    $y = $b.Replace('/', '\').TrimEnd('\').ToLowerInvariant()
    return ($x -eq $y)
}

function Quote-Arg([string]$valor) {
    if ($valor -match '\s') { return '"' + $valor + '"' }
    return $valor
}

function Get-GoldScore([string]$nome) {
    # nota de um símbolo: $null = não é o ouro em dólar; quanto menor, melhor (mesma regra do script)
    $u = $nome.ToUpperInvariant()
    if (-not ($u.Contains('XAU') -or $u.Contains('GOLD'))) { return $null }
    foreach ($x in $script:NaoOuro) { if ($u.Contains($x)) { return $null } }
    if ($u -eq 'XAUUSD' -or $u -eq 'XAU/USD') { return 0 }
    if ($u -eq 'GOLD') { return 1 }
    if ($u.StartsWith('XAUUSD')) { return 2 }
    if ($u.StartsWith('GOLD')) { return 3 }
    return 6
}

function Select-Gold([string[]]$simbolos) {
    $melhor = $null
    $nota = 1000
    foreach ($s in $simbolos) {
        if (-not $s) { continue }
        $n = Get-GoldScore $s
        if ($null -eq $n) { continue }
        if ($n -lt $nota -or ($n -eq $nota -and $s.Length -lt $melhor.Length)) { $melhor = $s; $nota = $n }
    }
    return $melhor
}

function Find-DataFolder([string]$instalacao) {
    # instalação normal: a pasta de dados fica em %APPDATA%\MetaQuotes\Terminal\<código>, com um origin.txt
    # que diz de qual instalação ela é. Modo portátil: os dados ficam na própria pasta do programa.
    $base = $null
    if ($env:APPDATA) { $base = [IO.Path]::Combine($env:APPDATA, 'MetaQuotes', 'Terminal') }
    if ($base -and (Test-Path -LiteralPath $base)) {
        foreach ($d in @(Get-ChildItem -LiteralPath $base -Directory -ErrorAction SilentlyContinue)) {
            $origem = [IO.Path]::Combine($d.FullName, 'origin.txt')
            if (-not (Test-Path -LiteralPath $origem)) { continue }
            $texto = ''
            try { $texto = (Read-Text $origem).Trim([char]0xFEFF).Trim() } catch { continue }
            if ((Same-Path $texto $instalacao) -and (Test-Path -LiteralPath ([IO.Path]::Combine($d.FullName, 'MQL5')))) {
                return $d.FullName
            }
        }
    }
    if (Test-Path -LiteralPath ([IO.Path]::Combine($instalacao, 'MQL5'))) { return $instalacao }
    return $null
}

function Get-ChartSymbols([string]$dados) {
    # símbolos dos gráficos que já estão salvos nos perfis (arquivos .chr, que são texto)
    $raiz = [IO.Path]::Combine($dados, 'MQL5', 'Profiles', 'Charts')
    if (-not (Test-Path -LiteralPath $raiz)) { return }
    $vistos = @{}
    foreach ($f in @(Get-ChildItem -LiteralPath $raiz -Recurse -Filter '*.chr' -File -ErrorAction SilentlyContinue)) {
        $texto = ''
        try { $texto = Read-Text $f.FullName } catch { continue }
        $m = [regex]::Match($texto, '(?m)^symbol=([^\r\n]+)')
        if ($m.Success) {
            $s = $m.Groups[1].Value.Trim()
            if ($s -and -not $vistos.ContainsKey($s)) { $vistos[$s] = $true; $s }
        }
    }
}

function Get-LastProfile([string]$dados) {
    # perfil em uso, lido de config\common.ini (só para dizer onde ficaram os gráficos antigos)
    $f = [IO.Path]::Combine($dados, 'config', 'common.ini')
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    try { $texto = Read-Text $f } catch { return $null }
    $secao = ''
    foreach ($linha in ($texto -split "`r?`n")) {
        $l = $linha.Trim()
        if ($l.StartsWith('[') -and $l.EndsWith(']')) { $secao = $l.Substring(1, $l.Length - 2).ToLowerInvariant(); continue }
        if ($secao -eq 'charts' -and $l -match '^ProfileLast\s*=\s*(.*)$') { return $Matches[1].Trim() }
    }
    return $null
}

function Get-PlainDir([string]$reserva) {
    # pasta sem espaços nem acentos para o arquivo de configuração (o caminho vai na linha de comando)
    foreach ($base in @($env:ProgramData, $env:PUBLIC)) {
        if (-not $base -or $base -match '[^\x21-\x7e]' -or -not (Test-Path -LiteralPath $base)) { continue }
        $p = [IO.Path]::Combine($base, 'GoldTFM')
        try {
            [void][IO.Directory]::CreateDirectory($p)
            $t = [IO.Path]::Combine($p, 'teste.tmp')
            [IO.File]::WriteAllText($t, 'ok')
            Remove-Item -LiteralPath $t -Force
            return $p
        } catch { continue }
    }
    return $reserva
}

function Write-Ascii([string]$arquivo, [string]$texto) {
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $arquivo))
    [IO.File]::WriteAllText($arquivo, $texto, [Text.Encoding]::ASCII)
}

function Remove-EmptyDir([string]$dir) {
    try {
        if ((Test-Path -LiteralPath $dir) -and -not (Get-ChildItem -LiteralPath $dir -Force | Select-Object -First 1)) {
            Remove-Item -LiteralPath $dir -Force
        }
    } catch { }
}

function New-IniText([string]$simbolo, [string]$perfil) {
    # configuração de inicialização: só o perfil e o script. Sem conta, sem senha, sem a seção de robôs.
    $l = @()
    if ($perfil) { $l += '[Charts]'; $l += ('ProfileLast=' + $perfil) }
    $l += '[StartUp]'
    $l += ('Script=' + $script:ScriptMt5)
    if ($simbolo) { $l += ('Symbol=' + $simbolo); $l += ('Period=' + $script:PeriodoProvisorio) }
    return (($l -join "`r`n") + "`r`n")
}

function New-RequestText([string]$token, [string]$ouro, [string]$grafico, [double]$agora) {
    # pedido lido pelo script: quem pediu, quando, o ouro (se já se sabe), o gráfico provisório e sem marcações
    $fechar = '0'
    if ($grafico) { $fechar = '1' }
    $l = @('#GoldTFM-pedido;1', ('token;' + $token), ('utc;' + [string][long]$agora), ('simbolo;' + $ouro),
           ('provisorio;' + $grafico), ('fechar;' + $fechar), 'marcacoes;0')
    return (($l -join "`r`n") + "`r`n")
}

function Read-Result([string]$arquivo, [string]$token) {
    # o que o script gravou em MQL5\Files\GoldTFM\configuracao.txt; $null se ainda não há (ou é de outra vez)
    if (-not (Test-Path -LiteralPath $arquivo)) { return $null }
    try { $texto = Read-Text $arquivo } catch { return $null }
    $linhas = @(($texto -split "`r?`n") | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne '' })
    if ($linhas.Count -lt 3 -or -not $linhas[0].StartsWith('#GoldTFM-resultado') -or $linhas[$linhas.Count - 1] -ne '#END') { return $null }
    $r = @{}
    for ($i = 1; $i -lt $linhas.Count - 1; $i++) {
        $k = $linhas[$i].IndexOf(';')
        if ($k -gt 0) { $r[$linhas[$i].Substring(0, $k)] = $linhas[$i].Substring($k + 1) }
    }
    if ($token -and $r['token'] -ne $token) { return $null }
    return $r
}

function Get-CompileSummary([string]$log) {
    $m = [regex]::Match($log, '(\d+)\s+errors?,\s*(\d+)\s+warnings?', 'IgnoreCase')
    if ($m.Success) { return ($m.Groups[1].Value + ' erros, ' + $m.Groups[2].Value + ' avisos') }
    return ''
}

function Invoke-Compile([string]$editor, [string]$fonte) {
    # o compilado anterior fica onde está: se esta compilação falhar, o que já funcionava continua funcionando
    $ex5 = [IO.Path]::ChangeExtension($fonte, '.ex5')
    $log = [IO.Path]::ChangeExtension($fonte, '.log')
    $antes = [datetime]::MinValue
    if (Test-Path -LiteralPath $ex5) { $antes = (Get-Item -LiteralPath $ex5).LastWriteTimeUtc }
    if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue }
    $terminou = $false
    try {
        $terminou = Invoke-MetaEditor $editor $fonte
    } catch {
        return @{ Ok = $false; Resumo = ('o MetaEditor não rodou (' + $_.Exception.Message + ')'); Log = '' }
    }
    $texto = ''
    if (Test-Path -LiteralPath $log) { try { $texto = Read-Text $log } catch { $texto = '' } }
    $existe = Test-Path -LiteralPath $ex5
    $novo = $existe -and ((Get-Item -LiteralPath $ex5).LastWriteTimeUtc -gt $antes)
    $limpo = $texto -match '\b0\s+errors?\b'
    $ok = $novo -or ($limpo -and $existe)
    $resumo = Get-CompileSummary $texto
    if (-not $ok) {
        $erros = @(($texto -split "`r?`n") | Where-Object { $_ -match '\berror\b' -and $_ -notmatch '\b0\s+errors?' } | Select-Object -Last 3)
        if ($erros.Count -gt 0) { $resumo = (@($erros | ForEach-Object { $_.Trim() })) -join ' | ' }
        elseif (-not $terminou) { $resumo = 'o MetaEditor não terminou em 3 minutos' }
        elseif (-not $resumo) { $resumo = 'o MetaEditor não gerou o arquivo compilado' }
    }
    return @{ Ok = $ok; Resumo = $resumo; Log = $texto }
}

function Wait-Until([scriptblock]$wuBloco, [double]$wuSegundos, [double]$wuPasso = 1) {
    # (nomes com wu: o bloco enxerga as variáveis de quem chamou e elas não podem ser escondidas)
    $wuFim = (Get-Now) + $wuSegundos
    while ($true) {
        if (& $wuBloco) { return $true }
        if ((Get-Now) -ge $wuFim) { return $false }
        Wait-Seconds $wuPasso
    }
}

function Test-AnyRunning([int[]]$ids) {
    foreach ($i in $ids) { if (Test-Running $i) { return $true } }
    return $false
}

function Close-Mt5([string]$exe) {
    # pede ao MetaTrader 5 para fechar e espera ele sair; se não der, pede para você fechar. -> fechou?
    $todos = @(Get-Terminais)
    if ($todos.Count -eq 0) { return $true }
    $meus = @($todos | Where-Object { $_.Path -and (Same-Path $_.Path $exe) })
    if ($meus.Count -eq 0 -and $todos.Count -eq 1) { $meus = $todos }      # um só aberto: é ele
    if ($meus.Count -eq 0 -and @($todos | Where-Object { -not $_.Path }).Count -eq 0) { return $true }   # este não está aberto
    $ids = @($meus | ForEach-Object { [int]$_.Id })
    $antes = $todos.Count
    if ($ids.Count -gt 0) {
        $pediu = $false
        foreach ($id in $ids) { if (Request-Close $id) { $pediu = $true } }
        if ($pediu -and (Wait-Until { -not (Test-AnyRunning $ids) } $script:EsperaFechar)) { return $true }
        Say '  O MetaTrader 5 não fechou sozinho (pode haver uma janela de aviso aberta nele, ou ele foi aberto como administrador).'
    } else {
        Say '  Há mais de um MetaTrader 5 aberto e não consegui saber qual é o do ouro.'
    }
    Say '  Feche você o MetaTrader 5 do ouro (clique no X da janela). Eu continuo sozinho assim que ele fechar; espero até 5 minutos...'
    if ($ids.Count -gt 0) { return (Wait-Until { -not (Test-AnyRunning $ids) } $script:EsperaManual) }
    return (Wait-Until { @(Get-Terminais).Count -lt $antes } $script:EsperaManual)
}

function Wait-Result([string]$arquivo, [string]$token) {
    $wrInicio = Get-Now
    $script:wrDito = 0
    [void](Wait-Until {
        $passou = [int]((Get-Now) - $wrInicio)
        if ($passou -ge $script:wrDito + 20) {
            $script:wrDito = $passou - ($passou % 20)
            Say ('  ... o MetaTrader 5 está abrindo e montando os gráficos (' + $script:wrDito + ' s)')
        }
        return [bool](Read-Result $arquivo $token)
    } $script:EsperaResultado)
    return (Read-Result $arquivo $token)
}

function Show-Result($r) {
    # traduz o que o script gravou. -> os cinco gráficos ficaram prontos?
    $feitos = @(([string]$r['graficos']) -split ',' | Where-Object { $_ })
    $falhas = @(([string]$r['falhas']) -split ',' | Where-Object { $_ })
    if ($feitos.Count -eq 0) {
        $motivo = [string]$r['nota']
        if (-not $motivo) { $motivo = 'falhou em ' + ($falhas -join ', ') }
        Bad ('O script rodou, mas não montou os gráficos: ' + $motivo + '.')
        return $false
    }
    $n = $feitos.Count
    Ok ('Gráficos do ouro (' + $r['simbolo'] + '): ' + ($feitos -join ', ') + ' (M5 é o principal). Abertos agora: ' + $r['novos'] + '.')
    if ($r['medias'] -eq [string]$n) { Ok ('Médias de 20, 50 e 200 nos ' + $n + ' gráficos') }
    else { Warn ('Médias de 20, 50 e 200 em ' + $r['medias'] + ' de ' + $n + ' gráficos') }
    if ($r['rsi_atr'] -eq '1') { Ok 'RSI 14 e ATR 14 no M5' } else { Warn 'RSI 14 e ATR 14 no M5: NÃO entraram' }
    $modelos = @()
    if ($r['modelo_analise'] -eq '1') { $modelos += 'OURO-ANALISE' }
    if ($r['modelo_limpo'] -eq '1') { $modelos += 'OURO-LIMPO' }
    if ($modelos.Count -eq 2) { Ok ('Modelos salvos: ' + ($modelos -join ' e ')) }
    elseif ($modelos.Count -eq 1) { Warn ('Modelo salvo: ' + $modelos[0] + ' (o outro não)') }
    else { Warn 'Modelos: nenhum foi salvo' }
    Ok 'Cores: fundo branco, candles azuis nas altas e pretos nas baixas (pavio e borda da mesma cor), sem grade, textos escuros'
    if ($r['modelo_padrao'] -eq '1') {
        $txt = 'Gráficos novos também abrem nesse padrão (modelo padrão do MetaTrader 5 atualizado'
        if ($r['copia_padrao'] -eq 'nova') { $txt += '; o anterior ficou guardado como default-original' }
        Ok ($txt + ')')
    } else {
        Warn 'Não consegui trocar o modelo padrão: gráficos novos podem abrir com as cores antigas. Neles, use botão direito > Modelos > OURO-LIMPO.'
    }
    if ($falhas.Count -gt 0) { Warn ('Não consegui abrir: ' + ($falhas -join ', ')); return $false }
    return $true
}

# ------------------------------------------------------------------------------ passos

function Main {
    Say 'CONFIGURAR OS GRÁFICOS DO OURO NO METATRADER 5'
    Say 'Só organiza gráficos: não envia ordens, não liga robôs e não pede a senha da sua conta.'

    # ---------------------------------------------------------------- 1. terminal
    Say ''
    Say '[1/5] Procurando o MetaTrader 5'
    $abertos = @(Get-Terminais)
    if ($abertos.Count -eq 0) {
        Bad 'O MetaTrader 5 não está aberto.'
        Say '  Abra o MetaTrader 5 da sua corretora, entre na sua conta (a de demonstração serve) e rode de novo.'
        return 1
    }
    $alvo = $abertos[0]
    if ($abertos.Count -gt 1) {
        Say '  Há mais de um MetaTrader 5 aberto:'
        for ($i = 0; $i -lt $abertos.Count; $i++) {
            $nome = '(pasta desconhecida)'
            if ($abertos[$i].Path) { $nome = Split-Path -Parent $abertos[$i].Path }
            Say ('    ' + ($i + 1) + '. ' + $nome)
        }
        $resp = (Ask '  Digite o número do que você usa para o ouro e tecle Enter').Trim()
        $n = 0
        if (-not [int]::TryParse($resp, [ref]$n) -or $n -lt 1 -or $n -gt $abertos.Count) {
            Bad 'Sem saber qual é o MetaTrader 5 do ouro, não mexi em nada.'
            Say '  Rode de novo e digite o número que aparece ao lado do MetaTrader 5 em que você acompanha o ouro.'
            return 1
        }
        $alvo = $abertos[$n - 1]
    }
    if (-not $alvo.Path) {
        Bad 'Não consegui ler a pasta do MetaTrader 5 aberto (ele pode ter sido aberto como administrador).'
        Say '  Feche o MetaTrader 5, abra-o de novo do jeito normal (sem "Executar como administrador") e rode de novo.'
        return 1
    }
    $exe = $alvo.Path
    $instalacao = Split-Path -Parent $exe
    $dados = Find-DataFolder $instalacao
    if (-not $dados) {
        Bad ('Não encontrei a pasta de dados do MetaTrader 5 instalado em ' + $instalacao + '.')
        Say '  No MetaTrader 5, use Arquivo > Abrir pasta de dados e envie ao Claude o caminho que aparecer.'
        return 1
    }
    $portatil = Same-Path $dados $instalacao
    Ok ('MetaTrader 5 aberto: ' + $instalacao)
    if ($portatil) { Ok ('Pasta de dados: ' + $dados + ' (modo portátil)') } else { Ok ('Pasta de dados: ' + $dados) }
    $simbolos = @(Get-ChartSymbols $dados)
    $ouro = Select-Gold $simbolos
    $grafico = $ouro
    if (-not $grafico -and $simbolos.Count -gt 0) { $grafico = $simbolos[0] }
    if ($ouro) { Ok ('Ouro na corretora (lido dos seus gráficos): ' + $ouro) }
    else { Warn 'Não achei um gráfico do ouro entre os seus: o script vai procurar o ouro sozinho na lista da corretora.' }
    $editor = $null
    foreach ($nome in @('MetaEditor64.exe', 'metaeditor64.exe')) {
        $c = [IO.Path]::Combine($instalacao, $nome)
        if (Test-Path -LiteralPath $c) { $editor = $c; break }
    }

    # ---------------------------------------------------------------- 2. arquivos
    Say ''
    Say '[2/5] Copiando e compilando os arquivos no MetaTrader 5'
    $itens = @(@{ Nome = 'OURO_Medias.mq5'; Tipo = 'Indicators' }, @{ Nome = 'OURO_Configurar.mq5'; Tipo = 'Scripts' })
    foreach ($it in $itens) {
        $destino = [IO.Path]::Combine($dados, 'MQL5', $it.Tipo, 'GoldTFM')
        $it.Fonte = [IO.Path]::Combine($destino, $it.Nome)
        try {
            [void][IO.Directory]::CreateDirectory($destino)
            Copy-Item -LiteralPath ([IO.Path]::Combine($script:Pasta, $it.Nome)) -Destination $it.Fonte -Force
        } catch {
            Bad ('Não consegui copiar ' + $it.Nome + ': ' + $_.Exception.Message)
            return 1
        }
    }
    Ok ('2 arquivos copiados para ' + [IO.Path]::Combine($dados, 'MQL5'))
    if (-not $editor) {
        Bad 'Não encontrei o MetaEditor na pasta do MetaTrader 5, então não deu para compilar.'
        Say '  No MetaTrader 5, tecle F4 (abre o MetaEditor). No Navegador dele, abra Indicators > GoldTFM > OURO_Medias e'
        Say '  tecle F7; depois Scripts > GoldTFM > OURO_Configurar e F7. Em seguida rode este configurador de novo.'
        return 1
    }
    $falhou = $false
    foreach ($it in $itens) {
        $r = Invoke-Compile $editor $it.Fonte
        if ($r.Ok) {
            $txt = $it.Nome + ' compilado'
            if ($r.Resumo) { $txt += ' (' + $r.Resumo + ')' }
            Ok $txt
            if ($r.Log -and $r.Log -notmatch '\b0\s+warnings?') { [void]$script:Extra.Add('--- registro do MetaEditor: ' + $it.Nome + "`r`n" + $r.Log) }
        } else {
            Bad ($it.Nome + ' NÃO compilou: ' + $r.Resumo)
            [void]$script:Extra.Add('--- registro do MetaEditor: ' + $it.Nome + "`r`n" + $r.Log)
            $falhou = $true
        }
    }
    if ($falhou) {
        Say '  Parei aqui para não mexer no seu MetaTrader 5 com arquivos que não compilaram.'
        Say '  Envie o arquivo configuracao_graficos.txt (nesta pasta) para o Claude: ele traz a mensagem exata do MetaEditor.'
        return 1
    }

    # ---------------------------------------------------------------- 3. licença
    Say ''
    Say '[3/5] Fechar e reabrir o MetaTrader 5'
    Say '  Para montar os gráficos, o MetaTrader 5 precisa ser fechado e aberto de novo (duas vezes; leva cerca de um'
    Say '  minuto). Suas posições e ordens não são tocadas: elas ficam no servidor da corretora. Se você usa algum robô'
    Say '  (Expert Advisor) neste MetaTrader 5, ele fica parado durante esse minuto.'
    $resp = (Ask '  Posso fechar e reabrir o MetaTrader 5 agora? Digite S e tecle Enter (N deixa para depois)').Trim().ToLowerInvariant()
    if (@('s', 'sim', 'y', 'yes') -notcontains $resp) {
        Say ''
        Say 'Tudo bem, não fechei nada. Os arquivos já estão copiados e compilados.'
        Say ('Quando quiser, rode de novo. Ou faça à mão: ' + $script:Manual)
        return 1
    }

    # ---------------------------------------------------------------- 4. gráficos
    Say ''
    Say '[4/5] Montando os gráficos'
    $arquivos = [IO.Path]::Combine($dados, 'MQL5', 'Files', 'GoldTFM')
    $pedido = [IO.Path]::Combine($arquivos, 'pedido.txt')
    $resultado = [IO.Path]::Combine($arquivos, 'configuracao.txt')
    $perfilDir = [IO.Path]::Combine($dados, 'MQL5', 'Profiles', 'Charts', $script:Perfil)
    $perfilAntigo = Get-LastProfile $dados
    $usarPerfil = [bool]$grafico                       # perfil novo só com um gráfico provisório para o script rodar
    $criado = $false
    if ($usarPerfil) {
        try {
            $criado = -not (Test-Path -LiteralPath $perfilDir)
            [void][IO.Directory]::CreateDirectory($perfilDir)
        } catch {
            Warn 'Não consegui criar a pasta do perfil novo: os gráficos vão para o perfil atual.'
            $usarPerfil = $false
            $criado = $false
        }
    }
    $perfilIni = $null
    if ($usarPerfil) { $perfilIni = $script:Perfil }
    $iniDir = Get-PlainDir $arquivos
    $ini = [IO.Path]::Combine($iniDir, 'goldtfm_graficos.ini')
    $token = ([string][long](Get-Now)) + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    $res = $null
    $fechou = $false
    try {
        Say '  Pedindo para o MetaTrader 5 fechar...'
        if (-not (Close-Mt5 $exe)) {
            Bad 'O MetaTrader 5 continua aberto, então não rodei o script.'
            Say ('  Nada foi alterado nos seus gráficos. Para fazer à mão: ' + $script:Manual)
            if ($criado) { Remove-EmptyDir $perfilDir }
            return 1
        }
        if (Test-Path -LiteralPath $resultado) { Remove-Item -LiteralPath $resultado -Force -ErrorAction SilentlyContinue }
        Write-Ascii $pedido (New-RequestText $token $ouro $grafico (Get-Now))
        Write-Ascii $ini (New-IniText $grafico $perfilIni)
        $argumentos = @()
        if ($portatil) { $argumentos += '/portable' }
        $argumentos += ('/config:' + (Quote-Arg $ini))
        if ($usarPerfil) { $argumentos += ('/profile:' + (Quote-Arg $script:Perfil)) }
        if ($usarPerfil) { Say '  Abrindo o MetaTrader 5 com o script OURO_Configurar no perfil novo...' }
        else { Say '  Abrindo o MetaTrader 5 com o script OURO_Configurar...' }
        Start-Terminal $exe $argumentos
        $res = Wait-Result $resultado $token
        if ($res) { Wait-Seconds 4 }                     # deixa o MetaTrader 5 terminar de desenhar antes de gravar
        Say '  Fechando para o MetaTrader 5 gravar o perfil e reabrindo do jeito normal...'
        $fechou = Close-Mt5 $exe
    } finally {
        Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $pedido -Force -ErrorAction SilentlyContinue
        if (-not (Same-Path $iniDir $arquivos)) { Remove-EmptyDir $iniDir }
    }
    $salvos = @()
    if ($usarPerfil) { $salvos = @(Get-ChildItem -LiteralPath $perfilDir -Filter '*.chr' -File -ErrorAction SilentlyContinue) }
    if (-not $fechou) {
        Warn 'O MetaTrader 5 ficou aberto na sessão de configuração. Quando puder, feche-o e abra de novo.'
    } else {
        if ($criado -and $salvos.Count -eq 0) { Remove-EmptyDir $perfilDir }
        $argumentos = @()
        if ($portatil) { $argumentos += '/portable' }
        if ($salvos.Count -gt 0) { $argumentos += ('/profile:' + (Quote-Arg $script:Perfil)) }
        Start-Terminal $exe $argumentos
    }

    # ---------------------------------------------------------------- 5. resultado
    Say ''
    Say '[5/5] Resultado'
    if (-not $res) {
        Bad ('O MetaTrader 5 abriu, mas o script não avisou que terminou (esperei ' + $script:EsperaResultado + ' segundos).')
        Say ('  Os arquivos estão no lugar e compilados; falta só rodar o script: ' + $script:Manual)
        Say '  Se quiser que eu investigue, envie o arquivo configuracao_graficos.txt (nesta pasta) para o Claude.'
        return 1
    }
    [void]$script:Extra.Add('--- resultado gravado pelo script' + "`r`n" + ((@($res.Keys | Sort-Object) | ForEach-Object { $_ + ';' + $res[$_] }) -join "`r`n"))
    $bom = Show-Result $res
    if ($salvos.Count -gt 0) {
        $txt = 'Perfil "' + $script:Perfil + '" gravado com ' + $salvos.Count + ' gráficos'
        if ($perfilAntigo -and -not (Same-Path $perfilAntigo $script:Perfil)) { $txt += '; os gráficos que você já tinha continuam no perfil "' + $perfilAntigo + '"' }
        Ok $txt
    } elseif ($usarPerfil) {
        Warn 'Não encontrei os gráficos gravados no perfil novo: eles devem ter ido para o perfil que você já usava.'
    }
    $outros = 0
    [void][int]::TryParse([string]$res['outros_graficos'], [ref]$outros)
    if ($outros -gt 0) { Ok ('Os outros ' + $outros + ' gráficos abertos nesse perfil também ficaram com essas cores') }

    Say ''
    Say 'FALTA SÓ ISTO, NO METATRADER 5:'
    $passo = 1
    if (-not $bom) {
        Say ('  ' + $passo + '. Alguma parte não entrou (veja os avisos acima). Para repetir: ' + $script:Manual)
        $passo++
    }
    if ($salvos.Count -gt 0) {
        Say ('  ' + $passo + '. Se os gráficos do ouro não estiverem na tela: menu Arquivo > Perfis > ' + $script:Perfil + '.')
    } else {
        Say ('  ' + $passo + '. Confira se os gráficos do ouro estão abertos. Se estiverem: Arquivo > Perfis > Salvar como, com o nome ' +
             $script:Perfil + '. Se não estiverem: ' + $script:Manual)
    }
    $passo++
    Say ('  ' + $passo + '. Aperte Alt+R: os gráficos ficam lado a lado, e o MetaTrader 5 guarda essa arrumação no perfil.')
    $passo++
    if ($outros -gt 0 -and $salvos.Count -eq 0) {
        Say ('  ' + $passo + '. Há ' + $outros + ' outros gráficos abertos: feche os que não quiser ver antes do Alt+R.')
    }
    Say ''
    Say 'O nome do perfil ficou sem acento para não dar problema de compatibilidade. Se quiser com acento, use'
    Say 'Arquivo > Perfis > Salvar como e digite OURO - MONITORAMENTO E ANÁLISE.'
    if ($bom) { return 0 }
    return 1
}

function Invoke-Configurador {
    $codigo = 1
    try {
        $saida = @(Main)
        if ($saida.Count -gt 0) { $codigo = [int]$saida[$saida.Count - 1] }
    } catch {
        Say ''
        Bad ('Erro inesperado: ' + $_.Exception.Message)
        Say '  Envie o arquivo configuracao_graficos.txt (nesta pasta) para o Claude.'
        [void]$script:Extra.Add(($_ | Out-String))
        [void]$script:Extra.Add([string]$_.ScriptStackTrace)
        $codigo = 1
    }
    Save-Report
    return $codigo
}

if ($MyInvocation.InvocationName -ne '.') { exit (Invoke-Configurador) }
