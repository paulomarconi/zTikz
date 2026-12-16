<#
Builds dist\zTikz-<version>-setup.exe:  powershell -ExecutionPolicy Bypass -File installer\build.ps1

Needs conda with the packages from requirements.txt plus pyinstaller, and Inno Setup 7.
To sign the program and the setup, pass the signing command with $f where the file goes, e.g.
  -SignCommand 'signtool.exe sign /fd sha256 /a /tr http://timestamp.digicert.com /td sha256 $f'
#>
param(
    [string]$CondaRoot = "$env:USERPROFILE\miniconda3",
    [string]$CondaEnv = "base",
    [string]$InnoCompiler = "$env:ProgramFiles\Inno Setup 7\ISCC.exe",
    [string]$SignCommand = "",
    [switch]$SkipTests
)
$ErrorActionPreference = "Stop"
$repo = Split-Path $PSScriptRoot -Parent
# Not inside the repository: cloud-synced folders lock files while they are being built
$work = Join-Path ([IO.Path]::GetTempPath()) "zTikz-build"

function Check([string]$step) { if ($LASTEXITCODE -ne 0) { throw "$step failed (exit code $LASTEXITCODE)" } }
function Step([string]$text) { Write-Host "`n== $text" -ForegroundColor Cyan }

if (-not (Test-Path $InnoCompiler)) { throw "Inno Setup compiler not found: $InnoCompiler" }

Push-Location $repo
try {
    Step "Activating conda ($CondaEnv)"
    # Required, not just tidy: without it PyInstaller can't find conda's DLLs and leaves them out
    (& "$CondaRoot\Scripts\conda.exe" "shell.powershell" "hook") | Out-String | Invoke-Expression
    conda activate $CondaEnv
    if (-not $env:CONDA_PREFIX) { throw "Could not activate conda environment '$CondaEnv'" }

    $version = python -c "import zTikz; print(zTikz.__version__)"; Check "Reading the version"
    Write-Host "zTikz $version, $(python --version), $env:CONDA_PREFIX"

    if (-not $SkipTests) {
        Step "Running the tests"
        python -m unittest discover -s tests; Check "The test suite"
    }

    Step "Building the program"
    if (Test-Path $work) { Remove-Item $work -Recurse -Force }
    New-Item -ItemType Directory $work | Out-Null
    $log = "$work\pyinstaller.log"
    cmd /c "python -m PyInstaller zTikz.spec --noconfirm --distpath ""$work\dist"" --workpath ""$work\build"" > ""$log"" 2>&1"
    if ($LASTEXITCODE -ne 0) { Get-Content $log -Tail 20; throw "PyInstaller failed, see $log" }
    $missing = Select-String -Path $log -Pattern "Library not found" | ForEach-Object Line
    if ($missing) { throw "PyInstaller left out libraries the program needs:`n$($missing -join "`n")" }

    Step "Trying the program without Python or conda on PATH"
    python installer\smoke_test.py "$work\dist\zTikz\zTikz.exe"; Check "The smoke test"

    Step "Building the installer"
    $options = @("/Qp", "/DAppVersion=$version", "/DSourceDir=$work\dist\zTikz", "/DOutputDir=$repo\dist")
    if ($SignCommand) { $options += "/DSignTool=ztikz", "/Sztikz=$SignCommand" }
    & $InnoCompiler $options "installer\zTikz.iss"; Check "Inno Setup"

    $setup = Get-Item "dist\zTikz-$version-setup.exe"
    Step ("Done: {0} ({1:N1} MB)" -f $setup.FullName, ($setup.Length / 1MB))
    Write-Host "SHA-256: $((Get-FileHash $setup).Hash)"
    Remove-Item $work -Recurse -Force
}
finally { Pop-Location }
