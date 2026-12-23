# Voz instalada no Windows (System.Speech), usada quando a voz neural não está instalada ou falhou.
# Chamado pelo voz.py. Não usa internet e não muda nada no computador: só grava o arquivo de áudio pedido.
#   -Listar                              escreve os nomes das vozes em português, uma por linha
#   -Texto arquivo.txt -Saida fala.wav   lê o texto (UTF-8) e grava a fala em WAV de 22.050 Hz, 16 bits, mono
param([switch]$Listar, [string]$Texto, [string]$Saida, [int]$Ritmo = 0)
$ErrorActionPreference = 'Stop'
try {
    Add-Type -AssemblyName System.Speech
    $fala = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $vozes = @($fala.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'pt*' } |
        ForEach-Object { $_.VoiceInfo } | Sort-Object { if ($_.Culture.Name -eq 'pt-BR') { 0 } else { 1 } })
    if ($Listar) {
        foreach ($v in $vozes) { Write-Output $v.Name }
        exit 0
    }
    if ($vozes.Count -eq 0) { Write-Output 'sem voz em portugues'; exit 3 }
    $fala.SelectVoice($vozes[0].Name)
    $fala.Rate = [Math]::Max(-10, [Math]::Min(10, $Ritmo))
    $formato = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(22050, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    $fala.SetOutputToWaveFile($Saida, $formato)
    $fala.Speak([IO.File]::ReadAllText($Texto, [Text.Encoding]::UTF8))
    $fala.Dispose()
    exit 0
} catch {
    Write-Output $_.Exception.Message
    exit 1
}
