$ErrorActionPreference = 'Stop'

$projectRoot = $PSScriptRoot
$pythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
$mainPy = Join-Path $projectRoot 'main.py'
$iconPath = Join-Path $projectRoot 'assets\app.ico'

if (-not (Test-Path -LiteralPath $pythonw -PathType Leaf)) {
    throw "pythonw.exe not found: $pythonw`nCreate the virtual environment first."
}
if (-not (Test-Path -LiteralPath $mainPy -PathType Leaf)) {
    throw "main.py not found: $mainPy"
}

$desktop = [Environment]::GetFolderPath('Desktop')
if ([string]::IsNullOrWhiteSpace($desktop) -or -not (Test-Path -LiteralPath $desktop -PathType Container)) {
    throw "Desktop folder not found."
}

$shortcutPath = Join-Path $desktop 'BiliOBSLive.lnk'
$shell = New-Object -ComObject WScript.Shell
try {
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $pythonw
    $shortcut.Arguments = '"main.py"'
    $shortcut.WorkingDirectory = $projectRoot
    if (Test-Path -LiteralPath $iconPath -PathType Leaf) {
        $shortcut.IconLocation = $iconPath
    }
    else {
        $shortcut.IconLocation = "$pythonw,0"
    }
    $shortcut.Description = 'BiliOBSLive - Bilibili live and OBS control'
    $shortcut.WindowStyle = 1
    $shortcut.Save()
}
finally {
    if ($null -ne $shortcut) {
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shortcut)
    }
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
}

# Re-open the saved shortcut and verify the important properties.
$shell = New-Object -ComObject WScript.Shell
try {
    $check = $shell.CreateShortcut($shortcutPath)
    if ($check.TargetPath -ne $pythonw) {
        throw "Shortcut target verification failed: $($check.TargetPath)"
    }
    if ($check.WorkingDirectory -ne $projectRoot) {
        throw "Shortcut working directory verification failed: $($check.WorkingDirectory)"
    }
    Write-Host "Shortcut created: $shortcutPath"
    Write-Host "Target: $($check.TargetPath)"
    Write-Host "Arguments: $($check.Arguments)"
    Write-Host "WorkingDirectory: $($check.WorkingDirectory)"
}
finally {
    if ($null -ne $check) {
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($check)
    }
    [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shell)
}
