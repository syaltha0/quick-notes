# Install, use, update while running and remove the packages in the given folder.
# Changes the app of the current user, so it is meant for a disposable machine.
param([Parameter(Mandatory)] [string] $Packages)
$ErrorActionPreference = 'Stop'
$setup = Join-Path $Packages 'QuickNotes-Setup.exe'
$app = "$env:LOCALAPPDATA\Programs\Quick Notes"
$exe = "$app\QuickNotes.exe"
$run = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
$notes = Join-Path $HOME 'Quick Notes'

function Check($what, $value) {
    if (-not $value) { throw "Failed: $what" }
    Write-Host "ok  $what"
}
function Await($what, [scriptblock] $test) {
    foreach ($i in 1..80) { if (& $test) { Write-Host "ok  $what"; return }; Start-Sleep -Milliseconds 250 }
    throw "Failed: $what"
}
function Running($path) { @(Get-Process QuickNotes -ErrorAction SilentlyContinue | Where-Object Path -eq $path) }
function Startup { (Get-ItemProperty $run).QuickNotes }
function Run($file) {
    # -Wait would also wait for the app that an installer leaves running.
    $process = Start-Process $file $args -PassThru
    $null = $process.Handle
    if (-not $process.WaitForExit(120000)) { throw "Still running: $file $args" }
    $process
}
function Install($more) {
    $process = Run $setup '/VERYSILENT' '/SUPPRESSMSGBOXES' '/NORESTART' $more
    Check "installer $more" ($process.ExitCode -eq 0)
}

Install '/TASKS=startup'
Check 'program' (Test-Path $exe)
Check 'start menu' (Test-Path "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Quick Notes.lnk")
Check 'starts at login' ((Startup) -eq "`"$exe`" --background")
Check 'no portable data' (-not (Test-Path "$app\Data"))
Start-Process $exe '--background'
Await 'running' { Running $exe }
$null = Run $exe '--add' 'from-setup' '--note' 'Packages'
Await 'note saved' { (Test-Path "$notes\Packages.md") -and (Select-String 'from-setup' "$notes\Packages.md" -Quiet) }

# An update must close the running app, respect a switched-off startup and start again.
Remove-ItemProperty $run QuickNotes
$old = (Running $exe).Id
Set-Content "$app\_internal\stale.txt" x
Install '/UPDATE'
Await 'running again' { (Running $exe) -and (Running $exe).Id -ne $old }
Check 'startup stays off' (-not (Startup))
Check 'old files are gone' (-not (Test-Path "$app\_internal\stale.txt"))

Set-ItemProperty $run QuickNotes "`"$exe`" --background"
$null = Run "$app\unins000.exe" '/VERYSILENT' '/SUPPRESSMSGBOXES'
Await 'removed' { -not (Test-Path $exe) }
Await 'startup entry removed' { -not (Startup) }
Check 'notes are kept' (Test-Path "$notes\Packages.md")

$folder = Join-Path ([IO.Path]::GetTempPath()) "Taşınabilir $PID"
Expand-Archive (Join-Path $Packages 'QuickNotes-Portable.zip') $folder
$portable = "$folder\QuickNotes\QuickNotes.exe"
Start-Process $portable '--background'
Await 'portable running' { Running $portable }
$null = Run $portable '--add' 'from-portable' '--note' 'Packages'
Await 'portable note saved' { Select-String 'from-portable' "$notes\Packages.md" -Quiet }
Check 'portable data' (Test-Path "$folder\QuickNotes\Data\quick-notes.log")

# The update of a portable copy runs from elsewhere and must carry the data over.
Set-Content "$folder\QuickNotes\Data\mine.txt" mine
$null = Run $portable '--quit'
Await 'portable closed' { -not (Running $portable) }
Expand-Archive (Join-Path $Packages 'QuickNotes-Portable.zip') "$folder\new"
$null = Run "$folder\new\QuickNotes\QuickNotes.exe" '--finish-update' "`"$folder\QuickNotes`""
Await 'portable restarted' { Running $portable }
Check 'portable data kept' (Test-Path "$folder\QuickNotes\Data\mine.txt")
Check 'no old copy left' (-not (Test-Path "$folder\QuickNotes.old"))
$null = Run $portable '--quit'
Await 'portable closed again' { -not (Running $portable) }
Remove-Item $folder -Recurse -Force
Remove-Item "$notes\Packages.md"
Write-Host 'All good'
