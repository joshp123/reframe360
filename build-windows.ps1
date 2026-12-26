#Requires -Version 7.3
# Build the native x64 CLI and MCP server with a private copy of Blood and FFmpeg.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
    throw 'This build targets x64 Windows.'
}

function Get-VerifiedArchive {
    param([string] $Url, [string] $File, [string] $Sha256)
    if (-not (Test-Path -LiteralPath $File -PathType Leaf)) {
        curl.exe --fail --location --retry 2 --output "$File.part" $Url
        if ((Get-FileHash -LiteralPath "$File.part").Hash -ne $Sha256) {
            throw "Downloaded archive failed SHA-256 verification for $File"
        }
        Move-Item -LiteralPath "$File.part" -Destination $File
    } elseif ((Get-FileHash -LiteralPath $File).Hash -ne $Sha256) {
        throw "Unexpected SHA-256 for cached $File. Check the file before rebuilding."
    }
}

$oldPath = $env:PATH
$oldCache = $env:BLOOD_CACHE_DIR
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not (Get-Command clang.exe -ErrorAction SilentlyContinue)) {
        $env:PATH = "$env:ProgramFiles\LLVM\bin;$env:PATH"
    }
    if (-not (Get-Command clang.exe -ErrorAction SilentlyContinue) -or
        -not (Get-Command lld-link.exe -ErrorAction SilentlyContinue)) {
        throw 'Install LLVM with clang.exe and lld-link.exe, plus the Visual Studio C++ build tools and Windows SDK.'
    }
    $tools = Join-Path $PSScriptRoot 'dist\tools'
    $compiler = Join-Path $tools 'blood'
    New-Item -ItemType Directory -Force -Path $compiler, 'dist\ffmpeg-license' | Out-Null
    $archive = 'blood-0.0.23-windows-x86_64.zip'
    Get-VerifiedArchive "https://github.com/anomalyco/blood/releases/download/v0.0.23/$archive" `
        "$tools\$archive" '5db3eb5c56217271f373b0000e5e6f8943a2eb22bf043af9d9da8aa95a2869dc'
    # Blood scans the checkout for sources. Its bundled example programs must stay out of that scan.
    tar.exe -xf "$tools\$archive" -C $compiler --exclude 'share/blood/skill/examples/*'
    Get-VerifiedArchive 'https://github.com/GyanD/codexffmpeg/releases/download/9.1/ffmpeg-9.1-essentials_build.zip' `
        "$tools\ffmpeg.zip" 'b9bbbb3acece000cbeec994f856649354e52c773807841e78908374b24d658fd'
    tar.exe -xf "$tools\ffmpeg.zip" -C dist --strip-components 2 '*/bin/ffmpeg.exe' '*/bin/ffprobe.exe'
    tar.exe -xf "$tools\ffmpeg.zip" -C dist\ffmpeg-license --strip-components 1 '*/LICENSE' '*/README.txt'
    Copy-Item -LiteralPath LICENSE -Destination dist\LICENSE

    $blood = Join-Path $compiler 'bin\blood.exe'
    if (-not $env:BLOOD_CACHE_DIR) {
        $env:BLOOD_CACHE_DIR = Join-Path $env:TEMP 'reframe360-blood-0.0.23'
    }
    & $blood pkg fetch
    & $blood check
    & $blood test
    & $blood build --lto thin -o dist\reframe360.exe
    & .\dist\reframe360.exe --version
} finally {
    $env:PATH = $oldPath
    $env:BLOOD_CACHE_DIR = $oldCache
    Pop-Location
}
