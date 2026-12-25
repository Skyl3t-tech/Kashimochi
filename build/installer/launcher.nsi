Unicode true
; The program people open: starts the app's own Python on app\lyricards.pyw. Every name comes from app/appname.py
; through ..\stage\names.nsh (written by build\make_stage.ps1 with build\names.py).
!include "..\stage\names.nsh"
Name "${INSTALL_NAME}"
OutFile "..\stage\${INSTALL_SLUG}.exe"
Icon "..\stage\icon.ico"
SilentInstall silent
RequestExecutionLevel user
VIProductVersion "${VERSION_NUM}"
VIAddVersionKey "ProductName" "${INSTALL_NAME}"
VIAddVersionKey "FileDescription" "${INSTALL_NAME}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "© 2026 ${PUBLISHER} · GPL-3.0"
Section
  SetOutPath "$EXEDIR\app"
  IfFileExists "$EXEDIR\python\pythonw.exe" +3
    MessageBox MB_ICONSTOP "${INSTALL_NAME} is incomplete. Please run its installer again."
    Quit
  Exec '"$EXEDIR\python\pythonw.exe" "$EXEDIR\app\lyricards.pyw"'
SectionEnd
