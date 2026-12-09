Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"
SetCompressor /SOLID lzma
SetCompressorDictSize 64
Name "Kashimochi"
OutFile "..\Kashimochi-Setup.exe"
InstallDir "$LOCALAPPDATA\Programs\Kashimochi"
InstallDirRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kashimochi" "InstallLocation"
RequestExecutionLevel user
BrandingText "Kashimochi · free software (GPL-3.0)"
VIProductVersion "1.10.1.0"
VIAddVersionKey "ProductName" "Kashimochi"
VIAddVersionKey "FileDescription" "Kashimochi setup"
VIAddVersionKey "FileVersion" "1.10.1"
VIAddVersionKey "LegalCopyright" "© 2026 Skyl3t-tech · GPL-3.0"
ShowInstDetails show
Var Existing
Var Dlg
Var LangCombo
Var ModelCombo
Var UiLang
Var Model
!define MUI_ICON "..\stage\icon.ico"
!define MUI_UNICON "..\stage\icon.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Kashimochi"
!define MUI_WELCOMEPAGE_TEXT "Learn Korean, Japanese and Chinese from the songs you love.$\r$\n$\r$\nThe app takes about 1.2 GB. You can download the speech model that writes down lyrics (about 1.6 GB) during the installation, or later with your first song.$\r$\n$\r$\nYour songs and decks are kept when you update."
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose where to install Kashimochi. Pick a drive with a few GB free; your songs and the speech model are kept in this folder too."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Kashimochi.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open Kashimochi"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\stage\LICENSE"
!insertmacro MUI_PAGE_DIRECTORY
Page custom OptionsPage OptionsLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ; started with /D (the app's own updater gives its folder): that folder; otherwise where it was installed
  StrCpy $0 ""
  ${If} ${FileExists} "$INSTDIR\Kashimochi.exe"
  ${OrIf} ${FileExists} "$INSTDIR\Lyricards.exe"
    StrCpy $0 $INSTDIR
  ${EndIf}
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kashimochi" "InstallLocation"
  ${EndIf}
  ${If} $0 != ""
  ${AndIfNot} ${FileExists} "$0\*.*"
    StrCpy $0 ""  ; that folder isn't there any more (moved or renamed)
  ${EndIf}
  ${If} $0 == ""
    ; the app's former name: an update keeps the folder it was installed in
    ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lyricards" "InstallLocation"
    ${IfNot} ${FileExists} "$0\*.*"
      StrCpy $0 ""
    ${EndIf}
  ${EndIf}
  StrCpy $Existing "0"
  ${If} $0 != ""
    StrCpy $INSTDIR $0
    ; already installed: this is an update, so the app's language and speech model stay as they are
    ${If} ${FileExists} "$0\Kashimochi.exe"
    ${OrIf} ${FileExists} "$0\Lyricards.exe"
      StrCpy $Existing "1"
    ${EndIf}
  ${EndIf}
  StrCpy $UiLang "en"
  StrCpy $Model "turbo"
FunctionEnd

Function OptionsPage
  ${If} $Existing == "1"
    Abort
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "Options" "The app's language, and the speech model that writes down lyrics."
  nsDialogs::Create 1018
  Pop $Dlg
  ${NSD_CreateLabel} 0 0 100% 12u "App language (you can change it later in Settings):"
  Pop $0
  ${NSD_CreateDropList} 0 14u 60% 100u ""
  Pop $LangCombo
  ${NSD_CB_AddString} $LangCombo "English"
  ${NSD_CB_AddString} $LangCombo "Français (French)"
  ${NSD_CB_AddString} $LangCombo "日本語 (Japanese)"
  ${NSD_CB_AddString} $LangCombo "한국어 (Korean)"
  ${NSD_CB_AddString} $LangCombo "简体中文 (Chinese, Simplified)"
  ${NSD_CB_AddString} $LangCombo "繁體中文 (Chinese, Traditional)"
  ${NSD_CB_AddString} $LangCombo "Español (Spanish)"
  ${NSD_CB_SelectString} $LangCombo "English"
  ${NSD_CreateLabel} 0 42u 100% 26u "Speech model: download it now so your first song is ready sooner. It runs on your computer and downloads only once."
  Pop $0
  ${NSD_CreateDropList} 0 70u 100% 100u ""
  Pop $ModelCombo
  ${NSD_CB_AddString} $ModelCombo "Turbo: accurate and fast (1.6 GB, recommended)"
  ${NSD_CB_AddString} $ModelCombo "Small: quickest, less accurate (480 MB)"
  ${NSD_CB_AddString} $ModelCombo "Medium (1.5 GB)"
  ${NSD_CB_AddString} $ModelCombo "Large: most accurate, slowest (3 GB)"
  ${NSD_CB_AddString} $ModelCombo "Don't download now (it downloads with the first song)"
  ${If} ${FileExists} "$INSTDIR\models\turbo\model.bin"
    ${NSD_CB_SelectString} $ModelCombo "Don't download now (it downloads with the first song)"
  ${Else}
    ${NSD_CB_SelectString} $ModelCombo "Turbo: accurate and fast (1.6 GB, recommended)"
  ${EndIf}
  nsDialogs::Show
FunctionEnd

Function OptionsLeave
  ; by position in the list, so it doesn't depend on how the names are encoded
  SendMessage $LangCombo ${CB_GETCURSEL} 0 0 $0
  StrCpy $UiLang "en"
  StrCmp $0 1 0 +2
    StrCpy $UiLang "fr"
  StrCmp $0 2 0 +2
    StrCpy $UiLang "ja"
  StrCmp $0 3 0 +2
    StrCpy $UiLang "ko"
  StrCmp $0 4 0 +2
    StrCpy $UiLang "zh-Hans"
  StrCmp $0 5 0 +2
    StrCpy $UiLang "zh-Hant"
  StrCmp $0 6 0 +2
    StrCpy $UiLang "es"
  ${NSD_GetText} $ModelCombo $0
  StrCpy $1 $0 5
  StrCpy $Model ""
  StrCmp $1 "Turbo" 0 +2
    StrCpy $Model "turbo"
  StrCmp $1 "Small" 0 +2
    StrCpy $Model "small"
  StrCmp $1 "Mediu" 0 +2
    StrCpy $Model "medium"
  StrCmp $1 "Large" 0 +2
    StrCpy $Model "large-v3"
FunctionEnd

Section "Kashimochi"
  ; close a running copy so its files can be replaced
  nsExec::Exec `powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -like '$INSTDIR\python\*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force }"`
  Sleep 500
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR"
  File "..\stage\Kashimochi.exe"
  ; the former name's launcher, shortcuts and uninstall entry
  Delete "$INSTDIR\Lyricards.exe"
  Delete "$SMPROGRAMS\Lyricards.lnk"
  Delete "$DESKTOP\Lyricards.lnk"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lyricards"
  File "..\stage\icon.ico"
  File "..\stage\LICENSE"
  File "..\stage\THIRD_PARTY_NOTICES.md"
  File /r "..\stage\app"
  File /r "..\stage\python"
  File /r "..\stage\tools"
  File /r "..\stage\dicts"
  CreateDirectory "$INSTDIR\models"
  CreateDirectory "$INSTDIR\data"
  ${If} $Existing != "1"
    FileOpen $0 "$INSTDIR\data\install.json" w
    FileWrite $0 '{"ui_lang": "$UiLang", "model": "$Model"}'
    FileClose $0
  ${EndIf}
  ${If} $Existing != "1"
  ${AndIf} $Model != ""
  ${AndIfNot} ${FileExists} "$INSTDIR\models\$Model\model.bin"
    DetailPrint "Downloading the speech model ($Model). This can take a few minutes..."
    nsExec::ExecToLog '"$INSTDIR\python\python.exe" -u "$INSTDIR\app\fetch_model.py" $Model'
    Pop $0
  ${EndIf}
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\Kashimochi.lnk" "$INSTDIR\Kashimochi.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$DESKTOP\Kashimochi.lnk" "$INSTDIR\Kashimochi.exe" "" "$INSTDIR\icon.ico"
  !define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kashimochi"
  WriteRegStr HKCU "${KEY}" "DisplayName" "Kashimochi"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "1.10.1"
  WriteRegStr HKCU "${KEY}" "Publisher" "Skyl3t-tech"
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "https://github.com/Skyl3t-tech/Kashimochi"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $0
  ; started by the app's own updater: open Kashimochi again when done
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\Kashimochi.exe"'
  ${EndIf}
SectionEnd

Section "Uninstall"
  nsExec::Exec `powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -like '$INSTDIR\python\*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force }"`
  Sleep 500
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\tools"
  RMDir /r "$INSTDIR\dicts"
  RMDir /r "$INSTDIR\gpu"
  Delete "$INSTDIR\Kashimochi.exe"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\THIRD_PARTY_NOTICES.md"
  Delete "$SMPROGRAMS\Kashimochi.lnk"
  Delete "$DESKTOP\Kashimochi.lnk"
  MessageBox MB_YESNO|MB_ICONQUESTION "Also delete your songs, decks and the downloaded speech models?$\r$\n$\r$\nChoose No to keep them for a later install." IDNO keep
    RMDir /r "$INSTDIR\data"
    RMDir /r "$INSTDIR\models"
  keep:
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\Kashimochi"
SectionEnd
