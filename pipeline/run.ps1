# PowerShell equivalent to orchestrate execution of all five cameras sequentially on Windows

$VideoDir = if ($args[0]) { $args[0] } else { "." }
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "APEX STORE INTELLIGENCE SYSTEM - DETECT PIPELINE INITIALIZATION" -ForegroundColor Cyan
Write-Host "Store: ST1008 (Brigade Road, Bangalore)" -ForegroundColor Cyan
Write-Host "Target Video Directory: $VideoDir" -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

# Clean any old events logs to ensure test idempotency
if (Test-Path "events.jsonl") {
    Remove-Item "events.jsonl" -Force
    Write-Host "Cleared old events.jsonl log." -ForegroundColor Yellow
}

# Process all 5 CCTV clips sequentially
# CAM_3: Entry/Exit Threshold
Write-Host "Processing CAM_3 (Entry/Exit Threshold)..." -ForegroundColor Green
python pipeline/detect.py CAM_3 "$VideoDir/CAM 3.mp4"

# CAM_1: Skincare floor zone
Write-Host "Processing CAM_1 (Floor Skincare)..." -ForegroundColor Green
python pipeline/detect.py CAM_1 "$VideoDir/CAM 1.mp4"

# CAM_2: Makeup floor zone
Write-Host "Processing CAM_2 (Floor Makeup)..." -ForegroundColor Green
python pipeline/detect.py CAM_2 "$VideoDir/CAM 2.mp4"

# CAM_4: Stock room (Staff room hard-rule)
Write-Host "Processing CAM_4 (Stock Room / Staff)..." -ForegroundColor Green
python pipeline/detect.py CAM_4 "$VideoDir/CAM 4.mp4"

# CAM_5: Billing Counter
Write-Host "Processing CAM_5 (Billing Counter)..." -ForegroundColor Green
python pipeline/detect.py CAM_5 "$VideoDir/CAM 5.mp4"

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "PROCESSED ALL FEEDS. Canonical events saved in events.jsonl." -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan
