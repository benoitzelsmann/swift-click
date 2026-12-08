<#
.SYNOPSIS
  Package the frozen Windows build (dist\SwiftClick) as an MSIX for the Microsoft Store.

.DESCRIPTION
  The Store re-signs the package with Microsoft's certificate: no code-signing
  certificate is needed. The identity (Name, Publisher, PublisherDisplayName) must
  match Partner Center > the app > Product identity, and is read from
  release\windows\msix\identity.json (see identity.example.json), with DisplayName:
  the app name reserved in Partner Center ("Swift Click" is taken by another app).

  -Build      runs build.ps1 first (tests + PyInstaller), as for the installer.
  -Register   registers the unpacked layout for a local test instead of producing a
              .msix (needs Windows Developer Mode). Remove it with
              Get-AppxPackage *SwiftClick* | Remove-AppxPackage
  -LocalTest  uses a throwaway identity when identity.json does not exist yet. The
              result is for local tests only: the Store rejects it.

.EXAMPLE
  .\release\windows\build-msix.ps1 -Build
  .\release\windows\build-msix.ps1 -LocalTest -Register
#>
param([switch]$Build, [switch]$Register, [switch]$LocalTest)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $root
function Assert-Success($what) { if ($LASTEXITCODE -ne 0) { throw "$what a echoue ($LASTEXITCODE)" } }

$version = (Get-Content -Raw VERSION).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'VERSION invalide.' }
# The Store reserves the fourth number: it must stay 0.
$packageVersion = "$version.0"

$identityFile = Join-Path $root 'release\windows\msix\identity.json'
if (Test-Path -LiteralPath $identityFile) {
    # UTF-8 explicitly: Windows PowerShell 5.1 would read accents (Benoît) as ANSI.
    $identity = Get-Content -Raw -Encoding UTF8 -LiteralPath $identityFile | ConvertFrom-Json
} elseif ($LocalTest) {
    $identity = [pscustomobject]@{ IdentityName = 'SwiftClick.LocalTest'; Publisher = 'CN=SwiftClickLocalTest'; PublisherDisplayName = 'Swift Click local test'; DisplayName = 'Swift Click' }
    Write-Warning 'Identite de test : ce paquet ne peut pas etre envoye au Store.'
} else {
    throw "Copiez release\windows\msix\identity.example.json en identity.json avec les valeurs de Partner Center (Identite du produit), ou ajoutez -LocalTest."
}
foreach ($field in 'IdentityName', 'Publisher', 'PublisherDisplayName', 'DisplayName') {
    if ([string]::IsNullOrWhiteSpace($identity.$field)) { throw "identity.json : $field manquant." }
}

if ($Build) {
    & (Join-Path $PSScriptRoot 'build.ps1')
    if (!$?) { throw 'build.ps1 a echoue.' }
}
$frozen = Join-Path $root 'dist\SwiftClick'
if (!(Test-Path -LiteralPath (Join-Path $frozen 'SwiftClick.exe'))) { throw 'dist\SwiftClick\SwiftClick.exe introuvable : lancez build.ps1 (ou ajoutez -Build).' }
$builtVersion = (Get-Content -Raw -LiteralPath (Join-Path $frozen '_internal\swift_click\resources\VERSION')).Trim()
if ($builtVersion -ne $version) { throw "dist\SwiftClick contient la version $builtVersion, VERSION indique $version : reconstruisez (-Build)." }

# Windows SDK tools (installed on GitHub's windows-latest runners too).
$sdkBin = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\makeappx.exe" -ErrorAction SilentlyContinue |
    Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
if (!$sdkBin) { throw 'Windows SDK introuvable (MakeAppx.exe). Installez le Windows 10/11 SDK.' }
$makeappx = $sdkBin.FullName
$makepri = Join-Path $sdkBin.DirectoryName 'makepri.exe'
$python = Join-Path $root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) { $python = (Get-Command python).Source }

$work = Join-Path $root 'build\msix'
$layout = Join-Path $work 'layout'
$priRoot = Join-Path $work 'pri'
if ($Register) {
    # A registered layout must not be deleted while Windows uses it.
    Get-AppxPackage -Name $identity.IdentityName | Remove-AppxPackage
}
if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
New-Item -ItemType Directory -Force -Path $layout, $priRoot | Out-Null

# Same files as the Inno Setup installer puts in {app}, except INSTALLATION.md (Setup.exe and
# SmartScreen steps do not apply to a Store install).
Copy-Item -Path (Join-Path $frozen '*') -Destination $layout -Recurse
Copy-Item -LiteralPath 'dist\notices' -Destination (Join-Path $layout 'notices') -Recurse
Copy-Item -LiteralPath 'LICENSE' -Destination (Join-Path $layout 'LICENSE.txt')
Copy-Item -LiteralPath 'docs\PRIVACY.md' -Destination $layout

# Logos, then resources.pri indexed from a folder holding only the logos and the
# manifest, so MakePri does not index the whole Python runtime.
& $python release\windows\msix\assets.py (Join-Path $priRoot 'Assets')
Assert-Success 'La generation des logos'
function Escape-Xml($text) { [System.Security.SecurityElement]::Escape($text) }
$manifest = (Get-Content -Raw -Encoding UTF8 -LiteralPath 'release\windows\msix\AppxManifest.xml').
    Replace('{{IdentityName}}', (Escape-Xml $identity.IdentityName)).
    Replace('{{Publisher}}', (Escape-Xml $identity.Publisher)).
    Replace('{{PublisherDisplayName}}', (Escape-Xml $identity.PublisherDisplayName)).
    Replace('{{DisplayName}}', (Escape-Xml $identity.DisplayName)).
    Replace('{{Version}}', $packageVersion)
if ($manifest -match '\{\{') { throw 'Valeur non remplacee dans AppxManifest.xml.' }
$utf8 = New-Object System.Text.UTF8Encoding $false
[IO.File]::WriteAllText((Join-Path $priRoot 'AppxManifest.xml'), $manifest, $utf8)
$priConfig = Join-Path $work 'priconfig.xml'
& $makepri createconfig /cf $priConfig /dq en-US_fr-FR /pv 10.0.0 /o | Out-Null
Assert-Success 'MakePri createconfig'
# One package holds every scale: keep all logos in resources.pri instead of the
# resources.scale-NNN.pri files meant for bundles.
$config = [xml](Get-Content -Raw -LiteralPath $priConfig)
$config.resources.SelectNodes('packaging') | ForEach-Object { [void]$config.resources.RemoveChild($_) }
$config.Save($priConfig)
& $makepri new /pr $priRoot /cf $priConfig /mn (Join-Path $priRoot 'AppxManifest.xml') /of (Join-Path $layout 'resources.pri') /o | Out-Null
Assert-Success 'MakePri new'
Copy-Item -LiteralPath (Join-Path $priRoot 'Assets') -Destination (Join-Path $layout 'Assets') -Recurse
Copy-Item -LiteralPath (Join-Path $priRoot 'AppxManifest.xml') -Destination $layout

if ($Register) {
    Add-AppxPackage -Register (Join-Path $layout 'AppxManifest.xml')
    Write-Host "Swift Click $packageVersion enregistre depuis $layout : lancez-le depuis le menu Demarrer."
    return
}
$package = Join-Path $root "dist\SwiftClick-$version-Store.msix"
& $makeappx pack /d $layout /p $package /o | Where-Object { $_ -notmatch '^\s*$|^Processing ' }
Assert-Success 'MakeAppx pack'
Write-Host "Paquet Store : $package"
