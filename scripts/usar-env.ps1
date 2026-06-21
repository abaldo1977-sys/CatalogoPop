param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string]$Perfil
)

$ErrorActionPreference = 'Stop'

$repoRoot = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')
$secretosRoot = 'C:\Users\Javo\_LocalSecrets\Sistema_Gestion_POP'
$origen = Join-Path $secretosRoot "$Perfil.env"
$destino = Join-Path $repoRoot '.env'

if (-not (Test-Path -LiteralPath $secretosRoot -PathType Container)) {
    throw "No existe la carpeta de secretos locales: $secretosRoot"
}

if (-not (Test-Path -LiteralPath $origen -PathType Leaf)) {
    $perfilesDisponibles = Get-ChildItem -LiteralPath $secretosRoot -Filter '*.env' -File |
        Where-Object { $_.Name -notlike '*.template.env' } |
        ForEach-Object { [System.IO.Path]::GetFileNameWithoutExtension($_.Name) }

    $mensaje = "No existe el perfil '$Perfil'. Archivo esperado: $origen"
    if ($perfilesDisponibles) {
        $mensaje += "`nPerfiles disponibles: $($perfilesDisponibles -join ', ')"
    }

    throw $mensaje
}

Copy-Item -LiteralPath $origen -Destination $destino -Force

Write-Host "Entorno activo: $Perfil"
Write-Host "Origen: $origen"
Write-Host "Destino: $destino"
Write-Host "Contenido del .env no mostrado por seguridad."
