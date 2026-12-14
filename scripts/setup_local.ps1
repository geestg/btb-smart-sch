param([switch]$EnableDemo)
$ErrorActionPreference = 'Stop'
$projectDirectory = Split-Path $PSScriptRoot -Parent
$target = Join-Path $projectDirectory '.env'
if (Test-Path -LiteralPath $target) {
    throw '.env sudah ada dan tidak diubah. Periksa konfigurasi lokal yang ada.'
}
function New-LocalSecret {
    $buffer = New-Object byte[] 48
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($buffer) } finally { $generator.Dispose() }
    return [Convert]::ToBase64String($buffer)
}
$configuration = Get-Content -LiteralPath (Join-Path $projectDirectory '.env.example') -Raw
$configuration = $configuration.Replace('DJANGO_SECRET_KEY=', ('DJANGO_SECRET_KEY=' + (New-LocalSecret)))
$configuration = $configuration.Replace('POSTGRES_PASSWORD=', ('POSTGRES_PASSWORD=' + (New-LocalSecret)))
if ($EnableDemo) { $configuration = $configuration.Replace('ENABLE_DEMO_DATA=false', 'ENABLE_DEMO_DATA=true') }
[IO.File]::WriteAllText($target, $configuration, [Text.UTF8Encoding]::new($false))
Write-Output '.env dibuat dengan rahasia acak lokal. Jangan unggah atau membagikan berkas ini.'
