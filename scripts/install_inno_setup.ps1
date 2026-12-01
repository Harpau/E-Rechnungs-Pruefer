[CmdletBinding()]
param(
    [string]$InstallDirectory = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$InnoSetupVersion = "7.0.2"
$InstallerFileName = "innosetup-$InnoSetupVersion-x64.exe"
$InstallerUrl = "https://github.com/jrsoftware/issrc/releases/download/is-7_0_2/$InstallerFileName"
$ExpectedInstallerSha256 = "5ad54ca3def786f8f4212552e54cc6d8d61329e2d24a1cfee0571d42c2684ff1"
$ExpectedCompilerSha256 = "0ff6140d641f84b64204a2c4d52207c6fc437c9f4db8779c83083d84f7e3d70d"

if (-not $IsWindows) {
    throw "Inno Setup kann nur unter Windows installiert werden."
}

if (-not $InstallDirectory) {
    if ($env:EINVOICE_INNO_SETUP_COMPILER) {
        $InstallDirectory = Split-Path -Parent $env:EINVOICE_INNO_SETUP_COMPILER
    } elseif ($env:RUNNER_TEMP) {
        $InstallDirectory = Join-Path $env:RUNNER_TEMP "inno-setup-$InnoSetupVersion"
    } else {
        $InstallDirectory = Join-Path $ProjectRoot ".cache\windows-build-tools\inno-setup-$InnoSetupVersion"
    }
}

$InstallDirectory = [System.IO.Path]::GetFullPath($InstallDirectory)
$CompilerPath = Join-Path $InstallDirectory "ISCC.exe"
if ($env:EINVOICE_INNO_SETUP_COMPILER) {
    $ConfiguredCompilerPath = [System.IO.Path]::GetFullPath($env:EINVOICE_INNO_SETUP_COMPILER)
    if (-not $CompilerPath.Equals($ConfiguredCompilerPath, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Installationsziel und EINVOICE_INNO_SETUP_COMPILER bezeichnen nicht denselben Compiler."
    }
}

function Get-Sha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Assert-CompilerHash {
    if (-not (Test-Path -LiteralPath $CompilerPath -PathType Leaf)) {
        throw "Der erwartete Inno-Setup-Compiler fehlt: $CompilerPath"
    }
    $ActualCompilerSha256 = Get-Sha256 $CompilerPath
    if ($ActualCompilerSha256 -ne $ExpectedCompilerSha256) {
        throw "Der Inno-Setup-Compiler entspricht nicht dem festgeschriebenen Inno Setup $InnoSetupVersion x64."
    }
}

function Test-TransientDownloadFailure([System.Management.Automation.ErrorRecord]$Failure) {
    # Same rule as scripts/kosit_components.py: only an unambiguous client error such as 403 or 404 is
    # final. Timeouts, connection failures, server errors and non-standard status codes such as GitHub's
    # "618 jwt:expired" for a release asset are worth a bounded repetition.
    $Response = $Failure.Exception.PSObject.Properties["Response"]
    if ($null -eq $Response -or $null -eq $Response.Value) {
        return $true
    }
    $Status = [int]$Response.Value.StatusCode
    return ($Status -ge 500) -or ($Status -in @(408, 425, 429))
}

function Save-WebFile {
    param(
        [Parameter(Mandatory = $true)][string]$Uri,
        [Parameter(Mandatory = $true)][string]$OutFile,
        # Pauses before the second, third and fourth attempt.
        [int[]]$RetryDelaysSeconds = @(2, 5, 15)
    )

    # Callers capture the output of this script as the compiler path, so nothing here may reach the
    # success stream. The caller still verifies the SHA-256 of the downloaded file.
    $Attempts = $RetryDelaysSeconds.Count + 1
    for ($Attempt = 1; $Attempt -le $Attempts; $Attempt++) {
        try {
            Invoke-WebRequest -Uri $Uri -OutFile $OutFile
            return
        } catch {
            $Failure = $_
            Remove-Item -LiteralPath $OutFile -Force -ErrorAction SilentlyContinue
            if ($Attempt -eq $Attempts -or -not (Test-TransientDownloadFailure $Failure)) {
                $Tried = if ($Attempt -gt 1) { " nach $Attempt Versuchen" } else { "" }
                throw "Download fehlgeschlagen${Tried}: ${Uri}: $($Failure.Exception.Message)"
            }
            $Pause = $RetryDelaysSeconds[$Attempt - 1]
            Write-Warning (
                "Download-Versuch $Attempt von $Attempts fehlgeschlagen ($($Failure.Exception.Message)); " +
                "neuer Versuch in $Pause Sekunden: $Uri"
            )
            Start-Sleep -Seconds $Pause
        }
    }
}

if (Test-Path -LiteralPath $CompilerPath -PathType Leaf) {
    Assert-CompilerHash
    Write-Host "Festgeschriebener Inno-Setup-Compiler bereits vorhanden: $CompilerPath"
    Write-Output $CompilerPath
    return
}
if (Test-Path -LiteralPath $InstallDirectory) {
    throw "Das Inno-Setup-Installationsziel ist nicht frisch: $InstallDirectory"
}

$DownloadRoot = if ($env:RUNNER_TEMP) {
    $env:RUNNER_TEMP
} else {
    Join-Path $ProjectRoot ".cache\windows-build-tools"
}
New-Item -Path $DownloadRoot -ItemType Directory -Force | Out-Null
$InstallerPath = Join-Path $DownloadRoot $InstallerFileName

if (Test-Path -LiteralPath $InstallerPath -PathType Leaf) {
    if ((Get-Sha256 $InstallerPath) -ne $ExpectedInstallerSha256) {
        Remove-Item -LiteralPath $InstallerPath -Force
    }
}
if (-not (Test-Path -LiteralPath $InstallerPath -PathType Leaf)) {
    Save-WebFile -Uri $InstallerUrl -OutFile $InstallerPath
}
$ActualInstallerSha256 = Get-Sha256 $InstallerPath
if ($ActualInstallerSha256 -ne $ExpectedInstallerSha256) {
    throw "SHA-256-Prüfung für $InstallerFileName fehlgeschlagen."
}

$InstallProcess = Start-Process -FilePath $InstallerPath -ArgumentList @(
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/CURRENTUSER",
    "/DIR=`"$InstallDirectory`""
) -Wait -PassThru
if ($InstallProcess.ExitCode -ne 0) {
    throw "Inno Setup $InnoSetupVersion konnte nicht installiert werden (Exitcode $($InstallProcess.ExitCode))."
}

Assert-CompilerHash
Write-Host "Inno Setup $InnoSetupVersion x64 installiert: $CompilerPath"
Write-Output $CompilerPath
