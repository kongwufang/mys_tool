# 下载 baksmali 及其依赖到 ./libs/
# 用法: pwsh ./setup_tools.ps1
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$libs = Join-Path $PSScriptRoot "libs"
New-Item -ItemType Directory -Force -Path $libs | Out-Null

$base = "https://repo1.maven.org/maven2"
$files = @(
    @{ u = "$base/org/smali/baksmali/2.5.2/baksmali-2.5.2.jar";                        f = "baksmali.jar" },
    @{ u = "$base/org/smali/dexlib2/2.5.2/dexlib2-2.5.2.jar";                         f = "dexlib2.jar" },
    @{ u = "$base/org/smali/util/2.5.2/util-2.5.2.jar";                               f = "util.jar" },
    @{ u = "$base/com/google/guava/guava/27.1-android/guava-27.1-android.jar";         f = "guava.jar" },
    @{ u = "$base/com/beust/jcommander/1.64/jcommander-1.64.jar";                      f = "jcommander.jar" }
)

foreach ($x in $files) {
    $out = Join-Path $libs $x.f
    if (Test-Path $out) { Write-Host "skip   $($x.f)"; continue }
    Write-Host "fetch  $($x.f)"
    curl.exe --noproxy "*" -sL --max-time 180 -o $out $x.u
    if (-not (Test-Path $out) -or (Get-Item $out).Length -lt 1000) {
        throw "下载失败: $($x.u)"
    }
}

Write-Host ""
Write-Host "完成，classpath:"
Write-Host ('  ' + (($files | ForEach-Object { "libs\" + $_.f }) -join ';'))
Write-Host ""
Write-Host "反汇编命令:"
Write-Host '  java -cp "libs\baksmali.jar;libs\dexlib2.jar;libs\util.jar;libs\guava.jar;libs\jcommander.jar" org.jf.baksmali.Main d classes5.dex -o out5'
