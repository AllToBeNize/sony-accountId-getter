#requires -Version 5.1
<#
    PSN Account ID helper - PowerShell edition.

    Same flow as the Python version, no Python required:
      1. starts the default Chromium browser with a throw-away profile
      2. you sign in on Sony's page
      3. the script watches the DevTools endpoint (and the clipboard) for the
         redirect URL, exchanges the code, and prints the Account ID

    Password never leaves Sony's page. No third-party service, no NPSSO.
#>
[CmdletBinding()]
param(
    [string]$RedirectUrl,
    [switch]$NoBrowser,
    [switch]$DryRun,
    [int]$TimeoutSeconds = 600
)

$ErrorActionPreference = 'Stop'

$ClientId     = 'ba495a24-818c-472b-b12d-ff231c1b5745'
$ClientSecret = 'mvaiZkRsAsI1IBkY'
$Redirect     = 'https://remoteplay.dl.playstation.net/remoteplay/redirect'
$AuthUrl      = 'https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/authorize'
$TokenUrl     = 'https://auth.api.sonyentertainmentnetwork.com/2.0/oauth/token'

$ChromiumExes = @('msedge.exe', 'chrome.exe', 'brave.exe', 'vivaldi.exe')
$InstallRels  = @(
    'Microsoft\Edge\Application\msedge.exe',
    'Google\Chrome\Application\chrome.exe',
    'BraveSoftware\Brave-Browser\Application\brave.exe',
    'Vivaldi\Application\vivaldi.exe'
)
$CodePattern = '[?&]code=([A-Za-z0-9._~\-]+)'
$OutputFile  = 'psn-account-id.txt'

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]::Tls11
}
catch {
    # older .NET: TLS 1.2 may already be the default
}

function Write-Step {
    param([string]$Message)
    Write-Host $Message
}

function Get-ExeFromCommandLine {
    param([string]$CommandLine)
    if ([string]::IsNullOrWhiteSpace($CommandLine)) { return $null }
    $line = $CommandLine.Trim()
    if ($line.StartsWith('"')) {
        $end = $line.IndexOf('"', 1)
        if ($end -gt 0) { return $line.Substring(1, $end - 1) }
        return $null
    }
    return ($line -split '\s+')[0]
}

function Get-DefaultBrowserExe {
    foreach ($scheme in @('https', 'http')) {
        $key = "HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\$scheme\UserChoice"
        if (-not (Test-Path $key)) { continue }
        $progId = (Get-ItemProperty -Path $key -ErrorAction SilentlyContinue).ProgId
        if ([string]::IsNullOrWhiteSpace($progId)) { continue }
        $cmdKey = "Registry::HKEY_CLASSES_ROOT\$progId\shell\open\command"
        if (-not (Test-Path $cmdKey)) { continue }
        $exe = Get-ExeFromCommandLine ((Get-ItemProperty -Path $cmdKey).'(default)')
        if ($exe -and (Test-Path $exe)) { return $exe }
    }
    return $null
}

function Get-AppPathExe {
    param([string]$Name)
    foreach ($root in @('HKLM:', 'HKCU:')) {
        $key = "$root\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$Name"
        if (-not (Test-Path $key)) { continue }
        $exe = Get-ExeFromCommandLine ((Get-ItemProperty -Path $key).'(default)')
        if ($exe -and (Test-Path $exe)) { return $exe }
    }
    return $null
}

function Test-IsChromium {
    param([string]$Path)
    if ([string]::IsNullOrWhiteSpace($Path)) { return $false }
    return $ChromiumExes -contains ([IO.Path]::GetFileName($Path).ToLowerInvariant())
}

function Find-ChromiumBrowser {
    $exe = Get-DefaultBrowserExe
    if (Test-IsChromium $exe) { return $exe }

    foreach ($name in @('msedge.exe', 'chrome.exe', 'brave.exe')) {
        $exe = Get-AppPathExe $name
        if (Test-IsChromium $exe) { return $exe }
    }

    $roots = @($env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:LocalAppData)
    foreach ($root in $roots) {
        if ([string]::IsNullOrWhiteSpace($root)) { continue }
        foreach ($rel in $InstallRels) {
            $candidate = Join-Path $root $rel
            if (Test-Path $candidate) { return $candidate }
        }
    }

    foreach ($name in $ChromiumExes) {
        $found = Get-Command $name -ErrorAction SilentlyContinue
        if ($found) { return $found.Source }
    }
    return $null
}

function New-LoginUrl {
    $query = @(
        'service_entity=urn%3Aservice-entity%3Apsn',
        'response_type=code',
        "client_id=$ClientId",
        ('redirect_uri=' + [Uri]::EscapeDataString($Redirect)),
        'scope=psn%3Aclientapp',
        'request_locale=en_US',
        'ui=pr',
        'service_logo=ps',
        'layout_type=popup',
        'smcid=remoteplay',
        'PlatformPrivacyWs1=minimal'
    ) -join '&'
    return "$AuthUrl`?$query"
}

function Get-CodeFromTargets {
    param([int]$Port)
    try {
        $targets = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/json/list" -TimeoutSec 2 -UseBasicParsing
    }
    catch {
        return $null
    }
    foreach ($target in @($targets)) {
        $url = [string]$target.url
        if ($url -match 'remoteplay' -and $url -match $CodePattern) {
            return @{ Code = $Matches[1]; Source = 'browser tab' }
        }
    }
    return $null
}

function Get-CodeFromClipboard {
    try {
        $text = Get-Clipboard -Raw -ErrorAction SilentlyContinue
    }
    catch {
        return $null
    }
    if ([string]::IsNullOrWhiteSpace($text)) { return $null }
    if ($text -match 'redirect' -and $text -match $CodePattern) {
        return @{ Code = $Matches[1]; Source = 'clipboard' }
    }
    return $null
}

function Invoke-Exchange {
    param([string]$Code)

    $auth = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("${ClientId}:${ClientSecret}"))
    $headers = @{ Authorization = "Basic $auth" }
    $body = 'grant_type=authorization_code&code={0}&redirect_uri={1}' -f `
        [Uri]::EscapeDataString($Code), [Uri]::EscapeDataString($Redirect)

    $token = Invoke-RestMethod -Uri $TokenUrl -Method Post -Headers $headers `
        -ContentType 'application/x-www-form-urlencoded' -Body $body -TimeoutSec 45

    $info = Invoke-RestMethod -Uri ($TokenUrl + '/' + [Uri]::EscapeDataString($token.access_token)) `
        -Headers $headers -TimeoutSec 45

    return $info
}

function Get-CodeFromUrl {
    param([string]$Url)
    if ($Url -match $CodePattern) { return $Matches[1] }
    return $null
}

function Show-Result {
    param($Info)

    $userId = [Int64]$Info.user_id
    $bytes = [BitConverter]::GetBytes($userId)
    $base64 = [Convert]::ToBase64String($bytes)

    Write-Host ''
    Write-Host ('=' * 46)
    Write-Host ("  numeric Account ID : {0}" -f $userId)
    Write-Host ("  base64  Account ID : {0}" -f $base64)
    Write-Host ('=' * 46)

    $content = "numeric=$userId`r`nbase64=$base64`r`n"
    Set-Content -Path (Join-Path (Get-Location) $OutputFile) -Value $content -Encoding ASCII
    Write-Host "saved -> $OutputFile"
}

function Invoke-ExchangeWithRetry {
    param([string]$Code, [int]$Attempts = 3)

    for ($i = 1; $i -le $Attempts; $i++) {
        try {
            return Invoke-Exchange -Code $Code
        }
        catch {
            $detail = $_.Exception.Message
            if ($detail -match '400') {
                throw "Sony rejected the code (HTTP 400). It is single-use; log in again for a new one.`n$detail"
            }
            Write-Step ("[!] attempt {0}/{1} failed: {2}" -f $i, $Attempts, $detail)
            if ($i -lt $Attempts) { Start-Sleep -Seconds (2 * $i) }
        }
    }
    throw 'token exchange failed after retries'
}

function Stop-BrowserByProfile {
    param([string]$ProfilePath, $FallbackProcess)

    $killed = $false
    try {
        Get-CimInstance Win32_Process -Filter "Name='msedge.exe' OR Name='chrome.exe' OR Name='brave.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine.Contains($ProfilePath) } |
            ForEach-Object {
                try {
                    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
                    $killed = $true
                }
                catch { }
            }
    }
    catch { }

    if (-not $killed -and $FallbackProcess -and -not $FallbackProcess.HasExited) {
        try { Stop-Process -Id $FallbackProcess.Id -Force -ErrorAction SilentlyContinue } catch { }
    }
}

# ---------------------------------------------------------------- main

if ($RedirectUrl) {
    $code = Get-CodeFromUrl -Url $RedirectUrl
    if (-not $code) {
        Write-Host '[!] no ?code= found in the URL'
        exit 1
    }
    Write-Step '[*] exchanging authorization code ...'
    try {
        $info = Invoke-ExchangeWithRetry -Code $code
    }
    catch {
        Write-Host ("[!] {0}" -f $_.Exception.Message)
        exit 1
    }
    Show-Result -Info $info
    exit 0
}

$loginUrl = New-LoginUrl
$browser = Find-ChromiumBrowser

if (-not $browser) {
    Write-Host '[!] No Chromium browser found (Edge / Chrome / Brave / Vivaldi).'
    Write-Host '    Open this URL manually and paste the redirect URL back:'
    Write-Host $loginUrl
    exit 1
}

Write-Step ("[*] browser: {0}" -f $browser)
if ($DryRun) {
    Write-Host ("[*] login URL: {0}" -f $loginUrl)
    exit 0
}
$port = 9222
try {
    Invoke-RestMethod -Uri "http://127.0.0.1:$port/json/version" -TimeoutSec 1 -UseBasicParsing | Out-Null
    $port = 9333
}
catch {
    # port free
}

$profile = Join-Path $env:TEMP 'psn-id-profile'
if (-not $NoBrowser) {
    Write-Step '[*] starting browser ...'
    $proc = Start-Process -FilePath $browser -PassThru -ArgumentList @(
        "--remote-debugging-port=$port",
        "--user-data-dir=$profile",
        '--no-first-run',
        '--no-default-browser-check',
        $loginUrl
    )
}

Write-Step '[*] sign in with the PSN account you want the ID for.'
Write-Step ("[*] waiting for the redirect (max {0}s) ..." -f $TimeoutSeconds)
$initialClip = $null
try { $initialClip = Get-Clipboard -Raw -ErrorAction SilentlyContinue } catch { }

$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$code = $null
$source = $null

while ((Get-Date) -lt $deadline) {
    $hit = Get-CodeFromTargets -Port $port
    if ($hit) { $code = $hit.Code; $source = $hit.Source; break }

    $clip = Get-CodeFromClipboard
    if ($clip -and $clip.Code) {
        $current = $null
        try { $current = Get-Clipboard -Raw -ErrorAction SilentlyContinue } catch { }
        if ($current -ne $initialClip) { $code = $clip.Code; $source = $clip.Source; break }
    }
    Start-Sleep -Milliseconds 300
}

if ($proc) {
    Stop-BrowserByProfile -ProfilePath $profile -FallbackProcess $proc
}

if (-not $code) {
    Write-Host '[!] timed out: no redirect code captured'
    exit 1
}

Write-Step ("[*] captured code ({0}): {1}" -f $source, $code)
Write-Step '[*] exchanging for token ...'
try {
    $info = Invoke-ExchangeWithRetry -Code $code
}
catch {
    Write-Host ("[!] token exchange failed: {0}" -f $_.Exception.Message)
    Write-Host '[!] Often a network/proxy hiccup. The code is single-use, so log in again for a new one.'
    exit 1
}

Show-Result -Info $info
exit 0
