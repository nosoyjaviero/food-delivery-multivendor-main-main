param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('customer', 'rider', 'store')]
  [string]$App,
  [ValidateSet('MULTI', 'SINGLE')]
  [string]$VendorMode = 'MULTI'
)

$ErrorActionPreference = 'Stop'

if ($App -ne 'customer' -and $VendorMode -ne 'MULTI') {
  Write-Error 'El modo monovendedor solo se admite para la app de cliente.'
  exit 1
}

$env:EXPO_PUBLIC_VENDOR_MODE = $VendorMode

$appDirectories = @{
  customer = 'enatega-multivendor-app'
  rider    = 'enatega-multivendor-rider'
  store    = 'enatega-multivendor-store'
}
$root = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$appDirectory = Join-Path $root $appDirectories[$App]
$issues = [System.Collections.Generic.List[string]]::new()

if (-not (Test-Path -LiteralPath (Join-Path $appDirectory 'package.json'))) {
  Write-Error "No se encontro el proyecto Expo '$appDirectory'."
  exit 1
}

$nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $nodeCommand -or -not $npmCommand) {
  $issues.Add('Instala Node.js LTS y npm; el lanzador puede instalar Node.js con winget.')
}

$drive = Get-PSDrive -Name (Split-Path -Qualifier $appDirectory).TrimEnd(':')
$freeSpaceGb = $drive.Free / 1GB
if ($freeSpaceGb -lt 12) {
  $issues.Add(('{0} solo tiene {1:N2} GB libres; libera al menos 12 GB antes de compilar para no dejar una compilacion incompleta.' -f $drive.Name, $freeSpaceGb))
}

$javaPath = $null
if ($env:JAVA_HOME) {
  $javaPath = Join-Path $env:JAVA_HOME 'bin\java.exe'
}
if (-not $javaPath -or -not (Test-Path -LiteralPath $javaPath)) {
  $javaCommand = Get-Command java.exe -ErrorAction SilentlyContinue
  if ($javaCommand) {
    $javaPath = $javaCommand.Source
  }
}

$javaHome = $null
if (-not $javaPath -or -not (Test-Path -LiteralPath $javaPath)) {
  $issues.Add('Falta un JDK 17. Instala JDK 17 y configura JAVA_HOME; Node/Expo no sustituyen Java.')
} else {
  $javaVersion = (& $javaPath -version 2>&1 | Out-String)
  if ($javaVersion -notmatch 'version "17(?:\.|")') {
    $issues.Add("El APK requiere JDK 17. Java detectado: $($javaVersion.Trim())")
  } else {
    $javaHome = Split-Path (Split-Path $javaPath -Parent) -Parent
    if (-not (Test-Path -LiteralPath (Join-Path $javaHome 'bin\javac.exe'))) {
      $issues.Add('Se encontro Java, pero no javac. Instala el JDK completo, no solo el JRE.')
    }
  }
}

$sdkCandidates = @(
  $env:ANDROID_SDK_ROOT,
  $env:ANDROID_HOME,
  (Join-Path $env:LOCALAPPDATA 'Android\Sdk')
) | Where-Object { $_ } | Select-Object -Unique
$sdkRoot = $sdkCandidates | Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Select-Object -First 1
if (-not $sdkRoot) {
  $issues.Add('Falta Android SDK. Instala Android Studio/SDK Manager y configura ANDROID_HOME y ANDROID_SDK_ROOT.')
} else {
  $requiredSdkPaths = @(
    'platforms\android-36\android.jar',
    'build-tools\36.0.0\aapt.exe',
    'build-tools\36.0.0\apksigner.bat',
    'platform-tools\adb.exe',
    'cmdline-tools\latest\bin\sdkmanager.bat'
  )
  foreach ($relativePath in $requiredSdkPaths) {
    if (-not (Test-Path -LiteralPath (Join-Path $sdkRoot $relativePath))) {
      $issues.Add("Falta Android SDK: $relativePath")
    }
  }
}

$expoCommand = Join-Path $appDirectory 'node_modules\.bin\expo.cmd'
if (
  $issues.Count -eq 0 -and
  -not (Test-Path -LiteralPath $expoCommand) -and
  (Test-Path -LiteralPath (Join-Path $appDirectory 'package-lock.json'))
) {
  Push-Location $appDirectory
  try {
    Write-Host 'Instalando las dependencias bloqueadas por package-lock.json con npm ci...'
    & $npmCommand.Source ci
    if ($LASTEXITCODE -ne 0) {
      $issues.Add("npm ci termino con codigo $LASTEXITCODE.")
    }
  } finally {
    Pop-Location
  }
}

if (-not (Test-Path -LiteralPath $expoCommand)) {
  $issues.Add('Faltan dependencias locales de Expo. Ejecuta npm ci en la carpeta de esta app y vuelve a intentar.')
}

$expoConfig = $null
if (Test-Path -LiteralPath $expoCommand) {
  Push-Location $appDirectory
  try {
    $configOutput = @(& $expoCommand config --type public --json 2>&1)
    if ($LASTEXITCODE -ne 0) {
      $configOutput | Select-Object -Last 20 | ForEach-Object { Write-Host $_ }
      $issues.Add('Expo no pudo cargar la configuracion publica. Revisa el error anterior; no se modifico ningun ID ni archivo.')
    } else {
      try {
        $expoConfig = ($configOutput -join [Environment]::NewLine) | ConvertFrom-Json -ErrorAction Stop
      } catch {
        $issues.Add("La configuracion Expo no devolvio JSON valido: $($_.Exception.Message)")
      }
    }

    $compatibilityOutput = @(& $expoCommand install --check 2>&1)
    if ($LASTEXITCODE -ne 0) {
      $compatibilityOutput | ForEach-Object { Write-Host $_ }
      $issues.Add('Las versiones de dependencias no coinciden con el SDK Expo. Revisa la lista anterior y actualiza con expo install --fix antes de compilar.')
    }
  } finally {
    Pop-Location
  }
}

if ($expoConfig) {
  Write-Host ''
  Write-Host "Expo: slug='$($expoConfig.slug)' owner='$($expoConfig.owner)' package='$($expoConfig.android.package)'"
  Write-Host "ID EAS actual: '$($expoConfig.extra.eas.projectId)'"
  Write-Host 'La compilacion local no inicia sesion en Expo y no necesita ese ID. No borres ni reemplaces el ID para corregir un APK local.'

  if (-not $expoConfig.android.package) {
    $issues.Add('Falta android.package en la configuracion Expo.')
  }

  $googleServicesFile = if ($App -eq 'customer' -and $VendorMode -eq 'SINGLE') {
    'google-services.singlevendor.json'
  } else {
    'google-services.json'
  }
  $googleServicesPath = Join-Path $appDirectory $googleServicesFile
  if (-not (Test-Path -LiteralPath $googleServicesPath)) {
    $issues.Add("Falta $googleServicesPath. Registra el package '$($expoConfig.android.package)' en Firebase, descarga su google-services.json y guardalo con ese nombre.")
  } else {
    try {
      $googleServices = Get-Content -LiteralPath $googleServicesPath -Raw | ConvertFrom-Json -ErrorAction Stop
      $firebasePackages = @(
        $googleServices.client | ForEach-Object {
          $_.client_info.android_client_info.package_name
        }
      )
      if ($expoConfig.android.package -notin $firebasePackages) {
        $issues.Add("google-services.json no contiene el package '$($expoConfig.android.package)'. Descarga la configuracion Firebase para esa app Android.")
      }
    } catch {
      $issues.Add("google-services.json no es JSON valido: $($_.Exception.Message)")
    }
  }
}

if ($issues.Count -gt 0) {
  Write-Host ''
  Write-Host 'No se inicio la compilacion. Corrige estos requisitos:'
  foreach ($issue in $issues) {
    Write-Host " - $issue"
  }
  if (-not $sdkRoot) {
    Write-Host ' En Android Studio instala Android SDK Platform 36, Build Tools 36.0.0, Platform Tools y Command-line Tools (latest).'
    Write-Host ' Acepta las licencias desde SDK Manager. Gradle indicara si hace falta una version especifica de NDK.'
  }
  exit 1
}

$env:JAVA_HOME = $javaHome
$env:ANDROID_HOME = $sdkRoot
$env:ANDROID_SDK_ROOT = $sdkRoot
$env:CMAKE_BUILD_PARALLEL_LEVEL = '2'

Push-Location $appDirectory
try {
  Write-Host ''
  Write-Host 'Preparando el proyecto Android con Expo sin borrar personalizaciones nativas...'
  & $expoCommand prebuild --platform android --no-install
  if ($LASTEXITCODE -ne 0) {
    Write-Error "Expo prebuild termino con codigo $LASTEXITCODE. Revisa los plugins y los archivos de configuracion indicados por Expo."
    exit 1
  }

  $gradleWrapper = Join-Path $appDirectory 'android\gradlew.bat'
  if (-not (Test-Path -LiteralPath $gradleWrapper)) {
    Write-Error 'Expo termino, pero no genero android\gradlew.bat.'
    exit 1
  }

  Push-Location (Join-Path $appDirectory 'android')
  try {
    Write-Host 'Compilando APK standalone de pruebas (release, sin EAS)...'
    $gradleArguments = @(
      'assembleRelease',
      '--no-daemon',
      '--no-parallel',
      '--max-workers=2',
      '-Dorg.gradle.jvmargs=-Xmx3072m -XX:MaxMetaspaceSize=768m'
    )
    & $gradleWrapper @gradleArguments
    if ($LASTEXITCODE -ne 0) {
      Write-Error "Gradle termino con codigo $LASTEXITCODE. No se declaro exitoso ni se borro la salida para que puedas revisar el error."
      exit 1
    }
  } finally {
    Pop-Location
  }

  $apkDirectory = Join-Path $appDirectory 'android\app\build\outputs\apk\release'
  $apkPath = Join-Path $apkDirectory 'app-release.apk'
  if (-not (Test-Path -LiteralPath $apkPath -PathType Leaf)) {
    $apkPath = Join-Path $apkDirectory 'app-release-unsigned.apk'
  }
  if (-not (Test-Path -LiteralPath $apkPath -PathType Leaf)) {
    Write-Error "Gradle termino, pero no se encontro el APK esperado en '$apkDirectory'."
    exit 1
  }

  $apksigner = Join-Path $sdkRoot 'build-tools\36.0.0\apksigner.bat'
  & $apksigner verify --verbose $apkPath
  if ($LASTEXITCODE -ne 0) {
    Write-Error "Se genero '$apkPath', pero no paso la verificacion de firma y no se puede marcar como instalable."
    exit 1
  }

  $aapt = Join-Path $sdkRoot 'build-tools\36.0.0\aapt.exe'
  $badging = @(& $aapt dump badging $apkPath)
  if ($LASTEXITCODE -ne 0 -or -not ($badging -match [regex]::Escape("name='$($expoConfig.android.package)'"))) {
    Write-Error "El APK no reporto el package Android esperado '$($expoConfig.android.package)'."
    exit 1
  }

  $apk = Get-Item -LiteralPath $apkPath
  $apkName = switch ($App) {
    'customer' {
      if ($VendorMode -eq 'SINGLE') {
        'enatega-customer-monovendor.apk'
      } else {
        'enatega-customer-multivendor.apk'
      }
    }
    'rider' { 'enatega-rider.apk' }
    'store' { 'enatega-store.apk' }
  }
  $apkOutputDirectory = Join-Path $root 'generated-apks'
  New-Item -ItemType Directory -Path $apkOutputDirectory -Force | Out-Null
  $apkOutputPath = Join-Path $apkOutputDirectory $apkName
  Copy-Item -LiteralPath $apkPath -Destination $apkOutputPath -Force

  Write-Host ''
  Write-Host "APK firmado y verificado: $($apk.FullName)"
  Write-Host "Copia independiente: $apkOutputPath"
  Write-Host ('Tamano: {0:N0} MB' -f ($apk.Length / 1MB))
  Write-Host 'Es una compilacion local para instalar/probar; no es una firma de publicacion para Google Play.'
  Write-Host 'Si una app debe usar el backend local, configura su URL con la IP LAN de esta PC; 127.0.0.1 del telefono no es esta computadora.'
} finally {
  Pop-Location
}
