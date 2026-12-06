$ErrorActionPreference = 'Stop'
$workspace = Split-Path -Parent $PSScriptRoot
$keyPath = Join-Path $workspace 'qwythos-key-clean.pem'
$hostKeysPath = Join-Path $PSScriptRoot 'aws-model-known-hosts'
$ssh = Join-Path $env:WINDIR 'System32/OpenSSH/ssh.exe'

foreach ($path in @($keyPath, $hostKeysPath, $ssh)) {
    if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
        throw "Required AWS tunnel file is missing: $path"
    }
}

$sshArgs = @(
    '-N',
    '-o', 'BatchMode=yes',
    '-o', 'IdentitiesOnly=yes',
    '-o', 'StrictHostKeyChecking=yes',
    '-o', 'ExitOnForwardFailure=yes',
    '-o', 'ConnectTimeout=10',
    '-o', 'ServerAliveInterval=20',
    '-o', 'ServerAliveCountMax=3',
    '-o', "UserKnownHostsFile=$hostKeysPath",
    '-i', $keyPath,
    '-L', '127.0.0.1:18000:127.0.0.1:11434',
    'ubuntu@13.238.159.103'
)

function Test-AwsModelForward {
    try {
        $models = Invoke-RestMethod -Uri 'http://127.0.0.1:18000/v1/models' -TimeoutSec 3
        return $models.data.id -contains 'deepseek-v4-pro-qwen3.5-9b:q8_0'
    } catch {
        return $false
    }
}

while ($true) {
    if (Test-AwsModelForward) {
        Start-Sleep -Seconds 10
        continue
    }

    Write-Host 'Opening the private AWS model tunnel on 127.0.0.1:18000.'
    & $ssh @sshArgs
    Write-Host "AWS SSH tunnel exited ($LASTEXITCODE). Retrying in 10 seconds."
    Start-Sleep -Seconds 10
}
