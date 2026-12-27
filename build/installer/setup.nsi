Unicode true
; The Windows installer of 2.0. Every name, id and the version come from app/appname.py and app/version.py through
; ..\stage\names.nsh (written by build\make_stage.ps1 with build\names.py): nothing here spells the app's name.
; 2.0 installs into its OWN folder (%LOCALAPPDATA%\Programs\<INSTALL_SLUG>) and keeps the library outside it
; (%LOCALAPPDATA%\<DATA_ID>, spec §4). It never installs into a 1.x folder, never runs 1.x's uninstaller and never
; changes 1.x's shortcuts or uninstall entry: 2.0 offers to copy the 1.x library when it first opens (app/libmove.py).
!include "..\stage\names.nsh"
!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "nsDialogs.nsh"
!define UNKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall"
!define HOME "$LOCALAPPDATA\${DATA_ID}"
!define OLD_HOME "$LOCALAPPDATA\${OLD_DATA_ID}"  ; 0.5.0 and 0.5.1: the app renames it when it opens (app/homemove.py)
SetCompressor /SOLID lzma
SetCompressorDictSize 64
Name "${INSTALL_NAME}"
OutFile "..\${WIN_SETUP}"
InstallDir "$LOCALAPPDATA\Programs\${INSTALL_SLUG}"
InstallDirRegKey HKCU "${UNKEY}\${INSTALL_SLUG}" "InstallLocation"
RequestExecutionLevel user
BrandingText "${INSTALL_NAME} ${VERSION} · free software (GPL-3.0)"
VIProductVersion "${VERSION_NUM}"
VIAddVersionKey "ProductName" "${INSTALL_NAME}"
VIAddVersionKey "FileDescription" "${INSTALL_NAME} setup"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "© 2026 ${PUBLISHER} · GPL-3.0"
ShowInstDetails show
Var Existing
Var FromOld
Var OldDir
Var Dlg
Var LangCombo
Var ModelCombo
Var UiLang
Var Model
!define MUI_ICON "..\stage\icon.ico"
!define MUI_UNICON "..\stage\icon.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${INSTALL_NAME} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Learn Korean, Japanese and Chinese from the songs you love.$\r$\n$\r$\nThe app takes about 1.2 GB. You can download the speech model that writes down lyrics (about 1.6 GB) during the installation, or later with your first song.$\r$\n$\r$\nYour songs and decks are kept in your own folder (${HOME}), so updating or uninstalling never touches them. A library from version 1 stays where it is: the app offers to copy it when it opens."
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose where to install ${INSTALL_NAME}. Your songs, decks and speech models are not kept here but in ${HOME}."
!define MUI_FINISHPAGE_RUN "$INSTDIR\${INSTALL_SLUG}.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open ${INSTALL_NAME}"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\stage\LICENSE"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirLeave
!insertmacro MUI_PAGE_DIRECTORY
Page custom OptionsPage OptionsLeave
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; $R8 = a folder -> $R9 = "1" when a 1.x install is there (its library is inside it, or its launcher without ours)
Function OldInstallAt
  StrCpy $R9 "0"
  ${If} ${FileExists} "$R8\data\*.*"
    StrCpy $R9 "1"
  ${ElseIf} ${FileExists} "$R8\${OLD_NAME_1}.exe"
  ${OrIf} ${FileExists} "$R8\${OLD_NAME_2}.exe"
    ${IfNot} ${FileExists} "$R8\${INSTALL_SLUG}.exe"
      StrCpy $R9 "1"
    ${EndIf}
  ${EndIf}
FunctionEnd

; The app gets a folder of its own (review 22 Dec): the install replaces "app" and "python" in $INSTDIR, and those could be
; someone's own in a folder such as D:\. In a folder that holds other things and not this app, it goes into <INSTALL_SLUG>.
; $R9 = "1" when $INSTDIR was changed.
Function OwnFolder
  StrCpy $R9 "0"
  ${GetFileName} "$INSTDIR" $R7
  ${If} $R7 != "${INSTALL_SLUG}"
  ${AndIfNot} ${FileExists} "$INSTDIR\${INSTALL_SLUG}.exe"
    ${DirState} "$INSTDIR" $R7
    ${If} $R7 == "1"
      ${If} $INSTDIR != ""
        StrCpy $R7 $INSTDIR "" -1
        ${If} $R7 == "\"
          StrCpy $INSTDIR $INSTDIR -1
        ${EndIf}
      ${EndIf}
      StrCpy $INSTDIR "$INSTDIR\${INSTALL_SLUG}"
      StrCpy $R9 "1"
    ${EndIf}
  ${EndIf}
FunctionEnd

Function .onInit
  StrCpy $FromOld "0"
  StrCpy $OldDir ""
  ; 1.x's own updater runs this file as "/S /UPDATE /D=<its folder>": 2.0 goes into its own folder instead, beside it
  StrCpy $R8 $INSTDIR
  Call OldInstallAt
  ${If} $R9 == "1"
    StrCpy $FromOld "1"
    StrCpy $OldDir $INSTDIR
    ReadRegStr $0 HKCU "${UNKEY}\${INSTALL_SLUG}" "InstallLocation"
    ${If} $0 == ""
    ${OrIfNot} ${FileExists} "$0\*.*"
      StrCpy $0 "$LOCALAPPDATA\Programs\${INSTALL_SLUG}"
    ${EndIf}
    StrCpy $INSTDIR $0
  ${EndIf}
  Call OwnFolder
  ${If} $OldDir == ""
    ReadRegStr $OldDir HKCU "${UNKEY}\${OLD_NAME_1}" "InstallLocation"
  ${EndIf}
  ${If} $OldDir == ""
    ReadRegStr $OldDir HKCU "${UNKEY}\${OLD_NAME_2}" "InstallLocation"
  ${EndIf}
  ; already installed (2.0 or later): an update, so the app's language and speech model stay as they are
  StrCpy $Existing "0"
  ${If} ${FileExists} "$INSTDIR\${INSTALL_SLUG}.exe"
    StrCpy $Existing "1"
  ${EndIf}
  StrCpy $UiLang "en"
  StrCpy $Model "turbo"
  ; /MODEL=small|turbo|…|none: the speech model for a silent install (none: download it with the first song)
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/MODEL=" $R1
  ${IfNot} ${Errors}
    StrCpy $Model $R1
    StrCmp $Model "none" 0 +2
      StrCpy $Model ""
  ${EndIf}
  ${If} $FromOld == "1"
    StrCpy $Model ""  ; coming from 1.x: its models are copied with its library, nothing to download now
  ${EndIf}
FunctionEnd

Function DirLeave
  StrCpy $R8 $INSTDIR
  Call OldInstallAt
  ${If} $R9 == "1"
    MessageBox MB_ICONEXCLAMATION "This folder holds version 1 of the app and its library. Choose another folder: version 1 stays as it is, and ${INSTALL_NAME} offers to copy its library when it opens."
    Abort
  ${EndIf}
  Call OwnFolder
  ${If} $R9 == "1"
    MessageBox MB_OKCANCEL|MB_ICONINFORMATION "This folder has other files in it, so ${INSTALL_NAME} goes into its own folder there:$\r$\n$\r$\n$INSTDIR" IDOK +2
    Abort
  ${EndIf}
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
  ; already on this computer (2.0's models, or version 1's, which are copied with its library)
  ${If} ${FileExists} "${HOME}\models\turbo\model.bin"
  ${OrIf} ${FileExists} "${OLD_HOME}\models\turbo\model.bin"
  ${OrIf} ${FileExists} "$OldDir\models\turbo\model.bin"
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

Section "${INSTALL_NAME}"
  ; close a running copy of THIS install so its files can be replaced (version 1, in its own folder, is left alone)
  nsExec::Exec `powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $$_.ExecutablePath -like '$INSTDIR\python\*' } | ForEach-Object { Stop-Process -Id $$_.ProcessId -Force }"`
  Sleep 500
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\python"
  SetOutPath "$INSTDIR"
  File "..\stage\${INSTALL_SLUG}.exe"
  File "..\stage\icon.ico"
  File "..\stage\LICENSE"
  File "..\stage\THIRD_PARTY_NOTICES.md"
  File /r "..\stage\app"
  File /r "..\stage\python"
  File /r "..\stage\tools"
  File /r "..\stage\dicts"
  ; the installer's choices, for the app's first start (never over a library that's already there)
  ${If} $Existing != "1"
  ${AndIf} $FromOld != "1"
  ${AndIfNot} ${FileExists} "${HOME}\data\library.db"
  ${AndIfNot} ${FileExists} "${OLD_HOME}\data\library.db"
    CreateDirectory "${HOME}\data"
    FileOpen $0 "${HOME}\data\install.json" w
    FileWrite $0 '{"ui_lang": "$UiLang", "model": "$Model"}'
    FileClose $0
  ${EndIf}
  ${If} $Existing != "1"
  ${AndIf} $Model != ""
  ${AndIfNot} ${FileExists} "${HOME}\models\$Model\model.bin"
  ${AndIfNot} ${FileExists} "${OLD_HOME}\models\$Model\model.bin"
    DetailPrint "Downloading the speech model ($Model). This can take a few minutes..."
    nsExec::ExecToLog '"$INSTDIR\python\python.exe" -u "$INSTDIR\app\fetch_model.py" $Model'
    Pop $0
  ${EndIf}
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\${INSTALL_NAME}.lnk" "$INSTDIR\${INSTALL_SLUG}.exe" "" "$INSTDIR\icon.ico"
  CreateShortcut "$DESKTOP\${INSTALL_NAME}.lnk" "$INSTDIR\${INSTALL_SLUG}.exe" "" "$INSTDIR\icon.ico"
  !define KEY "${UNKEY}\${INSTALL_SLUG}"
  WriteRegStr HKCU "${KEY}" "DisplayName" "${INSTALL_NAME}"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "${HOMEPAGE}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" $0
  ; started by an updater (this app's, or version 1's): open the app again when done
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\${INSTALL_SLUG}.exe"'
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
  Delete "$INSTDIR\${INSTALL_SLUG}.exe"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\THIRD_PARTY_NOTICES.md"
  Delete "$SMPROGRAMS\${INSTALL_NAME}.lnk"
  Delete "$DESKTOP\${INSTALL_NAME}.lnk"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNKEY}\${INSTALL_SLUG}"
  ; the library is never deleted here (spec §4): it's the person's, in its own folder
  ${If} ${FileExists} "${OLD_HOME}\data\library.db"
  ${AndIfNot} ${FileExists} "${HOME}\data\library.db"  ; (uninstalled before 0.5.2 was ever opened)
    DetailPrint "Your songs, decks and speech models were kept in ${OLD_HOME}."
  ${Else}
    DetailPrint "Your songs, decks and speech models were kept in ${HOME}."
  ${EndIf}
SectionEnd
