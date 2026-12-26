param(
    [Parameter(Position = 0)]
    [ValidateSet("install", "build", "seed", "api", "web", "test", "typecheck", "check", "mcp", "compact", "rebuild", "models")]
    [string]$Command = "check",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

switch ($Command) {
    "install" {
        Push-Location "$Root\backend"; uv sync; Pop-Location
        Push-Location "$Root\web"; npm install; Pop-Location
    }
    "build" {
        Push-Location "$Root\web"; npm run build; Pop-Location
    }
    "seed" {
        Push-Location "$Root\backend"; uv run lastseen seed; Pop-Location
    }
    "rebuild" {
        Push-Location "$Root\backend"; uv run lastseen rebuild; Pop-Location
    }
    "models" {
        Push-Location "$Root\backend"; uv run lastseen models; Pop-Location
    }
    "compact" {
        Push-Location "$Root\backend"; uv run lastseen compact; Pop-Location
    }
    "api" {
        Push-Location "$Root\backend"; uv run lastseen serve --port $Port; Pop-Location
    }
    "web" {
        Push-Location "$Root\web"; npm run dev; Pop-Location
    }
    "mcp" {
        Push-Location "$Root\backend"; uv run lastseen mcp; Pop-Location
    }
    "typecheck" {
        Push-Location "$Root\web"; npx tsc -b; Pop-Location
    }
    "test" {
        Push-Location "$Root\backend"; uv run pytest -q; Pop-Location
        npm --prefix "$Root\web" run test
    }
    "check" {
        Push-Location "$Root\backend"; uv run pytest -q; Pop-Location
        npm --prefix "$Root\web" run test
        Push-Location "$Root\web"; npx tsc -b; Pop-Location
        Push-Location "$Root\backend"; uv run python "$Root\scripts\check_scenarios.py"; Pop-Location
    }
}
