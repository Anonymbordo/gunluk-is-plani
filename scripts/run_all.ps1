# Tüm değerlendirme ve deneyleri tek komutla yeniden üretir (Windows / PowerShell).
#   .\scripts\run_all.ps1            # GPU'da vektörleri üretir + her şeyi yeniden çalıştırır
#   .\scripts\run_all.ps1 -SkipGpu   # mevcut results/embeddings/*.npz ile yalnızca analiz
param([switch]$SkipGpu, [switch]$Screenshots)
$env:PYTHONIOENCODING = "utf-8"
$env:PYTHONUTF8 = "1"
# OpenBLAS/MKL'nin her çekirdek için büyük bellek ayırıp "Memory allocation failed" vermesini önler
$env:OPENBLAS_NUM_THREADS = "1"; $env:OMP_NUM_THREADS = "1"; $env:MKL_NUM_THREADS = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Set-Location (Split-Path -Parent $PSScriptRoot)
New-Item -ItemType Directory -Force results\logs | Out-Null
function Step($name, $cmd) {
    Write-Host "`n=== $name ===" -ForegroundColor Cyan
    $log = "results\logs\$($name -replace '[^a-zA-Z0-9_-]', '_').log"
    $prev = $ErrorActionPreference; $ErrorActionPreference = "Continue"   # uyarılar stderr'e yazar; durdurmasın
    & python @cmd 2>&1 | ForEach-Object { "$_" } | Tee-Object -Variable lines
    $lines | Out-File -FilePath $log -Encoding utf8
    $code = $LASTEXITCODE; $ErrorActionPreference = $prev
    if ($code -ne 0) { Write-Host "$name başarısız (log: $log)" -ForegroundColor Red; exit $code }
}
if (-not $SkipGpu) { Step "1_extract_bilge" @("scripts/extract_bilge.py") }
Step "2_evaluate" @("scripts/evaluate.py", "--method", "all")
Step "3_experiments" @("scripts/experiments/run_experiments.py")
Step "4_linkedin" @("scripts/experiments/linkedin.py")
Step "5_tests" @("-m", "pytest", "-q")
if ($Screenshots) {
    Write-Host "`n=== 6_screenshots ===" -ForegroundColor Cyan
    $st = Start-Process python -ArgumentList "-m streamlit run app.py --server.port 8599 --server.headless true" -PassThru -WindowStyle Hidden
    Start-Sleep -Seconds 12
    try { & python scripts/screenshots.py --url "http://localhost:8599/" --tag bilge } finally { Stop-Process -Id $st.Id -Force }
}
Write-Host "`nBitti. Rapor: docs\teknik_analiz.md · Carousel: docs\linkedin\carousel.pdf · Loglar: results\logs\" -ForegroundColor Green
