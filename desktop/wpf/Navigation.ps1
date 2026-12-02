function Get-SecureUri {
    param([string]$Value)
    if ([string]::IsNullOrWhiteSpace($Value) -or $Value.Length -gt 4096 -or $Value -match '[\x00-\x20\x7f]') {
        throw 'URL HTTPS invalide.'
    }
    $uri = $null
    if (-not [Uri]::TryCreate($Value, [UriKind]::Absolute, [ref]$uri) -or
        $uri.Scheme -ne 'https' -or $uri.UserInfo -or -not $uri.Host) {
        throw 'URL HTTPS sans identifiants requise.'
    }
    return $uri
}

function Get-AllowedOrigins {
    param([Uri]$Target, [string]$Extra)
    if ($Extra.Length -gt 4096) { throw 'Liste trop longue.' }
    $origins = @($Target.GetLeftPart([UriPartial]::Authority))
    foreach ($value in ($Extra -split '\s+')) {
        if (-not $value) { continue }
        $uri = Get-SecureUri $value
        if ($uri.AbsolutePath -ne '/' -or $uri.Query -or $uri.Fragment) {
            throw 'Saisir uniquement les origines SSO HTTPS.'
        }
        $origins += $uri.GetLeftPart([UriPartial]::Authority)
    }
    return $origins
}

function Test-AllowedNavigation {
    param([string]$Value, [string[]]$Origins)
    try {
        $uri = Get-SecureUri $Value
        return $Origins -contains $uri.GetLeftPart([UriPartial]::Authority)
    } catch {
        return $false
    }
}
