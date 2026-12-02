param([switch]$Installer, [switch]$Public, [switch]$TestInstaller,
      [string]$CertificateThumbprint, [string]$TimestampUrl, [string]$SupportUrl)
$ErrorActionPreference = 'Stop'
# Run from anywhere: everything below works from the repository root.
$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
Set-Location -LiteralPath $root
$runtime = Join-Path $root '.venv\Scripts\python.exe'
$releaseVersion = (Get-Content -Raw VERSION).Trim()
if ([Environment]::OSVersion.Platform -ne 'Win32NT') { throw 'La construction .exe doit se faire sur Windows.' }
if ($releaseVersion -notmatch '^\d+\.\d+\.\d+$') { throw 'VERSION invalide.' }
if ($TestInstaller -and (!$Installer -or $Public)) { throw '-TestInstaller exige -Installer, sans -Public.' }
$defines = @("/DAppVer=$releaseVersion")
if ($TestInstaller) { $defines += '/DTestInstall' }
function Assert-Success { if ($LASTEXITCODE -ne 0) { throw "Echec de construction ($LASTEXITCODE)" } }
if ($Installer) {
    $compiler = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    $compilerPath = if ($compiler) { $compiler.Source } else { "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" }
    if (!(Test-Path -LiteralPath $compilerPath)) { $compilerPath = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe" }
    if (!(Test-Path -LiteralPath $compilerPath)) { throw 'Installer Inno Setup 6 avant la construction.' }
}
if ($Public) {
    if (!$Installer -or $CertificateThumbprint -notmatch '^[A-Fa-f0-9]{40}$' -or $TimestampUrl -notmatch '^https?://[^\s"$]+$' -or $SupportUrl -notmatch '^https://[^\s"]+$') { throw 'Signature, horodatage et URL HTTPS de support requis pour la publication.' }
    $signer = (Get-Command signtool.exe).Source
    $certificate = Get-ChildItem Cert:\CurrentUser\My, Cert:\LocalMachine\My |
        Where-Object { $_.Thumbprint -eq $CertificateThumbprint -and $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) }
    if (!$certificate) { throw 'Certificat de signature valide avec clé privée introuvable.' }
    $defines += "/DPublicBuild"
    # Inno signs Setup, its temporary copies and the uninstaller with this tool.
    $defines += ('/Sswiftclick=$q{0}$q sign /sha1 {1} /fd SHA256 /tr $q{2}$q /td SHA256 $f' -f $signer, $CertificateThumbprint, $TimestampUrl)
}
if (!(Test-Path -LiteralPath $runtime)) {
    & py -3.12 -m venv .venv
    Assert-Success
    & $runtime -m pip install -r requirements\windows.lock.txt
    Assert-Success
}
& $runtime release/prepare.py
Assert-Success
& $runtime release/notices.py
Assert-Success
& $runtime -m unittest discover -s tests -t . -v
Assert-Success
& $runtime -m PyInstaller --clean --noconfirm release\SwiftClick.spec
Assert-Success
function Sign-Artifact($file) {
    & $signer sign /sha1 $CertificateThumbprint /fd SHA256 /tr $TimestampUrl /td SHA256 $file
    Assert-Success
    & $signer verify /pa $file
    Assert-Success
}
if ($Public) { Sign-Artifact 'dist/SwiftClick/SwiftClick.exe'; Sign-Artifact 'dist/SwiftClick/SwiftClickAccess.exe' }
if ($Installer) {
    & $compilerPath @defines release\windows\SwiftClick.iss
    Assert-Success
    if ($TestInstaller) { return }
    if ($Public) {
        & $signer verify /pa "dist/SwiftClick-$releaseVersion-Setup.exe"
        Assert-Success
    }
    $artifactArgs = @()
    if ($Public) { $artifactArgs += '--signed' }
    & $runtime release/artifacts.py @artifactArgs
    Assert-Success
    $pageArgs = @()
    if ($SupportUrl) { $pageArgs = @('--support-url', $SupportUrl) }
    & $runtime release/download_page.py @pageArgs
    Assert-Success
}
