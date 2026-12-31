# Create one new private template. This does not rent or modify any instances.
$ErrorActionPreference = "Stop"
$body = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'vast-template.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($body.private -ne $true -or $body.runtype -ne 'args' -or $body.image -ne 'ghcr.io/ftbpro04/vast-forge-neo' -or $body.tag -ne 'anima-v3.2.1-amd64') { throw 'Unexpected template settings' }
function Read-LocalKey([string]$Prompt) {
    $secret = Read-Host -Prompt $Prompt -AsSecureString
    return [System.Net.NetworkCredential]::new('', $secret).Password.Trim()
}
$vast = Read-LocalKey 'Vast API key (used once to create the private template)'
if (!$vast) { throw 'Missing Vast API key' }
try {
    $cv = Read-LocalKey 'Civitai API key (saved to the private template, or Enter to use Vast account variables)'
    if ($cv) {
        if ($cv -notmatch '^[a-zA-Z0-9_.-]+$') { throw 'Check the Civitai key format' }
        $body.env += " -e CIVITAI_API_KEY=$cv"
    }
    $json = $body | ConvertTo-Json -Depth 8
    $response = Invoke-RestMethod -Uri 'https://console.vast.ai/api/v0/template/' -Method Post -Headers @{Authorization="Bearer $vast"} -Body ([Text.Encoding]::UTF8.GetBytes($json)) -ContentType 'application/json; charset=utf-8' -MaximumRedirection 0
    if (!$response.success) { throw 'Could not confirm template creation.' }
    Write-Host "Created private template $($response.template.id). No machine was rented."
    Start-Process 'https://console.vast.ai/templates/'
} catch {
    Write-Host 'Could not confirm template creation. Check My Templates before retrying. Verify API key permissions.'
    exit 1
} finally {
    Remove-Variable vast,cv,body,json,response -ErrorAction SilentlyContinue
}
