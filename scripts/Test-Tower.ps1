# Teste seguro: cria uma base DEMO nova, nunca a base de producao.
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw 'Testes falharam' }
    $db = "data/demo-$([guid]::NewGuid().ToString('N')).sqlite3"
    python -m tower --db $db --brain demo import-catalog examples/catalog.demo.json
    if ($LASTEXITCODE -ne 0) { throw 'Importacao falhou' }
    python -m tower --db $db --brain demo daily
    if ($LASTEXITCODE -ne 0) { throw 'Fila falhou' }
    python -m tower --db $db --brain demo drain
    if ($LASTEXITCODE -ne 0) { throw 'Execucao falhou' }
    Write-Host "Base demonstrativa: $db"
    Write-Host "Nenhuma publicacao, video ou chamada de IA paga."
} finally { Pop-Location }
