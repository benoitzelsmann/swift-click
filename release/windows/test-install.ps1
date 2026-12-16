param([Parameter(Mandatory=$true)][string]$InstallerPath)
$ErrorActionPreference = 'Stop'
if (!('SwiftClickInstallDpi' -as [type])) {
    Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class SwiftClickInstallDpi {
    [DllImport("user32.dll")] static extern IntPtr GetWindowDpiAwarenessContext(IntPtr hwnd);
    [DllImport("user32.dll")] [return: MarshalAs(UnmanagedType.Bool)]
    static extern bool AreDpiAwarenessContextsEqual(IntPtr a, IntPtr b);
    public static bool IsPerMonitorV2(IntPtr hwnd) {
        return AreDpiAwarenessContextsEqual(GetWindowDpiAwarenessContext(hwnd), new IntPtr(-4));
    }
}
'@
}
$workspace = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$installer = (Resolve-Path -LiteralPath $InstallerPath).Path
if ((Split-Path -Leaf $installer) -notmatch '^SwiftClick-\d+\.\d+\.\d+-InstallerTest\.exe$') {
    throw 'Utiliser uniquement le paquet isolé produit avec -TestInstaller.'
}
$runDir = Join-Path $workspace ('artifacts\install-test-' + [guid]::NewGuid().ToString('N'))
$target = Join-Path $runDir 'application'
$data = Join-Path $runDir 'user-data'
$registry = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\SwiftClick.InstallerTest_is1'
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'Swift Click Installer Test.lnk'
$desktopShortcut = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Swift Click Installer Test.lnk'
if (Test-Path -LiteralPath $registry) { throw 'Un essai précédent est encore installé. Le désinstaller avant de relancer.' }
New-Item -ItemType Directory -Path $data -Force | Out-Null
Set-Content -LiteralPath (Join-Path $data 'keep.txt') -Value 'Réglages utilisateur à conserver' -Encoding UTF8
$buttons = @{}
foreach ($key in @('a', 'b', 'y', 'z', 'plus')) {
    $buttons[$key] = @{short='volume_up'; long='media_play_pause'; hold='volume_down'}
}
$configuration = @{schema=2; address=''; idle_recovery_s=45; buttons=$buttons; positions=@{}} | ConvertTo-Json -Depth 6
[IO.File]::WriteAllText((Join-Path $data 'controller.json'), $configuration, (New-Object Text.UTF8Encoding($false)))

function Run-Setup($exe, $parameters) {
    $process = Start-Process -FilePath $exe -ArgumentList $parameters -WindowStyle Hidden -PassThru
    if (!$process.WaitForExit(60000)) { throw "Délai dépassé : $exe" }
    if ($process.ExitCode -ne 0) { throw "Installation échouée ($($process.ExitCode)) : $exe" }
}

function Start-TestApp {
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = Join-Path $target 'SwiftClick.exe'
    $info.WorkingDirectory = $target
    $info.UseShellExecute = $false
    $info.EnvironmentVariables['SWIFT_CLICK_DATA_DIR'] = $data
    $info.EnvironmentVariables['PATH'] = [Environment]::GetFolderPath('System')
    foreach ($variable in @('QT_QPA_PLATFORM', 'QT_PLUGIN_PATH', 'QML2_IMPORT_PATH', 'PYTHONPATH', 'PYTHONHOME', 'VIRTUAL_ENV')) {
        [void]$info.EnvironmentVariables.Remove($variable)
    }
    $app = [System.Diagnostics.Process]::Start($info)
    $ready = $false
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Milliseconds 250
        $app.Refresh()
        if ($app.HasExited) { throw "L'application installée s'est arrêtée ($($app.ExitCode))." }
        if ($app.MainWindowTitle -like 'Swift Click*' -and $app.Responding) { $ready = $true; break }
    }
    if (!$ready) { throw "La fenêtre installée n'est pas prête." }
    if (![SwiftClickInstallDpi]::IsPerMonitorV2($app.MainWindowHandle)) {
        throw 'The installed window is not Per-Monitor V2 DPI aware.'
    }
    return $app
}

$app = $null
try {
    Run-Setup $installer @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/TASKS="desktopicon"', ('/DIR="{0}"' -f $target), ('/LOG="{0}"' -f (Join-Path $runDir 'install.log')))
    if (!(Test-Path -LiteralPath $registry) -or !(Test-Path -LiteralPath $shortcut) -or !(Test-Path -LiteralPath $desktopShortcut)) { throw 'Inscription Windows ou raccourci absent.' }
    $app = Start-TestApp
    Start-Sleep -Seconds 1
    $config = Join-Path $data 'controller.json'
    $migrated = Get-Content -Raw -LiteralPath $config | ConvertFrom-Json
    # The settings must reach the schema this build writes (CURRENT_SCHEMA in swift_click/core/settings.py).
    $settingsSource = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot '..\..\swift_click\core\settings.py')
    $schema = [int]([regex]::Match($settingsSource, '(?m)^CURRENT_SCHEMA\s*=\s*(\d+)').Groups[1].Value)
    if ($schema -lt 2 -or $migrated.schema -ne $schema -or !(Test-Path -LiteralPath (Join-Path $data 'controller.pre-v3.json'))) { throw "Migration 1.0 vers le schéma $schema ou sauvegarde absente." }
    foreach ($key in @('a','b','y','z','plus')) {
        if ($migrated.buttons.$key.short -ne 'volume_up' -or $migrated.buttons.$key.long -ne 'media_play_pause' -or
            $migrated.buttons.$key.hold -ne 'volume_down' -or $migrated.buttons.$key.double -ne 'none' -or
            $migrated.enabled.$key.double -ne $false -or $migrated.enabled.$key.long -ne $true -or $migrated.enabled.$key.hold -ne $true) {
            throw 'Les affectations 1.0 ne sont pas conservées.'
        }
    }
    $before = if (Test-Path -LiteralPath $config) { (Get-FileHash -LiteralPath $config).Hash } else { $null }
    # Exercise the real upgrade with a running app and a stale private runtime file.
    $stale = Join-Path $target '_internal\obsolete-install-test.txt'
    Set-Content -LiteralPath $stale -Value 'obsolete'
    Run-Setup $installer @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/LOG="{0}"' -f (Join-Path $runDir 'upgrade.log')))
    if (!$app.WaitForExit(1000)) { throw "La mise à jour n'a pas fermé l'application normalement." }
    if (Test-Path -LiteralPath $stale) { throw 'Ancien fichier du runtime non nettoyé.' }
    if ($before -and (Get-FileHash -LiteralPath $config).Hash -ne $before) { throw 'La mise à jour a modifié la configuration.' }
    $app = Start-TestApp
    Run-Setup (Join-Path $target 'unins000.exe') @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/LOG="{0}"' -f (Join-Path $runDir 'uninstall.log')))
    if (!$app.WaitForExit(1000)) { throw "La désinstallation n'a pas fermé l'application normalement." }
    if ((Test-Path -LiteralPath (Join-Path $target 'SwiftClick.exe')) -or (Test-Path -LiteralPath $registry) -or (Test-Path -LiteralPath $shortcut) -or (Test-Path -LiteralPath $desktopShortcut)) { throw 'Désinstallation incomplète.' }
    if (!(Test-Path -LiteralPath (Join-Path $data 'keep.txt'))) { throw 'Données utilisateur supprimées.' }
    if ((Get-FileHash -LiteralPath $config).Hash -ne $before) { throw 'Configuration modifiée par la désinstallation.' }
    Write-Output "Installation, ouverture, mise à niveau en cours d'exécution et désinstallation validées. Journaux : $runDir"
} finally {
    if ($app -and !$app.HasExited) {
        [void]$app.CloseMainWindow()
        [void]$app.WaitForExit(35000)
    }
}
