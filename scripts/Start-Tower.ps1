# Executa somente a parte escolhida, sem instalar nada nem alterar o n8n.
param(
    [ValidateSet('demo','ollama')][string]$Brain='demo',
    [ValidateSet('doctor','worker','api')][string]$Role='doctor',
    [string]$Model='qwen2.5:1.5b',
    [string]$Database='',
    [switch]$Daily
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    if (-not $Database) {
        if ($Brain -eq 'demo') { $Database='data/demo.sqlite3' }
        else { $Database='data/real.sqlite3' }
    }
    if ($Role -eq 'doctor') {
        python -m tower --db $Database --brain $Brain --model $Model doctor
    } elseif ($Role -eq 'worker') {
        if ($Daily) { python -m tower --db $Database --brain $Brain --model $Model worker --daily }
        else { python -m tower --db $Database --brain $Brain --model $Model worker }
    } else {
        if (-not $env:TOWER_TOKEN -or $env:TOWER_TOKEN.Length -lt 32) {
            throw 'Defina TOWER_TOKEN (token privado aleatorio de pelo menos 32 caracteres).'
        }
        python -m tower --db $Database --brain $Brain --model $Model serve
    }
    if ($LASTEXITCODE -ne 0) { throw "Tower retornou $LASTEXITCODE" }
} finally { Pop-Location }
