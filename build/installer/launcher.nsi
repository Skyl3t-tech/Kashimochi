Unicode true
Name "Lyricards"
OutFile "..\stage\Lyricards.exe"
Icon "..\stage\icon.ico"
SilentInstall silent
RequestExecutionLevel user
VIProductVersion "1.3.0.0"
VIAddVersionKey "ProductName" "Lyricards"
VIAddVersionKey "FileDescription" "Lyricards"
VIAddVersionKey "FileVersion" "1.3.0"
VIAddVersionKey "LegalCopyright" "© 2026 Skyl3t-tech · GPL-3.0"
Section
  SetOutPath "$EXEDIR\app"
  IfFileExists "$EXEDIR\python\pythonw.exe" +3
    MessageBox MB_ICONSTOP "Lyricards is incomplete. Please run Lyricards-Setup.exe again."
    Quit
  Exec '"$EXEDIR\python\pythonw.exe" "$EXEDIR\app\lyricards.pyw"'
SectionEnd
