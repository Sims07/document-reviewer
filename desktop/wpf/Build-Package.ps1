param([string]$Output = (Join-Path $PSScriptRoot 'package'))
$ErrorActionPreference = 'Stop'
$version = '1.0.4370.26'
$staging = Join-Path ([IO.Path]::GetTempPath()) ('review-sdk-' + [Guid]::NewGuid().ToString('N'))
try {
    New-Item -ItemType Directory -Path $staging | Out-Null
    $package = Join-Path $staging 'sdk.nupkg'
    Invoke-WebRequest -UseBasicParsing -Uri "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg" -OutFile $package
    & nuget verify -Signatures $package
    if ($LASTEXITCODE -ne 0) { throw 'SDK signature verification failed.' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $unpacked = Join-Path $staging 'sdk'
    [IO.Compression.ZipFile]::ExtractToDirectory($package, $unpacked)
    $lib = Join-Path $Output 'lib'
    New-Item -ItemType Directory -Path $lib -Force | Out-Null
    foreach ($name in @('Microsoft.Web.WebView2.Core.dll', 'Microsoft.Web.WebView2.Wpf.dll')) {
        $dll = @(Get-ChildItem -LiteralPath $unpacked -Recurse -File -Filter $name |
            Where-Object { $_.Directory.Name -in @('net462', 'net45') })
        if ($dll.Count -ne 1) { throw 'Unexpected SDK assembly layout.' }
        Copy-Item -LiteralPath $dll[0].FullName -Destination $lib
    }
    $loader = @(Get-ChildItem -LiteralPath $unpacked -Recurse -File -Filter 'WebView2Loader.dll' |
        Where-Object { $_.FullName -match '\\(?:win-x64|x64)\\' })
    if ($loader.Count -lt 1) { throw 'SDK x64 loader missing.' }
    Copy-Item -LiteralPath $loader[0].FullName -Destination $lib
    foreach ($name in @('Start-DocumentReviewer.ps1', 'Navigation.ps1')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $Output
    }
    Get-ChildItem -LiteralPath $unpacked -File | Where-Object {
        $_.Name -match 'license|notice'
    } | Copy-Item -Destination $Output
} finally {
    if (Test-Path -LiteralPath $staging) { Remove-Item -LiteralPath $staging -Recurse -Force }
}
