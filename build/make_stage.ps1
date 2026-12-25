# Builds build\stage (everything the installer packs) on Windows, then the installer with NSIS.
# The name, icon and version come from app/appname.py and app/version.py (build/names.py writes stage\names.nsh).
# Used by .github/workflows/build.yml; can also be run by hand from the repository root:
#   powershell -ExecutionPolicy Bypass -File build\make_stage.ps1
# Needs: Python 3.12 on PATH (a full install, copied into the app), NSIS (makensis) on PATH,
#        and the dictionaries: build\downloads\lyricards-dicts.zip (ja.db, ko.db, zh.db).
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # the download progress bar slows Invoke-WebRequest a lot
$root  = Split-Path -Parent $PSScriptRoot
$stage = Join-Path $PSScriptRoot "stage"
$dl    = Join-Path $PSScriptRoot "downloads"
New-Item -ItemType Directory -Force $stage, $dl | Out-Null
Remove-Item -Recurse -Force "$stage\*" -ErrorAction SilentlyContinue
python "$PSScriptRoot\names.py" nsh "$stage\names.nsh"
if ($LASTEXITCODE) { throw "build\names.py failed" }
$names = (python "$PSScriptRoot\names.py" json) -join "`n" | ConvertFrom-Json

# 1. Python: a copy of the build machine's Python 3.12, with the app's packages in it
$py = (Get-Command python).Source | Split-Path -Parent
Copy-Item -Recurse $py "$stage\python"
& "$stage\python\python.exe" -m pip install --no-warn-script-location --disable-pip-version-check -r "$root\requirements.txt"
Get-ChildItem "$stage\python" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Remove-Item -Recurse -Force "$stage\python\Lib\test", "$stage\python\Doc", "$stage\python\Scripts" -ErrorAction SilentlyContinue

# 2. Tools: yt-dlp, ffmpeg (gyan.dev essentials build, GPLv3), deno (yt-dlp uses it for YouTube)
New-Item -ItemType Directory -Force "$stage\tools" | Out-Null
# (the versions and SHA-256 pinned in build/tools.json, checked by build/tool_pins.py: review 22 Dec point 12)
python "$root\build\tool_pins.py" get yt-dlp-win "$stage\tools\yt-dlp.exe"; if ($LASTEXITCODE) { throw "yt-dlp" }
python "$root\build\tool_pins.py" get ffmpeg-win "$dl\ffmpeg.zip"; if ($LASTEXITCODE) { throw "ffmpeg" }
Expand-Archive -Force "$dl\ffmpeg.zip" "$dl\ffmpeg"
Copy-Item (Get-ChildItem "$dl\ffmpeg" -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1).FullName "$stage\tools\"
python "$root\build\tool_pins.py" get deno-win "$dl\deno.zip"; if ($LASTEXITCODE) { throw "deno" }
Expand-Archive -Force "$dl\deno.zip" "$stage\tools"

# 3. Dictionaries (built with build\build_dicts.py and build\build_freq.py; see README)
Expand-Archive -Force "$dl\lyricards-dicts.zip" "$stage\dicts"
if (Test-Path "$dl\kashimochi-dict-en.zip") { Expand-Archive -Force "$dl\kashimochi-dict-en.zip" "$stage\dicts" }  # English (en.db)

# 4. The app, its icon, the launcher, the licences
Copy-Item -Recurse "$root\app" "$stage\app"
Get-ChildItem "$stage\app" -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Copy-Item (Join-Path $root $names.ICON_WIN) "$stage\icon.ico"
Copy-Item "$root\LICENSE", "$root\THIRD_PARTY_NOTICES.md" "$stage\"
New-Item -ItemType Directory -Force "$stage\models" | Out-Null
makensis /INPUTCHARSET UTF8 "$PSScriptRoot\installer\launcher.nsi"
if ($LASTEXITCODE) { throw "makensis (launcher) failed" }
makensis /INPUTCHARSET UTF8 "$PSScriptRoot\installer\setup.nsi"
if ($LASTEXITCODE) { throw "makensis (setup) failed" }
Write-Host "Built $PSScriptRoot\$($names.WIN_SETUP)"
