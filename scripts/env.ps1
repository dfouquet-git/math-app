# Charge monku.local.env (paramètres de ce poste, ignorés par git) dans la session PowerShell.
#
#   powershell -ExecutionPolicy Bypass -File .\scripts\env.ps1 -Install   # une fois, depuis le dossier du projet : enregistre MONKU_DIR pour ton compte Windows,
#                                  # pour que les commandes du guide marchent dans toute nouvelle fenêtre PowerShell
#   (si les scripts sont autorisés)  . "$env:MONKU_DIR\scripts\env.ps1"   # charge toutes les valeurs dans la session en cours et va dans le projet
param([switch]$Install)

$root = Split-Path $PSScriptRoot -Parent
$file = Join-Path $root "monku.local.env"
if (-not (Test-Path $file)) {
    Copy-Item (Join-Path $root "monku.local.env.example") $file
    Write-Host "monku.local.env créé à partir du modèle : vérifie les valeurs ($file)."
}
foreach ($line in Get-Content $file -Encoding UTF8) {
    if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$' -and $Matches[2] -ne '') {
        Set-Item "Env:$($Matches[1])" ($Matches[2].Trim('"', "'"))
    }
}
if (-not $env:MONKU_DIR -or -not (Test-Path (Join-Path $env:MONKU_DIR "app\main.py"))) {
    $env:MONKU_DIR = $root          # valeur absente ou erronée : le dossier de ce script fait foi
}
if ($Install) {
    [Environment]::SetEnvironmentVariable("MONKU_DIR", $env:MONKU_DIR, "User")
    Write-Host "MONKU_DIR = $env:MONKU_DIR enregistré pour ton compte (ouvre une nouvelle fenêtre PowerShell)."
}
Set-Location $env:MONKU_DIR
