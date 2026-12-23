# Gold TFM no MetaTrader 5 - instalador único (Windows PowerShell 5.1 ou mais novo).
# Dois cliques no INSTALAR_NO_MT5.bat (ou no CONFIGURAR_MT5.bat, na pasta do Gold TFM). Para voltar atrás, DESFAZER_NO_MT5.bat.
#
# O que ele faz, sempre mostrando na tela:
#   1. encontra o MetaTrader 5 (de preferência o da ActivTrades) e pede licença para fechá-lo;
#   2. guarda uma cópia da pasta Profiles (gráficos, perfis e modelos) e das peças do Gold TFM que já estavam lá;
#   3. copia e compila, com o MetaEditor do próprio MetaTrader 5: o indicador OURO_Leitura_IA (marcações e painel
#      lateral), o script OURO_Configurar (padrão visual), o robô OURO_StopAlvo (stop e alvo de US$ 15 nas ordens que
#      VOCÊ abre), o OURO_Scalper8 (fica desligado; só Testador de Estratégia e conta demo) e o OURO_Remover_Marcacoes;
#   4. abre o MetaTrader 5 mandando rodar o OURO_Configurar, que deixa os gráficos M1, M5, M15, H1 e H4 do ouro no padrão
#      e salva o modelo XAUUSD_OPERACAO_LIMPA;
#   5. fecha, põe o robô de stop e alvo num gráfico do ouro que fica salvo e abre o MetaTrader 5 do jeito normal;
#   6. confere, depois dessa reabertura, se cada gráfico e o robô respondem de verdade, e escreve um relatório com fotos.
#
# Com -Remover (usado pelo desinstalador do Gold TFM) ele tira do MetaTrader 5 o indicador, os scripts e os robôs do Gold TFM,
# depois de guardar uma cópia. Os gráficos, os modelos e os seus desenhos ficam.
#
# O que ele não faz: não envia ordens, não abre nem fecha posições, não pede nem lê senha, não apaga os seus desenhos,
# modelos, indicadores ou robôs e nunca encerra o MetaTrader 5 à força.
#
# Como o MetaTrader 5 é mandado rodar o script: pelo arquivo de configuração de inicialização documentado pela MetaQuotes
# (terminal64.exe /config:arquivo, seção [StartUp]). O gráfico aberto por esse arquivo não fica salvo quando o programa
# fecha; por isso o robô é levado para um dos gráficos que ficam (era o defeito das versões até a 2.0.1).
param(
    [string]$Simbolo = '',             # nome do ouro na corretora (vazio = descobrir sozinho)
    [switch]$Restaurar,                # desfazer: põe de volta uma cópia de segurança
    [switch]$Remover,                  # tira o Gold TFM do MetaTrader 5
    [switch]$SemRobo,                  # não mexer no robô de stop e alvo
    [switch]$SemPerguntas              # responde "sim" a tudo
)

$ErrorActionPreference = 'Stop'

$script:Aqui = $PSScriptRoot
$script:Versao = '4.0.0'
$script:Modelo = 'XAUUSD_OPERACAO_LIMPA'
$script:ModeloRobo = 'GoldTFM-robo'                     # modelo provisório gravado pelo script; apagado aqui
$script:Robo = 'OURO_StopAlvo'
$script:ScriptMt5 = 'GoldTFM\OURO_Configurar'           # relativo a MQL5\Scripts (sintaxe do MetaTrader 5)
$script:PeriodoProvisorio = 'M2'                        # gráfico provisório em que o script roda (o script o fecha)
$script:OuroPadrao = 'GOLD'                             # nome do ouro na ActivTrades
$script:Periodos = @('M1', 'M5', 'M15', 'H1', 'H4')
$script:ArquivoTf = @{ M1 = '1m'; M5 = '5m'; M15 = '15m'; H1 = '1h'; H4 = '4h' }
$script:Pecas = @(
    @{ Nome = 'OURO_Leitura_IA'; Pasta = @('Indicators', 'GoldTFM'); Essencial = $true; Texto = 'indicador das marcações e do painel lateral' },
    @{ Nome = 'OURO_Configurar'; Pasta = @('Scripts', 'GoldTFM'); Essencial = $true; Texto = 'padrão visual dos gráficos' },
    @{ Nome = 'OURO_StopAlvo'; Pasta = @('Experts'); Essencial = $false; Texto = 'robô de stop e alvo de US$ 15 nas ordens que você abre' },
    @{ Nome = 'OURO_Scalper8'; Pasta = @('Experts'); Essencial = $false; Texto = 'robô de scalp: desligado, só Testador e conta demo' },
    @{ Nome = 'OURO_Remover_Marcacoes'; Pasta = @('Scripts'); Essencial = $false; Texto = 'tira do gráfico as marcações do Gold TFM' })
$script:NaoOuro = @('EUR', 'AUD', 'GBP', 'CHF', 'JPY', 'CNH', 'SGD', 'TRY', 'XAG', 'SILVER', 'MINER', 'ETF')
$script:EsperaInicio = 90        # segundos até o script começar
$script:EsperaResultado = 240    # segundos até o script terminar
$script:EsperaFechar = 45
$script:EsperaManual = 300
$script:EsperaGraficos = 100     # segundos para os gráficos e o robô responderem depois da reabertura
$script:EsperaBotao = 120
$script:Painel = 'http://127.0.0.1:8765'
$script:Linhas = New-Object System.Collections.Generic.List[string]
$script:Extra = New-Object System.Collections.Generic.List[string]
$script:Itens = New-Object System.Collections.Generic.List[object]       # linhas do relatório: Estado, Texto
$script:Falta = New-Object System.Collections.Generic.List[string]       # o que sobrou para você fazer
$script:Mudou = New-Object System.Collections.Generic.List[object]       # Onde, Texto
$script:PastaRelatorio = $null
$script:Conferidos = @{}
$script:Saude = $null
$script:Titulo = 'Instalação'

# ------------------------------------------------------------------------------ tela

function Say([string]$texto = '') { Write-Host $texto; [void]$script:Linhas.Add($texto) }
function Etapa([string]$texto) { Write-Host ''; Write-Host $texto -ForegroundColor Cyan; [void]$script:Linhas.Add(''); [void]$script:Linhas.Add($texto) }
function Ok([string]$texto) {
    Write-Host ('  [ok] ' + $texto) -ForegroundColor Green
    [void]$script:Linhas.Add('  [ok] ' + $texto); [void]$script:Itens.Add(@{ Estado = 'ok'; Texto = $texto })
}
function Warn([string]$texto) {
    Write-Host ('  [!]  ' + $texto) -ForegroundColor Yellow
    [void]$script:Linhas.Add('  [!]  ' + $texto); [void]$script:Itens.Add(@{ Estado = 'aviso'; Texto = $texto })
}
function Bad([string]$texto) {
    Write-Host ('  [X]  ' + $texto) -ForegroundColor Red
    [void]$script:Linhas.Add('  [X]  ' + $texto); [void]$script:Itens.Add(@{ Estado = 'falha'; Texto = $texto })
}
function Pendente([string]$texto) { if (-not $script:Falta.Contains($texto)) { [void]$script:Falta.Add($texto) } }
function Registrar([string]$onde, [string]$texto) { [void]$script:Mudou.Add(@{ Onde = $onde; Texto = $texto }) }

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

function Invoke-MetaEditor([string]$editor, [string]$fonte, [string]$mql5) {
    # formato da documentação do MetaEditor: metaeditor64.exe /compile:"arquivo" /inc:"pasta MQL5" /log
    $p = Start-Process -FilePath $editor -ArgumentList @(('/compile:"' + $fonte + '"'), ('/inc:"' + $mql5 + '"'), '/log') -PassThru -WindowStyle Hidden
    return [bool]$p.WaitForExit(180000)
}

function Ask([string]$pergunta) {
    if ($SemPerguntas) { return 'S' }
    return [string](Read-Host $pergunta)
}

function Wait-Seconds([double]$segundos) { Start-Sleep -Milliseconds ([int]($segundos * 1000)) }

function Get-Now { return [double][DateTimeOffset]::UtcNow.ToUnixTimeSeconds() }

function Get-Raiz { return [IO.Path]::Combine($env:APPDATA, 'MetaQuotes', 'Terminal') }

function Get-PastaDocumentos {
    $d = [Environment]::GetFolderPath('MyDocuments')
    if (-not $d) { $d = $env:USERPROFILE }
    return [IO.Path]::Combine($d, 'Gold TFM - MetaTrader 5')
}

function Open-Item([string]$caminho) { try { Start-Process -FilePath $caminho | Out-Null } catch { } }

function Get-Painel([string]$rota) {
    # pergunta ao painel Gold TFM deste computador. $null = fechado; 404 = aberto, mas de uma versão antiga
    try {
        $r = Invoke-WebRequest -Uri ($script:Painel + $rota) -UseBasicParsing -TimeoutSec 20
        return ($r.Content | ConvertFrom-Json)
    } catch {
        if ($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 404) { return 404 }
        return $null
    }
}

function Start-Painel([string]$pasta) {
    # o mesmo que o atalho Gold TFM faz; sem o ambiente ou em uma versão antiga, o run.bat
    $janela = [IO.Path]::Combine($pasta, '.venv', 'Scripts', 'pythonw.exe')
    $programa = [IO.Path]::Combine($pasta, 'programa.py')
    if ((Test-Path -LiteralPath $janela) -and (Test-Path -LiteralPath $programa)) {
        Start-Process -FilePath $janela -ArgumentList ('"' + $programa + '"') -WorkingDirectory $pasta | Out-Null
    } else { Start-Process -FilePath ([IO.Path]::Combine($pasta, 'run.bat')) -WorkingDirectory $pasta | Out-Null }
}

# ------------------------------------------------------------------------------ textos e caminhos

function Read-File([string]$arquivo) {
    # arquivos do MetaTrader 5 vêm em UTF-16 (com ou sem marca), UTF-8 ou ANSI. Devolve o texto e o formato, para gravar igual.
    $b = [IO.File]::ReadAllBytes($arquivo)
    if ($b.Length -ge 2 -and $b[0] -eq 0xFF -and $b[1] -eq 0xFE) { return @{ Texto = [Text.Encoding]::Unicode.GetString($b, 2, $b.Length - 2); Formato = 'utf16' } }
    if ($b.Length -ge 3 -and $b[0] -eq 0xEF -and $b[1] -eq 0xBB -and $b[2] -eq 0xBF) { return @{ Texto = [Text.Encoding]::UTF8.GetString($b, 3, $b.Length - 3); Formato = 'utf8' } }
    if ($b.Length -ge 2 -and $b[0] -ne 0 -and $b[1] -eq 0) { return @{ Texto = [Text.Encoding]::Unicode.GetString($b); Formato = 'utf16-sem-marca' } }
    return @{ Texto = [Text.Encoding]::Default.GetString($b); Formato = 'ansi' }
}

function Write-File([string]$arquivo, [string]$texto, [string]$formato) {
    switch ($formato) {
        'utf16'           { [IO.File]::WriteAllText($arquivo, $texto, (New-Object Text.UnicodeEncoding($false, $true))) }
        'utf16-sem-marca' { [IO.File]::WriteAllBytes($arquivo, [Text.Encoding]::Unicode.GetBytes($texto)) }
        'utf8'            { [IO.File]::WriteAllText($arquivo, $texto, (New-Object Text.UTF8Encoding($true))) }
        default           { [IO.File]::WriteAllText($arquivo, $texto, [Text.Encoding]::Default) }
    }
}

function Write-Ascii([string]$arquivo, [string]$texto) {
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $arquivo))
    [IO.File]::WriteAllText($arquivo, $texto, [Text.Encoding]::ASCII)
}

function Same-Path([string]$a, [string]$b) {
    if (-not $a -or -not $b) { return $false }
    return ($a.Replace('/', '\').TrimEnd('\').ToLowerInvariant() -eq $b.Replace('/', '\').TrimEnd('\').ToLowerInvariant())
}

function Quote-Arg([string]$valor) {
    if ($valor -match '\s') { return '"' + $valor + '"' }
    return $valor
}

function Copy-Tree([string]$de, [string]$para) {
    [void][IO.Directory]::CreateDirectory($para)
    foreach ($x in @(Get-ChildItem -LiteralPath $de -Force)) { Copy-Item -LiteralPath $x.FullName -Destination $para -Recurse -Force }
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

# ------------------------------------------------------------------------------ esperar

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

function Get-DesteTerminal([string]$exe) {
    # os processos deste MetaTrader 5; sem conseguir ler o caminho, só conta quando é o único aberto
    $todos = @(Get-Terminais)
    $meus = @($todos | Where-Object { $_.Path -and (Same-Path $_.Path $exe) })
    if ($meus.Count -eq 0 -and $todos.Count -eq 1 -and -not $todos[0].Path) { $meus = $todos }
    return $meus
}

function Close-Mt5([string]$exe) {
    # pede ao MetaTrader 5 para fechar e espera ele sair; se não der, pede para você fechar. -> fechou?
    $meus = @(Get-DesteTerminal $exe)
    if ($meus.Count -eq 0) { return $true }
    $ids = @($meus | ForEach-Object { [int]$_.Id })
    $pediu = $false
    foreach ($id in $ids) { if (Request-Close $id) { $pediu = $true } }
    if ($pediu -and (Wait-Until { -not (Test-AnyRunning $ids) } $script:EsperaFechar)) { return $true }
    Say '  O MetaTrader 5 não fechou sozinho (pode haver uma janela de aviso aberta nele, ou ele foi aberto como administrador).'
    Say '  Feche você o MetaTrader 5 (clique no X da janela). Eu continuo sozinho assim que ele fechar; espero até 5 minutos...'
    return (Wait-Until { -not (Test-AnyRunning $ids) } $script:EsperaManual)
}

# ------------------------------------------------------------------------------ o MetaTrader 5 deste computador

function New-Instalacao([string]$pasta, [string]$dados) {
    $editor = $null
    foreach ($nome in @('metaeditor64.exe', 'MetaEditor64.exe')) {
        $c = [IO.Path]::Combine($pasta, $nome)
        if (Test-Path -LiteralPath $c) { $editor = $c; break }
    }
    return @{ Pasta = $pasta; Exe = [IO.Path]::Combine($pasta, 'terminal64.exe'); Editor = $editor; Dados = $dados
              MQL5 = [IO.Path]::Combine($dados, 'MQL5'); Portatil = (Same-Path $pasta $dados); Aberto = $false }
}

function Find-Instalacoes {
    # instalação normal: a pasta de dados fica em %APPDATA%\MetaQuotes\Terminal\<código>, com um origin.txt que diz de qual
    # instalação ela é. Modo portátil: os dados ficam na própria pasta do programa (só dá para saber com ele aberto).
    $lista = New-Object System.Collections.Generic.List[object]
    $raiz = Get-Raiz
    if (Test-Path -LiteralPath $raiz) {
        foreach ($d in @(Get-ChildItem -LiteralPath $raiz -Directory -ErrorAction SilentlyContinue)) {
            $origem = [IO.Path]::Combine($d.FullName, 'origin.txt')
            if (-not (Test-Path -LiteralPath $origem) -or -not (Test-Path -LiteralPath ([IO.Path]::Combine($d.FullName, 'MQL5')))) { continue }
            try { $pasta = (Read-File $origem).Texto.Trim([char]0xFEFF, [char]0).Trim() } catch { continue }
            if ($pasta -and (Test-Path -LiteralPath ([IO.Path]::Combine($pasta, 'terminal64.exe')))) { [void]$lista.Add((New-Instalacao $pasta $d.FullName)) }
        }
    }
    foreach ($p in @(Get-Terminais)) {
        if (-not $p.Path) { continue }
        $achei = $false
        foreach ($t in $lista) { if (Same-Path $t.Exe $p.Path) { $t.Aberto = $true; $achei = $true } }
        $pasta = Split-Path -Parent $p.Path
        if (-not $achei -and (Test-Path -LiteralPath ([IO.Path]::Combine($pasta, 'MQL5')))) {
            $t = New-Instalacao $pasta $pasta
            $t.Aberto = $true
            [void]$lista.Add($t)
        }
    }
    return $lista.ToArray()
}

function Select-Instalacao($todas) {
    # o da ActivTrades tem preferência; na dúvida, você escolhe pelo número
    if ($todas.Count -eq 1) { return $todas[0] }
    $activ = @($todas | Where-Object { $_.Pasta -match 'activ' })
    if ($activ.Count -eq 1) { return $activ[0] }
    $entre = $todas
    if ($activ.Count -gt 1) { $entre = $activ }
    $abertos = @($entre | Where-Object { $_.Aberto })
    if ($abertos.Count -eq 1) { return $abertos[0] }
    if ($SemPerguntas) { return $entre[0] }
    Say '  Há mais de um MetaTrader 5 neste computador:'
    for ($i = 0; $i -lt $entre.Count; $i++) { Say ('    ' + ($i + 1) + '. ' + $entre[$i].Pasta) }
    for ($k = 0; $k -lt 3; $k++) {
        $n = 0
        if ([int]::TryParse((Ask '  Digite o número do que você usa para o ouro e tecle Enter').Trim(), [ref]$n) -and $n -ge 1 -and $n -le $entre.Count) { return $entre[$n - 1] }
    }
    return $null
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

function Get-IniValue([string]$texto, [string]$secao, [string]$chave) {
    $atual = ''
    foreach ($linha in ($texto -split "`r?`n")) {
        $l = $linha.Trim()
        if ($l.StartsWith('[') -and $l.EndsWith(']')) { $atual = $l.Substring(1, $l.Length - 2); continue }
        if ($atual -eq $secao -and $l -match ('^' + [regex]::Escape($chave) + '\s*=\s*(.*)$')) { return $Matches[1].Trim() }
    }
    return $null
}

function Get-PastaPerfil($t) {
    # a pasta dos gráficos do perfil em uso: o nome está em config\common.ini; sem ele, a dos arquivos mais recentes
    $raiz = [IO.Path]::Combine($t.MQL5, 'Profiles', 'Charts')
    $ini = [IO.Path]::Combine($t.Dados, 'config', 'common.ini')
    if (Test-Path -LiteralPath $ini) {
        $nome = $null
        try { $nome = Get-IniValue (Read-File $ini).Texto 'Charts' 'ProfileLast' } catch { }
        if ($nome) {
            $p = [IO.Path]::Combine($raiz, $nome)
            if (Test-Path -LiteralPath $p) { return $p }
        }
    }
    if (-not (Test-Path -LiteralPath $raiz)) { return $null }
    $novo = Get-ChildItem -LiteralPath $raiz -Recurse -Filter '*.chr' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
    if ($novo) { return $novo.DirectoryName }
    return $null
}

function Read-Graficos([string]$pasta) {
    # os gráficos salvos num perfil (arquivos .chr, que são texto)
    if (-not $pasta -or -not (Test-Path -LiteralPath $pasta)) { return }
    foreach ($f in @(Get-ChildItem -LiteralPath $pasta -Filter '*.chr' -File -ErrorAction SilentlyContinue | Sort-Object Name)) {
        try { $lido = Read-File $f.FullName } catch { continue }
        $c = @{ Arquivo = $f.FullName; Nome = $f.Name; Texto = $lido.Texto; Formato = $lido.Formato; Id = ''; Simbolo = ''; Periodo = ''; Robo = '' }
        $cabeca = $lido.Texto
        $k = $cabeca.IndexOf('<window>')
        if ($k -gt 0) { $cabeca = $cabeca.Substring(0, $k) }
        if ($cabeca -match '(?m)^id=(\d+)') { $c.Id = $Matches[1] }
        if ($cabeca -match '(?m)^symbol=([^\r\n]+)') { $c.Simbolo = $Matches[1].Trim() }
        $tipo = ''
        $tam = ''
        if ($cabeca -match '(?m)^period_type=(\d+)') { $tipo = $Matches[1] }
        if ($cabeca -match '(?m)^period_size=(\d+)') { $tam = $Matches[1] }
        if ($tipo -eq '0' -and $tam) { $c.Periodo = 'M' + $tam }
        if ($tipo -eq '1' -and $tam) { $c.Periodo = 'H' + $tam }
        $e = [regex]::Match($lido.Texto, '(?is)<expert>(.*?)</expert>')
        if ($e.Success) {
            $c.Robo = '?'
            if ($e.Groups[1].Value -match '(?im)^\s*name=([^\r\n]+)') { $c.Robo = $Matches[1].Trim() }
        }
        $c
    }
}

function Find-Ouro($t) {
    # o nome do ouro nesta corretora, lido dos seus gráficos (o perfil em uso vem primeiro). '' = não achei
    $melhor = ''
    $nota = 1000
    $raiz = [IO.Path]::Combine($t.MQL5, 'Profiles', 'Charts')
    $pastas = @(Get-PastaPerfil $t)
    if (Test-Path -LiteralPath $raiz) { $pastas += @(Get-ChildItem -LiteralPath $raiz -Directory -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }) }
    foreach ($p in $pastas) {
        foreach ($c in @(Read-Graficos $p)) {
            if (-not $c.Simbolo) { continue }
            $n = Get-GoldScore $c.Simbolo
            if ($null -ne $n -and $n -lt $nota) { $melhor = $c.Simbolo; $nota = $n }
        }
        if ($melhor) { return $melhor }
    }
    return ''
}

# ------------------------------------------------------------------------------ cópia, compilação e limpeza

function Save-Backup($t) {
    # tudo o que pode mudar, antes de mudar: gráficos, perfis e modelos inteiros e as peças do Gold TFM que já existiam
    $destino = [IO.Path]::Combine($script:PastaRelatorio, 'copia-de-seguranca')
    [void][IO.Directory]::CreateDirectory($destino)
    $perfis = [IO.Path]::Combine($t.MQL5, 'Profiles')
    $modelos = 0
    $graficos = 0
    if (Test-Path -LiteralPath $perfis) {
        Copy-Tree $perfis ([IO.Path]::Combine($destino, 'Profiles'))
        $modelos = @(Get-ChildItem -LiteralPath $perfis -Recurse -Filter '*.tpl' -File).Count
        $graficos = @(Get-ChildItem -LiteralPath $perfis -Recurse -Filter '*.chr' -File).Count
        $feitos = @(Get-ChildItem -LiteralPath ([IO.Path]::Combine($destino, 'Profiles')) -Recurse -File -Force).Count
        if ($feitos -lt @(Get-ChildItem -LiteralPath $perfis -Recurse -File -Force).Count) { throw 'a cópia de segurança ficou incompleta (disco cheio?)' }
    }
    $pecas = 0
    foreach ($p in $script:Pecas) {
        foreach ($ext in @('.mq5', '.ex5')) {
            $f = [IO.Path]::Combine((Get-PastaPeca $t $p), $p.Nome + $ext)
            if (-not (Test-Path -LiteralPath $f)) { continue }
            $d = [IO.Path]::Combine($destino, 'MQL5', ($p.Pasta -join '-'))
            [void][IO.Directory]::CreateDirectory($d)
            Copy-Item -LiteralPath $f -Destination $d -Force
            $pecas++
        }
    }
    Write-File ([IO.Path]::Combine($destino, 'de-onde-veio.txt')) ($t.Dados + "`r`n" + $t.Pasta + "`r`n") 'utf8'
    Ok ('Cópia de segurança feita: ' + $modelos + ' modelos, ' + $graficos + ' gráficos e ' + $pecas + ' arquivos do Gold TFM que já estavam lá')
}

function Get-PastaPeca($t, $p) {
    $d = $t.MQL5
    foreach ($x in $p.Pasta) { $d = [IO.Path]::Combine($d, $x) }
    return $d
}

function Invoke-Compile([string]$editor, [string]$fonte, [string]$mql5) {
    # o compilado anterior fica onde está: se esta compilação falhar, o que já funcionava continua funcionando
    $ex5 = [IO.Path]::ChangeExtension($fonte, '.ex5')
    $log = [IO.Path]::ChangeExtension($fonte, '.log')
    $antes = [datetime]::MinValue
    if (Test-Path -LiteralPath $ex5) { $antes = (Get-Item -LiteralPath $ex5).LastWriteTimeUtc }
    if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log -Force -ErrorAction SilentlyContinue }
    $terminou = $false
    try { $terminou = Invoke-MetaEditor $editor $fonte $mql5 }
    catch { return @{ Ok = $false; Resumo = ('o MetaEditor não rodou (' + $_.Exception.Message + ')'); Log = '' } }
    $texto = ''
    if (Test-Path -LiteralPath $log) { try { $texto = (Read-File $log).Texto } catch { $texto = '' } }
    $existe = Test-Path -LiteralPath $ex5
    $novo = $existe -and ((Get-Item -LiteralPath $ex5).LastWriteTimeUtc -gt $antes)
    $ok = $novo -or ($existe -and $texto -match '\b0\s+errors?\b')
    $resumo = ''
    $m = [regex]::Match($texto, '(\d+)\s+errors?,\s*(\d+)\s+warnings?', 'IgnoreCase')
    if ($m.Success) { $resumo = $m.Groups[1].Value + ' erros, ' + $m.Groups[2].Value + ' avisos' }
    if (-not $ok) {
        $erros = @(($texto -split "`r?`n") | Where-Object { $_ -match '\berror\b' -and $_ -notmatch '\b0\s+errors?' } | Select-Object -Last 3)
        if ($erros.Count -gt 0) { $resumo = (@($erros | ForEach-Object { $_.Trim() })) -join ' | ' }
        elseif (-not $terminou) { $resumo = 'o MetaEditor não terminou em 3 minutos' }
        elseif (-not $resumo) { $resumo = 'o MetaEditor não gerou o arquivo compilado' }
    }
    return @{ Ok = $ok; Resumo = $resumo; Log = $texto }
}

function Install-Pecas($t) {
    # -> nomes das peças compiladas; $null = não dá para continuar
    $prontas = @()
    $ruins = @()
    foreach ($p in $script:Pecas) {
        $pasta = Get-PastaPeca $t $p
        $fonte = [IO.Path]::Combine($pasta, $p.Nome + '.mq5')
        $existia = Test-Path -LiteralPath $fonte
        [void][IO.Directory]::CreateDirectory($pasta)
        Copy-Item -LiteralPath ([IO.Path]::Combine($script:Aqui, $p.Nome + '.mq5')) -Destination $fonte -Force
        $r = Invoke-Compile $t.Editor $fonte $t.MQL5
        if ($r.Log -and ($r.Log -notmatch '\b0\s+warnings?' -or -not $r.Ok)) { [void]$script:Extra.Add('--- MetaEditor: ' + $p.Nome + "`r`n" + $r.Log) }
        if ($r.Ok) {
            $prontas += $p.Nome
            Ok ($p.Nome + ' compilado (' + $r.Resumo + '): ' + $p.Texto)
            $como = 'arquivo novo'
            if ($existia) { $como = 'atualizado (o anterior está na cópia de segurança)' }
            Registrar 'arquivos' ('MQL5\' + ($p.Pasta -join '\') + '\' + $p.Nome + ': ' + $como)
        } else {
            Bad ($p.Nome + ' NÃO compilou: ' + $r.Resumo)
            if ($p.Essencial) { $ruins += $p.Nome }
        }
    }
    if ($ruins.Count -gt 0) { return $null }
    return ,$prontas
}

function Remove-Blocos([string]$texto, [string]$bloco, [string]$nome) {
    # tira de um gráfico ou modelo salvo os blocos <$bloco> que têm uma linha "name=", "path=" ou "short=" igual a $nome (expressão
    # regular, sem diferença entre maiúsculas e minúsculas). O resto do texto não muda. -> texto; $script:conta soma o que saiu
    $linha = '(?im)^\s*(?:name|path|short)=(?:' + $nome + ')\s*$'
    return [regex]::Replace($texto, ('(?is)<' + $bloco + '>(?:(?!</?' + $bloco + '>).)*?</' + $bloco + '>[ \t]*(?:\r?\n)?'), [Text.RegularExpressions.MatchEvaluator]{
        param($m)
        if ([regex]::IsMatch($m.Value, $linha)) { $script:conta++; return '' }
        return $m.Value
    })
}

function Remove-MarcacoesAntigas([string]$pasta) {
    # o indicador OURO_Marcacoes e os desenhos dele (versões 1.x), só nos gráficos salvos; modelos não são tocados
    $tirados = 0
    foreach ($c in @(Read-Graficos $pasta)) {
        $script:conta = 0
        $novo = Remove-Blocos $c.Texto 'indicator' '.*ouro_marcac.*'
        $novo = Remove-Blocos $novo 'object' '.*(?:gtfm|gold tfm|marcac).*|ouro_.*'
        if ($script:conta -gt 0) {
            Write-File $c.Arquivo $novo $c.Formato
            $tirados += $script:conta
        }
    }
    if ($tirados -gt 0) {
        Ok ('Marcações antigas do Gold TFM retiradas dos gráficos: ' + $tirados)
        Registrar 'gráficos' ($tirados.ToString() + ' marcações antigas (OURO_Marcacoes) retiradas')
    }
}

# ------------------------------------------------------------------------------ o script dentro do MetaTrader 5

function New-IniText([string]$simbolo, [bool]$comRobo) {
    # configuração de inicialização. Sem conta e sem senha. O Algo Trading é preciso para o robô de stop e alvo trabalhar.
    $l = @('[Experts]', 'AllowLiveTrading=1', 'Enabled=1', '[StartUp]', ('Script=' + $script:ScriptMt5))
    if ($comRobo) { $l += ('Expert=' + $script:Robo) }
    if ($simbolo) { $l += ('Symbol=' + $simbolo); $l += ('Period=' + $script:PeriodoProvisorio) }
    return (($l -join "`r`n") + "`r`n")
}

function New-RequestText([string]$token, [string]$ouro, [string]$grafico, [bool]$comRobo, [bool]$programa, [double]$agora) {
    $l = @('#GoldTFM-pedido;2', ('token;' + $token), ('utc;' + [string][long]$agora), ('simbolo;' + $ouro), ('provisorio;' + $grafico),
           ('fechar;' + [string][int][bool]$grafico), ('robo;' + [string][int]$comRobo), ('programa;' + [string][int]$programa))
    return (($l -join "`r`n") + "`r`n")
}

function Read-Result([string]$arquivo, [string]$token) {
    # o que o script gravou em MQL5\Files\GoldTFM\configuracao.txt; $null se ainda não há (ou é de outra vez)
    if (-not (Test-Path -LiteralPath $arquivo)) { return $null }
    try { $texto = (Read-File $arquivo).Texto } catch { return $null }
    $linhas = @(($texto -split "`r?`n") | Where-Object { $_.Trim() -ne '' })
    if ($linhas.Count -lt 3 -or -not $linhas[0].StartsWith('#GoldTFM-resultado;2') -or $linhas[$linhas.Count - 1].Trim() -ne '#END') { return $null }
    $r = @{ conf = @{}; graf = @{}; reg = @() }
    for ($i = 1; $i -lt $linhas.Count - 1; $i++) {
        $p = $linhas[$i].Split([char[]]@(';'), 2)
        if ($p.Count -lt 2) { continue }
        $v = $p[1].Split([char[]]@(';'), 3)
        if ($p[0] -eq 'conf' -and $v.Count -eq 3) { $r.conf[$v[0]] = @{ Certo = ($v[1] -eq '1'); Difere = $v[2] } }
        elseif ($p[0] -eq 'graf' -and $v.Count -ge 2) { $r.graf[$v[0]] = $v[1] }
        elseif ($p[0] -eq 'reg') { $w = $p[1].Split([char[]]@(';'), 2); $r.reg += ,@($w[0], $w[1]) }
        else { $r[$p[0]] = $p[1] }
    }
    if ($r['token'] -ne $token) { return $null }
    return $r
}

function Invoke-Script($t, [string]$ouro, [bool]$comRobo, [bool]$programa, [bool]$semSimbolo) {
    # abre o MetaTrader 5 mandando rodar o OURO_Configurar e espera ele contar o que fez. -> resultado ou $null
    $arquivos = [IO.Path]::Combine($t.MQL5, 'Files', 'GoldTFM')
    $pedido = [IO.Path]::Combine($arquivos, 'pedido.txt')
    $resultado = [IO.Path]::Combine($arquivos, 'configuracao.txt')
    $grafico = ''
    if (-not $semSimbolo) { $grafico = $ouro; if (-not $grafico) { $grafico = $script:OuroPadrao } }
    $iniDir = Get-PlainDir $arquivos
    $ini = [IO.Path]::Combine($iniDir, 'goldtfm_graficos.ini')
    $token = ([string][long](Get-Now)) + '-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
    $script:wsDito = 0
    $script:wsInicio = Get-Now
    try {
        if (Test-Path -LiteralPath $resultado) { Remove-Item -LiteralPath $resultado -Force -ErrorAction SilentlyContinue }
        Write-Ascii $pedido (New-RequestText $token $ouro $grafico $comRobo $programa (Get-Now))
        Write-Ascii $ini (New-IniText $grafico $comRobo)
        $argumentos = @()
        if ($t.Portatil) { $argumentos += '/portable' }
        $argumentos += ('/config:' + (Quote-Arg $ini))
        Start-Terminal $t.Exe $argumentos
        # o script apaga o pedido quando começa: se ele continua lá, o script nem começou
        $comecou = Wait-Until { (-not (Test-Path -LiteralPath $pedido)) -or [bool](Read-Result $resultado $token) } $script:EsperaInicio
        if (-not $comecou) { return $null }
        [void](Wait-Until {
            $passou = [int]((Get-Now) - $script:wsInicio)
            if ($passou -ge $script:wsDito + 20) {
                $script:wsDito = $passou - ($passou % 20)
                Say ('  ... montando os gráficos (' + $script:wsDito + ' s)')
            }
            return [bool](Read-Result $resultado $token)
        } $script:EsperaResultado)
        return (Read-Result $resultado $token)
    } finally {
        Remove-Item -LiteralPath $ini -Force -ErrorAction SilentlyContinue
        Remove-Item -LiteralPath $pedido -Force -ErrorAction SilentlyContinue
    }
}

function Show-Result($r) {
    # traduz o que o script gravou. -> os cinco gráficos ficaram prontos?
    $feitos = @(([string]$r['graficos']) -split ',' | Where-Object { $_ })
    $falhas = @(([string]$r['falhas']) -split ',' | Where-Object { $_ })
    foreach ($x in $r.reg) { Registrar $x[0] $x[1] }
    if ($feitos.Count -eq 0) {
        $motivo = [string]$r['nota']
        if (-not $motivo) { $motivo = 'não abriu ' + ($falhas -join ', ') }
        Bad ('O script rodou, mas não montou os gráficos: ' + $motivo + '.')
        return $false
    }
    $novos = [string]$r['novos']
    $txt = 'Gráficos do ouro (' + $r['simbolo'] + ') no padrão: ' + ($feitos -join ', ') + '. '
    if ($novos) { $txt += 'Abertos agora: ' + $novos.Replace(',', ', ') + '; os outros já existiam e só mudaram de aparência.' } else { $txt += 'Todos já existiam e só mudaram de aparência.' }
    if ($novos -and @($novos -split ',').Count -eq $feitos.Count) { $txt = 'Gráficos do ouro (' + $r['simbolo'] + ') abertos no padrão: ' + ($feitos -join ', ') + '.' }
    Ok $txt
    $certo = $true
    foreach ($p in $feitos) {
        $c = $r.conf[$p]
        if (-not $c -or -not $c.Certo) {
            $certo = $false
            $difere = 'não deu para conferir'
            if ($c) { $difere = $c.Difere }
            Warn ($p + ' ficou diferente do padrão: ' + $difere)
        }
    }
    if ($certo) { Ok 'Lido de volta nos gráficos: fundo branco, candle de alta azul, de baixa preto, pavio e borda da mesma cor, sem grade e sem volume' }
    if ($r['modelo'] -eq $script:Modelo) { Ok ('Modelo salvo: ' + $script:Modelo) } else { Bad ('O modelo ' + $script:Modelo + ' não foi salvo') }
    if ($r['modelo_padrao'] -eq '1') {
        $txt = 'Gráficos novos também abrem com essas cores'
        if ($r['copia_padrao'] -eq 'nova') { $txt += ' (o modelo padrão anterior ficou guardado como default-original)' }
        Ok $txt
    } else {
        Warn ('O modelo padrão dos gráficos novos não foi trocado. Num gráfico novo do ouro, use o botão direito > Modelos > ' + $script:Modelo + '.')
    }
    if ($r['outros_graficos'] -eq '1') { Ok 'No outro gráfico aberto, só as cores mudaram' }
    elseif ([string]$r['outros_graficos'] -match '^[1-9]') { Ok ('Nos outros ' + $r['outros_graficos'] + ' gráficos abertos, só as cores mudaram') }
    if ($falhas.Count -gt 0) { Bad ('Não consegui abrir: ' + ($falhas -join ', ')) }
    return ($certo -and $falhas.Count -eq 0 -and $r['modelo'] -eq $script:Modelo)
}

# ------------------------------------------------------------------------------ o robô de stop e alvo num gráfico que fica salvo

function Set-RoboNoGrafico($t, $r) {
    # O próprio MetaTrader 5 gravou um modelo com o robô ligado. O trecho do robô é copiado, igual, para o gráfico M5 do ouro
    # no perfil (com o programa fechado). -> @{ Periodo; Arquivo; Copia } ou $null
    $tpl = [IO.Path]::Combine($t.MQL5, 'Profiles', 'Templates', $script:ModeloRobo + '.tpl')
    if (-not (Test-Path -LiteralPath $tpl)) { return $null }
    try { $texto = (Read-File $tpl).Texto } finally { Remove-Item -LiteralPath $tpl -Force -ErrorAction SilentlyContinue }
    $m = [regex]::Match($texto, '(?is)<expert>.*?</expert>[ \t]*\r?\n?')
    if (-not $m.Success -or $m.Value -notmatch [regex]::Escape($script:Robo)) { return $null }
    $bloco = $m.Value.TrimEnd() + "`r`n"
    $graficos = @(Read-Graficos (Get-PastaPerfil $t))
    foreach ($p in @('M5', 'M15', 'H1', 'M1', 'H4')) {
        $alvo = $null
        foreach ($c in $graficos) { if ($c.Id -and $c.Id -eq [string]$r.graf[$p]) { $alvo = $c } }
        if (-not $alvo) { foreach ($c in $graficos) { if (-not $alvo -and $c.Simbolo -eq $r['simbolo'] -and $c.Periodo -eq $p) { $alvo = $c } } }
        if (-not $alvo -or $alvo.Robo) { continue }                 # o gráfico já tem outro robô: ele fica, tento o próximo
        $onde = $alvo.Texto.IndexOf('<window>')
        if ($onde -lt 0) { continue }
        $copia = [IO.Path]::Combine($script:PastaRelatorio, 'antes-do-robo-' + $alvo.Nome)
        Copy-Item -LiteralPath $alvo.Arquivo -Destination $copia -Force
        Write-File $alvo.Arquivo ($alvo.Texto.Substring(0, $onde) + $bloco + $alvo.Texto.Substring($onde)) $alvo.Formato
        return @{ Periodo = $p; Arquivo = $alvo.Arquivo; Copia = $copia }
    }
    return $null
}

function Read-Robo($t, [double]$desde) {
    # sinal de vida que o robô grava a cada 5 segundos; $null se não há um posterior a $desde
    $f = [IO.Path]::Combine($t.MQL5, 'Files', 'GoldTFM', 'robo_stopalvo.txt')
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    try { $linhas = @(((Read-File $f).Texto -split "`r?`n") | Where-Object { $_ }) } catch { return $null }
    if ($linhas.Count -lt 3 -or $linhas[0] -ne '#GoldTFM-robo;1' -or $linhas[$linhas.Count - 1] -ne '#END') { return $null }
    $r = @{}
    foreach ($l in $linhas) { $p = $l.Split([char[]]@(';'), 2); if ($p.Count -eq 2) { $r[$p[0]] = $p[1] } }
    $utc = 0
    if (-not [long]::TryParse([string]$r['utc'], [ref]$utc) -or $utc -lt $desde -or $r['ligado'] -ne '1') { return $null }
    return $r
}

function Read-Retorno($t, [string]$periodo, [double]$desde) {
    # o que o indicador de cada gráfico responde a cada 5 segundos; $null se não há resposta posterior a $desde
    $f = [IO.Path]::Combine($t.MQL5, 'Files', 'GoldTFM', 'retorno_' + $script:ArquivoTf[$periodo] + '.txt')
    if (-not (Test-Path -LiteralPath $f)) { return $null }
    try { $p = (Read-File $f).Texto.Trim().Split(';') } catch { return $null }
    $utc = 0
    if ($p.Count -lt 25 -or $p[0] -ne 'R' -or -not [long]::TryParse($p[2], [ref]$utc) -or $utc -lt $desde) { return $null }
    return @{ Marcacoes = $p[5]; Teste = $p[10]; Erro = $p[11]; Padrao = ($p[23] -eq '1'); Simbolo = $p[24] }
}

function Test-Reabertura($t, [bool]$esperarRobo, [string]$simbolo) {
    # abre do jeito normal e espera os cinco gráficos e o robô darem sinal: prova de que tudo voltou depois de reiniciar
    $script:trDesde = (Get-Now) - 1
    $argumentos = @()
    if ($t.Portatil) { $argumentos += '/portable' }
    Start-Terminal $t.Exe $argumentos
    $script:trGraf = @{}
    $script:trRobo = $null
    [void](Wait-Until {
        foreach ($p in $script:Periodos) { if (-not $script:trGraf[$p]) { $x = Read-Retorno $t $p $script:trDesde; if ($x -and $x.Simbolo -eq $simbolo) { $script:trGraf[$p] = $x } } }
        if (-not $script:trRobo) { $script:trRobo = Read-Robo $t $script:trDesde }
        return ($script:trGraf.Count -eq $script:Periodos.Count -and ($script:trRobo -or -not $esperarRobo))
    } $script:EsperaGraficos 2)
    return @{ Graficos = $script:trGraf; Robo = $script:trRobo; Desde = $script:trDesde }
}

function Confirm-Robo($t, [double]$desde) {
    # o robô respondeu: está liberado para trabalhar? Espera você entrar na conta ou ligar o botão, se for o caso
    $script:crDesde = $desde
    $r = Read-Robo $t $desde
    if ($r -and $r['impede'] -eq 'conectando') {
        Say '  O robô está no gráfico, esperando o MetaTrader 5 entrar na conta...'
        [void](Wait-Until { $x = Read-Robo $t $script:crDesde; return ($x -and $x['impede'] -ne 'conectando') } 60 2)
        $r = Read-Robo $t $desde
    }
    if ($r -and $r['impede'] -eq 'algo') {
        Say ''
        Say '  >>> No MetaTrader 5, clique no botão Algo Trading (barra de cima). Ele precisa ficar VERDE. Espero até 2 minutos...'
        [void](Wait-Until { $x = Read-Robo $t $script:crDesde; return ($x -and $x['impede'] -ne 'algo') } $script:EsperaBotao 2)
        $r = Read-Robo $t $desde
    }
    $onde = ''
    $min = 0
    if ($r -and [int]::TryParse([string]$r['segundos'], [ref]$min) -and $min -ge 60) { $onde = ' M' + [string]($min / 60); if ($min -ge 3600) { $onde = ' H' + [string]($min / 3600) } }
    if (-not $r) { return $false }
    switch ([string]$r['impede']) {
        '' {
            Ok ('Robô de stop e alvo LIGADO no gráfico ' + $r['simbolo'] + $onde + ', depois de reabrir o programa: stop de US$ ' + ([double]$r['stop']).ToString() + ' e alvo de US$ ' + ([double]$r['alvo']).ToString() + ' nas ordens que você abrir no ouro')
            return $true
        }
        'conectando' { Warn 'O robô de stop e alvo está no gráfico, mas o MetaTrader 5 não entrou na conta'; Pendente 'Entre na sua conta no MetaTrader 5: Arquivo > Login da Conta de Negociação.' }
        'algo' { Warn 'O robô de stop e alvo está no gráfico, mas parado: o botão Algo Trading está desligado'; Pendente 'Clique no botão Algo Trading (barra de cima do MetaTrader 5) até ele ficar verde. Sem isso, as ordens novas ficam sem stop automático.' }
        'robo' { Warn 'O robô de stop e alvo está no gráfico, mas sem permissão para alterar o stop e o alvo'; Pendente 'No gráfico do ouro com o robô, tecle F7, aba Comum, marque "Permitir Algo Trading" e dê OK.' }
        default { Warn 'O robô está no gráfico, mas a corretora não aceita robôs nesta conta: ele não vai colocar stop nem alvo'; Pendente 'Pergunte à ActivTrades se esta conta aceita robôs (Expert Advisors). Até lá, ponha o stop e o alvo à mão.' }
    }
    return $false
}

$script:RoboAMao = 'Ponha o robô de stop e alvo à mão: no MetaTrader 5, Ctrl+N abre o Navegador; arraste OURO_StopAlvo (em Expert Advisors) para o gráfico M5 do ouro e dê OK. Sem ele, as ordens novas ficam sem stop automático.'
$script:ScriptAMao = 'Monte os gráficos à mão: no MetaTrader 5, Ctrl+N abre o Navegador; em Scripts > GoldTFM, dê dois cliques em OURO_Configurar.'

# ------------------------------------------------------------------------------ painel Gold TFM (14 verificações)

function Find-Programa {
    # pasta do Gold TFM instalado neste computador (para abrir o painel, se ele estiver fechado)
    foreach ($d in @((Split-Path -Parent $script:Aqui), [IO.Path]::Combine([string]$env:USERPROFILE, 'GoldTFM'))) {
        if ($d -and (Test-Path -LiteralPath ([IO.Path]::Combine($d, '.venv'))) -and (Test-Path -LiteralPath ([IO.Path]::Combine($d, 'run.bat')))) { return $d }
    }
    return $null
}

function Test-Sistema([bool]$perguntar) {
    # as 14 verificações do painel, medidas agora, com o MetaTrader 5 deste computador
    $programa = Find-Programa
    $s = Get-Painel '/api/saude'
    if (-not $s -and $programa -and $perguntar) {
        Say '  Abrindo o painel Gold TFM para medir o conjunto (na primeira vez pode levar um minuto)...'
        try { Start-Painel $programa } catch { }
        [void](Wait-Until { $script:tsPainel = Get-Painel '/api/saude'; return [bool]$script:tsPainel } 120 3)
        $s = $script:tsPainel
    }
    if ($s -is [int]) {
        Warn 'O painel Gold TFM aberto é de uma versão antiga: não dá para medir o conjunto'
        Pendente 'Atualize o Gold TFM com o INSTALAR.bat do pacote novo. Se já atualizou, feche a janela do Gold TFM e abra de novo.'
        return
    }
    if (-not $s) {
        if ($programa) { Warn 'O painel Gold TFM não respondeu: sem ele, os gráficos ficam sem as marcações novas'; Pendente 'Abra o Gold TFM (atalho na Área de Trabalho) e deixe a janela dele aberta ou minimizada: é ele que manda as marcações para os gráficos.' }
        else { Warn 'O Gold TFM não está instalado neste computador: os gráficos ficam limpos, sem as marcações da IA'; Pendente 'Para ter as marcações da IA nos gráficos, instale o Gold TFM (INSTALAR.bat, no pacote do programa).' }
        return
    }
    # a leitura completa dos cinco gráficos leva um ou dois minutos: mede de novo até não sobrar nada esperando
    [void](Wait-Until {
        $x = Get-Painel '/api/saude?agora=1'
        if ($x -and $x -isnot [int]) { $script:Saude = $x }
        return ($script:Saude -and @($script:Saude.itens | Where-Object { $_.estado -ne 'ok' }).Count -eq 0)
    } 90 10)
    if (-not $script:Saude) { Warn 'O painel abriu, mas não respondeu às verificações'; return }
    $n = @{ ok = 0; aviso = 0; falha = 0; neutro = 0 }
    foreach ($i in $script:Saude.itens) { $n[[string]$i.estado]++ }
    $txt = 'Verificações do sistema: ' + $n.ok + ' de ' + @($script:Saude.itens).Count + ' certas'
    if ($n.neutro) { $txt += ', ' + $n.neutro + ' sem como medir agora' }
    if ($n.aviso) { $txt += ', ' + $n.aviso + ' com aviso' }
    if ($n.falha) { Bad ($txt + ', ' + $n.falha + ' com falha (veja o relatório)') } elseif ($n.aviso) { Warn $txt } else { Ok $txt }
}

# ------------------------------------------------------------------------------ relatório

function Html([string]$t) { return [Net.WebUtility]::HtmlEncode($t) }

function Copy-Marca {
    # o logotipo oficial vai junto do relatório. -> copiou?
    foreach ($f in @([IO.Path]::Combine($script:Aqui, 'marca.png'), [IO.Path]::Combine((Split-Path -Parent $script:Aqui), 'static', 'marca', 'janela_200.png'))) {
        if (-not (Test-Path -LiteralPath $f)) { continue }
        try { Copy-Item -LiteralPath $f -Destination ([IO.Path]::Combine($script:PastaRelatorio, 'marca.png')) -Force; return $true } catch { return $false }
    }
    return $false
}

function Save-Report([string]$resumo, [string]$estado) {
    $nome = @{ ok = 'certo'; aviso = 'atenção'; falha = 'falhou'; neutro = 'sem medida' }
    $icone = @{ ok = '&#10003;'; aviso = '!'; falha = '&#10007;'; neutro = '&#8211;' }
    $h = New-Object System.Text.StringBuilder
    [void]$h.Append('<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Gold TFM no MetaTrader 5</title><style>')
    [void]$h.Append('body{margin:0;background:#f4f5f7;color:#1f2733;font:16px/1.5 "Segoe UI",system-ui,sans-serif}main{max-width:900px;margin:0 auto;padding:28px 20px 60px}')
    [void]$h.Append('h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:32px 0 8px}p{margin:6px 0}.quando{color:#5a626d}section{background:#fff;border:1px solid #dfe3e8;border-radius:8px;padding:6px 18px}')
    [void]$h.Append('.resumo{padding:14px 18px;font-size:18px;border-left:5px solid #7b838f}.resumo.ok{border-left-color:#347e2f}.resumo.aviso{border-left-color:#b36b00}.resumo.falha{border-left-color:#b3261e}')
    [void]$h.Append('ul,ol{padding-left:22px;margin:10px 0}li{margin:6px 0}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:7px 10px 7px 0;border-bottom:1px solid #eceff2;vertical-align:top}tr:last-child td{border-bottom:0}')
    [void]$h.Append('.e{white-space:nowrap;font-weight:600;width:112px}.e.ok{color:#2f6429}.e.aviso{color:#8a4b00}.e.falha{color:#b3261e}.e.neutro{color:#5a626d}figure{margin:0 0 18px}img{max-width:100%;border:1px solid #dfe3e8;border-radius:6px;display:block}figcaption{color:#5a626d;margin-top:4px}')
    [void]$h.Append('header{background:#0a1423;border-bottom:2px solid #e0b552;-webkit-print-color-adjust:exact;print-color-adjust:exact}header div{max-width:900px;margin:0 auto;padding:10px 20px;display:flex;align-items:center;justify-content:space-between;color:#97a6b9;font-size:14px}')
    [void]$h.Append('header img{border:0;border-radius:0;height:84px;width:auto}header b{color:#eff3f8;font-size:22px;letter-spacing:.04em}header span{color:#e0b552;font-weight:600;letter-spacing:.08em}')
    [void]$h.Append('.mudou{max-height:360px;overflow:auto}code{background:#eef0f3;padding:1px 5px;border-radius:4px;word-break:break-all}</style></head><body>')
    $marca = '<b>GOLD TFM</b>'
    if (Copy-Marca) { $marca = '<img src="marca.png" alt="Gold TFM">' }
    [void]$h.Append('<header><div>' + $marca + '<span>CANCIAN</span></div></header><main>')
    [void]$h.Append('<h1>Gold TFM no MetaTrader 5</h1><p class="quando">' + (Html ($script:Titulo + ' de ' + (Get-Date -Format 'dd/MM/yyyy') + ' às ' + (Get-Date -Format 'HH:mm') + ' - versão ' + $script:Versao)) + '</p>')
    [void]$h.Append('<section class="resumo ' + $estado + '">' + (Html $resumo) + '</section>')
    if ($script:Falta.Count -gt 0) {
        [void]$h.Append('<h2>Falta você fazer</h2><section><ol>')
        foreach ($x in $script:Falta) { [void]$h.Append('<li>' + (Html $x) + '</li>') }
        [void]$h.Append('</ol></section>')
    }
    [void]$h.Append('<h2>O que foi feito e conferido</h2><section><table>')
    foreach ($i in $script:Itens) { [void]$h.Append('<tr><td class="e ' + $i.Estado + '">' + $icone[$i.Estado] + ' ' + $nome[$i.Estado] + '</td><td>' + (Html $i.Texto) + '</td></tr>') }
    [void]$h.Append('</table></section>')
    if ($script:Saude) {
        [void]$h.Append('<h2>As 14 verificações do sistema</h2><section><table>')
        foreach ($i in $script:Saude.itens) {
            $e = [string]$i.estado
            [void]$h.Append('<tr><td class="e ' + $e + '">' + $icone[$e] + ' ' + $nome[$e] + '</td><td><b>' + (Html ([string]$i.n + '. ' + $i.titulo)) + '</b><br>' + (Html ([string]$i.texto)) + '</td></tr>')
        }
        [void]$h.Append('</table></section>')
    }
    $fotos = @()
    $pasta = [IO.Path]::Combine($script:PastaRelatorio, 'telas')
    if (Test-Path -LiteralPath $pasta) { foreach ($p in @('M5', 'M15', 'H1', 'H4', 'M1')) { $fotos += @(Get-ChildItem -LiteralPath $pasta -Filter ('*_' + $p + '.png') -File) } }
    if ($fotos.Count -gt 0) {
        [void]$h.Append('<h2>Fotos dos gráficos, tiradas pelo próprio MetaTrader 5</h2>')
        foreach ($f in $fotos) {
            $legenda = [IO.Path]::GetFileNameWithoutExtension($f.Name).Replace('_', ' ')
            [void]$h.Append('<figure><img src="telas/' + (Html ([Uri]::EscapeDataString($f.Name))) + '" alt="' + (Html $legenda) + '"><figcaption>' + (Html $legenda) + '</figcaption></figure>')
        }
    }
    if ($script:Mudou.Count -gt 0) {
        [void]$h.Append('<h2>Registro do que mudou</h2><section class="mudou"><table>')
        foreach ($x in $script:Mudou) { [void]$h.Append('<tr><td class="e neutro">' + (Html $x.Onde) + '</td><td>' + (Html $x.Texto) + '</td></tr>') }
        [void]$h.Append('</table></section>')
    }
    [void]$h.Append('<h2>Cópia de segurança</h2><section><p>Tudo o que existia antes está em <code>' + (Html ([IO.Path]::Combine($script:PastaRelatorio, 'copia-de-seguranca'))) + '</code>.</p>')
    [void]$h.Append('<p>Para voltar os gráficos e modelos ao que eram, dê dois cliques em <b>DESFAZER_NO_MT5.bat</b>, ao lado do instalador.</p></section>')
    [void]$h.Append('</main></body></html>')
    $html = [IO.Path]::Combine($script:PastaRelatorio, 'relatorio.html')
    [IO.File]::WriteAllText($html, $h.ToString(), (New-Object Text.UTF8Encoding($true)))
    Save-Log
    return $html
}

function Save-Log {
    if (-not $script:PastaRelatorio) { return }
    $l = @($script:Linhas) + @('', '=== O que mudou ===') + @($script:Mudou | ForEach-Object { $_.Onde + ': ' + $_.Texto }) + @('', '=== Detalhes ===') + @($script:Extra)
    try { [IO.File]::WriteAllText([IO.Path]::Combine($script:PastaRelatorio, 'registro.txt'), ($l -join "`r`n") + "`r`n", (New-Object Text.UTF8Encoding($true))) } catch { }
}

function New-PastaRelatorio {
    $raiz = Get-PastaDocumentos
    $nome = Get-Date -Format 'yyyy-MM-dd HH-mm-ss'
    $script:PastaRelatorio = [IO.Path]::Combine($raiz, $nome)
    for ($k = 2; Test-Path -LiteralPath $script:PastaRelatorio; $k++) { $script:PastaRelatorio = [IO.Path]::Combine($raiz, $nome + ' (' + $k + ')') }
    [void][IO.Directory]::CreateDirectory($script:PastaRelatorio)
}

function Save-Entrega($t, $r) {
    # a configuração nova e as fotos, junto do relatório
    $tpl = [IO.Path]::Combine($t.MQL5, 'Profiles', 'Templates', $script:Modelo + '.tpl')
    if (Test-Path -LiteralPath $tpl) { Copy-Item -LiteralPath $tpl -Destination $script:PastaRelatorio -Force }
    $telas = [IO.Path]::Combine($t.MQL5, 'Files', 'GoldTFM', 'telas')
    foreach ($f in @(([string]$r['fotos']) -split ',' | Where-Object { $_ })) {
        $de = [IO.Path]::Combine($telas, $f)
        if (-not (Test-Path -LiteralPath $de)) { continue }
        $para = [IO.Path]::Combine($script:PastaRelatorio, 'telas')
        [void][IO.Directory]::CreateDirectory($para)
        Copy-Item -LiteralPath $de -Destination $para -Force
    }
}

# ------------------------------------------------------------------------------ passos

function Find-Mt5 {
    $todas = @(Find-Instalacoes)
    if ($todas.Count -eq 0) {
        Bad 'Não encontrei o MetaTrader 5 neste computador.'
        Say '  Instale o MetaTrader 5 da ActivTrades (activtrades.com/pt/metatrader-5), abra-o uma vez, entre na sua conta'
        Say '  (a de demonstração serve) e rode este instalador de novo.'
        return $null
    }
    $t = Select-Instalacao $todas
    if (-not $t) { Bad 'Sem saber qual é o MetaTrader 5 do ouro, não mexi em nada. Rode de novo e digite o número dele.'; return $null }
    Ok ('MetaTrader 5: ' + $t.Pasta)
    return $t
}

function Install-Tudo {
    Say 'GOLD TFM NO METATRADER 5'
    Say 'Deixa os gráficos do ouro limpos e padronizados e liga o robô de stop e alvo de US$ 15 nas ordens que você abrir.'
    Say 'Não envia ordens, não fecha posições e não pede a senha da sua conta.'

    Etapa '[1/7] Procurando o MetaTrader 5'
    $faltam = @($script:Pecas | Where-Object { -not (Test-Path -LiteralPath ([IO.Path]::Combine($script:Aqui, $_.Nome + '.mq5'))) } | ForEach-Object { $_.Nome + '.mq5' })
    if ($faltam.Count -gt 0) {
        Bad ('Faltam arquivos ao lado do instalador: ' + ($faltam -join ', '))
        Say '  Extraia o .zip inteiro (botão direito > Extrair tudo) e rode o INSTALAR_NO_MT5.bat de dentro da pasta extraída.'
        return 1
    }
    $t = Find-Mt5
    if (-not $t) { return 1 }
    if (-not $t.Editor) {
        Bad 'Não encontrei o MetaEditor na pasta do MetaTrader 5, e sem ele não dá para compilar.'
        Say '  Reinstale o MetaTrader 5 pelo site da ActivTrades (as suas contas e gráficos ficam) e rode este instalador de novo.'
        return 1
    }
    $eraAberto = @(Get-DesteTerminal $t.Exe).Count -gt 0
    Say ''
    Say '  Vou fechar e abrir o MetaTrader 5 duas vezes (leva uns 3 minutos). As suas posições não são tocadas: elas ficam na'
    Say '  corretora. Antes de mudar qualquer coisa, guardo uma cópia dos gráficos e modelos. Os seus desenhos, modelos e robôs'
    Say '  ficam. Enquanto o programa estiver fechado, os robôs que você usa nele ficam parados.'
    $resp = (Ask '  Posso começar? Digite S e tecle Enter (N deixa para depois)').Trim().ToLowerInvariant()
    if (@('s', 'sim', 'y', 'yes') -notcontains $resp) { Say ''; Say 'Tudo bem: não mexi em nada.'; return 1 }

    Etapa '[2/7] Fechando o MetaTrader 5 e guardando uma cópia'
    if (-not (Close-Mt5 $t.Exe)) {
        Bad 'O MetaTrader 5 continua aberto, então não mudei nada. Feche-o e rode o instalador de novo.'
        return 1
    }
    New-PastaRelatorio
    $reabrir = { if ($eraAberto) { $a = @(); if ($t.Portatil) { $a += '/portable' }; Start-Terminal $t.Exe $a } }
    try { Save-Backup $t } catch {
        Bad ('Não consegui fazer a cópia de segurança (' + $_.Exception.Message + '), então não mudei nada.')
        & $reabrir
        return 1
    }

    Etapa '[3/7] Copiando e compilando'
    $prontas = Install-Pecas $t
    if ($null -eq $prontas) {
        Say '  Parei aqui para não mexer nos seus gráficos com arquivos que não compilaram.'
        Say '  Mande o arquivo registro.txt (abaixo) para o Claude: ele traz a mensagem exata do MetaEditor.'
        & $reabrir
        return 1
    }

    Etapa '[4/7] Montando os gráficos do ouro'
    $perfil = Get-PastaPerfil $t
    if ($perfil) { Remove-MarcacoesAntigas $perfil }
    $ouro = $Simbolo
    if (-not $ouro) { $ouro = Find-Ouro $t }
    $querRobo = (-not $SemRobo) -and ($prontas -contains $script:Robo)
    $jaTem = @(Read-Graficos $perfil | Where-Object { $_.Robo -eq $script:Robo -and $null -ne (Get-GoldScore $_.Simbolo) }).Count -gt 0
    $programa = [bool](Get-Painel '/api/saude')
    $r = Invoke-Script $t $ouro ($querRobo -and -not $jaTem) $programa $false
    if (-not $r) {
        Say '  O MetaTrader 5 abriu, mas o script não respondeu. Tento mais uma vez, de outro jeito...'
        if (Close-Mt5 $t.Exe) { $r = Invoke-Script $t $ouro $false $programa (-not $ouro) }
    }
    $bom = $false
    if ($r) {
        [void]$script:Extra.Add('MetaTrader 5 build ' + $r['build'])
        $bom = Show-Result $r
        if (-not $bom) { Pendente $script:ScriptAMao }
    } else {
        Bad 'O script não respondeu dentro do MetaTrader 5: os gráficos ficaram como estavam.'
        Pendente $script:ScriptAMao
        if ($querRobo -and -not $jaTem) { Pendente $script:RoboAMao }
        return (Complete-Relatorio $false)
    }

    Etapa '[5/7] Salvando os gráficos e o robô de stop e alvo'
    Wait-Seconds 3
    $posto = $null
    if (-not (Close-Mt5 $t.Exe)) {
        Warn 'O MetaTrader 5 ficou aberto. Os gráficos novos só ficam salvos quando ele fecha.'
        Pendente 'Feche o MetaTrader 5 e abra de novo: é nesse momento que ele guarda os gráficos.'
        if ($querRobo -and -not $jaTem -and -not $r['robo_em']) { Pendente $script:RoboAMao }
        Save-Entrega $t $r
        return (Complete-Relatorio $false)
    }
    $temRobo = $jaTem -or [bool]$r['robo_em']
    if ($querRobo -and -not $temRobo -and $r['robo_modelo'] -eq $script:ModeloRobo) {
        try { $posto = Set-RoboNoGrafico $t $r } catch { [void]$script:Extra.Add('robô no gráfico: ' + $_.Exception.Message) }
    }
    Remove-Item -LiteralPath ([IO.Path]::Combine($t.MQL5, 'Profiles', 'Templates', $script:ModeloRobo + '.tpl')) -Force -ErrorAction SilentlyContinue
    if ($posto) {
        Ok ('Robô de stop e alvo colocado no gráfico ' + $r['simbolo'] + ' ' + $posto.Periodo + ', que fica salvo')
        Registrar $posto.Periodo ('robô ' + $script:Robo + ' colocado neste gráfico (stop e alvo de US$ 15 nas ordens abertas por você)')
        Registrar 'MetaTrader 5' 'Algo Trading ligado na abertura (o robô de stop e alvo precisa dele)'
    } elseif ($querRobo -and $temRobo) { Ok 'O robô de stop e alvo já estava num gráfico do ouro: continua onde estava, na versão nova' }
    Save-Entrega $t $r
    Ok ('Modelo ' + $script:Modelo + ', fotos e registro guardados na pasta do relatório')

    Etapa '[6/7] Reabrindo o MetaTrader 5 e conferindo se tudo ficou'
    Say '  (é o teste de reinício: cada gráfico e o robô precisam responder de novo; leva até 2 minutos)'
    $v = Test-Reabertura $t ([bool]($posto -or $temRobo)) $r['simbolo']
    if ($posto -and -not $v.Graficos[$posto.Periodo] -and $v.Graficos.Count -gt 0) {
        # o gráfico que recebeu o robô foi o único a não voltar: desfaz só isso
        Warn ('O gráfico ' + $posto.Periodo + ' não voltou com o robô: ponho de volta como estava')
        if (Close-Mt5 $t.Exe) {
            Copy-Item -LiteralPath $posto.Copia -Destination $posto.Arquivo -Force
            $posto = $null
            $v = Test-Reabertura $t $temRobo $r['simbolo']
        }
    }
    $voltaram = @($script:Periodos | Where-Object { $v.Graficos[$_] })
    $fora = @($script:Periodos | Where-Object { -not $v.Graficos[$_] })
    $diferentes = @($voltaram | Where-Object { -not $v.Graficos[$_].Padrao })
    $script:Conferidos = $v.Graficos
    if ($fora.Count -eq 0) { Ok 'Depois de reabrir: os cinco gráficos (M1, M5, M15, H1 e H4) voltaram e o indicador responde em todos' }
    elseif ($voltaram.Count -gt 0) { Warn ('Depois de reabrir, responderam ' + ($voltaram -join ', ') + '; não responderam ' + ($fora -join ', ')); Pendente $script:ScriptAMao }
    else { Bad 'Depois de reabrir, nenhum gráfico respondeu'; Pendente $script:ScriptAMao }
    if ($voltaram.Count -gt 0 -and $diferentes.Count -eq 0) { Ok 'As cores continuam no padrão depois de reabrir' }
    elseif ($diferentes.Count -gt 0) { Warn ('Cores fora do padrão depois de reabrir: ' + ($diferentes -join ', ')); Pendente $script:ScriptAMao }
    $comErro = @($voltaram | Where-Object { $v.Graficos[$_].Erro -ne '0' })
    if ($comErro.Count -gt 0) { Warn ('O indicador acusou erro em ' + ($comErro -join ', ')) }
    $roboCerto = $true
    if ($querRobo) {
        $roboCerto = $false
        if ($posto -or $temRobo) { $roboCerto = [bool](Confirm-Robo $t $v.Desde) }
        if (-not $roboCerto -and -not (Read-Robo $t $v.Desde)) { Warn 'O robô de stop e alvo não deu sinal: as ordens novas ficam SEM stop automático'; Pendente $script:RoboAMao }
    } elseif (-not $SemRobo) { Pendente 'O robô de stop e alvo não compilou: mande o registro.txt para o Claude. Até lá, ponha o stop e o alvo à mão.' }

    Etapa '[7/7] Medindo o conjunto com o painel Gold TFM'
    Test-Sistema $true
    return (Complete-Relatorio ($bom -and $fora.Count -eq 0 -and $diferentes.Count -eq 0 -and $roboCerto))
}

function Complete-Relatorio([bool]$certo) {
    $estado = 'ok'
    $resumo = 'Tudo instalado e conferido depois de reabrir o MetaTrader 5.'
    if (-not $certo -or $script:Falta.Count -gt 0) { $estado = 'aviso'; $resumo = 'Instalado, com pendências: veja a lista logo abaixo.' }
    if (-not $certo -and @($script:Itens | Where-Object { $_.Estado -eq 'falha' }).Count -gt 0) { $estado = 'falha'; $resumo = 'A instalação não terminou. O que faltou está na lista logo abaixo.' }
    Etapa 'Pronto'
    Say ('  ' + $resumo)
    $k = 1
    foreach ($x in $script:Falta) { Say ('  ' + $k + '. ' + $x); $k++ }
    $html = Save-Report $resumo $estado
    Say ('  Relatório com fotos, cópia de segurança e registro: ' + $script:PastaRelatorio)
    Open-Item $html
    if ($estado -eq 'ok') { return 0 }
    return 1
}

function Restore-Copia {
    # desfazer: volta a pasta Profiles (gráficos, perfis e modelos) de uma cópia de segurança; a atual também fica guardada
    $script:Titulo = 'Retorno ao que era antes,'
    Say 'DESFAZER: VOLTAR OS GRÁFICOS E MODELOS DO METATRADER 5'
    Etapa '[1/3] Procurando as cópias de segurança'
    $raiz = Get-PastaDocumentos
    $copias = @()
    if (Test-Path -LiteralPath $raiz) {
        foreach ($d in @(Get-ChildItem -LiteralPath $raiz -Directory | Sort-Object Name -Descending)) {
            $c = [IO.Path]::Combine($d.FullName, 'copia-de-seguranca')
            $f = [IO.Path]::Combine($c, 'de-onde-veio.txt')
            if ((Test-Path -LiteralPath ([IO.Path]::Combine($c, 'Profiles'))) -and (Test-Path -LiteralPath $f)) {
                $copias += @{ Nome = $d.Name; Pasta = $c; Linhas = @((Read-File $f).Texto -split "`r?`n") }
            }
        }
    }
    if ($copias.Count -eq 0) { Bad ('Não há cópia de segurança em ' + $raiz + ': não mexi em nada.'); return 1 }
    $c = $copias[0]
    if ($copias.Count -gt 1) {
        Say '  Cópias que existem (a 1 é a mais nova; a última da lista é a mais antiga):'
        for ($i = 0; $i -lt $copias.Count; $i++) { Say ('    ' + ($i + 1) + '. ' + $copias[$i].Nome) }
        $n = 0
        $resp = (Ask '  Digite o número da cópia que quer de volta e tecle Enter').Trim()
        if ($SemPerguntas) { $resp = '1' }
        if (-not [int]::TryParse($resp, [ref]$n) -or $n -lt 1 -or $n -gt $copias.Count) { Bad 'Número fora da lista: não mexi em nada.'; return 1 }
        $c = $copias[$n - 1]
    }
    $dados = [string]$c.Linhas[0]
    $pasta = [string]$c.Linhas[1]
    if (-not (Test-Path -LiteralPath ([IO.Path]::Combine($dados, 'MQL5')))) { Bad ('A pasta deste MetaTrader 5 não existe mais: ' + $dados); return 1 }
    $t = New-Instalacao $pasta $dados
    Ok ('Cópia de ' + $c.Nome)
    Say '  Os gráficos, perfis e modelos voltam ao que eram nesse dia. O que você tiver agora fica guardado também.'
    Say '  Atenção: o robô de stop e alvo só continua se já estava num gráfico nesse dia.'
    $resp = (Ask '  Posso fechar o MetaTrader 5 e voltar? Digite S e tecle Enter').Trim().ToLowerInvariant()
    if (@('s', 'sim', 'y', 'yes') -notcontains $resp) { Say 'Tudo bem: não mexi em nada.'; return 1 }

    Etapa '[2/3] Voltando a cópia'
    if (-not (Close-Mt5 $t.Exe)) { Bad 'O MetaTrader 5 continua aberto, então não mudei nada.'; return 1 }
    New-PastaRelatorio
    try { Save-Backup $t } catch { Bad ('Não consegui guardar os gráficos de agora (' + $_.Exception.Message + '), então não mudei nada.'); return 1 }
    $atual = [IO.Path]::Combine($t.MQL5, 'Profiles')
    $velho = $atual + '-antes-de-desfazer'
    if (Test-Path -LiteralPath $velho) { Remove-Item -LiteralPath $velho -Recurse -Force }
    if (Test-Path -LiteralPath $atual) { [IO.Directory]::Move($atual, $velho) }
    try { Copy-Tree ([IO.Path]::Combine($c.Pasta, 'Profiles')) $atual } catch {
        if (Test-Path -LiteralPath $atual) { Remove-Item -LiteralPath $atual -Recurse -Force }
        if (Test-Path -LiteralPath $velho) { [IO.Directory]::Move($velho, $atual) }
        Bad ('A cópia não voltou (' + $_.Exception.Message + '): deixei tudo como estava.')
        return 1
    }
    if (Test-Path -LiteralPath $velho) { Remove-Item -LiteralPath $velho -Recurse -Force }
    Ok 'Gráficos, perfis e modelos de volta'
    Registrar 'gráficos e modelos' ('pasta Profiles devolvida da cópia de ' + $c.Nome)

    Etapa '[3/3] Abrindo o MetaTrader 5'
    $argumentos = @()
    if ($t.Portatil) { $argumentos += '/portable' }
    Start-Terminal $t.Exe $argumentos
    if (@(Read-Graficos (Get-PastaPerfil $t) | Where-Object { $_.Robo -eq $script:Robo }).Count -eq 0) {
        Warn 'O robô de stop e alvo não está nesses gráficos: as ordens novas ficam SEM stop automático'
        Pendente $script:RoboAMao
    }
    Etapa 'Pronto'
    $k = 1
    foreach ($x in $script:Falta) { Say ('  ' + $k + '. ' + $x); $k++ }
    Say ('  O que você tinha antes de desfazer ficou em: ' + $script:PastaRelatorio)
    [void](Save-Report 'Gráficos e modelos de volta ao que eram.' 'ok')
    return 0
}

function Find-Pecas($t) {
    # os arquivos do Gold TFM que estão neste MetaTrader 5, contando os de versões antigas
    foreach ($p in ($script:Pecas + @(@{ Nome = 'OURO_Marcacoes'; Pasta = @('Indicators') }, @{ Nome = 'OURO_Medias'; Pasta = @('Indicators') }))) {
        foreach ($ext in @('.mq5', '.ex5', '.log')) {
            $f = [IO.Path]::Combine((Get-PastaPeca $t $p), $p.Nome + $ext)
            if (Test-Path -LiteralPath $f) { $f }
        }
    }
    foreach ($d in @('Files', 'Images')) {
        $f = [IO.Path]::Combine($t.MQL5, $d, 'GoldTFM')
        if (Test-Path -LiteralPath $f) { $f }
    }
}

function Remove-DosGraficos($t) {
    # gráficos, perfis e modelos salvos: saem o indicador, os desenhos dele e os robôs do Gold TFM; o resto do arquivo não muda
    $perfis = [IO.Path]::Combine($t.MQL5, 'Profiles')
    if (-not (Test-Path -LiteralPath $perfis)) { return }
    $quantos = 0
    foreach ($f in @(Get-ChildItem -LiteralPath $perfis -Recurse -File | Where-Object { @('.chr', '.tpl') -contains $_.Extension.ToLowerInvariant() })) {
        $x = Read-File $f.FullName
        $script:conta = 0
        $novo = Remove-Blocos $x.Texto 'indicator' '.*ouro_(?:leitura_ia|marcac).*'
        $novo = Remove-Blocos $novo 'expert' 'ouro_(?:stopalvo|scalper8)'
        $novo = Remove-Blocos $novo 'object' 'xauia_.*'
        if ($script:conta -eq 0) { continue }
        Write-File $f.FullName $novo $x.Formato
        $quantos++
        Registrar $f.Name ($script:conta.ToString() + ' itens do Gold TFM retirados')
    }
    if ($quantos -gt 0) { Ok ('Gráficos e modelos sem o indicador e os robôs do Gold TFM: ' + $quantos) }
}

function Remove-Tudo {
    # usado pelo desinstalador do Gold TFM: vale para todos os MetaTrader 5 em que há peças dele
    $script:Titulo = 'Retirada'
    Say 'TIRAR O GOLD TFM DO METATRADER 5'
    $alvos = @(Find-Instalacoes | Where-Object { @(Find-Pecas $_).Count -gt 0 })
    if ($alvos.Count -eq 0) { Ok 'Não há nada do Gold TFM no MetaTrader 5 deste computador.'; return 0 }
    Say '  Saem o indicador, os scripts e os robôs do Gold TFM. Os gráficos, os modelos e os seus desenhos ficam.'
    Say '  Atenção: sem o robô de stop e alvo, as ordens novas que você abrir ficam SEM stop e alvo automáticos.'
    $resp = (Ask '  Posso fechar o MetaTrader 5 e tirar? Digite S e tecle Enter').Trim().ToLowerInvariant()
    if (@('s', 'sim', 'y', 'yes') -notcontains $resp) { Say 'Tudo bem: não mexi em nada.'; return 1 }
    $certo = $true
    New-PastaRelatorio
    $raiz = $script:PastaRelatorio
    foreach ($t in $alvos) {
        Etapa ('MetaTrader 5 em ' + $t.Pasta)
        $eraAberto = @(Get-DesteTerminal $t.Exe).Count -gt 0
        if (-not (Close-Mt5 $t.Exe)) { Bad 'Continua aberto, então não mudei nada nele.'; $certo = $false; continue }
        if ($alvos.Count -gt 1) { $script:PastaRelatorio = [IO.Path]::Combine($raiz, (Split-Path -Leaf $t.Dados)) }
        try { Save-Backup $t } catch { Bad ('Não consegui fazer a cópia de segurança (' + $_.Exception.Message + '), então não mudei nada nele.'); $certo = $false; $script:PastaRelatorio = $raiz; continue }
        $script:PastaRelatorio = $raiz
        Remove-DosGraficos $t
        $n = 0
        foreach ($f in @(Find-Pecas $t)) {
            Remove-Item -LiteralPath $f -Recurse -Force -ErrorAction SilentlyContinue
            if (Test-Path -LiteralPath $f) { Warn ('Não consegui apagar ' + $f); $certo = $false } else { $n++; Registrar 'arquivos' ('apagado: ' + $f.Substring($t.Dados.Length + 1)) }
        }
        foreach ($p in $script:Pecas) {
            $d = Get-PastaPeca $t $p
            if ($p.Pasta.Count -gt 1 -and (Test-Path -LiteralPath $d) -and @(Get-ChildItem -LiteralPath $d -Force).Count -eq 0) { Remove-Item -LiteralPath $d -Force }
        }
        Ok ($n.ToString() + ' arquivos do Gold TFM retirados')
        if ($eraAberto) { $a = @(); if ($t.Portatil) { $a += '/portable' }; Start-Terminal $t.Exe $a }
    }
    $estado = 'ok'; $resumo = 'O Gold TFM saiu do MetaTrader 5. As ordens novas ficam sem stop e alvo automáticos.'
    if (-not $certo) { $estado = 'aviso'; $resumo = 'Parte do Gold TFM continua no MetaTrader 5: veja a lista abaixo.' }
    Say ('  ' + $resumo)
    [void](Save-Report $resumo $estado)
    Say ('  Cópia de segurança e registro: ' + $script:PastaRelatorio)
    if ($certo) { return 0 }
    return 1
}

function Invoke-Instalador {
    $codigo = 1
    try {
        if ($Restaurar) { $saida = @(Restore-Copia) } elseif ($Remover) { $saida = @(Remove-Tudo) } else { $saida = @(Install-Tudo) }
        if ($saida.Count -gt 0) { $codigo = [int]$saida[$saida.Count - 1] }
    } catch {
        Say ''
        Bad ('Erro inesperado: ' + $_.Exception.Message)
        [void]$script:Extra.Add(($_ | Out-String))
        [void]$script:Extra.Add([string]$_.ScriptStackTrace)
        $codigo = 1
    }
    Save-Log
    if ($codigo -ne 0 -and $script:PastaRelatorio) { Say ('  Se precisar de ajuda, mande o arquivo registro.txt desta pasta: ' + $script:PastaRelatorio) }
    return $codigo
}

if ($MyInvocation.InvocationName -ne '.') { exit (Invoke-Instalador) }
