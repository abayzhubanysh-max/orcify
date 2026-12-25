# Жергілікті Gemma 4-ті іске қосады: тек осы компьютерден көрінеді (127.0.0.1:8888).
# llama.cpp пен GGUF файлы әдепкіде %USERPROFILE%\orcify-model ішінен алынады.
param([string]$Root = "$env:USERPROFILE\orcify-model", [int]$Port = 8888)

$server = Join-Path $Root 'bin\llama-server.exe'
$model = Join-Path $Root 'models\gemma-4-E4B-it-UD-Q4_K_XL.gguf'
foreach ($file in $server, $model) {
    if (-not (Test-Path $file)) { Write-Output "Файл табылмады: $file"; exit 1 }
}
function Test-Gemma {
    try { (Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2).status -eq 'ok' } catch { $false }
}
if (Test-Gemma) { Write-Output 'Gemma 4 бұрыннан қосулы.'; exit 0 }

$options = @('-m', "`"$model`"", '--alias', 'unsloth/gemma-4-E4B-it-GGUF', '--host', '127.0.0.1', '--port', $Port,
    '-c', '8192', '-np', '1', '-ngl', '0', '-t', '6', '--reasoning-budget', '0')
$process = Start-Process $server -ArgumentList $options -WindowStyle Hidden -PassThru
for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep 2
    if ($process.HasExited) { Write-Output "Gemma 4 іске қосылмады, код $($process.ExitCode)."; exit 1 }
    if (Test-Gemma) { Write-Output "Gemma 4 дайын (процесс $($process.Id))."; exit 0 }
}
Write-Output 'Gemma 4 екі минут ішінде жауап бермеді.'
exit 1
