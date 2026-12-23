# Instalador do Gold TFM para Windows (Windows PowerShell 5.1 ou superior).
#
# O que este script faz, nesta ordem:
#   1. Copia a plataforma para a pasta GoldTFM dentro da sua pasta de usuário.
#   2. Procura um Python 3.10 a 3.13. Se não houver, baixa o instalador oficial do
#      Python 3.12 em python.org e instala só para o seu usuário (não pede administrador).
#   3. Cria um ambiente virtual (.venv) dentro de GoldTFM.
#   4. Instala as dependências (PyTorch para CPU, TimesFM, numpy, tzdata) via pip.
#   5. Baixa o modelo TimesFM 2.5 do Hugging Face (~900 MB, só na primeira vez).
#   6. Cria os atalhos na Área de Trabalho, abre a plataforma e chama o instalador do MetaTrader 5
#      (mt5\instalar_mt5.ps1), que pede licença antes de mudar qualquer coisa.
#
# Pode ser executado de novo a qualquer momento: reaproveita o que já estiver instalado.

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'  # a barra de progresso deixa o download muito lento no PowerShell 5.1
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { }

$Src   = $PSScriptRoot
$Dest  = Join-Path $env:USERPROFILE 'GoldTFM'
$PyUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$Model = 'google/timesfm-2.5-200m-pytorch'
$OkVersions = @('3.12', '3.11', '3.13', '3.10')

function Step([int]$n, [string]$msg) { Write-Host ''; Write-Host "[$n/6] $msg" -ForegroundColor Cyan }
function Ok([string]$msg)   { Write-Host "      $msg" -ForegroundColor Green }
function Info([string]$msg) { Write-Host "      $msg" -ForegroundColor Gray }
function Warn([string]$msg) { Write-Host "      $msg" -ForegroundColor Yellow }

function Get-PyVersion([string]$exe, [string[]]$pre) {
    $cmd = Get-Command $exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $cmd) { return $null }
    # o "python" da pasta WindowsApps é só um atalho para a Microsoft Store: ignora
    if ($cmd.Source -and $cmd.Source -like '*\WindowsApps\*') { return $null }
    $out = & $exe @pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $out) { return $null }
    return ("$out").Trim()
}

function Find-Python {
    $cands = @()
    foreach ($v in $OkVersions) { $cands += @{ Exe = 'py'; Pre = @("-$v") } }
    $cands += @{ Exe = 'python'; Pre = @() }
    foreach ($dir in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'), $env:ProgramFiles)) {
        foreach ($v in @('312', '311', '313', '310')) {
            $cands += @{ Exe = (Join-Path $dir "Python$v\python.exe"); Pre = @() }
        }
    }
    foreach ($c in $cands) {
        $ver = Get-PyVersion $c.Exe $c.Pre
        if ($ver -and ($OkVersions -contains $ver)) { return @{ Exe = $c.Exe; Pre = $c.Pre; Ver = $ver } }
    }
    return $null
}

function Install-Python {
    $tmp = Join-Path $env:TEMP 'python-3.12.10-amd64.exe'
    Info 'Baixando o Python 3.12 de python.org (cerca de 25 MB)...'
    try {
        Invoke-WebRequest -Uri $PyUrl -OutFile $tmp -UseBasicParsing -ErrorAction Stop
    } catch {
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            Warn 'O download direto falhou; tentando instalar pelo winget...'
            & winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
            return
        }
        throw "Não consegui baixar o Python ($($_.Exception.Message)). Instale o Python 3.12 pelo site python.org e rode este instalador de novo."
    }
    Info 'Instalando o Python 3.12 só para o seu usuário (pode levar 1 a 2 minutos)...'
    $pyArgs = @('/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'InstallLauncherAllUsers=0', 'Include_test=0')
    $p = Start-Process -FilePath $tmp -ArgumentList $pyArgs -Wait -PassThru
    Remove-Item $tmp -ErrorAction SilentlyContinue
    if ($p.ExitCode -ne 0) { throw "O instalador do Python terminou com o código $($p.ExitCode)." }
}

function Save-VersaoAnterior([string]$instalada, [string]$nova) {
    # antes de atualizar: guarda a versão instalada, com o histórico e as configurações. Devolve a pasta da cópia ($null = nada a guardar)
    if (-not (Test-Path -LiteralPath (Join-Path $instalada 'app.py'))) { return $null }
    $antiga = 'sem numero'
    $arquivo = Join-Path $instalada 'VERSION'
    if (Test-Path -LiteralPath $arquivo) { $antiga = ([string](Get-Content -LiteralPath $arquivo -TotalCount 1)).Trim() }
    if ($antiga -eq $nova) { return $null }
    $docs = [Environment]::GetFolderPath('MyDocuments')
    if (-not $docs) { $docs = $env:USERPROFILE }
    $copia = Join-Path (Join-Path $docs 'Gold TFM - versoes anteriores') ($antiga + ' guardada em ' + (Get-Date -Format 'yyyy-MM-dd HH-mm'))
    & robocopy $instalada $copia /E /XD .venv __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8 -or -not (Test-Path -LiteralPath (Join-Path $copia 'app.py'))) {
        throw "Não consegui guardar a versão $antiga em $copia (robocopy $LASTEXITCODE), então não mudei nada."
    }
    return $copia
}

try {
    Write-Host ''
    Write-Host '  Gold TFM - instalador' -ForegroundColor Yellow
    Write-Host '  Gráfico do ouro com previsões do TimesFM (Google Research)' -ForegroundColor Gray
    Write-Host "  Destino: $Dest" -ForegroundColor Gray

    if (-not [Environment]::Is64BitOperatingSystem) { throw 'O Windows precisa ser de 64 bits (o PyTorch não roda em 32 bits).' }
    if (-not (Test-Path (Join-Path $Src 'app.py'))) { throw "Arquivos da plataforma não encontrados em $Src. Extraia o .zip inteiro antes de rodar o instalador." }

    # o Gold TFM aberto continuaria rodando a versão antiga e ocupando a porta 8765: precisa fechar antes
    function GoldTfmAberto {
        try {
            $r = Invoke-WebRequest -Uri 'http://127.0.0.1:8765/api/status' -UseBasicParsing -TimeoutSec 3
            return ($r.StatusCode -eq 200)
        } catch { return $false }
    }
    if (GoldTfmAberto) {
        Warn 'O Gold TFM está aberto. Para atualizar, feche a janela preta dele (o servidor do Gold TFM).'
        while (GoldTfmAberto) {
            Read-Host '      Depois de fechar a janela preta, aperte Enter aqui' | Out-Null
        }
        Ok 'Gold TFM fechado: seguindo com a instalação.'
    }

    # 1 ---------------------------------------------------------------- arquivos
    Step 1 'Copiando a plataforma'
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    $same = (Resolve-Path $Src).Path.TrimEnd('\') -eq (Resolve-Path $Dest).Path.TrimEnd('\')
    if (-not $same) {
        $copia = Save-VersaoAnterior $Dest ([string](Get-Content -LiteralPath (Join-Path $Src 'VERSION') -TotalCount 1)).Trim()
        if ($copia) {
            Ok "Versão anterior guardada em $copia"
            Info 'Para voltar a ela, dê dois cliques no INSTALAR.bat dessa pasta (o histórico volta ao de hoje).'
        }
        & robocopy $Src $Dest /E /XD .venv __pycache__ /NFL /NDL /NJH /NJS /NP | Out-Null
        if ($LASTEXITCODE -ge 8) { throw "Falha ao copiar os arquivos para $Dest (robocopy $LASTEXITCODE)." }
        # peças do próprio Gold TFM que saíram na versão 3 (o instalador do MetaTrader 5 agora é um só)
        foreach ($velho in @('configurar_mt5.py', 'mt5\configurar_graficos.ps1', 'mt5\CONFIGURAR_GRAFICOS.bat', 'mt5\OURO_Medias.mq5', 'mt5\LEIA-ME.txt')) {
            Remove-Item -LiteralPath (Join-Path $Dest $velho) -Force -ErrorAction SilentlyContinue
        }
    }
    Ok "Arquivos em $Dest"

    # 2 ------------------------------------------------------------------ python
    Step 2 'Procurando o Python'
    $py = Find-Python
    if (-not $py) {
        Info 'Nenhum Python 3.10 a 3.13 encontrado.'
        Install-Python
        $py = Find-Python
    }
    if (-not $py) { throw 'O Python não foi encontrado nem depois da instalação. Feche esta janela, abra o instalador de novo e, se persistir, instale o Python 3.12 pelo site python.org.' }
    Ok "Python $($py.Ver) ($($py.Exe) $($py.Pre -join ' '))"

    # 3 ---------------------------------------------------------- ambiente virtual
    Step 3 'Preparando o ambiente virtual'
    $venv = Join-Path $Dest '.venv'
    $vpy = Join-Path $venv 'Scripts\python.exe'
    $vver = $null
    if (Test-Path $vpy) { $vver = Get-PyVersion $vpy @() }
    if ($vver -and ($OkVersions -contains $vver)) {
        Ok "Reaproveitando o ambiente existente (Python $vver)"
    } else {
        if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
        $pre = $py.Pre
        & $py.Exe @pre -m venv $venv
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $vpy)) { throw 'Não consegui criar o ambiente virtual do Python.' }
        Ok 'Ambiente criado'
    }

    # 4 ------------------------------------------------------------- dependencias
    Step 4 'Instalando as dependências (PyTorch, TimesFM...). Na primeira vez leva alguns minutos.'
    & $vpy -m pip install --disable-pip-version-check --quiet --upgrade pip
    & $vpy -m pip install --disable-pip-version-check -r (Join-Path $Dest 'requirements.txt')
    if ($LASTEXITCODE -ne 0) {
        throw 'A instalação das dependências falhou (veja as mensagens acima). Em rede corporativa, o proxy ou o firewall pode estar bloqueando pypi.org, files.pythonhosted.org ou download.pytorch.org.'
    }
    $env:PYTHONWARNINGS = 'ignore'
    & $vpy -c "import torch" 2>$null
    if ($LASTEXITCODE -ne 0) {
        # erro típico no Windows: falta o Microsoft Visual C++ Redistributable (DLLs do PyTorch)
        Warn 'O PyTorch não carregou. Instalando o Microsoft Visual C++ Redistributable...'
        Warn 'O Windows vai pedir permissão de administrador: clique em Sim.'
        $vc = Join-Path $env:TEMP 'vc_redist.x64.exe'
        try {
            Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $vc -UseBasicParsing -ErrorAction Stop
            Start-Process -FilePath $vc -ArgumentList '/install', '/quiet', '/norestart' -Verb RunAs -Wait | Out-Null
        } catch {
            Warn "Não consegui instalar o Visual C++ Redistributable ($($_.Exception.Message))."
        }
        Remove-Item $vc -ErrorAction SilentlyContinue
        & $vpy -c "import torch" 2>$null
        if ($LASTEXITCODE -ne 0) {
            throw 'O PyTorch continua sem carregar. Instale o "Microsoft Visual C++ Redistributable x64" (site da Microsoft), reinicie o computador e rode o instalador de novo.'
        }
    }
    Remove-Item Env:\PYTHONWARNINGS -ErrorAction SilentlyContinue
    Ok 'Dependências instaladas'

    # 5 ------------------------------------------------------------------ modelo
    Step 5 'Baixando o modelo TimesFM 2.5 (cerca de 900 MB, só na primeira vez)'
    $env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
    & $vpy -c "import timesfm; timesfm.TimesFM_2p5_200M_torch.from_pretrained('$Model'); print('      Modelo pronto')"
    if ($LASTEXITCODE -ne 0) {
        Warn 'Não consegui baixar o modelo agora (rede bloqueada para huggingface.co?).'
        Warn 'A plataforma tenta de novo ao abrir; sem o modelo, o gráfico aparece mas sem previsão.'
    }

    # 6 ------------------------------------------------------------ atalho e abrir
    Step 6 'Criando o atalho na Área de Trabalho'
    $run = Join-Path $Dest 'run.bat'
    try {
        $desk = [Environment]::GetFolderPath('Desktop')
        $ws = New-Object -ComObject WScript.Shell
        $lnk = $ws.CreateShortcut((Join-Path $desk 'Gold TFM.lnk'))
        $lnk.TargetPath = $run
        $lnk.WorkingDirectory = $Dest
        $lnk.Description = 'Gráfico do ouro com previsões TimesFM'
        $lnk.Save()
        Ok "Atalho 'Gold TFM' criado em $desk"
        $cfg = $ws.CreateShortcut((Join-Path $desk 'Configurar MetaTrader 5 (Gold TFM).lnk'))
        $cfg.TargetPath = (Join-Path $Dest 'CONFIGURAR_MT5.bat')
        $cfg.WorkingDirectory = $Dest
        $cfg.Description = 'Gráficos do ouro no padrão, marcações da IA e robô de stop e alvo (não envia ordens)'
        $cfg.Save()
        Ok "Atalho 'Configurar MetaTrader 5 (Gold TFM)' criado em $desk"
        $cel = $ws.CreateShortcut((Join-Path $desk 'Gold TFM no celular.lnk'))
        $cel.TargetPath = (Join-Path $Dest 'CELULAR_LIGAR.bat')
        $cel.WorkingDirectory = $Dest
        $cel.Description = 'Abre o painel no celular pelo Tailscale (só os seus aparelhos acessam)'
        $cel.Save()
        Ok "Atalho 'Gold TFM no celular' criado em $desk"
    } catch {
        Warn "Não consegui criar o atalho ($($_.Exception.Message)). Para abrir, use $run"
    }

    Write-Host ''
    Write-Host '  Instalação concluída.' -ForegroundColor Green
    Write-Host '  Abrindo a plataforma: uma janela preta vai ficar aberta (é o servidor) e o navegador'
    Write-Host '  vai abrir em http://127.0.0.1:8765. Nas próximas vezes, use o atalho Gold TFM.'
    Write-Host ''
    Write-Host '  Para usar as cotações da ActivTrades: deixe o MetaTrader 5 da ActivTrades aberto e logado'
    Write-Host '  (conta demo serve). O Gold TFM conecta sozinho; veja o LEIA-ME (README.md).'
    Start-Process -FilePath $run -WorkingDirectory $Dest
    Write-Host ''
    Write-Host '  Agora, os gráficos do MetaTrader 5. Se preferir deixar para depois, responda N e use o atalho'
    Write-Host '  Configurar MetaTrader 5 (Gold TFM) da Área de Trabalho.'
    Write-Host ''
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest 'mt5\instalar_mt5.ps1')
    exit 0
} catch {
    Write-Host ''
    Write-Host "  ERRO: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host '  Tire um print desta janela e envie para o Claude, que eu ajudo a resolver.' -ForegroundColor Yellow
    exit 1
}
