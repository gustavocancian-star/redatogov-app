# Windows + MetaTrader 5 de mentira para testar mt5/instalar_mt5.ps1 (roda no PowerShell 7, ate no Linux).
#
#   pwsh -NoProfile -NonInteractive -File tests/windows_falso.ps1 -Opcoes cenario.json
#
# O cenario (feito pelo tests/test_instalar_mt5.py) traz as pastas de uma instalacao de mentira e como o "terminal" deve se
# comportar. Este arquivo carrega o instalador, troca as funcoes que tocam o Windows por imitacoes (processos, MetaEditor,
# abrir e fechar o terminal, perguntas, relogio, painel) e roda tudo. O terminal faz o que a documentacao descreve: o grafico
# do [StartUp] nao fica salvo, os outros sao gravados no perfil ao fechar, e o script so roda com /config. Quem roda o script e
# o simulador do OURO_Configurar.mq5 (tests/roda_configurar.py). No fim imprime ###RESULTADO### e um JSON com o que aconteceu.
param([string]$Opcoes)

$ErrorActionPreference = 'Stop'
$cenario = Get-Content -LiteralPath $Opcoes -Raw | ConvertFrom-Json

. ([IO.Path]::Combine($PSScriptRoot, '..', 'mt5', 'instalar_mt5.ps1')) -Simbolo ([string]$cenario.simbolo) -Restaurar:([bool]$cenario.restaurar) -Remover:([bool]$cenario.remover) -SemRobo:([bool]$cenario.sem_robo) -SemPerguntas:([bool]$cenario.sem_perguntas)
if ($cenario.pacote) { $script:Aqui = $cenario.pacote }
$env:ProgramData = $cenario.programdata
$env:PUBLIC = $null
$env:USERPROFILE = $cenario.usuario

$script:F = @{
    clock    = [double]$cenario.agora
    pid      = 4000
    procs    = [System.Collections.ArrayList]::new()
    sessions = @{}
    events   = [System.Collections.ArrayList]::new()
    launches = [System.Collections.ArrayList]::new()
    prompts  = [System.Collections.ArrayList]::new()
    answers  = [System.Collections.ArrayList]::new()
    timers   = [System.Collections.ArrayList]::new()
    erros    = [System.Collections.ArrayList]::new()
    inis     = [System.Collections.ArrayList]::new()
    pedidos  = [System.Collections.ArrayList]::new()
    abertos  = [System.Collections.ArrayList]::new()
    painel   = $cenario.painel
    algo     = $cenario.algo
    conta    = $cenario.conta
}
foreach ($a in @($cenario.answers)) { if ($null -ne $a) { [void]$script:F.answers.Add([string]$a) } }
$script:TfDe = @{ '1m' = @(0, 1); '2m' = @(0, 2); '3m' = @(0, 3); '5m' = @(0, 5); '15m' = @(0, 15); '30m' = @(0, 30); '1h' = @(1, 1); '4h' = @(1, 4); '1d' = @(1, 24) }
$script:Raizes = @{ Perfis = [IO.Path]::Combine($cenario.dados, 'MQL5', 'Profiles', 'Charts'); Modelos = [IO.Path]::Combine($cenario.dados, 'MQL5', 'Profiles', 'Templates')
                    Files = [IO.Path]::Combine($cenario.dados, 'MQL5', 'Files') }

# ---------------------------------------------------------------------------- arquivos de grafico (.chr) e de modelo (.tpl)

function Grafico-Texto($g, [bool]$modelo) {
    $l = @('<chart>')
    if (-not $modelo) {
        $p = $script:TfDe[$g.tf]
        $l += @(('id=' + [string]([long]$g.id + [long]$cenario.ids_diferentes)), ('symbol=' + $g.simbolo), ('description=' + $g.simbolo), ('period_type=' + $p[0]), ('period_size=' + $p[1]))
    }
    foreach ($k in $g.props.Keys) { $l += ($k + '=' + $g.props[$k]) }
    if ($g.expert) { $l += $g.expert.TrimEnd() -split "`r?`n" }
    $w = 0
    foreach ($nomes in $g.janelas) {
        $l += @('<window>', 'height=100.000000')
        foreach ($n in $nomes) { $l += @('<indicator>', 'name=Custom Indicator', ('path=Indicators\' + $n.Replace(' ', '_') + '.ex5'), ('short=' + $n), '</indicator>') }
        if ($w -eq 0) { foreach ($o in $g.objetos) { $l += @('<object>', 'type=1', ('name=' + $o), '</object>') } }
        $l += '</window>'
        $w++
    }
    $l += '</chart>'
    return ($l -join "`r`n") + "`r`n"
}

function Grafico-Le([string]$arquivo) {
    $t = [IO.File]::ReadAllText($arquivo, [Text.Encoding]::Unicode)
    $g = @{ id = 0; simbolo = ''; tf = ''; props = [ordered]@{}; janelas = @(); objetos = @(); robo = ''; expert = '' }
    $cabeca = $t.Substring(0, $t.IndexOf('<window>'))
    $e = [regex]::Match($t, '(?s)<expert>.*?</expert>')
    if ($e.Success) {
        $g.expert = $e.Value
        $g.robo = [regex]::Match($e.Value, '(?m)^name=(.*?)\r?$').Groups[1].Value
        if ($cabeca.IndexOf('<expert>') -lt 0) { [void]$script:F.erros.Add('trecho do robo fora do lugar') }
        $cabeca = $cabeca.Replace($e.Value, '')
    }
    $tipo = [regex]::Match($cabeca, '(?m)^period_type=(\d+)').Groups[1].Value + ',' + [regex]::Match($cabeca, '(?m)^period_size=(\d+)').Groups[1].Value
    foreach ($k in $script:TfDe.Keys) { if (($script:TfDe[$k] -join ',') -eq $tipo) { $g.tf = $k } }
    foreach ($linha in ($cabeca -split "`r?`n")) {
        if ($linha -match '^(\w+)=(.*)$') {
            if ($Matches[1] -eq 'symbol') { $g.simbolo = $Matches[2] }
            elseif (@('id', 'description', 'period_type', 'period_size') -notcontains $Matches[1]) { $g.props[$Matches[1]] = [long]$Matches[2] }
        }
    }
    foreach ($w in [regex]::Matches($t, '(?s)<window>.*?</window>')) {
        $nomes = @([regex]::Matches($w.Value, '(?m)^short=(.*?)\r?$') | ForEach-Object { $_.Groups[1].Value })
        $g.janelas += ,$nomes
        foreach ($o in [regex]::Matches($w.Value, '(?s)<object>.*?\nname=(.*?)\r?\n</object>')) { $g.objetos += $o.Groups[1].Value }
    }
    return $g
}

function Pasta-Perfil {
    $ini = [IO.Path]::Combine($cenario.dados, 'config', 'common.ini')
    $nome = [regex]::Match([IO.File]::ReadAllText($ini, [Text.Encoding]::Unicode), '(?m)^ProfileLast=(.*?)\r?$').Groups[1].Value
    return [IO.Path]::Combine($script:Raizes.Perfis, $nome)
}

# ---------------------------------------------------------------------------- imitacoes do Windows

function Get-Raiz { return $cenario.raiz }
function Get-PastaDocumentos { return $cenario.documentos }
function Open-Item([string]$caminho) { [void]$script:F.abertos.Add($caminho) }

function New-Session([string]$exe) {
    $script:F.pid++
    $s = @{ id = $script:F.pid; exe = $exe; graficos = [System.Collections.ArrayList]::new(); vivo = $false; provisorio = $null; desde = $script:F.clock }
    $script:F.sessions[$s.id] = $s
    [void]$script:F.procs.Add(@{ Id = $s.id; Path = $exe })
    return $s
}

function Get-Terminais {
    foreach ($p in @($script:F.procs)) {
        $caminho = $p.Path
        if ($cenario.sem_caminho) { $caminho = $null }
        [pscustomobject]@{ Id = $p.Id; Path = $caminho }
    }
}

function Request-Close([int]$id) {
    [void]$script:F.events.Add('fecha')
    if ($cenario.fecha -eq 'obedece') { [void]$script:F.timers.Add(@{ at = $script:F.clock + 2; kind = 'fim'; id = $id }) }
    if ($cenario.fecha -eq 'a mao') { [void]$script:F.timers.Add(@{ at = $script:F.clock + 90; kind = 'fim'; id = $id }) }
    return $true
}

function Test-Running([int]$id) { return (@($script:F.procs | Where-Object { $_.Id -eq $id }).Count -gt 0) }

function Start-Terminal([string]$exe, [string[]]$argumentos) {
    [void]$script:F.launches.Add((@($argumentos) -join ' '))
    [void]$script:F.events.Add('abre')
    if (@($script:F.procs | Where-Object { $_.Path -eq $exe }).Count -gt 0) { [void]$script:F.erros.Add('abriu o terminal com ele ainda aberto') }
    $s = New-Session $exe
    $pasta = Pasta-Perfil
    if (Test-Path -LiteralPath $pasta) {
        foreach ($f in @(Get-ChildItem -LiteralPath $pasta -Filter '*.chr' | Sort-Object Name)) {
            $g = Grafico-Le $f.FullName
            if ($g.robo -eq 'OURO_StopAlvo' -and $cenario.rejeita_robo -and -not (Test-Path -LiteralPath ($f.FullName + '.dele'))) { continue }    # como se o terminal recusasse o arquivo mexido
            [void]$s.graficos.Add($g)
        }
    }
    foreach ($a in @($argumentos)) {
        if (-not $a -or -not $a.StartsWith('/config:')) { continue }
        $p = $a.Substring(8).Trim('"')
        if ($p -match '[^\x21-\x7e]') { [void]$script:F.erros.Add('caminho da configuracao com espaco ou acento') }
        $bytes = [IO.File]::ReadAllBytes($p)
        if (@($bytes | Where-Object { $_ -gt 127 }).Count -gt 0) { [void]$script:F.erros.Add('configuracao fora do ASCII') }
        $ini = [Text.Encoding]::ASCII.GetString($bytes)
        if ($ini -match '(?i)password|login') { [void]$script:F.erros.Add('configuracao com conta') }
        [void]$script:F.inis.Add($ini)
        $req = [IO.Path]::Combine($script:Raizes.Files, 'GoldTFM', 'pedido.txt')
        $pedido = ''
        if (Test-Path -LiteralPath $req) { $pedido = [IO.File]::ReadAllText($req) }
        [void]$script:F.pedidos.Add($pedido)
        $simb = Get-IniValue $ini 'StartUp' 'Symbol'
        $robo = Get-IniValue $ini 'StartUp' 'Expert'
        if ((Get-IniValue $ini 'StartUp' 'Script') -ne 'GoldTFM\OURO_Configurar') { [void]$script:F.erros.Add('script errado no [StartUp]') }
        if ($simb) {
            if (@($cenario.simbolos -split ',') -notcontains $simb) { continue }              # simbolo que a corretora nao tem: nada abre
            $s.provisorio = @{ simbolo = $simb; tf = '2m'; robo = '' }
            if ($robo -and -not $cenario.robo_nao_liga) { $s.provisorio.robo = $robo }
        } elseif ($s.graficos.Count -eq 0) { continue }                                       # sem Symbol e perfil vazio: o script nao roda
        if ($cenario.script -eq 'nunca' -or ($cenario.script -eq 'so sem robo' -and $robo)) { continue }
        [void]$script:F.timers.Add(@{ at = $script:F.clock + 25; kind = 'script'; id = $s.id })
    }
    if (@($argumentos | Where-Object { $_ -and $_.StartsWith('/config:') }).Count -eq 0) { $s.vivo = $true }
}

function Invoke-MetaEditor([string]$editor, [string]$fonte, [string]$mql5) {
    $nome = [IO.Path]::GetFileName($fonte)
    [void]$script:F.events.Add('compila ' + $nome)
    if ($mql5 -ne [IO.Path]::Combine($cenario.dados, 'MQL5')) { [void]$script:F.erros.Add('pasta /inc errada') }
    $log = [IO.Path]::ChangeExtension($fonte, '.log')
    if (@($cenario.nao_compila) -contains $nome) {
        [IO.File]::WriteAllText($log, "$nome(41,7) : error 165: 'Abc' - undeclared identifier`r`nResult: 1 errors, 0 warnings`r`n", [Text.Encoding]::Unicode)
        return $true
    }
    [IO.File]::WriteAllText($log, "$nome : information: compiling`r`nResult: 0 errors, 0 warnings, 310 msec elapsed`r`n", [Text.Encoding]::Unicode)
    [IO.File]::WriteAllText([IO.Path]::ChangeExtension($fonte, '.ex5'), 'ex5 ' + $script:F.clock)
    return $true
}

function Ask([string]$pergunta) {
    [void]$script:F.prompts.Add($pergunta)
    if ($SemPerguntas) { return 'S' }
    if ($script:F.answers.Count -gt 0) {
        $a = $script:F.answers[0]
        $script:F.answers.RemoveAt(0)
        return [string]$a
    }
    return ''
}

function Get-Painel([string]$rota) {
    if ($script:F.painel -eq 'antigo') { return 404 }
    if ($script:F.painel -ne 'aberto') { return $null }
    return ($cenario.saude | ConvertTo-Json -Depth 6 | ConvertFrom-Json)
}

function Start-Painel([string]$pasta) { [void]$script:F.events.Add('painel'); [void]$script:F.timers.Add(@{ at = $script:F.clock + 20; kind = 'painel' }) }

function Get-Now { return [double]$script:F.clock }

function Wait-Seconds([double]$segundos) {
    $script:F.clock += $segundos
    foreach ($t in @($script:F.timers | Where-Object { $_.at -le $script:F.clock })) {
        $script:F.timers.Remove($t)
        if ($t.kind -eq 'fim') { End-Session $t.id }
        if ($t.kind -eq 'script') { Run-Script $t.id }
        if ($t.kind -eq 'painel') { $script:F.painel = 'aberto' }
    }
    if ($cenario.liga_algo_em -and $script:F.clock -ge [double]$cenario.agora + [double]$cenario.liga_algo_em) { $script:F.algo = $true }
    foreach ($s in @($script:F.sessions.Values)) { if ($s.vivo -and $script:F.clock -ge $s.desde + 6) { Sinal-DeVida $s } }
}

# ---------------------------------------------------------------------------- o terminal de mentira

function End-Session([int]$id) {
    # o terminal fecha direito: grava no perfil os graficos abertos (o do [StartUp] nao)
    $s = $script:F.sessions[$id]
    $script:F.sessions.Remove($id)
    foreach ($x in @($script:F.procs | Where-Object { $_.Id -eq $id })) { $script:F.procs.Remove($x) }
    if (-not $s) { return }
    $pasta = Pasta-Perfil
    [void][IO.Directory]::CreateDirectory($pasta)
    foreach ($f in @(Get-ChildItem -LiteralPath $pasta -File | Where-Object { $_.Name -match '\.chr(\.dele)?$' })) { Remove-Item -LiteralPath $f.FullName -Force }
    $i = 1
    foreach ($g in $s.graficos) {
        $arq = [IO.Path]::Combine($pasta, ('chart{0:00}.chr' -f $i))
        [IO.File]::WriteAllText($arq, (Grafico-Texto $g $false), [Text.Encoding]::Unicode)
        if ($g.robo) { [IO.File]::WriteAllText($arq + '.dele', '') }                          # robo posto pelo proprio terminal
        $i++
    }
}

$script:Bloco = "<expert>`r`nname=OURO_StopAlvo`r`npath=Experts\OURO_StopAlvo.ex5`r`nexpertmode=5`r`n<inputs>`r`nModo=0`r`nDistanciaStop=15.0`r`nDistanciaAlvo=15.0`r`n</inputs>`r`n</expert>`r`n"

function Run-Script([int]$id) {
    $s = $script:F.sessions[$id]
    if (-not $s) { return }
    if (-not (Test-Path -LiteralPath ([IO.Path]::Combine($cenario.dados, 'MQL5', 'Scripts', 'GoldTFM', 'OURO_Configurar.ex5')))) { [void]$script:F.erros.Add('rodou sem o script compilado'); return }
    $comp = @()
    if (Test-Path -LiteralPath ([IO.Path]::Combine($cenario.dados, 'MQL5', 'Indicators', 'GoldTFM', 'OURO_Leitura_IA.ex5'))) { $comp = @('GoldTFM\OURO_Leitura_IA') }
    $temModelos = @(Get-ChildItem -LiteralPath $script:Raizes.Modelos -Filter '*.tpl' -ErrorAction SilentlyContinue | ForEach-Object { [IO.Path]::GetFileNameWithoutExtension($_.Name) })
    $entrada = @{ exe = $cenario.exe_script; files = $script:Raizes.Files; agora = [long]$script:F.clock; provisorio = $s.provisorio; graficos = @($s.graficos)
                  modelos = $temModelos; simbolos = $cenario.simbolos; compilados = $comp; falhas = @($cenario.falhas | Where-Object { $_ }) }
    $de = $Opcoes + '.entra'
    $para = $Opcoes + '.sai'
    [IO.File]::WriteAllText($de, ($entrada | ConvertTo-Json -Depth 8))
    & $cenario.python ([IO.Path]::Combine($PSScriptRoot, 'roda_configurar.py')) $de $para 2>&1 | ForEach-Object { [void]$script:F.erros.Add([string]$_) }
    $r = Get-Content -LiteralPath $para -Raw | ConvertFrom-Json
    $antigos = @{}
    foreach ($g in $s.graficos) { if ($g.expert) { $antigos[$g.simbolo + $g.tf] = $g.expert } }
    $s.graficos.Clear()
    foreach ($g in $r.graficos) {
        $n = @{ id = $g.id; simbolo = $g.simbolo; tf = $g.tf; robo = $g.robo; expert = ''; props = [ordered]@{}; janelas = @(); objetos = @($g.objetos) }
        foreach ($k in $g.props.PSObject.Properties) { $n.props[$k.Name] = [long]$k.Value }
        foreach ($w in $g.janelas) { $n.janelas += ,@($w) }
        if ($g.robo) { $n.expert = $antigos[$g.simbolo + $g.tf] }
        [void]$s.graficos.Add($n)
    }
    [void][IO.Directory]::CreateDirectory($script:Raizes.Modelos)
    foreach ($m in $r.modelos) {
        if ($temModelos -contains $m.nome -and $m.nome -ne 'default') { continue }            # os que o script nao gravou ficam como estao
        $n = @{ props = [ordered]@{}; janelas = @(); objetos = @(); expert = '' }
        foreach ($k in $m.props.PSObject.Properties) { $n.props[$k.Name] = [long]$k.Value }
        foreach ($w in $m.janelas) { $n.janelas += ,@($w) }
        if ($m.robo) { $n.expert = $script:Bloco }
        [IO.File]::WriteAllText([IO.Path]::Combine($script:Raizes.Modelos, $m.nome + '.tpl'), (Grafico-Texto $n $true), [Text.Encoding]::Unicode)
    }
    [void]$script:F.events.Add('script')
}

function Sinal-DeVida($s) {
    # depois de abrir do jeito normal: cada grafico do ouro com o indicador responde, e o robo da sinal de vida
    $utc = [string][long]$script:F.clock
    $pasta = [IO.Path]::Combine($script:Raizes.Files, 'GoldTFM')
    [void][IO.Directory]::CreateDirectory($pasta)
    foreach ($g in $s.graficos) {
        $ia = $false
        foreach ($w in $g.janelas) { if ($w -contains 'OURO Leitura IA') { $ia = $true } }
        if ($ia) {
            $certo = '0'
            if ($g.props['cor_fundo'] -eq 16777215 -and $g.props['cor_corpo_baixa'] -eq 0) { $certo = '1' }
            $l = 'R;' + $g.tf + ';' + $utc + ';0;0;0;1;1;0;0;1;0;2.5;4380.10;4380.40;1;1;0;0;0;50;3;5000;' + $certo + ';' + $g.simbolo
            [IO.File]::WriteAllText([IO.Path]::Combine($pasta, 'retorno_' + $g.tf + '.txt'), $l + "`r`n")
        }
        if ($g.robo -eq 'OURO_StopAlvo') {
            $impede = ''
            if ($g.expert -ne $script:Bloco.TrimEnd()) { $impede = 'robo' }                   # trecho diferente do que o terminal gravou
            if (-not $script:F.algo) { $impede = 'algo' }
            if (-not $script:F.conta) { $impede = 'conectando' }
            $seg = $script:TfDe[$g.tf]
            $seg = @(60, 3600)[$seg[0]] * $seg[1]
            $t = "#GoldTFM-robo;1`r`nrobo;OURO_StopAlvo`r`nversao;1.02`r`nutc;$utc`r`nligado;1`r`nsaida;-1`r`nimpede;$impede`r`nsimbolo;$($g.simbolo)`r`nsegundos;$seg`r`nmodo;preco`r`nstop;15.00`r`nalvo;15.00`r`ntratadas;0`r`nfalha;0`r`n#END`r`n"
            [IO.File]::WriteAllText([IO.Path]::Combine($pasta, 'robo_stopalvo.txt'), $t)
        }
    }
}

# ---------------------------------------------------------------------------- roda e conta o que aconteceu

if ($cenario.aberto) {
    $s = New-Session $cenario.exe
    foreach ($arq in @(Get-ChildItem -LiteralPath (Pasta-Perfil) -Filter '*.chr' -ErrorAction SilentlyContinue | Sort-Object Name)) { [void]$s.graficos.Add((Grafico-Le $arq.FullName)) }
}
$codigo = Invoke-Instalador
$fim = [ordered]@{
    codigo = $codigo; events = @($script:F.events); launches = @($script:F.launches); prompts = @($script:F.prompts); procs = @($script:F.procs | ForEach-Object { $_.Path })
    erros = @($script:F.erros); inis = @($script:F.inis); pedidos = @($script:F.pedidos); abertos = @($script:F.abertos); segundos = $script:F.clock - [double]$cenario.agora
    linhas = @($script:Linhas); falta = @($script:Falta); pasta = $script:PastaRelatorio
}
Write-Output ('###RESULTADO###' + ($fim | ConvertTo-Json -Depth 4 -Compress))
