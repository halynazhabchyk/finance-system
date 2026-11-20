# Validates the monitoring configuration with the tools of the same images that run it.
# Usage (project root): .\tools\monitoring\check_config.ps1
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
$prometheus = "prom/prometheus:v3.4.1"
$alertmanager = "prom/alertmanager:v0.28.1"

$checks = @(
    @{ Name = "Prometheus config"; Args = @("run", "--rm", "-v", "$root\infra\prometheus:/etc/prometheus:ro", "--entrypoint", "promtool", $prometheus, "check", "config", "/etc/prometheus/prometheus.yml") },
    @{ Name = "Alert rules"; Args = @("run", "--rm", "-v", "$root\infra\prometheus:/etc/prometheus:ro", "--entrypoint", "promtool", $prometheus, "check", "rules", "/etc/prometheus/alerts.yml") },
    @{ Name = "Alert rule tests"; Args = @("run", "--rm", "-v", "$root\infra\prometheus:/etc/prometheus:ro", "-w", "/etc/prometheus/tests", "--entrypoint", "promtool", $prometheus, "test", "rules", "alerts_test.yml") },
    @{ Name = "Alertmanager config"; Args = @("run", "--rm", "-v", "$root\infra\alertmanager:/etc/alertmanager:ro", "--entrypoint", "amtool", $alertmanager, "check-config", "/etc/alertmanager/alertmanager.yml") }
)

$failed = @()
foreach ($check in $checks) {
    Write-Host "`n=== $($check.Name) ===" -ForegroundColor Cyan
    & docker @($check.Args)
    if ($LASTEXITCODE -ne 0) { $failed += $check.Name }
}

if ($failed.Count -gt 0) {
    Write-Host "`nFailed: $($failed -join ', ')" -ForegroundColor Red
    exit 1
}
Write-Host "`nMonitoring configuration is valid." -ForegroundColor Green
