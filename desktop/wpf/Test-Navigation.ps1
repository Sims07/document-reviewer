$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Navigation.ps1')
$target = Get-SecureUri 'https://example.invalid/path'
$origins = @(Get-AllowedOrigins $target 'https://sso.example.invalid')
foreach ($value in @('https://example.invalid/a', 'https://sso.example.invalid/login')) {
    if (-not (Test-AllowedNavigation $value $origins)) { throw 'Expected allowed URL' }
}
foreach ($value in @('http://example.invalid', 'file:///test', 'https://user@example.invalid', 'https://example.invalid.evil.invalid', 'https://example.invalid:8443', 'https://example.invalid/a b')) {
    if (Test-AllowedNavigation $value $origins) { throw 'Expected denied URL' }
}
$rejected = $false
try { $null = Get-AllowedOrigins $target 'https://sso.example.invalid/path' } catch { $rejected = $true }
if (-not $rejected) { throw 'Expected origin-only validation' }
Write-Output 'Navigation tests passed.'
