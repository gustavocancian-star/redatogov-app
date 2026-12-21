# Windows + MetaTrader 5 de mentira para testar mt5/configurar_graficos.ps1 (roda no PowerShell 7, ate no Linux).
#
#   pwsh -NoProfile -NonInteractive -File tests/fake_windows.ps1 -Opcoes cenario.json
#
# O cenario (feito pelo tests/test_configurar_graficos.py) traz as pastas de uma instalacao de mentira e como o
# "terminal" deve se comportar. Este arquivo carrega o configurador, troca as funcoes que tocam o Windows por
# imitacoes (processos, MetaEditor, abrir e fechar o terminal, perguntas, relogio) e roda tudo. O terminal de
# mentira faz o que a documentacao descreve: so roda o script quando aberto com /config, fecha quando a janela
# recebe o pedido e grava o perfil ao fechar. No fim imprime ###RESULTADO### e um JSON com o que aconteceu.
param([string]$Opcoes)

$ErrorActionPreference = 'Stop'
$cenario = Get-Content -LiteralPath $Opcoes -Raw | ConvertFrom-Json

. ([IO.Path]::Combine($PSScriptRoot, '..', 'mt5', 'configurar_graficos.ps1'))

$script:Relatorio = $cenario.relatorio
$env:APPDATA = $cenario.appdata
$env:ProgramData = $cenario.programdata
$env:PUBLIC = $null

$script:F = @{
    clock    = [double]1700000000
    pid      = 4000
    procs    = [System.Collections.ArrayList]::new()
    sessions = @{}
    events   = [System.Collections.ArrayList]::new()
    launches = [System.Collections.ArrayList]::new()
    prompts  = [System.Collections.ArrayList]::new()
    answers  = [System.Collections.ArrayList]::new()
    timers   = [System.Collections.ArrayList]::new()
    erros    = [System.Collections.ArrayList]::new()
}
foreach ($a in @($cenario.answers)) { if ($null -ne $a) { [void]$script:F.answers.Add([string]$a) } }

function New-Session([string]$exe, [string]$perfil, [string]$ini) {
    $script:F.pid++
    $s = @{ id = $script:F.pid; path = $exe; profile = $perfil; charts = @(); ini = $ini }
    $script:F.sessions[$s.id] = $s
    [void]$script:F.procs.Add(@{ Id = $s.id; Path = $exe })
    return $s
}

if ($cenario.running) { [void](New-Session $cenario.exe 'Default' $null) }
if ($cenario.extra_terminal) { [void]$script:F.procs.Add(@{ Id = 999; Path = $cenario.outro_exe }) }

# ---------------------------------------------------------------------------- imitacoes do Windows

function Get-Terminais {
    foreach ($p in @($script:F.procs)) {
        $caminho = $p.Path
        if (-not $cenario.paths_known) { $caminho = $null }
        elseif ($cenario.short_names) { $caminho = $caminho.Replace('Program Files', 'PROGRA~1').ToUpperInvariant() }
        [pscustomobject]@{ Id = $p.Id; Path = $caminho }
    }
}

function Request-Close([int]$id) {
    [void]$script:F.events.Add('close ' + $id)
    if ($cenario.obey_close) {
        [void]$script:F.timers.Add(@{ at = $script:F.clock + 2; kind = 'end'; id = $id })
    } elseif ($cenario.manual_close_after) {
        [void]$script:F.timers.Add(@{ at = $script:F.clock + [double]$cenario.manual_close_after; kind = 'end'; id = $id })
    }
    return $true
}

function Test-Running([int]$id) { return (@($script:F.procs | Where-Object { $_.Id -eq $id }).Count -gt 0) }

function Start-Terminal([string]$exe, [string[]]$argumentos) {
    $linha = '"' + $exe + '"'
    if ($argumentos -and $argumentos.Count -gt 0) { $linha += ' ' + ($argumentos -join ' ') }
    [void]$script:F.launches.Add($linha)
    [void]$script:F.events.Add('launch')
    if (@($script:F.procs | Where-Object { $_.Path -eq $exe }).Count -gt 0) { [void]$script:F.erros.Add('abriu o terminal com ele ainda aberto') }
    $perfil = 'Default'
    $ini = $null
    foreach ($a in @($argumentos)) {
        if ($a.StartsWith('/config:')) {
            $p = $a.Substring(8).Trim('"')
            if (-not (Test-Path -LiteralPath $p)) { [void]$script:F.erros.Add('o arquivo de configuracao nao existia'); continue }
            $bytes = [IO.File]::ReadAllBytes($p)
            if (@($bytes | Where-Object { $_ -gt 127 }).Count -gt 0) { [void]$script:F.erros.Add('configuracao com caractere fora do ASCII') }
            $ini = [Text.Encoding]::ASCII.GetString($bytes)
            if (-not $ini.Contains("`r`n")) { [void]$script:F.erros.Add('configuracao sem fim de linha do Windows') }
            if ($ini -match '(?i)password|login|\[experts\]|expert=') { [void]$script:F.erros.Add('configuracao com conta ou robo') }
            $script:F.ini = $ini
            $script:F.ini_path = $p
            $script:F.req = $null
            $req = [IO.Path]::Combine($cenario.data, 'MQL5', 'Files', 'GoldTFM', 'pedido.txt')
            if (Test-Path -LiteralPath $req) { $script:F.req = [IO.File]::ReadAllText($req) }
            $script:F.profile_ready = Test-Path -LiteralPath ([IO.Path]::Combine($cenario.data, 'MQL5', 'Profiles', 'Charts', 'OURO - MONITORAMENTO E ANALISE'))
        }
        if ($a.StartsWith('/profile:')) { $perfil = $a.Substring(9).Trim('"') }
    }
    if ($ini) {
        $m = [regex]::Match($ini, '(?m)^ProfileLast=(.+?)\r?$')
        if ($m.Success) { $perfil = $m.Groups[1].Value }
    }
    $s = New-Session $exe $perfil $ini
    if ($ini -and $cenario.script -ne 'never') {
        [void]$script:F.timers.Add(@{ at = $script:F.clock + [double]$cenario.script_delay; kind = 'script'; id = $s.id })
    }
}

function Invoke-MetaEditor([string]$editor, [string]$fonte) {
    $nome = [IO.Path]::GetFileName($fonte)
    [void]$script:F.events.Add('compile ' + $nome)
    $log = [IO.Path]::ChangeExtension($fonte, '.log')
    if ($nome -eq $cenario.compile_fail) {
        [IO.File]::WriteAllText($log, "$nome(41,7) : error 165: 'Abc' - undeclared identifier`r`nResult: 1 errors, 0 warnings`r`n", [Text.Encoding]::Unicode)
        return $true
    }
    [IO.File]::WriteAllText($log, "$nome : information: compiling`r`nResult: 0 errors, 0 warnings, 310 msec elapsed`r`n", [Text.Encoding]::Unicode)
    [IO.File]::WriteAllText([IO.Path]::ChangeExtension($fonte, '.ex5'), 'ex5')
    return $true
}

function Ask([string]$pergunta) {
    [void]$script:F.prompts.Add($pergunta)
    [void]$script:F.events.Add('ask')
    if ($script:F.answers.Count -gt 0) {
        $a = $script:F.answers[0]
        $script:F.answers.RemoveAt(0)
        return [string]$a
    }
    return ''
}

function Get-Now { return [double]$script:F.clock }

function Wait-Seconds([double]$segundos) {
    $script:F.clock += $segundos
    foreach ($t in @($script:F.timers | Where-Object { $_.at -le $script:F.clock })) {
        $script:F.timers.Remove($t)
        if ($t.kind -eq 'end') { End-Session $t.id } else { Run-Script $t.id }
    }
}

# ---------------------------------------------------------------------------- o terminal de mentira

function End-Session([int]$id) {
    # o terminal fecha direito: grava no perfil os graficos abertos (menos o provisorio)
    $s = $script:F.sessions[$id]
    $script:F.sessions.Remove($id)
    foreach ($x in @($script:F.procs | Where-Object { $_.Id -eq $id })) { $script:F.procs.Remove($x) }
    if ($s -and $s.charts.Count -gt 0) {
        $pasta = [IO.Path]::Combine($cenario.data, 'MQL5', 'Profiles', 'Charts', $s.profile)
        [void][IO.Directory]::CreateDirectory($pasta)
        for ($i = 0; $i -lt $s.charts.Count; $i++) {
            $arq = [IO.Path]::Combine($pasta, ('chart{0:00}.chr' -f ($i + 1)))
            [IO.File]::WriteAllText($arq, "<chart>`r`nsymbol=GOLD`r`nperiod=" + $s.charts[$i] + "`r`n</chart>`r`n", [Text.Encoding]::Unicode)
        }
    }
}

function Get-IniValue([string]$texto, [string]$secao, [string]$chave) {
    $atual = ''
    foreach ($l in ($texto -split "`r?`n")) {
        $l = $l.Trim()
        if ($l.StartsWith('[') -and $l.EndsWith(']')) { $atual = $l.Trim('[', ']').ToLowerInvariant(); continue }
        if ($atual -eq $secao.ToLowerInvariant() -and $l.StartsWith($chave + '=')) { return $l.Substring($chave.Length + 1) }
    }
    return $null
}

function Run-Script([int]$id) {
    # modelo do OURO_Configurar.mq5: le o pedido, abre os graficos e grava o resultado
    $s = $script:F.sessions[$id]
    if (-not $s) { return }
    $simboloIni = Get-IniValue $s.ini 'StartUp' 'Symbol'
    $periodoIni = Get-IniValue $s.ini 'StartUp' 'Period'
    if ((Get-IniValue $s.ini 'StartUp' 'Script') -ne 'GoldTFM\OURO_Configurar') { [void]$script:F.erros.Add('script errado no [StartUp]'); return }
    foreach ($par in @(@('Scripts', 'OURO_Configurar'), @('Indicators', 'OURO_Medias'))) {
        if (-not (Test-Path -LiteralPath ([IO.Path]::Combine($cenario.data, 'MQL5', $par[0], 'GoldTFM', $par[1] + '.ex5')))) {
            [void]$script:F.erros.Add('rodou sem o compilado de ' + $par[1]); return
        }
    }
    $perfilDir = [IO.Path]::Combine($cenario.data, 'MQL5', 'Profiles', 'Charts', $s.profile)
    $temGraficos = (Test-Path -LiteralPath $perfilDir) -and (@(Get-ChildItem -LiteralPath $perfilDir -Filter '*.chr').Count -gt 0)
    if (-not $simboloIni -and -not $temGraficos) { return }     # sem Symbol e perfil vazio: o terminal nao roda o script
    $pedido = @{}
    $arq = [IO.Path]::Combine($cenario.data, 'MQL5', 'Files', 'GoldTFM', 'pedido.txt')
    if (Test-Path -LiteralPath $arq) {
        $bytes = [IO.File]::ReadAllBytes($arq)
        if (@($bytes | Where-Object { $_ -gt 127 }).Count -gt 0) { [void]$script:F.erros.Add('pedido fora do ASCII') }
        foreach ($l in ([Text.Encoding]::ASCII.GetString($bytes) -split "`r`n")) {
            $p = $l.Split(';')
            if ($p.Count -ge 2) { $pedido[$p[0]] = $p[1] }
        }
        Remove-Item -LiteralPath $arq
    }
    $auto = $pedido['token'] -and ([math]::Abs($script:F.clock - [double]$pedido['utc']) -le 900)
    $simbolo = 'GOLD'                                          # o que o script acharia na lista da corretora
    if ($auto -and $pedido['simbolo']) { $simbolo = $pedido['simbolo'] }
    $temp = $auto -and $pedido['fechar'] -eq '1' -and $simboloIni -eq $pedido['provisorio'] -and $periodoIni -eq 'M2'
    $script:F.temp_closed = [bool]$temp
    $script:F.marks_requested = $pedido['marcacoes']
    $v = [ordered]@{}
    $v['token'] = ''
    if ($auto) { $v['token'] = $pedido['token'] }
    $v['utc'] = [string][long]$script:F.clock
    $v['ok'] = '1'; $v['nota'] = ''; $v['automatico'] = '0'
    if ($auto) { $v['automatico'] = '1' }
    $v['simbolo'] = $simbolo; $v['graficos'] = 'M5,M1,M15,H1,H4'; $v['falhas'] = ''; $v['novos'] = '5'; $v['medias'] = '5'
    $v['marcacoes'] = '0'
    if ($pedido['marcacoes'] -eq '1') { $v['marcacoes'] = '5' }
    $v['rsi_atr'] = '1'; $v['modelo_analise'] = '1'; $v['modelo_limpo'] = '1'
    $v['outros_graficos'] = '0'
    if ($s.profile -eq 'Default') { $v['outros_graficos'] = '2' }
    $v['modelo_padrao'] = '1'
    $v['copia_padrao'] = 'nova'
    $v['build'] = '5000'
    if ($cenario.script -eq 'partial') { $v['ok'] = '0'; $v['graficos'] = 'M5,M1,M15,H1'; $v['falhas'] = 'H4'; $v['novos'] = '4'; $v['medias'] = '4' }
    if ($cenario.script -eq 'nogold') {
        $v['ok'] = '0'; $v['nota'] = 'nao encontrei o ouro (XAUUSD ou GOLD) na lista de simbolos da corretora'; $v['simbolo'] = ''
        $v['graficos'] = ''; $v['novos'] = '0'; $v['medias'] = '0'; $v['rsi_atr'] = '0'; $v['modelo_analise'] = '0'; $v['modelo_limpo'] = '0'
        $v['modelo_padrao'] = '0'; $v['copia_padrao'] = ''
    }
    if ($v['graficos']) { $s.charts = @($v['graficos'].Split(',')) }
    $chaves = @($cenario.result_keys)
    $faltam = @($chaves | Where-Object { -not $v.Contains($_) })
    $sobram = @($v.Keys | Where-Object { $chaves -notcontains $_ })
    if ($faltam.Count -or $sobram.Count) { [void]$script:F.erros.Add('chaves do resultado diferentes do .mq5: ' + ($faltam + $sobram -join ',')) }
    $texto = "#GoldTFM-resultado;1`r`n"
    foreach ($k in $chaves) { $texto += $k + ';' + $v[$k] + "`r`n" }
    $texto += "#END`r`n"
    $saida = [IO.Path]::Combine($cenario.data, 'MQL5', 'Files', 'GoldTFM', 'configuracao.txt')
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $saida))
    [IO.File]::WriteAllText($saida, $texto, [Text.Encoding]::ASCII)
}

# ---------------------------------------------------------------------------- roda e conta o que aconteceu

$codigo = Invoke-Configurador
$fim = [ordered]@{
    code          = $codigo
    events        = @($script:F.events)
    launches      = @($script:F.launches)
    prompts       = @($script:F.prompts)
    procs         = @($script:F.procs | ForEach-Object { $_.Path })
    erros         = @($script:F.erros)
    ini           = $script:F.ini
    ini_path      = $script:F.ini_path
    req           = $script:F.req
    profile_ready = $script:F.profile_ready
    temp_closed   = $script:F.temp_closed
    marks         = $script:F.marks_requested
    clock         = $script:F.clock
    linhas        = @($script:Linhas)
}
Write-Output ('###RESULTADO###' + ($fim | ConvertTo-Json -Depth 4 -Compress))
