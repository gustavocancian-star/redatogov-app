# Peças comuns ao instalador e ao desinstalador do Gold TFM: atalhos, "Aplicativos instalados" do Windows e o que é seu na pasta.
#
# Os atalhos do Gold TFM são reconhecidos pelo que eles abrem (algo de dentro da pasta do programa), e não pelo nome. Assim uma
# atualização acerta o atalho que já existe, mesmo que você o tenha renomeado, em vez de criar outro; e o desinstalador só apaga
# os atalhos do Gold TFM.

# o que é seu: nenhuma atualização mexe, e o desinstalador só apaga se você mandar
$script:Seus = @('config.json', 'assistente.json', 'historico_alertas.json', 'historico_noticias.json', 'historico_ia', 'basis.json', 'mt5_offset.json')
# o que o programa cria sozinho e pode ser refeito
$script:Gerados = @('.venv', '.voz', 'audio', 'programa.log', 'programa.1.log', 'diagnostico.txt', 'endereco_celular.txt')
$script:ChaveWindows = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\GoldTFM'
$script:PastaMenu = 'Gold TFM'

function Get-Pasta([string]$nome) { return [Environment]::GetFolderPath($nome) }          # Desktop, Programs, MyDocuments
function New-Atalhador { return (New-Object -ComObject WScript.Shell) }                   # abre e grava arquivos .lnk

function Get-Atalhos([string]$pasta) {
    # os atalhos do Gold TFM. Mesa = também na Área de Trabalho; todos ficam no menu Iniciar
    $janela = Join-Path $pasta '.venv\Scripts\pythonw.exe'
    return @(
        @{ Tipo = 'programa'; Nome = 'Gold TFM'; Mesa = $true; Alvo = $janela; Argumentos = '"' + (Join-Path $pasta 'programa.py') + '"'
           Texto = 'CANCIAN Gold TFM: gráfico do ouro, leitura da IA, avisos e voz' },
        @{ Tipo = 'mt5'; Nome = 'Configurar MetaTrader 5 (Gold TFM)'; Mesa = $true; Alvo = (Join-Path $pasta 'CONFIGURAR_MT5.bat'); Argumentos = ''
           Texto = 'Gráficos do ouro no padrão, marcações da IA e robô de stop e alvo (não envia ordens)' },
        @{ Tipo = 'celular'; Nome = 'Gold TFM no celular'; Mesa = $true; Alvo = (Join-Path $pasta 'CELULAR_LIGAR.bat'); Argumentos = ''
           Texto = 'Abre o painel no celular pelo Tailscale (só os seus aparelhos acessam)' },
        @{ Tipo = 'voz'; Nome = 'Instalar a voz do Gold TFM'; Mesa = $false; Alvo = (Join-Path $pasta 'INSTALAR_VOZ.bat'); Argumentos = ''
           Texto = 'Baixa e confere a voz em português do assistente' },
        @{ Tipo = 'desinstalar'; Nome = 'Desinstalar o Gold TFM'; Mesa = $false; Alvo = (Join-Path $pasta 'DESINSTALAR.bat'); Argumentos = ''
           Texto = 'Tira o Gold TFM deste computador; pergunta antes de apagar os seus dados' })
}

function Get-TipoDeAtalho([string]$pasta, [string]$alvo, [string]$argumentos) {
    # qual dos nossos é este? '' = não abre nada de dentro da pasta do Gold TFM; 'outro' = abre, mas não é um dos da lista
    $dentro = $pasta.Replace('/', '\').TrimEnd('\').ToLowerInvariant() + '\'
    $a = ([string]$alvo).Replace('/', '\').ToLowerInvariant()
    if (-not $a.StartsWith($dentro)) { return '' }
    $arquivo = $a.Substring($a.LastIndexOf('\') + 1)
    if ($arquivo -eq 'run.bat') { return 'programa' }
    if (@('pythonw.exe', 'python.exe') -contains $arquivo -and ([string]$argumentos) -match '(programa|app)\.py') { return 'programa' }
    foreach ($x in (Get-Atalhos $pasta)) { if ($x.Alvo.Replace('/', '\').ToLowerInvariant() -eq $a -and -not $x.Argumentos) { return $x.Tipo } }
    return 'outro'
}

function Find-Atalhos($ws, [string]$onde, [string]$pasta) {
    # os atalhos do Gold TFM que já existem em $onde, com o nome que tiverem
    if (-not $onde -or -not (Test-Path -LiteralPath $onde)) { return }
    foreach ($f in @(Get-ChildItem -LiteralPath $onde -Filter '*.lnk' -Force -ErrorAction SilentlyContinue)) {
        try { $a = $ws.CreateShortcut($f.FullName); $tipo = Get-TipoDeAtalho $pasta $a.TargetPath $a.Arguments } catch { continue }
        if ($tipo) { @{ Arquivo = $f.FullName; Tipo = $tipo } }
    }
}

function Save-Atalho($ws, [string]$arquivo, $x, [string]$pasta) {
    $a = $ws.CreateShortcut($arquivo)
    $a.TargetPath = $x.Alvo
    $a.Arguments = $x.Argumentos
    $a.WorkingDirectory = $pasta
    $a.Description = $x.Texto
    $a.IconLocation = (Join-Path $pasta 'static\GoldTFM.ico') + ',0'
    $a.Save()
}

function Set-Atalhos([string]$pasta, [bool]$primeira) {
    # cria ou acerta os atalhos. Devolve um registro por atalho: Nome, Onde e Novo
    # numa atualização, um atalho secundário que você tirou da Área de Trabalho não volta para lá (continua no menu Iniciar)
    $ws = New-Atalhador
    $menu = Get-Pasta 'Programs'
    if ($menu) { $menu = Join-Path $menu $script:PastaMenu; [void][IO.Directory]::CreateDirectory($menu) }
    foreach ($lugar in @(@{ Nome = 'Área de Trabalho'; Pasta = (Get-Pasta 'Desktop'); Mesa = $true }, @{ Nome = 'menu Iniciar'; Pasta = $menu; Mesa = $false })) {
        if (-not $lugar.Pasta) { continue }
        $tem = @(Find-Atalhos $ws $lugar.Pasta $pasta)
        foreach ($x in (Get-Atalhos $pasta)) {
            if ($lugar.Mesa -and -not $x.Mesa) { continue }
            $ja = @($tem | Where-Object { $_.Tipo -eq $x.Tipo })
            foreach ($j in $ja) { Save-Atalho $ws $j.Arquivo $x $pasta; @{ Nome = [IO.Path]::GetFileNameWithoutExtension($j.Arquivo); Onde = $lugar.Nome; Novo = $false } }
            if ($ja.Count -gt 0 -or ($lugar.Mesa -and -not $primeira -and $x.Tipo -ne 'programa')) { continue }
            Save-Atalho $ws (Join-Path $lugar.Pasta ($x.Nome + '.lnk')) $x $pasta
            @{ Nome = $x.Nome; Onde = $lugar.Nome; Novo = $true }
        }
    }
}

function Remove-Atalhos([string]$pasta) {
    # tira os atalhos do Gold TFM da Área de Trabalho e do menu Iniciar. Devolve os nomes
    $ws = New-Atalhador
    $menu = Get-Pasta 'Programs'
    if ($menu) { $menu = Join-Path $menu $script:PastaMenu }
    foreach ($onde in @((Get-Pasta 'Desktop'), $menu)) {
        foreach ($a in @(Find-Atalhos $ws $onde $pasta)) { Remove-Item -LiteralPath $a.Arquivo -Force; [IO.Path]::GetFileNameWithoutExtension($a.Arquivo) }
    }
    if ($menu -and (Test-Path -LiteralPath $menu) -and @(Get-ChildItem -LiteralPath $menu -Force).Count -eq 0) { Remove-Item -LiteralPath $menu -Force }
}

function Set-RegistroWindows([string]$pasta, [string]$versao, [long]$kb) {
    # faz o Gold TFM aparecer em Configurações > Aplicativos > Aplicativos instalados, com o botão Desinstalar (só para o seu usuário)
    New-Item -Path $script:ChaveWindows -Force | Out-Null
    $ps = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
    $textos = @{ DisplayName = 'Gold TFM'; DisplayVersion = $versao; Publisher = 'CANCIAN'; InstallLocation = $pasta; InstallDate = (Get-Date -Format 'yyyyMMdd')
                 DisplayIcon = (Join-Path $pasta 'static\GoldTFM.ico')
                 UninstallString = '"' + $ps + '" -NoProfile -ExecutionPolicy Bypass -File "' + (Join-Path $pasta 'desinstalar.ps1') + '"' }
    foreach ($k in $textos.Keys) { New-ItemProperty -Path $script:ChaveWindows -Name $k -Value $textos[$k] -PropertyType String -Force | Out-Null }
    foreach ($x in @(@('NoModify', 1), @('NoRepair', 1), @('EstimatedSize', $kb))) {
        New-ItemProperty -Path $script:ChaveWindows -Name $x[0] -Value ([int]$x[1]) -PropertyType DWord -Force | Out-Null
    }
}

function Remove-RegistroWindows {
    if (Test-Path -Path $script:ChaveWindows) { Remove-Item -Path $script:ChaveWindows -Recurse -Force }
}

function Get-ListaDeArquivos([string]$pasta) {
    # o que o pacote do Gold TFM põe na pasta (arquivos.txt). Linha estranha, que sairia da pasta, é ignorada
    $f = Join-Path $pasta 'arquivos.txt'
    if (-not (Test-Path -LiteralPath $f)) { return }
    foreach ($l in @(Get-Content -LiteralPath $f)) {
        $l = $l.Trim()
        if ($l -and $l -notmatch '\.\.|:|^[\\/]') { $l }
    }
}

function Test-GoldTfmAberto {
    # o programa está aberto? (responde na porta dele)
    try {
        $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8765/api/status' -UseBasicParsing -TimeoutSec 3
        return ($r.StatusCode -eq 200)
    } catch { return $false }
}

function Wait-GoldTfmFechado([string]$motivo) {
    # nunca fecha nada à força: pede e espera
    if (-not (Test-GoldTfmAberto)) { return }
    Write-Host "      O Gold TFM está aberto. Para $motivo, feche a janela dele (se for a janela preta, clique no X dela)." -ForegroundColor Yellow
    while (Test-GoldTfmAberto) { Read-Host '      Depois de fechar, aperte Enter aqui' | Out-Null }
    Write-Host '      Gold TFM fechado: seguindo.' -ForegroundColor Green
}
