# Windows de mentira para testar o instalar.ps1 e o desinstalar.ps1 de verdade (roda no PowerShell 7, ate no Linux).
#
#   pwsh -NoProfile -NonInteractive -File tests/windows_instalar.ps1 -Opcoes cenario.json
#
# O cenario (feito pelo tests/test_instalar.py) traz as pastas, as respostas do usuario e o que deve falhar. Este arquivo carrega
# o script, troca o que toca o Windows por imitacoes (atalhos .lnk em JSON, registro, robocopy, processos, perguntas) e roda tudo.
# No fim imprime ###RESULTADO### e um JSON com o que aconteceu; os arquivos ficam no disco para o teste conferir.
param([string]$Opcoes)

$ErrorActionPreference = 'Stop'
$cenario = Get-Content -LiteralPath $Opcoes -Raw | ConvertFrom-Json
$env:USERPROFILE = $cenario.usuario
$env:APPDATA = [IO.Path]::Combine($cenario.usuario, 'AppData', 'Roaming')
$env:LOCALAPPDATA = [IO.Path]::Combine($cenario.usuario, 'AppData', 'Local')
$env:TEMP = $cenario.temp
$env:SystemRoot = [IO.Path]::Combine($cenario.usuario, 'Windows')
$env:HF_HOME = $null
$script:F = @{ respostas = [System.Collections.ArrayList]::new(); perguntas = [System.Collections.ArrayList]::new(); abertos = [System.Collections.ArrayList]::new()
               chamadas = [System.Collections.ArrayList]::new(); registro = [ordered]@{}; portas = [int]$cenario.aberto; passos = [System.Collections.ArrayList]::new() }
foreach ($r in @($cenario.respostas)) { if ($null -ne $r) { [void]$script:F.respostas.Add([string]$r) } }
[void](New-PSDrive -Name HKCU -PSProvider FileSystem -Root $cenario.registro -Scope Global)

. $cenario.script

function Get-Pasta([string]$nome) { return [string]$cenario.pastas.$nome }

function New-Atalhador {
    if ($cenario.sem_com) { throw 'a classe nao esta registrada' }
    $w = [pscustomobject]@{}
    $w | Add-Member ScriptMethod CreateShortcut {
        param($arquivo)
        $a = [pscustomobject]@{ TargetPath = ''; Arguments = ''; WorkingDirectory = ''; Description = ''; IconLocation = ',0'; Arquivo = $arquivo }
        if (Test-Path -LiteralPath $arquivo) { $x = Get-Content -LiteralPath $arquivo -Raw | ConvertFrom-Json; foreach ($p in $x.PSObject.Properties) { $a.($p.Name) = $p.Value } }
        $a | Add-Member ScriptMethod Save { $this | Select-Object TargetPath, Arguments, WorkingDirectory, Description, IconLocation | ConvertTo-Json | Set-Content -LiteralPath $this.Arquivo }
        return $a
    }
    return $w
}

function New-ItemProperty {
    param($Path, $Name, $Value, $PropertyType, [switch]$Force)
    if ($cenario.sem_registro) { throw 'acesso negado' }
    $script:F.registro[$Name] = @($PropertyType, $Value)
}

function robocopy {                       # copia a arvore, menos as pastas pedidas, sem apagar nada do destino; 1 = copiou
    $de, $para = $args[0], $args[1]
    [void]$script:F.passos.Add('copia ' + $para)
    $fora = @($args[($args.IndexOf('/XD') + 1)..($args.Count - 1)] | Where-Object { -not $_.StartsWith('/') })
    foreach ($a in Get-ChildItem -LiteralPath $de -Recurse -File -Force) {
        $rel = $a.FullName.Substring($de.Length + 1)
        if (@($rel -split '[\\/]' | Where-Object { $fora -contains $_ }).Count) { continue }
        $d = [IO.Path]::Combine($para, $rel)
        [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($d)); Copy-Item -LiteralPath $a.FullName -Destination $d -Force
    }
    $global:LASTEXITCODE = 1
}

function Invoke-WebRequest {
    if ("$args" -notmatch '127\.0\.0\.1:8765/api/status') { throw 'sem internet no teste' }
    if ($script:F.portas -le 0) { throw 'nada nessa porta' }
    return [pscustomobject]@{ StatusCode = 200 }
}

function Read-Host([string]$texto) {
    [void]$script:F.perguntas.Add($texto)
    [void]$script:F.passos.Add('pergunta')
    if ($texto -match 'Depois de fechar') { $script:F.portas--; return '' }
    if ($script:F.respostas.Count -eq 0) { return '' }
    $r = $script:F.respostas[0]
    $script:F.respostas.RemoveAt(0)
    return $r
}

function Start-Process {
    param($FilePath, $ArgumentList, $WorkingDirectory, $Verb, $WindowStyle, [switch]$Wait, [switch]$PassThru)
    [void]$script:F.abertos.Add(@([string]$FilePath, ((@($ArgumentList) | Where-Object { $_ }) -join ' '), [string]$WorkingDirectory))
}

function powershell { [void]$script:F.chamadas.Add(($args -join ' ')); $global:LASTEXITCODE = [int]$cenario.saida_powershell }

if ($cenario.python) { function Find-Python { return @{ Exe = $cenario.python; Pre = @(); Ver = '3.12' } } }

if ($cenario.preso) {                     # um arquivo em uso, que o Windows nao deixa apagar
    function Remove-Item {
        [CmdletBinding()]
        param([Parameter(Position = 0)]$Path, $LiteralPath, [switch]$Recurse, [switch]$Force)
        $p = $LiteralPath
        if (-not $p) { $p = $Path }
        if (([string]$p).EndsWith([string]$cenario.preso)) { if ($ErrorActionPreference -ne 'SilentlyContinue') { throw 'o arquivo esta sendo usado por outro processo' }; return }
        Microsoft.PowerShell.Management\Remove-Item -LiteralPath $p -Recurse:$Recurse -Force:$Force -ErrorAction SilentlyContinue
    }
}

$script:Codigo = -1
$erro = ''
try { if ($cenario.desinstalar) { Invoke-Desinstalador } else { Invoke-Instalador } } catch { $erro = $_.Exception.Message + ' @ ' + $_.ScriptStackTrace }
Write-Output '###RESULTADO###'
@{ codigo = $script:Codigo; erro = $erro; perguntas = @($script:F.perguntas); abertos = @($script:F.abertos); chamadas = @($script:F.chamadas)
   registro = $script:F.registro; passos = @($script:F.passos); sobraram = @($script:F.respostas) } | ConvertTo-Json -Depth 5
