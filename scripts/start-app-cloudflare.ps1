param(
  [string]$Module,
  [string]$AppName = 'Enatega',
  [ValidateRange(1, 65535)]
  [int]$Port = 8000,
  [ValidateSet('MULTI', 'SINGLE', 'TOGGLE')]
  [string]$VendorMode = 'MULTI',
  [ValidateSet('true', 'false')]
  [string]$IsWeb = 'false',
  [ValidateSet('true', 'false')]
  [string]$IsAdmin = 'false',
  [switch]$BackendOnly
)

$ErrorActionPreference = 'Stop'
$script:isWebMode = $IsWeb -ieq 'true'
$script:isAdminMode = $IsAdmin -ieq 'true'
$repositoryRoot = Split-Path -Parent $PSScriptRoot
$backendDirectory = Join-Path $repositoryRoot 'backend'
$modules = @(
  'enatega-multivendor-app',
  'enatega-multivendor-rider',
  'enatega-multivendor-store',
  'enatega-multivendor-web',
  'enatega-multivendor-admin',
  'enatega-singlevendor-admin',
  'enatega-business-portal'
)
$script:activeTunnels = [System.Collections.Generic.List[object]]::new()

function Find-Cloudflared {
  $command = Get-Command cloudflared.exe -ErrorAction SilentlyContinue |
    Select-Object -First 1
  if (-not $command) {
    $command = Get-Command cloudflared -ErrorAction SilentlyContinue |
      Select-Object -First 1
  }
  if ($command) {
    return [string]$command.Source
  }

  foreach ($candidate in @(
      (Join-Path ${env:ProgramFiles(x86)} 'cloudflared\cloudflared.exe'),
      (Join-Path $env:ProgramFiles 'cloudflared\cloudflared.exe'),
      (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links\cloudflared.exe'),
      (Join-Path $env:LOCALAPPDATA 'Enatega\bin\cloudflared.exe')
    )) {
    if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) {
      return $candidate
    }
  }
  return $null
}

function Install-CloudflaredFromOfficialRelease {
  $architecture = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
  $assetArchitecture = switch ($architecture) {
    'X64' { 'amd64'; break }
    'Arm64' {
      Write-Warning 'Cloudflare no ofrece un binario ARM64 en su publicacion actual; se usara x64 mediante la emulacion de Windows.'
      'amd64'
      break
    }
    'X86' { '386'; break }
    default { throw "Arquitectura de Windows no compatible con cloudflared: $architecture." }
  }
  $assetName = "cloudflared-windows-$assetArchitecture.exe"
  $headers = @{
    Accept = 'application/vnd.github+json'
    'User-Agent' = 'Enatega-Windows-Launcher'
  }
  $release = Invoke-RestMethod `
    -Uri 'https://api.github.com/repos/cloudflare/cloudflared/releases/latest' `
    -Headers $headers -ErrorAction Stop
  $asset = $release.assets | Where-Object { $_.name -eq $assetName } | Select-Object -First 1
  if (-not $asset -or -not $asset.browser_download_url) {
    throw "La version oficial no incluye el archivo requerido: $assetName."
  }

  $installDirectory = Join-Path $env:LOCALAPPDATA 'Enatega\bin'
  $destination = Join-Path $installDirectory 'cloudflared.exe'
  $temporaryFile = Join-Path ([System.IO.Path]::GetTempPath()) "cloudflared-$([Guid]::NewGuid().ToString('N')).exe"
  try {
    Write-Host "Descargando cloudflared $($release.tag_name) desde la publicacion oficial de Cloudflare..."
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $temporaryFile -Headers @{
      'User-Agent' = 'Enatega-Windows-Launcher'
    } -ErrorAction Stop

    $signature = Get-AuthenticodeSignature -FilePath $temporaryFile
    if ($signature.Status -ne 'Valid' -or
      $signature.SignerCertificate.Subject -notmatch 'CN="?Cloudflare, Inc\.?"?') {
      throw 'La firma digital del archivo no es valida o no pertenece a Cloudflare, Inc.; se cancelo la instalacion.'
    }

    New-Item -ItemType Directory -Path $installDirectory -Force | Out-Null
    Move-Item -LiteralPath $temporaryFile -Destination $destination -Force
    return $destination
  } finally {
    if (Test-Path -LiteralPath $temporaryFile) {
      Remove-Item -LiteralPath $temporaryFile -Force
    }
  }
}

function Ensure-Cloudflared {
  $path = Find-Cloudflared
  if ($path) {
    return $path
  }

  $downloadPage = 'https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/'
  $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
  if ($winget) {
    Write-Host 'Cloudflared no esta instalado. Intentando instalarlo desde el catalogo oficial de WinGet...'
    $installOutput = @(& $winget.Source install --exact --id Cloudflare.cloudflared --silent --accept-source-agreements --accept-package-agreements 2>&1)
    $installExitCode = $LASTEXITCODE
    if ($installOutput) {
      $installOutput | ForEach-Object { Write-Host $_ }
    }
    if ($installExitCode -eq 0) {
      $path = Find-Cloudflared
      if ($path) {
        return $path
      }
    }
  }

  try {
    return Install-CloudflaredFromOfficialRelease
  } catch {
    Start-Process $downloadPage
    throw "No se pudo instalar cloudflared automaticamente. Se abrio la pagina oficial para instalarlo manualmente. Detalle: $($_.Exception.Message)"
  }
}

function Test-LocalPort {
  param([Parameter(Mandatory = $true)][int]$PortNumber)

  $client = [System.Net.Sockets.TcpClient]::new()
  try {
    $connection = $client.ConnectAsync('127.0.0.1', $PortNumber)
    try {
      [void]$connection.Wait(800)
    } catch {
    }
    return $client.Connected
  } finally {
    $client.Dispose()
  }
}

function Stop-ExistingEnategaBackend {
  param([Parameter(Mandatory = $true)][int]$PortNumber)

  if (-not (Test-LocalPort -PortNumber $PortNumber)) {
    return
  }

  $connections = @(
    Get-NetTCPConnection -LocalPort $PortNumber -State Listen -ErrorAction SilentlyContinue
  )
  $processIds = @(
    $connections |
      Select-Object -ExpandProperty OwningProcess -Unique
  )
  if ($processIds.Count -eq 0) {
    throw "El puerto $PortNumber esta ocupado, pero Windows no permitio identificar su proceso. Deten manualmente el servicio que lo usa y vuelve a iniciar."
  }

  $backendPython = [System.IO.Path]::GetFullPath(
    (Join-Path $backendDirectory '.venv\Scripts\python.exe')
  )
  $runserverPattern = '(?i)manage\.py["'']?\s+runserver\b.*(?:0\.0\.0\.0|127\.0\.0\.1|localhost):' +
    [regex]::Escape([string]$PortNumber) + '(?:\s|$)'
  $backendProcesses = @()
  $otherProcesses = @()
  foreach ($processId in $processIds) {
    $process = Get-CimInstance -ClassName Win32_Process `
      -Filter "ProcessId = $processId" -ErrorAction Stop
    $isEnategaBackend = $false
    if ($process -and $process.ExecutablePath -and $process.CommandLine) {
      $executablePath = [System.IO.Path]::GetFullPath($process.ExecutablePath)
      $isEnategaBackend =
        $executablePath -ieq $backendPython -and
        $process.CommandLine -match $runserverPattern
    }

    if ($isEnategaBackend) {
      $backendProcesses += $process
    } else {
      $otherProcesses += $process
    }
  }

  if ($otherProcesses.Count -gt 0 -or $backendProcesses.Count -ne 1) {
    $owners = @(
      foreach ($process in @($otherProcesses) + @($backendProcesses)) {
        if ($process) {
          "$($process.Name) (PID $($process.ProcessId))"
        }
      }
    ) -join ', '
    if (-not $owners) {
      $owners = 'proceso desconocido'
    }
    throw "El puerto $PortNumber esta ocupado por $owners. No se detuvo ningun proceso; cierra el servicio manualmente y vuelve a iniciar."
  }

  $backendProcess = $backendProcesses[0]
  Write-Warning "El backend local de Enatega (PID $($backendProcess.ProcessId)) ocupa el puerto $PortNumber. El modo Internet debe reiniciarlo para configurar el host y CORS del tunel."
  if ((Read-Host 'Escribe DETENER para cerrar solo ese backend y continuar') -cne 'DETENER') {
    throw 'Operacion cancelada. Deten el backend local con Ctrl+C o vuelve a iniciar el modo Internet.'
  }

  Stop-Process -Id $backendProcess.ProcessId -ErrorAction Stop
  for ($attempt = 0; $attempt -lt 20; $attempt++) {
    if (-not (Test-LocalPort -PortNumber $PortNumber)) {
      Write-Host 'Backend local detenido; se iniciara con la configuracion temporal de Internet.'
      return
    }
    Start-Sleep -Milliseconds 250
  }
  throw "El backend se detuvo, pero el puerto $PortNumber sigue ocupado. Deten manualmente el proceso restante y vuelve a iniciar."
}

function New-DjangoSecret {
  $bytes = New-Object byte[] 48
  $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try {
    $generator.GetBytes($bytes)
  } finally {
    $generator.Dispose()
  }
  return [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Read-TunnelOutput {
  param([string[]]$Paths)

  $output = [System.Collections.Generic.List[string]]::new()
  foreach ($path in $Paths) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
      continue
    }

    $readComplete = $false
    $lastReadError = $null
    for ($attempt = 0; $attempt -lt 5; $attempt++) {
      $stream = $null
      $reader = $null
      try {
        $stream = [System.IO.File]::Open(
          $path,
          [System.IO.FileMode]::Open,
          [System.IO.FileAccess]::Read,
          [System.IO.FileShare]::ReadWrite
        )
        $reader = [System.IO.StreamReader]::new(
          $stream,
          [System.Text.Encoding]::UTF8,
          $true
        )
        $output.Add($reader.ReadToEnd())
        $readComplete = $true
        break
      } catch [System.IO.IOException] {
        $lastReadError = $_.Exception
        if ($attempt -lt 4) {
          Start-Sleep -Milliseconds 100
        }
      } finally {
        if ($reader) {
          $reader.Dispose()
        } elseif ($stream) {
          $stream.Dispose()
        }
      }
    }

    if (-not $readComplete) {
      throw [System.IO.IOException]::new(
        "No se pudo leer el log '$path' porque sigue ocupado.",
        $lastReadError
      )
    }
  }

  return ($output -join [Environment]::NewLine)
}

function Start-QuickTunnel {
  param(
    [Parameter(Mandatory = $true)][string]$Name,
    [Parameter(Mandatory = $true)][int]$LocalPort
  )

  if ($script:cloudflaredPath -isnot [string] -or
    -not (Test-Path -LiteralPath $script:cloudflaredPath -PathType Leaf)) {
    throw 'No se resolvio una ruta valida al ejecutable cloudflared.'
  }

  $logName = "enatega-$Name-$([Guid]::NewGuid().ToString('N'))"
  $stdoutPath = Join-Path ([System.IO.Path]::GetTempPath()) "$logName.out.log"
  $stderrPath = Join-Path ([System.IO.Path]::GetTempPath()) "$logName.err.log"
  $process = Start-Process -FilePath $script:cloudflaredPath `
    -ArgumentList @('tunnel', '--url', "http://127.0.0.1:$LocalPort", '--no-autoupdate') `
    -RedirectStandardOutput $stdoutPath -RedirectStandardError $stderrPath `
    -WindowStyle Hidden -PassThru
  $tunnel = [pscustomobject]@{
    Name = $Name
    Process = $process
    Logs = @($stdoutPath, $stderrPath)
    Url = $null
  }
  [void]$script:activeTunnels.Add($tunnel)

  $lastLogReadError = $null
  for ($attempt = 0; $attempt -lt 60; $attempt++) {
    $process.Refresh()
    if ($process.HasExited) {
      break
    }
    try {
      $logs = Read-TunnelOutput -Paths $tunnel.Logs
    } catch [System.IO.IOException] {
      $lastLogReadError = $_.Exception
      Start-Sleep -Seconds 1
      continue
    }
    $match = [regex]::Match($logs, 'https://[a-zA-Z0-9-]+\.trycloudflare\.com')
    if ($match.Success) {
      $tunnel.Url = $match.Value
      return $tunnel
    }
    Start-Sleep -Seconds 1
  }

  $diagnosticsText = ''
  try {
    $diagnosticsText = Read-TunnelOutput -Paths $tunnel.Logs
  } catch [System.IO.IOException] {
    $lastLogReadError = $_.Exception
  }
  $diagnostics = ($diagnosticsText -split '\r?\n' |
    Select-Object -Last 12) -join [Environment]::NewLine
  if ($lastLogReadError) {
    $diagnostics += "`nNo se pudo leer completamente el log del tunel: $($lastLogReadError.Message)"
  }
  throw "No se pudo crear el tunel Cloudflare para $Name en 60 segundos.`n$diagnostics"
}

function Start-Backend {
  param([Parameter(Mandatory = $true)][string]$AllowedHost)

  $env:DJANGO_DEBUG = 'false'
  $env:DJANGO_SECRET_KEY = New-DjangoSecret
  $env:DJANGO_ALLOWED_HOSTS = "localhost,127.0.0.1,$AllowedHost"
  if ($script:frontendUrl) {
    $env:DJANGO_CORS_ALLOWED_ORIGINS = $script:frontendUrl
  } else {
    $env:DJANGO_CORS_ALLOWED_ORIGINS = ''
  }

  Write-Host 'Iniciando Django con depuracion desactivada y hosts permitidos limitados...'
  $process = Start-Process -FilePath $env:ComSpec `
    -ArgumentList @('/k', 'call start.bat') `
    -WorkingDirectory $backendDirectory -PassThru
  Wait-ForPort -PortNumber 8000 -Process $process -Description 'Backend Django' -TimeoutSeconds 900
}

function Wait-ForPort {
  param(
    [Parameter(Mandatory = $true)][int]$PortNumber,
    [Parameter(Mandatory = $true)][System.Diagnostics.Process]$Process,
    [Parameter(Mandatory = $true)][string]$Description,
    [int]$TimeoutSeconds = 300
  )

  $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
  $lastNotice = Get-Date
  while ((Get-Date) -lt $deadline) {
    $Process.Refresh()
    if ($Process.HasExited) {
      throw "$Description termino antes de abrir el puerto $PortNumber. Revisa su ventana."
    }
    if (Test-LocalPort -PortNumber $PortNumber) {
      return
    }
    if (((Get-Date) - $lastNotice).TotalSeconds -ge 30) {
      Write-Host "Esperando que $Description responda en localhost:$PortNumber..."
      $lastNotice = Get-Date
    }
    Start-Sleep -Seconds 2
  }
  throw "$Description no respondio en localhost:$PortNumber despues de $TimeoutSeconds segundos. Revisa su ventana."
}

function Install-ModuleDependencies {
  param([Parameter(Mandatory = $true)][string]$Directory)

  $runtime = if ($Directory -in @('enatega-multivendor-web', 'enatega-multivendor-admin', 'enatega-singlevendor-admin', 'enatega-business-portal')) {
    'next.cmd'
  } else {
    'expo.cmd'
  }
  $modulePath = Join-Path $repositoryRoot $Directory
  $runtimePath = Join-Path $modulePath "node_modules\.bin\$runtime"
  if (-not (Test-Path -LiteralPath $runtimePath)) {
    Write-Host "Instalando dependencias de $script:AppName con npm ci..."
    Push-Location $modulePath
    try {
      & npm ci
      if ($LASTEXITCODE -ne 0) {
        throw "npm ci termino con codigo $LASTEXITCODE."
      }
    } finally {
      Pop-Location
    }
  }
}

function Set-FrontendEnvironment {
  param([Parameter(Mandatory = $true)][string]$ApiUrl)

  $graphqlUrl = "$ApiUrl/graphql"
  $websocketUrl = $ApiUrl.Replace('https://', 'wss://') + '/graphql'
  $baseUrl = "$ApiUrl/"

  $env:NEXT_PUBLIC_SERVER_URL = $baseUrl
  $env:NEXT_PUBLIC_WS_SERVER_URL = $ApiUrl.Replace('https://', 'wss://') + '/'
  $env:NEXT_PUBLIC_MAPS_API_URL = $ApiUrl
  $env:NEXT_PUBLIC_SINGLE_VENDOR_SERVER_URL = $baseUrl
  $env:NEXT_PUBLIC_SINGLE_VENDOR_WS_SERVER_URL = $ApiUrl.Replace('https://', 'wss://') + '/'
  $env:NEXT_PUBLIC_SINGLE_VENDOR_REST_URL = $baseUrl
  if ($Module -eq 'enatega-business-portal') {
    $env:NEXT_PUBLIC_API_URL = $baseUrl
  }
  $env:NEXT_PUBLIC_VENDOR_MODE = if ($VendorMode -eq 'TOGGLE') { '' } else { $VendorMode }
  if ($VendorMode -eq 'SINGLE') {
    $env:NEXT_PUBLIC_SINGLE_VENDOR_ENABLED = 'true'
  } else {
    $env:NEXT_PUBLIC_SINGLE_VENDOR_ENABLED = 'false'
  }

  $env:EXPO_PUBLIC_GRAPHQL_URL = $graphqlUrl
  $env:EXPO_PUBLIC_WS_GRAPHQL_URL = $websocketUrl
  $env:EXPO_PUBLIC_SERVER_URL = $baseUrl
  $env:EXPO_PUBLIC_REST_URL = $baseUrl
  $env:EXPO_PUBLIC_MAPS_API_URL = $ApiUrl
  $env:EXPO_PUBLIC_SINGLE_VENDOR_GRAPHQL_URL = $graphqlUrl
  $env:EXPO_PUBLIC_SINGLE_VENDOR_WS_GRAPHQL_URL = $websocketUrl
  $env:EXPO_PUBLIC_SINGLE_VENDOR_REST_URL = $baseUrl
  $env:EXPO_PUBLIC_SINGLE_VENDOR_ENABLED = if ($VendorMode -eq 'SINGLE') { 'true' } else { 'false' }
  $env:ENATEGA_NEXT_ALLOWED_DEV_ORIGINS = ''
  if ($script:frontendUrl) {
    $env:ENATEGA_NEXT_ALLOWED_DEV_ORIGINS = ([uri]$script:frontendUrl).Host
  }
  if ($VendorMode -eq 'TOGGLE') {
    $env:EXPO_PUBLIC_VENDOR_MODE = ''
  } else {
    $env:EXPO_PUBLIC_VENDOR_MODE = $VendorMode
  }
}

function Start-Frontend {
  param(
    [Parameter(Mandatory = $true)][string]$Directory,
    [Parameter(Mandatory = $true)][int]$FrontendPort,
    [bool]$WebMode
  )

  $isNext = $Directory -in @('enatega-multivendor-web', 'enatega-multivendor-admin', 'enatega-singlevendor-admin', 'enatega-business-portal')
  if ($isNext) {
    $command = "npm run dev -- --port $FrontendPort"
  } elseif ($WebMode) {
    $command = "npm run web -- --port $FrontendPort"
  } else {
    $command = "npm start -- --dev-client --tunnel --port $FrontendPort"
  }

  Write-Host "Iniciando $script:AppName..."
  $process = Start-Process -FilePath $env:ComSpec `
    -ArgumentList @('/k', $command) `
    -WorkingDirectory (Join-Path $repositoryRoot $Directory) -PassThru
  Wait-ForPort -PortNumber $FrontendPort -Process $process -Description $script:AppName
}

if (-not $BackendOnly -and
  (-not (Get-Command node -ErrorAction SilentlyContinue) -or
    -not (Get-Command npm -ErrorAction SilentlyContinue))) {
  throw 'No se encontro Node.js/npm. Instala Node.js LTS y vuelve a intentarlo.'
}
if (-not $BackendOnly -and $Module -notin $modules) {
  throw "Modulo de Enatega no reconocido: $Module."
}
if (-not (Test-Path -LiteralPath (Join-Path $backendDirectory 'start.bat'))) {
  throw 'No se encontro backend\start.bat.'
}
Stop-ExistingEnategaBackend -PortNumber 8000
if (-not $BackendOnly -and (Test-LocalPort -PortNumber $Port)) {
  throw "El puerto $Port ya esta ocupado. Cierra primero la aplicacion local y vuelve a intentarlo."
}
if ($script:isAdminMode) {
  Write-Warning 'Vas a publicar un panel administrativo. Cualquier persona con la URL temporal podra abrirlo; Cloudflare Quick Tunnel no añade autenticacion.'
  if ((Read-Host 'Escribe PUBLICAR para confirmar la exposicion temporal') -cne 'PUBLICAR') {
    Write-Host 'Operacion cancelada; no se inicio ningun tunel.'
    exit 0
  }
}

$script:AppName = $AppName
$script:frontendUrl = $null
$script:cloudflaredPath = Ensure-Cloudflared
if (-not $BackendOnly) {
  Install-ModuleDependencies -Directory $Module
}

try {
  Write-Host 'Creando un tunel temporal para la API local...'
  $apiTunnel = Start-QuickTunnel -Name 'api' -LocalPort 8000
  $apiUrl = $apiTunnel.Url
  $apiHost = ([uri]$apiUrl).Host
  $apiWebSocketUrl = $apiUrl.Replace('https://', 'wss://') + '/graphql'
  Write-Host "URL temporal de la API: $apiUrl"
  Write-Host 'URLs para configurar la app movil (el lanzador las inyecta al iniciar Expo):'
  Write-Host "  EXPO_PUBLIC_GRAPHQL_URL=$apiUrl/graphql"
  Write-Host "  EXPO_PUBLIC_WS_GRAPHQL_URL=$apiWebSocketUrl"
  Write-Host "  EXPO_PUBLIC_SINGLE_VENDOR_GRAPHQL_URL=$apiUrl/graphql"
  Write-Host "  EXPO_PUBLIC_SINGLE_VENDOR_WS_GRAPHQL_URL=$apiWebSocketUrl"
  Write-Host "  EXPO_PUBLIC_MAPS_API_URL=$apiUrl"
  Write-Host 'El lanzador las configura en Expo automaticamente; no las copies a .env para esta sesion temporal.'

  if (-not $BackendOnly -and $script:isWebMode) {
    Write-Host "Creando un tunel temporal para $AppName en localhost:$Port..."
    $frontendTunnel = Start-QuickTunnel -Name 'app' -LocalPort $Port
    $script:frontendUrl = $frontendTunnel.Url
  }

  Set-FrontendEnvironment -ApiUrl $apiUrl
  Start-Backend -AllowedHost $apiHost

  if (-not $BackendOnly) {
    $frontendProcess = Start-Frontend -Directory $Module -FrontendPort $Port -WebMode $script:isWebMode
    Write-Host ''
    if ($script:isWebMode) {
      Write-Host "URL PUBLICA DE $AppName : $script:frontendUrl"
      Write-Host 'Comparte esta URL con las personas autorizadas; no compartas la URL de la API.'
      Start-Process $script:frontendUrl
    } else {
      Write-Host 'Expo Tunnel esta iniciando. El QR/enlace de la app aparecera en la ventana de Expo; no es la URL de la API.'
      Write-Host 'Comparte el QR/enlace de Expo con usuarios autorizados que ya tengan instalado el development build de esta app.'
    }
  } else {
    Write-Host ''
    Write-Host "API PUBLICA TEMPORAL: $apiUrl"
    Write-Host 'Comparte la URL solo con usuarios autorizados.'
  }

  Write-Host ''
  Write-Host 'El equipo, Django, Expo/Next y las ventanas de Cloudflare deben permanecer activos.'
  Write-Host 'No se modificaron los archivos .env; las URLs y la clave son temporales para esta ejecucion.'
  Write-Host 'Los paneles, otras apps y PostgreSQL no se publican.'
  Write-Host 'Deten Django y la app con Ctrl+C en sus ventanas; presiona Enter aqui para cerrar los tuneles.'
  [void](Read-Host 'Acceso temporal activo')
} finally {
  foreach ($tunnel in $script:activeTunnels) {
    $tunnel.Process.Refresh()
    if (-not $tunnel.Process.HasExited) {
      Stop-Process -Id $tunnel.Process.Id -Force
    }
    Remove-Item -LiteralPath $tunnel.Logs -Force -ErrorAction SilentlyContinue
  }
}
