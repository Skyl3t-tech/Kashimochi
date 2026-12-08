Unicode true
Name "Kashimochi"
OutFile "..\stage\Kashimochi.exe"
Icon "..\stage\icon.ico"
SilentInstall silent
RequestExecutionLevel user
VIProductVersion "1.10.0.0"
VIAddVersionKey "ProductName" "Kashimochi"
VIAddVersionKey "FileDescription" "Kashimochi"
VIAddVersionKey "FileVersion" "1.10.0"
VIAddVersionKey "LegalCopyright" "© 2026 Skyl3t-tech · GPL-3.0"
Section
  SetOutPath "$EXEDIR\app"
  IfFileExists "$EXEDIR\python\pythonw.exe" +3
    MessageBox MB_ICONSTOP "Kashimochi is incomplete. Please run Kashimochi-Setup.exe again."
    Quit
  Exec '"$EXEDIR\python\pythonw.exe" "$EXEDIR\app\lyricards.pyw"'
SectionEnd
