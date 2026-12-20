; Save Garage for Windows: the installer.
;
; NSIS 3 with Modern UI 2 for the window and nsDialogs for the pages, built on Linux by build_installer.sh with the
; makensis in electron-builder's cache (no Windows needed):
;   ./build_installer.sh ["build/<version>/Save Garage"]  ->  build/<version>/SaveGarage-<version>-windows-x64-setup.exe
; build.sh runs it after every app build.
;
; What it does (the decisions are the Inno Setup draft's, SaveGarage.iss, which this replaces):
; - Installs for the current Windows user only, without administrator rights. The folder is the player's choice, on
;   any drive (the folder page, after the welcome page); %LOCALAPPDATA%\Programs\Save Garage is offered first. It has
;   to be one the engine's in-app updater can write to without administrator rights, so setup refuses Program Files,
;   the Windows folder, the top of a drive, network drives and UNC paths, the data folder, a folder holding other
;   files (an earlier Save Garage is fine), and any folder it can't make a file in (sgCheckDir). An update or a
;   reinstall uses the folder Save Garage is in (Apps & features' InstallLocation) without asking, unless the player
;   clicks "Change folder": then Save Garage moves, and the old folder's copy is removed. The data folder never moves.
; - A Start menu shortcut and, if ticked on the last page, a desktop one. Both carry the taskbar ID the app sets
;   (NotHGM.SaveGarage), so a pinned Save Garage and its window are one taskbar button.
; - An entry in Apps & features (HKCU): name, version, publisher, icon, size and savegarage.dev.
; - Updates: a running Save Garage is closed first, after asking, with "Save Garage.exe" --quit. That stops the engine
;   properly, and the app asks its own user first when a PS5 transfer runs or the page has unsaved edits. app\ is
;   only replaced when the engine in it isn't newer than this setup's: the in-app updater may already have installed
;   a newer one, which must not be rolled back.
; - The uninstaller removes the program, app\ and the updater's .update\, and asks before deleting the data folder
;   (%LOCALAPPDATA%\SaveGarage: downloaded saves, backups, PS5 pairings, the GarlicSaves sign-in, settings, the app's
;   logs). By default the data stays.
; - Silent: /S installs or updates with no questions (a running Save Garage is closed); /D=<folder> picks the folder,
;   checked as the folder page checks it (exit code 2 when it's refused). The uninstaller's /S keeps the data;
;   "/S /deletedata" deletes it too.
; - A folder that refuses a file part way through (1.56.0, haydyboy20: "error writing to file python314.zip", then
;   app.js, then es.json: antivirus or Windows' Controlled folder access): setup says so in words, names the folder and
;   what usually blocks it, and offers Retry. A file it can't open (SetOverwrite try sets the error flag instead of
;   NSIS's own box) is asked about in the section and tried again there (sgWriteFailed). A file that stops part way is
;   NSIS's own stop ("^ErrorWriting", reworded here); then setup offers to start again on the same folder (/sgretry,
;   sgWriteRetry), where another one can be picked. A new install's half-written files are taken away first. Silent:
;   exit code 5.
; - The look: the app's own night palette, art and display typeface, from installer/make_installer_art.py.
;
; Not signed: until there is a code-signing certificate, SmartScreen says "Windows protected your PC" (More info, then
; Run anyway).

Unicode true

!macro sgRequire NAME
  !ifndef ${NAME}
    !error "${NAME} isn't set: build the installer with build_installer.sh"
  !endif
!macroend
!insertmacro sgRequire VERSION       ; the engine version in app\build.json, x.y.z
!insertmacro sgRequire SOURCE_DIR    ; the app folder: Save Garage.exe, WebView2Loader.dll, app\
!insertmacro sgRequire ART_DIR       ; make_installer_art.py's output
!insertmacro sgRequire ICON          ; the app's icon (.ico)
!insertmacro sgRequire OUT_FILE
!insertmacro sgRequire PLUGIN_DIR    ; nsis-resources' x86-unicode plugins (WinShell)
!insertmacro sgRequire PAYLOAD_KB    ; what the app folder takes, in KB (these stubs leave the section instructions out)
!insertmacro sgRequire MAX_DIR       ; the longest install folder path the app's files still fit under (MAX_PATH)

!define APP "Save Garage"
!define EXE "Save Garage.exe"
!define UNINSTALLER "Uninstall Save Garage.exe"
!define APP_ID "NotHGM.SaveGarage"
; the draft's AppId: permanent once released
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\{6B1E3C52-8F0A-4E1D-9B7C-5A2D4F6E8C31}"
!define SITE "https://savegarage.dev"
!define WEBVIEW2_URL "https://developer.microsoft.com/microsoft-edge/webview2/"
!define WEBVIEW2_CLIENT "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define COPYRIGHT "Copyright (C) 2026 NotHGM. GNU GPL v3 with the additional terms in NOTICE."
!define TAGLINE "Edit your GTA VI story save on PS5"
!define DEFAULT_DIR "$LOCALAPPDATA\Programs\${APP}"
!define DATA_DIR "$LOCALAPPDATA\SaveGarage"
!getdllversion "${SOURCE_DIR}/${EXE}" SHELL_V_

Name "${APP}"
Caption "Save Garage setup"
UninstallCaption "Remove Save Garage"
OutFile "${OUT_FILE}"
InstallDir "${DEFAULT_DIR}"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
RequestExecutionLevel user
ManifestDPIAware true
ManifestSupportedOS all
SetCompressor /SOLID /FINAL lzma
SetCompressorDictSize 64
SetDatablockOptimize on
CRCCheck on
AllowSkipFiles off
ShowInstDetails nevershow
ShowUninstDetails nevershow
AutoCloseWindow true
BrandingText " "
SetFont "Segoe UI" 9
CompletedText "Done"
FileErrorText "Setup can't write this file:$\r$\n$\r$\n$0$\r$\n$\r$\nIf Save Garage is open, close it. Antivirus or Windows' Controlled folder access may also be blocking the folder: allow Save Garage's setup there. Then click Retry." \
              "Setup can't write this file:$\r$\n$\r$\n$0$\r$\n$\r$\nIf Save Garage is open, close it. Antivirus or Windows' Controlled folder access may also be blocking the folder: allow Save Garage's setup there. Then click Retry."

VIProductVersion "${VERSION}.0"
VIFileVersion "${VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName" "${APP}"
VIAddVersionKey /LANG=1033 "CompanyName" "NotHGM"
VIAddVersionKey /LANG=1033 "LegalCopyright" "${COPYRIGHT}"
VIAddVersionKey /LANG=1033 "FileDescription" "Save Garage setup"
VIAddVersionKey /LANG=1033 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${VERSION}"

!include MUI2.nsh
!include LogicLib.nsh
!include nsDialogs.nsh
!include FileFunc.nsh
!include WordFunc.nsh
!include WinVer.nsh
!include x64.nsh
!include WinMessages.nsh
!include Util.nsh
!include "${ART_DIR}/art.nsh"
!addplugindir /x86-unicode "${PLUGIN_DIR}"

; ------------------------------------------------------------------------------------------------------------ frame
; MUI2 draws the window: the header strip on the progress page, the bottom strip with the buttons, the icons. Its
; colours reach the header; make_installer_art.py's bitmaps go into it, and sgGUIInit below darkens the rest.
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_BGCOLOR "${SG_NIGHT_900}"
!define MUI_TEXTCOLOR "${SG_SHELL}"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_RIGHT
!define MUI_HEADERIMAGE_BITMAP "${ART_DIR}/header-100.bmp"
!define MUI_HEADERIMAGE_UNBITMAP "${ART_DIR}/header-100.bmp"
!define MUI_CUSTOMFUNCTION_GUIINIT sgGUIInit
!define MUI_CUSTOMFUNCTION_UNGUIINIT un.sgGUIInit
; No "are you sure?" on Cancel: before Install nothing has happened yet, and during it Cancel is off.

Var sgMutex          ; the app's single-instance mutex: Local\SaveGarage.Desktop.<id>
Var sgOld            ; the installed engine version ("" when there is none)
Var sgMode           ; install, update, reinstall or newer (the installed engine is newer than this setup's)
Var sgKeepApp        ; 1: keep the installed app\ (its engine is newer)
Var sgKeepExe        ; 1: keep the installed Save Garage.exe (it's newer)
Var sgAsked          ; 1: the user agreed to close a running Save Garage
Var sgWebView2       ; 1: the WebView2 Runtime is installed
Var sgHC             ; 1: high contrast is on (then the system's colours stay)
Var sgFontOK         ; 1: ArchivoSG.ttf is loaded
Var sgFontTitle
Var sgFontHead
Var sgFontLead
Var sgDialog
Var sgArt            ; the page's sidebar bitmap (HBITMAP), freed when the page goes
Var sgCheckRun
Var sgCheckDesktop
Var sgCheckData
Var sgDeleteData     ; uninstaller: 1 to delete the data folder
Var sgHeadTitle
Var sgHeadSub
Var sgHorizon        ; the sunset line under the header
Var sgPrev           ; the folder Save Garage is installed in now ("" when it isn't)
Var sgAppDir         ; the folder whose Save Garage is closed before the files change: $sgPrev, else $INSTDIR
Var sgChange         ; 1: the player clicked "Change folder" on the welcome page of an update or reinstall
Var sgDirEdit        ; the folder page's box, its line about space, and what was typed in it
Var sgDirInfo
Var sgDirText
Var sgDirWhy         ; sgCheckDir's answer: what's wrong with the folder ("" when it's fine), and the folder written out
Var sgDirPath
Var sgWriting        ; 1 while the section writes the app's files: a stop then is a write that failed part way
Var sgFresh          ; 1: the install folder had no Save Garage in it before (a failed write's files are taken away)
Var sgWriteAsked     ; 1: sgWriteRetry has asked already
Var sgAbortSub       ; the progress page's subtitle when setup didn't finish

; ------------------------------------------------------------------------------------------------------------ pages
Page custom sgWelcome sgWelcomeLeave
Page custom sgFolder sgFolderLeave

!define MUI_PAGE_HEADER_TEXT "$sgHeadTitle"
!define MUI_PAGE_HEADER_SUBTEXT "$sgHeadSub"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW sgProgressShow
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Save Garage is installed"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT " "
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE sgProgressLeave
!define MUI_INSTFILESPAGE_ABORTHEADER_TEXT "Setup didn't finish"
!define MUI_INSTFILESPAGE_ABORTHEADER_SUBTEXT "$sgAbortSub"
!insertmacro MUI_PAGE_INSTFILES

Page custom sgFinish sgFinishLeave

UninstPage custom un.sgConfirm un.sgConfirmLeave

; MUI2's page macro unsets the finish header's defines but not the abort header's (it unsets a misspelt name)
!undef MUI_INSTFILESPAGE_ABORTHEADER_TEXT
!undef MUI_INSTFILESPAGE_ABORTHEADER_SUBTEXT
!define MUI_PAGE_HEADER_TEXT "$sgHeadTitle"
!define MUI_PAGE_HEADER_SUBTEXT "$sgHeadSub"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.sgProgressShow
!define MUI_INSTFILESPAGE_FINISHHEADER_TEXT "Save Garage is removed"
!define MUI_INSTFILESPAGE_FINISHHEADER_SUBTEXT " "
!define MUI_INSTFILESPAGE_ABORTHEADER_TEXT "Save Garage wasn't removed"
!define MUI_INSTFILESPAGE_ABORTHEADER_SUBTEXT "Close this window, and try again when you're ready."
!insertmacro MUI_UNPAGE_INSTFILES

UninstPage custom un.sgDone

!insertmacro MUI_LANGUAGE "English"

; NSIS's own words when a file stops part way (a write that failed after the file was opened: antivirus or Controlled
; folder access stepping in, say). It adds the file's path; the install stops there, and sgWriteRetry says what next.
LangString ^ErrorWriting ${LANG_ENGLISH} "Setup couldn't finish writing a file, so it stopped. Antivirus or Windows' Controlled folder access may be blocking the folder.$\r$\n$\r$\nThe file: "

; The pages' art and the title typeface go first in the (solid) archive, so they unpack at once.
ReserveFile "${ART_DIR}/ArchivoSG.ttf"
ReserveFile "${ART_DIR}/horizon.bmp"
ReserveFile "${ART_DIR}/sidebar-*.bmp"
ReserveFile "${ART_DIR}/header-*.bmp"
ReserveFile /plugin nsDialogs.dll
ReserveFile /plugin System.dll

; ---------------------------------------------------------------------------------------------- building the pages
; Colours, unless high contrast is on.
!macro sgColors HWND FG BG
  ${If} $sgHC != 1
    SetCtlColors ${HWND} "${FG}" "${BG}"
  ${EndIf}
!macroend

; Text on a page: x, y, width, height (dialog units), colour, font (0: the dialog's), text. Leaves the control in $0.
!macro sgText X Y W H FG FONT TEXT
  ${NSD_CreateLabel} ${X}u ${Y}u ${W}u ${H}u "${TEXT}"
  Pop $0
  !insertmacro sgColors $0 "${FG}" "${SG_NIGHT_900}"
  ${If} ${FONT} <> 0
    SendMessage $0 ${WM_SETFONT} ${FONT} 0
  ${EndIf}
!macroend

; A path, shortened in the middle with "..." when it doesn't fit.
!macro sgPath X Y W H TEXT
  nsDialogs::CreateControl STATIC ${DEFAULT_STYLES}|${SS_NOPREFIX}|${SS_PATHELLIPSIS} 0 ${X}u ${Y}u ${W}u ${H}u "${TEXT}"
  Pop $0
  !insertmacro sgColors $0 "${SG_SHELL}" "${SG_NIGHT_900}"
!macroend

; A tick box whose text is in the page's colours. SetCtlColors doesn't reach a themed check box's text (NSIS bug
; #443), so it loses the theme and draws the classic way, as MUI2 itself does in high contrast. Leaves it in $0.
!macro sgCheckbox X Y W H TEXT
  ${NSD_CreateCheckbox} ${X}u ${Y}u ${W}u ${H}u "${TEXT}"
  Pop $0
  ${If} $sgHC != 1
    System::Call 'uxtheme::SetWindowTheme(p r0, w " ", w " ")'
  ${EndIf}
  !insertmacro sgColors $0 "${SG_SHELL}" "${SG_NIGHT_900}"
!macroend

!macro sgLink X Y W H TEXT FUNC
  ${NSD_CreateLink} ${X}u ${Y}u ${W}u ${H}u "${TEXT}"
  Pop $0
  !insertmacro sgColors $0 "${SG_FLAMINGO}" "${SG_NIGHT_900}"
  ${NSD_OnClick} $0 ${FUNC}
!macroend

; A last page has one button: it goes to the right, where Cancel was.
!macro sgLastButton TEXT
  SendMessage $mui.Button.Next ${WM_SETTEXT} 0 "STR:${TEXT}"
  System::Call 'user32::GetWindowRect(p $mui.Button.Cancel, @ r1)'
  System::Call 'user32::MapWindowPoints(p 0, p $HWNDPARENT, p r1, i 2)'
  System::Call '*$1(i .r2, i .r3, i, i)'
  System::Call 'user32::SetWindowPos(p $mui.Button.Next, p 0, i r2, i r3, i 0, i 0, i 0x15)'
  ShowWindow $mui.Button.Cancel ${SW_HIDE}
  ShowWindow $mui.Button.Next ${SW_SHOW}
!macroend

; Moves a control to a rectangle given in dialog units of its dialog (left, top, right, bottom).
!macro sgPlace DIALOG HWND L T R B
  System::Call '*(i ${L}, i ${T}, i ${R}, i ${B}) p .r9'
  System::Call 'user32::MapDialogRect(p ${DIALOG}, p r9)'
  System::Call '*$9(i .r5, i .r6, i .r7, i .r8)'
  System::Free $9
  IntOp $7 $7 - $5
  IntOp $8 $8 - $6
  System::Call 'user32::SetWindowPos(p ${HWND}, p 0, i r5, i r6, i r7, i r8, i 0x34)'
!macroend

; -------------------------------------------------------------------------- functions for setup and the uninstaller
!macro sgShared UN

; The name of the app's single-instance mutex (Program.cs, SingleInstance): "Local\SaveGarage.Desktop." and the first
; 16 hex digits, upper case, of SHA-256 over the user's SID as text. With it, "is Save Garage running?" has the same
; answer here as in the app, whatever folder it runs from.
Function ${UN}sgMutexName
  Push $0
  Push $1
  Push $2
  Push $3
  Push $4
  Push $5
  Push $6
  Push $7
  StrCpy $sgMutex ""
  StrCpy $6 ""
  System::Call 'advapi32::OpenProcessToken(p -1, i 8, *p .r1) i .r0'
  ${If} $0 <> 0
    StrCpy $2 0
    System::Call 'advapi32::GetTokenInformation(p r1, i 1, p 0, i 0, *i .r2)'
    ${If} $2 > 0
      System::Alloc $2
      Pop $3
      System::Call 'advapi32::GetTokenInformation(p r1, i 1, p r3, i r2, *i .r2) i .r0'
      ${If} $0 <> 0
        System::Call '*$3(p .r4)'
        System::Call 'advapi32::ConvertSidToStringSidW(p r4, *p .r5) i .r0'
        ${If} $0 <> 0
          System::Call '*$5(&w256 .r6)'
          System::Call 'kernel32::LocalFree(p r5)'
        ${EndIf}
      ${EndIf}
      System::Free $3
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r1)'
  ${EndIf}
  ${If} $6 != ""
    ; PROV_RSA_AES, CRYPT_VERIFYCONTEXT, CALG_SHA_256; a SID is ASCII, so its UTF-8 is the same bytes
    System::Call 'advapi32::CryptAcquireContextW(*p .r1, p 0, p 0, i 24, i 0xF0000000) i .r0'
    ${If} $0 <> 0
      System::Call 'advapi32::CryptCreateHash(p r1, i 0x800C, p 0, i 0, *p .r2) i .r0'
      ${If} $0 <> 0
        StrLen $7 $6
        System::Call 'advapi32::CryptHashData(p r2, m r6, i r7, i 0) i .r0'
        System::Alloc 32
        Pop $3
        System::Call 'advapi32::CryptGetHashParam(p r2, i 2, p r3, *i 32, i 0) i .r0'
        ${If} $0 <> 0
          StrCpy $5 ""
          ${For} $7 0 7
            IntOp $4 $3 + $7
            System::Call '*$4(&i1 .r0)'
            IntOp $0 $0 & 0xFF
            IntFmt $0 "%02X" $0
            StrCpy $5 "$5$0"
          ${Next}
          StrCpy $sgMutex "Local\SaveGarage.Desktop.$5"
        ${EndIf}
        System::Free $3
        System::Call 'advapi32::CryptDestroyHash(p r2)'
      ${EndIf}
      System::Call 'advapi32::CryptReleaseContext(p r1, i 0)'
    ${EndIf}
  ${EndIf}
  Pop $7
  Pop $6
  Pop $5
  Pop $4
  Pop $3
  Pop $2
  Pop $1
  Pop $0
FunctionEnd

; Pushes 1 when Save Garage is running for this user (its mutex exists), else 0. Without a mutex name (if it couldn't
; be worked out), a locked Save Garage.exe in the install folder counts as running. The install folder here is
; $sgAppDir: the one Save Garage runs from, which isn't $INSTDIR while setup moves it to another folder.
Function ${UN}sgRunning
  Push $0
  Push $1
  StrCpy $1 0
  ${If} $sgMutex != ""
    System::Call 'kernel32::OpenMutexW(i 0x00100000, i 0, w "$sgMutex") p .r0'
    ${If} $0 P<> 0
      System::Call 'kernel32::CloseHandle(p r0)'
      StrCpy $1 1
    ${EndIf}
  ${ElseIf} ${FileExists} "$sgAppDir\${EXE}"
    ClearErrors
    FileOpen $0 "$sgAppDir\${EXE}" a
    ${If} ${Errors}
      StrCpy $1 1
    ${Else}
      FileClose $0
    ${EndIf}
  ${EndIf}
  StrCpy $0 $1
  Pop $1
  Exch $0
FunctionEnd

; Waits (up to about 15 s) until the program and its Python can be written to: the app lets go of its mutex just
; before its process ends, and the engine's processes end with it (they're in its job object).
Function ${UN}sgWaitForFiles
  Push $0
  Push $1
  Push $2
  StrCpy $2 0
  ${Do}
    StrCpy $1 0
    ${If} ${FileExists} "$sgAppDir\${EXE}"
      ClearErrors
      FileOpen $0 "$sgAppDir\${EXE}" a
      ${If} ${Errors}
        StrCpy $1 1
      ${Else}
        FileClose $0
      ${EndIf}
    ${EndIf}
    ${If} ${FileExists} "$sgAppDir\app\python\python.exe"
      ClearErrors
      FileOpen $0 "$sgAppDir\app\python\python.exe" a
      ${If} ${Errors}
        StrCpy $1 1
      ${Else}
        FileClose $0
      ${EndIf}
    ${EndIf}
    ${If} $1 = 0
    ${OrIf} $2 >= 60
      ${ExitDo}
    ${EndIf}
    Sleep 250
    IntOp $2 $2 + 1
  ${Loop}
  Pop $2
  Pop $1
  Pop $0
FunctionEnd

; Closes a running Save Garage the way it wants to be closed: "Save Garage.exe" --quit, which asks the running copy to
; quit and returns once it has (the app asks its user first when it's busy with the PS5 or has unsaved edits).
; Pushes 0 when Save Garage isn't running any more, 1 when the user gave up.
Function ${UN}sgCloseApp
  Push $0
  Push $1
  Push $2
  ${Do}
    Call ${UN}sgRunning
    Pop $0
    ${If} $0 = 0
      ${ExitDo}
    ${EndIf}
    ${If} $sgAsked != 1
      MessageBox MB_YESNO|MB_ICONQUESTION "Save Garage is open, and setup needs to close it first.$\r$\n$\r$\nClose Save Garage now?" /SD IDYES IDYES +2
        Goto sgCloseGaveUp
      StrCpy $sgAsked 1
    ${EndIf}
    DetailPrint "Closing Save Garage…"
    SetDetailsPrint none                       ; (ExecWait would put its command line on the status line)
    ${If} ${FileExists} "$sgAppDir\${EXE}"
      ExecWait '"$sgAppDir\${EXE}" --quit' $1
    ${Else}
      ; a copy somewhere else (the zip version) holds the mutex: ask it the way --quit does, then wait for it to go
      System::Call 'kernel32::OpenEventW(i 2, i 0, w "$sgMutex.quit") p .r1'
      ${If} $1 P<> 0
        System::Call 'user32::AllowSetForegroundWindow(i -1)'
        System::Call 'kernel32::SetEvent(p r1)'
        System::Call 'kernel32::CloseHandle(p r1)'
      ${EndIf}
      StrCpy $2 0
      ${Do}
        Sleep 500
        IntOp $2 $2 + 1
        Call ${UN}sgRunning
        Pop $1
        ${If} $1 = 0
        ${OrIf} $2 >= 180
          ${ExitDo}
        ${EndIf}
      ${Loop}
    ${EndIf}
    Call ${UN}sgWaitForFiles
    SetDetailsPrint textonly
    Call ${UN}sgRunning
    Pop $0
    ${If} $0 = 0
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Save Garage is still open. It may be finishing something with your PS5.$\r$\n$\r$\nWait for it to finish, or close it yourself, then click Retry." /SD IDCANCEL IDRETRY +2
      Goto sgCloseGaveUp
  ${Loop}
  Pop $2
  Pop $1
  Pop $0
  Push 0
  Return
  sgCloseGaveUp:
  Pop $2
  Pop $1
  Pop $0
  Push 1
FunctionEnd

; The engine version in <folder>\app\build.json ("version": "x.y.z"), or "". The folder in, the version out.
Function ${UN}sgEngineVersion
  Exch $0
  Push $1
  Push $2
  Push $3
  StrCpy $3 ""
  ClearErrors
  FileOpen $1 "$0\app\build.json" r
  ${IfNot} ${Errors}
    ${Do}
      ClearErrors
      FileRead $1 $2
      ${If} ${Errors}
        ${ExitDo}
      ${EndIf}
      ${WordFind2X} "$2" '"version": "' '"' "E+1" $0
      ${If} ${Errors}
        ClearErrors
        ${WordFind2X} "$2" '"version":"' '"' "E+1" $0
      ${EndIf}
      ${IfNot} ${Errors}
        StrCpy $3 $0
        ${ExitDo}
      ${EndIf}
    ${Loop}
    FileClose $1
  ${EndIf}
  StrCpy $0 $3
  Pop $3
  Pop $2
  Pop $1
  Exch $0
FunctionEnd

; A size in KB as words: "820 KB", "94 MB", "1.2 GB". In and out on the stack.
Function ${UN}sgSize
  Exch $0
  Push $1
  ${If} $0 < 1024
    StrCpy $0 "$0 KB"
  ${ElseIf} $0 < 1048576
    IntOp $0 $0 + 512
    IntOp $0 $0 / 1024
    StrCpy $0 "$0 MB"
  ${Else}
    IntOp $1 $0 * 10
    IntOp $1 $1 / 1048576
    IntOp $0 $1 / 10
    IntOp $1 $1 % 10
    StrCpy $0 "$0.$1 GB"
  ${EndIf}
  Pop $1
  Exch $0
FunctionEnd

; Shows the best of make_installer_art.py's bitmaps in a static control: the smallest one that covers it, centred
; (SS_CENTERIMAGE), so it's never stretched. In: the kind ("sidebar" or "header"), then the control. Out: the HBITMAP.
Function ${UN}sgSetArt
  Exch $1          ; the control
  Exch
  Exch $0          ; the kind
  Push $2
  Push $3
  Push $4
  Push $5
  Push $6
  System::Call 'user32::GetWindowLongW(p r1, i -16) i .r2'
  IntOp $2 $2 | ${SS_CENTERIMAGE}
  System::Call 'user32::SetWindowLongW(p r1, i -16, i r2)'
  System::Call 'user32::GetClientRect(p r1, @ r2)'
  System::Call '*$2(i, i, i .r3, i .r4)'
  ${If} $0 == "sidebar"
    !insertmacro SG_PICK_SIDEBAR $3 $4 $5
  ${Else}
    !insertmacro SG_PICK_HEADER $3 $4 $5
  ${EndIf}
  System::Call 'user32::LoadImageW(p 0, w "$PLUGINSDIR\$5.bmp", i 0, i 0, i 0, i 0x10) p .r6'
  SendMessage $1 ${STM_SETIMAGE} 0 $6 $2
  ${If} $2 <> 0
    System::Call 'gdi32::DeleteObject(p r2)'
  ${EndIf}
  StrCpy $0 $6
  Pop $6
  Pop $5
  Pop $4
  Pop $3
  Pop $2
  Exch $0
  Exch
  Pop $1
FunctionEnd

; Unpacks the art and loads the title typeface (only for the pages: a silent run needs neither).
Function ${UN}sgLoadLook
  InitPluginsDir
  SetOutPath "$PLUGINSDIR"
  File "${ART_DIR}/ArchivoSG.ttf"
  File "${ART_DIR}/horizon.bmp"
  File "${ART_DIR}/sidebar-*.bmp"
  File "${ART_DIR}/header-*.bmp"
  ; FR_PRIVATE: only this process sees it, and it goes when setup ends
  System::Call 'gdi32::AddFontResourceExW(w "$PLUGINSDIR\ArchivoSG.ttf", i 0x10, p 0) i .r0'
  ${If} $0 > 0
    StrCpy $sgFontOK 1
    CreateFont $sgFontTitle "${SG_DISPLAY_FONT}" 22 400
    CreateFont $sgFontHead "${SG_DISPLAY_FONT}" 15 400
  ${Else}
    CreateFont $sgFontTitle "Segoe UI Semibold" 17 600
    CreateFont $sgFontHead "Segoe UI Semibold" 12 600
  ${EndIf}
  CreateFont $sgFontLead "Segoe UI" 10 400
  ${If} ${IsHighContrastModeActive}
    StrCpy $sgHC 1
  ${EndIf}
FunctionEnd

Function ${UN}sgUnloadLook
  ${If} $sgFontOK = 1
    System::Call 'gdi32::RemoveFontResourceExW(w "$PLUGINSDIR\ArchivoSG.ttf", i 0x10, p 0)'
  ${EndIf}
FunctionEnd

; The window around the pages: a dark title bar, the canvas colour, the header with the sunset line under it and its
; title in the app's display face, a footer in the UI's floor colour under a hairline, and Windows' own dark buttons
; where it has them.
Function ${UN}sgGUIInit
  ${If} $sgHC = 1
    Return
  ${EndIf}
  ; DWMWA_USE_IMMERSIVE_DARK_MODE, then Windows 11's caption, border and caption text colours (as the app does)
  System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 20, *i 1, i 4)'
  System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 35, *i ${SG_REF_NIGHT_900}, i 4)'
  System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 34, *i ${SG_REF_NIGHT_900}, i 4)'
  System::Call 'dwmapi::DwmSetWindowAttribute(p $HWNDPARENT, i 36, *i ${SG_REF_SHELL}, i 4)'
  SetCtlColors $HWNDPARENT "" "${SG_NIGHT_900}"

  ; the header: the app's display face, the subtitle in the UI's secondary text colour, the art at the right
  SendMessage $mui.Header.Text ${WM_SETFONT} $sgFontHead 0
  SetCtlColors $mui.Header.SubText "${SG_HAZE}" "${SG_NIGHT_900}"
  !insertmacro sgPlace $HWNDPARENT $mui.Header.Text 12 6 228 20
  !insertmacro sgPlace $HWNDPARENT $mui.Header.SubText 13 21 228 33
  SetCtlColors $mui.Header.Image "" "${SG_NIGHT_900}"
  Push "header"
  Push $mui.Header.Image
  Call ${UN}sgSetArt
  Pop $0

  ; the line under the header: --sg-horizon instead of the etched line (1036), a new bitmap control the width of the
  ; window, its bitmap stretched to fit (that only ever repeats columns of a smooth gradient). New controls, because
  ; changing a static control's type after it's made doesn't take everywhere (Wine keeps drawing the old one).
  System::Call 'user32::GetClientRect(p $HWNDPARENT, @ r1)'
  System::Call '*$1(i, i, i .r6, i .r7)'
  GetDlgItem $0 $HWNDPARENT 1036
  System::Call 'user32::GetWindowRect(p r0, @ r1)'
  System::Call 'user32::MapWindowPoints(p 0, p $HWNDPARENT, p r1, i 2)'
  System::Call '*$1(i, i .r3, i, i .r5)'
  ShowWindow $0 ${SW_HIDE}
  IntOp $5 $5 - $3
  ${If} $5 < 2
    StrCpy $5 2
  ${EndIf}
  System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "", i 0x5400000E, i 0, i r3, i r6, i r5, p $HWNDPARENT, p 0, p 0, p 0) p .r8'
  System::Call 'user32::LoadImageW(p 0, w "$PLUGINSDIR\horizon.bmp", i 0, i r6, i r5, i 0x10) p .r9'
  SendMessage $8 ${STM_SETIMAGE} 0 $9
  StrCpy $sgHorizon $8

  ; the bottom: no etched lines and no branding text; a hairline (line-2) across the window where the line was, and
  ; under it a footer in the floor colour, behind the buttons (WS_CLIPSIBLINGS, bottom of the z-order)
  ShowWindow $mui.Line.Standard ${SW_HIDE}
  ShowWindow $mui.Line.FullWindow ${SW_HIDE}
  ShowWindow $mui.Branding.Text ${SW_HIDE}
  ShowWindow $mui.Branding.Background ${SW_HIDE}
  System::Call 'user32::GetWindowRect(p $mui.Line.FullWindow, @ r1)'
  System::Call 'user32::MapWindowPoints(p 0, p $HWNDPARENT, p r1, i 2)'
  System::Call '*$1(i, i .r3, i, i)'
  System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "", i 0x54000000, i 0, i r3, i r6, i 1, p $HWNDPARENT, p 0, p 0, p 0) p .r0'
  SetCtlColors $0 "" "${SG_LINE_2}"
  System::Call 'user32::SetWindowPos(p r0, p 1, i 0, i 0, i 0, i 0, i 0x13)'
  IntOp $3 $3 + 1
  IntOp $7 $7 - $3
  System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "", i 0x54000000, i 0, i r3, i r6, i r7, p $HWNDPARENT, p 0, p 0, p 0) p .r0'
  SetCtlColors $0 "" "${SG_NIGHT_950}"
  System::Call 'user32::SetWindowPos(p r0, p 1, i 0, i 0, i 0, i 0, i 0x13)'

  ; the buttons: Windows' own dark style where it has one (Windows 10 1809 and later); elsewhere they stay as they are
  ${If} ${AtLeastBuild} 17763
    System::Call 'uxtheme::SetWindowTheme(p $mui.Button.Next, w "DarkMode_Explorer", p 0)'
    System::Call 'uxtheme::SetWindowTheme(p $mui.Button.Back, w "DarkMode_Explorer", p 0)'
    System::Call 'uxtheme::SetWindowTheme(p $mui.Button.Cancel, w "DarkMode_Explorer", p 0)'
  ${EndIf}
FunctionEnd

; Full-window pages (welcome, finish) cover the header: hide what's under them, or it can show through when Alt is
; pressed. 1 for a full-window page, 0 for the progress page.
Function ${UN}sgFullWindow
  Exch $0
  Push $1
  ${If} $0 = 1
    StrCpy $1 ${SW_HIDE}
  ${Else}
    StrCpy $1 ${SW_SHOW}
  ${EndIf}
  LockWindow on
  ShowWindow $mui.Header.Text $1
  ShowWindow $mui.Header.SubText $1
  ShowWindow $mui.Header.Image $1
  ShowWindow $mui.Header.Background $1
  ${If} $sgHorizon != ""
    ShowWindow $sgHorizon $1
  ${EndIf}
  ShowWindow $mui.Button.Back ${SW_HIDE}
  LockWindow off
  Pop $1
  Pop $0
FunctionEnd

; The progress page: the inner page in the canvas colour, the line saying what happens in the UI's text colour, and
; under it a flat bar in the UI's solid accent (coral, "where a gradient can't go") on its sunken colour.
Function ${UN}sgProgressShow
  Push 0
  Call ${UN}sgFullWindow
  ShowWindow $mui.Button.Next ${SW_HIDE}
  !insertmacro sgColors $mui.InstFilesPage "" "${SG_NIGHT_900}"
  !insertmacro sgColors $mui.InstFilesPage.Text "${SG_SHELL}" "${SG_NIGHT_900}"
  SendMessage $mui.InstFilesPage.Text ${WM_SETFONT} $sgFontLead 0
  ${If} $sgHC != 1
    ; unthemed, a progress bar takes colours but gives itself a sunken edge (WS_EX_STATICEDGE): take that off, and
    ; the template's WS_BORDER
    System::Call 'uxtheme::SetWindowTheme(p $mui.InstFilesPage.ProgressBar, w " ", w " ")'
    System::Call 'user32::GetWindowLongW(p $mui.InstFilesPage.ProgressBar, i -20) i .r0'
    IntOp $0 $0 & 0xFFFDFDFF
    System::Call 'user32::SetWindowLongW(p $mui.InstFilesPage.ProgressBar, i -20, i r0)'
    System::Call 'user32::GetWindowLongW(p $mui.InstFilesPage.ProgressBar, i -16) i .r0'
    IntOp $0 $0 & 0xFF7FFFFF
    System::Call 'user32::SetWindowLongW(p $mui.InstFilesPage.ProgressBar, i -16, i r0)'
    SendMessage $mui.InstFilesPage.ProgressBar ${PBM_SETBARCOLOR} 0 ${SG_REF_CORAL}
    SendMessage $mui.InstFilesPage.ProgressBar ${PBM_SETBKCOLOR} 0 ${SG_REF_NIGHT_950}
  ${EndIf}
  !insertmacro sgPlace $mui.InstFilesPage $mui.InstFilesPage.Text 0 48 300 61
  !insertmacro sgPlace $mui.InstFilesPage $mui.InstFilesPage.ProgressBar 0 64 300 68
FunctionEnd

; The left side of the welcome and finish pages: the full-height sidebar.
Function ${UN}sgSidebar
  nsDialogs::CreateControl STATIC ${DEFAULT_STYLES}|${SS_BITMAP}|${SS_CENTERIMAGE} 0 0 0 112u 100% ""
  Pop $0
  !insertmacro sgColors $0 "" "${SG_NIGHT_900}"
  Push "sidebar"
  Push $0
  Call ${UN}sgSetArt
  Pop $sgArt
FunctionEnd

; A full-window page: the dialog, its colour and the sidebar.
Function ${UN}sgPage
  Push 1
  Call ${UN}sgFullWindow
  nsDialogs::Create 1044
  Pop $sgDialog
  ${If} $sgDialog == error
    Abort
  ${EndIf}
  !insertmacro sgColors $sgDialog "" "${SG_NIGHT_900}"
  Call ${UN}sgSidebar
FunctionEnd

!macroend
!insertmacro sgShared ""
!insertmacro sgShared "un."

; ------------------------------------------------------------------------------------------------------------ setup
Function .onInit
  SetShellVarContext current
  StrCpy $sgAbortSub "Close this window, and run setup again when you're ready."
  ; one setup at a time. A setup started by sgWriteRetry (/sgretry) waits up to 30 s for the one that started it to close
  ${GetParameters} $2
  ClearErrors
  ${GetOptions} "$2" "/sgretry" $3
  StrCpy $3 1
  ${If} ${Errors}
    StrCpy $3 0
  ${EndIf}
  StrCpy $4 0
  ${Do}
    System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\SaveGarage.Setup") p .r0 ?e'
    Pop $1
    ${If} $1 <> 183
    ${OrIf} $3 <> 1
    ${OrIf} $4 >= 120
      ${ExitDo}
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r0)'
    Sleep 250
    IntOp $4 $4 + 1
  ${Loop}
  ${If} $1 = 183
    MessageBox MB_OK|MB_ICONINFORMATION "Save Garage setup is already open." /SD IDOK
    Abort
  ${EndIf}
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastBuild} 17763
    MessageBox MB_OK|MB_ICONSTOP "Save Garage needs 64-bit Windows 10 (version 1809 or later) or Windows 11." /SD IDOK
    SetErrorLevel 3
    Abort
  ${EndIf}

  Call sgMutexName
  ; where Save Garage is installed now: Apps & features' InstallLocation (InstallDirRegKey made it $INSTDIR, unless
  ; /D= gave another folder), else the default folder, if a Save Garage is there
  ReadRegStr $sgPrev HKCU "${UNINST_KEY}" "InstallLocation"
  ${If} $sgPrev == ""
    StrCpy $sgPrev "${DEFAULT_DIR}"
  ${EndIf}
  ${IfNot} ${FileExists} "$sgPrev\${EXE}"
  ${AndIfNot} ${FileExists} "$sgPrev\app\build.json"
    ; nothing there (any more, say its drive is gone): the registry's folder isn't offered again, a /D= folder is
    ${If} $INSTDIR == $sgPrev
      StrCpy $INSTDIR "${DEFAULT_DIR}"
    ${EndIf}
    StrCpy $sgPrev ""
  ${EndIf}
  StrCpy $sgAppDir $sgPrev
  ${If} $sgAppDir == ""
    StrCpy $sgAppDir $INSTDIR
  ${EndIf}

  ; what's installed already: the engine in app\ (the in-app updater may have made it newer than the registry says)
  StrCpy $sgMode "install"
  ${If} $sgPrev != ""
    Push $sgPrev
    Call sgEngineVersion
    Pop $sgOld
    ${If} $sgOld == ""
      ReadRegStr $sgOld HKCU "${UNINST_KEY}" "DisplayVersion"
    ${EndIf}
  ${EndIf}
  ${If} $sgOld != ""
    ${VersionCompare} "$sgOld" "${VERSION}" $0
    ${If} $0 = 0
      StrCpy $sgMode "reinstall"
    ${ElseIf} $0 = 1
      StrCpy $sgMode "newer"
      StrCpy $sgKeepApp 1
    ${Else}
      StrCpy $sgMode "update"
    ${EndIf}
  ${EndIf}
  ; and the program: never put an older Save Garage.exe over a newer one
  ${If} $sgPrev != ""
  ${AndIf} ${FileExists} "$sgPrev\${EXE}"
    GetDLLVersion "$sgPrev\${EXE}" $0 $1
    ${IfNot} ${Errors}
      IntOp $2 ${SHELL_V_1} << 16
      IntOp $2 $2 + ${SHELL_V_2}
      IntOp $3 ${SHELL_V_3} << 16
      IntOp $3 $3 + ${SHELL_V_4}
      ${If} $0 U> $2
        StrCpy $sgKeepExe 1
      ${ElseIf} $0 = $2
      ${AndIf} $1 U> $3
        StrCpy $sgKeepExe 1
      ${EndIf}
    ${EndIf}
  ${EndIf}

  ; WebView2 (the Edge part that shows the page in the window) comes with Windows 11 and recent Windows 10. Without
  ; it Save Garage opens in the browser, and the last page says so.
  StrCpy $sgWebView2 0
  ReadRegStr $0 HKLM "SOFTWARE\${WEBVIEW2_CLIENT}" "pv"
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    SetRegView 64
    ReadRegStr $0 HKLM "SOFTWARE\${WEBVIEW2_CLIENT}" "pv"
    SetRegView lastused
  ${EndIf}
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKCU "Software\${WEBVIEW2_CLIENT}" "pv"
  ${EndIf}
  ${If} $0 != ""
  ${AndIf} $0 != "0.0.0.0"
    StrCpy $sgWebView2 1
  ${EndIf}

  ${If} ${Silent}
    ; /D= isn't asked about, so it's checked here, as the folder page checks a folder. As typed: NSIS itself drops a
    ; /D= it can't use (the top of a drive, a network path, a drive that isn't there) and would quietly install in
    ; the usual folder instead.
    StrCpy $1 $INSTDIR
    System::Call 'kernel32::GetCommandLineW() w .r0'
    ClearErrors
    ${WordFindS} "$0" " /D=" "E-1}" $2
    ${IfNot} ${Errors}
      StrCpy $1 $2
    ${EndIf}
    Push $1
    Call sgCheckDir
    ${If} $sgDirWhy != ""
      SetErrorLevel 2
      Abort
    ${EndIf}
    StrCpy $INSTDIR $sgDirPath
  ${Else}
    Call sgLoadLook
  ${EndIf}
FunctionEnd

Function .onGUIEnd
  Call sgUnloadLook
FunctionEnd

Function sgWelcome
  StrCpy $sgChange 0
  Call sgPage
  Push ${PAYLOAD_KB}
  Call sgSize
  Pop $1
  ${If} $sgMode == "update"
    StrCpy $2 "Update Save Garage"
    StrCpy $3 "This updates Save Garage $sgOld to ${VERSION}. Your saves, backups and settings stay as they are."
    StrCpy $5 "Update"
  ${ElseIf} $sgMode == "reinstall"
    StrCpy $2 "Reinstall Save Garage"
    StrCpy $3 "Save Garage ${VERSION} is already installed. Installing it again repairs it, and your saves, backups and settings stay as they are."
    StrCpy $5 "Reinstall"
  ${ElseIf} $sgMode == "newer"
    StrCpy $2 "Reinstall Save Garage"
    StrCpy $3 "Save Garage $sgOld is installed, which is newer than this setup's ${VERSION}. Setup keeps the newer version and repairs the rest."
    StrCpy $5 "Reinstall"
  ${Else}
    StrCpy $2 "Welcome to Save Garage"
    StrCpy $3 "${TAGLINE}. Setup installs Save Garage just for you, so it doesn't need an administrator password."
    StrCpy $5 "Next"
  ${EndIf}
  !insertmacro sgText 132 24 184 10 "${SG_SMOKE}" 0 "Version ${VERSION}"
  !insertmacro sgText 132 35 184 24 "${SG_SHELL}" $sgFontTitle "$2"
  !insertmacro sgText 132 62 184 48 "${SG_HAZE}" $sgFontLead "$3"
  ${If} $sgMode != "install"
    ; an update or a reinstall stays where Save Garage is, unless the player changes it (the folder page)
    ${If} $INSTDIR == $sgPrev
      StrCpy $4 "Installed in"
    ${Else}
      StrCpy $4 "Moves to"
    ${EndIf}
    !insertmacro sgText 132 112 184 10 "${SG_SMOKE}" 0 "$4"
    !insertmacro sgPath 132 122 184 10 "$INSTDIR"
    !insertmacro sgLink 132 133 184 10 "Change folder" sgChangeFolder
    !insertmacro sgText 132 150 184 10 "${SG_SMOKE}" 0 "Space needed"
    !insertmacro sgText 132 160 184 10 "${SG_SHELL}" 0 "$1"
  ${EndIf}
  SendMessage $mui.Button.Next ${WM_SETTEXT} 0 "STR:$5"
  nsDialogs::Show
  System::Call 'gdi32::DeleteObject(p $sgArt)'
FunctionEnd

; "Change folder": on to the folder page, which an update or a reinstall otherwise skips
Function sgChangeFolder
  Pop $0
  StrCpy $sgChange 1
  SendMessage $HWNDPARENT 0x408 1 0     ; WM_NOTIFY_OUTER_NEXT
FunctionEnd

Function sgWelcomeLeave
  ${If} $sgMode == "install"
  ${OrIf} $sgChange = 1
    Return                              ; the folder page is next
  ${EndIf}
  Call sgReady
FunctionEnd

; The folder page: where Save Garage goes. A new install always shows it; an update or a reinstall only after "Change
; folder". The box is a borderless edit on the sunken colour in a hairline frame (line-2), the text centred in it, as
; the app's own inputs look; "Browse..." opens Windows' folder picker. With high contrast on, a plain edit box.
Function sgFolder
  ${If} $sgMode != "install"
  ${AndIf} $sgChange != 1
    Abort
  ${EndIf}
  Call sgPage
  ShowWindow $mui.Button.Back ${SW_SHOW}
  ${If} $sgDirText == ""
    StrCpy $sgDirText $INSTDIR
  ${EndIf}
  ${If} $sgMode == "install"
    StrCpy $2 "Choose a folder"
    StrCpy $3 "Save Garage can go on any drive, in a folder you can change without administrator rights."
    StrCpy $5 "Install"
  ${Else}
    StrCpy $2 "Move Save Garage"
    StrCpy $3 "Save Garage moves to the folder you choose, and the copy in its old folder is removed."
    ${If} $sgMode == "update"
      StrCpy $5 "Update"
    ${Else}
      StrCpy $5 "Reinstall"
    ${EndIf}
  ${EndIf}
  !insertmacro sgText 132 24 184 10 "${SG_SMOKE}" 0 "Version ${VERSION}"
  !insertmacro sgText 132 35 184 24 "${SG_SHELL}" $sgFontTitle "$2"
  !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "$3"
  SendMessage $mui.Button.Next ${WM_SETTEXT} 0 "STR:$5"
  !insertmacro sgText 132 98 184 10 "${SG_SMOKE}" 0 "Folder"

  ${If} $sgHC = 1
    ${NSD_CreateText} 132u 108u 138u 14u "$sgDirText"
    Pop $sgDirEdit
  ${Else}
    nsDialogs::CreateControl STATIC ${DEFAULT_STYLES} 0 132u 108u 138u 14u ""
    Pop $6                              ; the frame
    SetCtlColors $6 "" "${SG_LINE_2}"
    nsDialogs::CreateControl STATIC ${DEFAULT_STYLES} 0 132u 108u 138u 14u ""
    Pop $7                              ; the field inside it
    SetCtlColors $7 "" "${SG_NIGHT_950}"
    nsDialogs::CreateControl EDIT ${DEFAULT_STYLES}|${WS_TABSTOP}|${ES_AUTOHSCROLL} 0 132u 108u 138u 14u "$sgDirText"
    Pop $sgDirEdit
    SetCtlColors $sgDirEdit "${SG_SHELL}" "${SG_NIGHT_950}"
    ; in pixels: the frame's rectangle, a padding of 3 dialog units, and the height of a line of the box's font
    System::Call 'user32::GetWindowRect(p r6, @ r1)'
    System::Call 'user32::MapWindowPoints(p 0, p $sgDialog, p r1, i 2)'
    System::Call '*$1(i .r2, i .r3, i .r4, i .r5)'
    System::Call '*(i 3, i 0, i 0, i 0) p .r9'
    System::Call 'user32::MapDialogRect(p $sgDialog, p r9)'
    System::Call '*$9(i .r8)'
    System::Free $9
    SendMessage $sgDirEdit ${WM_GETFONT} 0 0 $0
    System::Call 'user32::GetDC(p $sgDirEdit) p .r9'
    System::Call 'gdi32::SelectObject(p r9, p r0) p .r0'
    System::Call '*(&i64) p .r1'
    System::Call 'gdi32::GetTextMetricsW(p r9, p r1)'
    System::Call '*$1(i .R0)'
    System::Free $1
    System::Call 'gdi32::SelectObject(p r9, p r0)'
    System::Call 'user32::ReleaseDC(p $sgDirEdit, p r9)'
    IntOp $4 $4 - $2                    ; the frame's width and height
    IntOp $5 $5 - $3
    System::Call 'user32::SetWindowPos(p r6, p 1, i r2, i r3, i r4, i r5, i 0x10)'
    IntOp $0 $2 + 1                     ; the field: a pixel inside the frame, just above it
    IntOp $1 $3 + 1
    IntOp $R1 $4 - 2
    IntOp $R2 $5 - 2
    System::Call 'user32::SetWindowPos(p r7, p 0, i r0, i r1, i R1, i R2, i 0x10)'
    System::Call 'user32::SetWindowPos(p r7, p $sgDirEdit, i 0, i 0, i 0, i 0, i 0x13)'
    System::Call 'user32::SetWindowPos(p r6, p r7, i 0, i 0, i 0, i 0, i 0x13)'
    IntOp $0 $2 + $8                    ; the edit: padded, a line high, centred
    IntOp $R1 $8 * 2
    IntOp $R1 $4 - $R1
    IntOp $R2 $5 - $R0
    IntOp $R2 $R2 / 2
    IntOp $1 $3 + $R2
    System::Call 'user32::SetWindowPos(p $sgDirEdit, p 0, i r0, i r1, i R1, i R0, i 0x10)'
  ${EndIf}
  ${NSD_OnChange} $sgDirEdit sgFolderTyped

  ${NSD_CreateButton} 274u 108u 42u 14u "Browse…"
  Pop $0
  ${NSD_OnClick} $0 sgBrowse
  ${If} $sgHC != 1
  ${AndIf} ${AtLeastBuild} 17763
    System::Call 'uxtheme::SetWindowTheme(p r0, w "DarkMode_Explorer", p 0)'
  ${EndIf}
  !insertmacro sgText 132 127 184 10 "${SG_SMOKE}" 0 ""
  StrCpy $sgDirInfo $0
  Call sgFolderInfo
  !insertmacro sgText 132 150 184 30 "${SG_SMOKE}" 0 "Your saves, backups and settings stay in your user folder, wherever the program goes."

  ${NSD_SetFocus} $sgDirEdit
  ${NSD_Edit_SetSel} $sgDirEdit 0 -1
  nsDialogs::Show
  System::Call 'gdi32::DeleteObject(p $sgArt)'
FunctionEnd

Function sgFolderTyped
  Pop $0
  ${NSD_GetText} $sgDirEdit $sgDirText
  Call sgFolderInfo
FunctionEnd

; The line under the box: the space Save Garage needs, and what the folder's drive has free.
Function sgFolderInfo
  Push ${PAYLOAD_KB}
  Call sgSize
  Pop $1
  StrCpy $2 "Save Garage needs $1."
  ; (a drive letter only: a network path is refused anyway)
  StrCpy $3 $sgDirText 1 1
  StrCpy $4 $sgDirText 1 2
  ${If} $3 == ":"
  ${AndIf} $4 == "\"
    StrCpy $3 $sgDirText 2
    System::Call 'user32::CharUpperW(w r3 r3)'
    ClearErrors
    ${DriveSpace} "$3\" "/D=F /S=M" $4
    ${IfNot} ${Errors}
      Push $4
      Call sgSizeMB
      Pop $4
      StrCpy $2 "$2 $3 has $4 free."
    ${EndIf}
  ${EndIf}
  SendMessage $sgDirInfo ${WM_SETTEXT} 0 "STR:$2"
FunctionEnd

; Windows' folder picker. A folder that isn't Save Garage's own gets "\Save Garage" on the end, so D:\Games becomes
; D:\Games\Save Garage, as other installers do; a folder already called that, or holding Save Garage, stays as it is.
Function sgBrowse
  Pop $0
  ${NSD_GetText} $sgDirEdit $0
  nsDialogs::SelectFolderDialog "Choose a folder for Save Garage" "$0"
  Pop $0
  ${If} $0 == "error"
  ${OrIf} $0 == ""
    Return
  ${EndIf}
  StrCpy $1 $0 "" -1
  ${If} $1 == "\"
    StrCpy $0 $0 -1
  ${EndIf}
  ${GetFileName} "$0" $1
  ${If} $1 != "${APP}"
  ${AndIfNot} ${FileExists} "$0\${EXE}"
    StrCpy $0 "$0\${APP}"
  ${EndIf}
  ${NSD_SetText} $sgDirEdit "$0"
  StrCpy $sgDirText $0
  Call sgFolderInfo
FunctionEnd

Function sgFolderLeave
  ${NSD_GetText} $sgDirEdit $sgDirText
  Push $sgDirText
  Call sgCheckDir
  ${If} $sgDirWhy != ""
    MessageBox MB_OK|MB_ICONEXCLAMATION "$sgDirWhy"
    ${NSD_SetFocus} $sgDirEdit
    Abort
  ${EndIf}
  StrCpy $INSTDIR $sgDirPath
  StrCpy $sgDirText $sgDirPath
  ${NSD_SetText} $sgDirEdit $sgDirPath
  Call sgReady
FunctionEnd

; The last step before installing, on whichever page comes last: close a running Save Garage (ask now, while the
; player is here), room on the drive, and the progress page's header.
Function sgReady
  StrCpy $sgAppDir $sgPrev
  ${If} $sgAppDir == ""
    StrCpy $sgAppDir $INSTDIR
  ${EndIf}
  Call sgRunning
  Pop $0
  ${If} $0 = 1
    MessageBox MB_YESNO|MB_ICONQUESTION "Save Garage is open, and setup needs to close it first.$\r$\n$\r$\nIf it's in the middle of something, Save Garage asks you before it closes. Close it now?" IDYES +2
      Abort
    StrCpy $sgAsked 1
  ${EndIf}
  ; room on the drive: what the files take, plus a margin for the in-app updater's next version (in MB, which a
  ; 32-bit number holds for any drive)
  IntOp $1 ${PAYLOAD_KB} / 1024
  IntOp $1 $1 + 65
  StrCpy $2 $INSTDIR 3
  ClearErrors
  ${DriveSpace} "$2" "/D=F /S=M" $3
  ${IfNot} ${Errors}
  ${AndIf} $3 < $1
    Push ${PAYLOAD_KB}
    Call sgSize
    Pop $1
    MessageBox MB_OK|MB_ICONEXCLAMATION "There isn't enough free space on $2 for Save Garage, which needs $1. Free up some space or choose another drive, then try again."
    Abort
  ${EndIf}
  ${If} $sgMode == "update"
    StrCpy $sgHeadTitle "Updating Save Garage"
    StrCpy $sgHeadSub "To version ${VERSION}. Your saves, backups and settings stay as they are."
  ${ElseIf} $sgMode == "install"
    StrCpy $sgHeadTitle "Installing Save Garage"
    StrCpy $sgHeadSub "Version ${VERSION}, for your Windows account. This takes a few seconds."
  ${Else}
    StrCpy $sgHeadTitle "Reinstalling Save Garage"
    StrCpy $sgHeadSub "This takes a few seconds."
  ${EndIf}
FunctionEnd

; A size in MB as words, for a drive's free space (more than KB can count): "820 MB", "1.2 GB", "3.6 TB".
Function sgSizeMB
  Exch $0
  Push $1
  ${If} $0 < 1024
    StrCpy $0 "$0 MB"
  ${ElseIf} $0 < 1048576
    IntOp $1 $0 * 10
    IntOp $1 $1 / 1024
    IntOp $0 $1 / 10
    IntOp $1 $1 % 10
    StrCpy $0 "$0.$1 GB"
  ${Else}
    IntOp $1 $0 / 104858
    IntOp $0 $1 / 10
    IntOp $1 $1 % 10
    StrCpy $0 "$0.$1 TB"
  ${EndIf}
  Pop $1
  Exch $0
FunctionEnd

; 1 when folder $0 is folder $1 or inside it (letter case aside), else 0, in $2.
Function sgInside
  Push $3
  StrLen $2 $1
  StrCpy $3 $0 $2
  ${If} $3 == $1
    StrCpy $3 $0 1 $2
    ${If} $3 == ""
    ${OrIf} $3 == "\"
      StrCpy $2 1
      Pop $3
      Return
    ${EndIf}
  ${EndIf}
  StrCpy $2 0
  Pop $3
FunctionEnd

; Checks a folder for Save Garage: one the player can write to without administrator rights, which the in-app updater
; can keep up to date. In (on the stack): the folder as typed. Out: $sgDirWhy, what's wrong with it in a sentence or
; two ("" when it's fine), and $sgDirPath, the folder written out in full. The folder Save Garage is in now is fine as
; it is. A folder that isn't there yet is made to try it, then taken away again.
Function sgCheckDir
  Exch $0
  Push $1
  Push $2
  Push $3
  Push $4
  Push $5
  Push $6
  Push $7
  StrCpy $sgDirWhy ""
  ; spaces and quotes around it (Explorer's "Copy as path" adds quotes)
  ${Do}
    StrCpy $2 $0 1
    ${If} $2 == " "
    ${OrIf} $2 == '"'
      StrCpy $0 $0 "" 1
    ${Else}
      ${ExitDo}
    ${EndIf}
  ${Loop}
  ${Do}
    StrCpy $2 $0 "" -1
    ${If} $2 == " "
    ${OrIf} $2 == '"'
      StrCpy $0 $0 -1
    ${Else}
      ${ExitDo}
    ${EndIf}
  ${Loop}
  StrCpy $sgDirPath $0
  ; the example in the messages, on the drive the player picked
  StrCpy $7 "D:"
  StrCpy $2 $0 1 1
  ${If} $2 == ":"
    StrCpy $7 $0 2
    System::Call 'user32::CharUpperW(w r7 r7)'
  ${EndIf}
  StrCpy $7 "$7\Games\${APP}"
  StrCpy $2 $0 2
  StrCpy $3 $0 1 2
  StrCpy $4 $0 1 1
  StrCpy $5 0                           ; 1: it starts with a drive, "D:\"
  ${If} $4 == ":"
    ${If} $3 == "\"
    ${OrIf} $3 == "/"
      StrCpy $5 1
    ${EndIf}
  ${EndIf}
  ${If} $0 == ""
    StrCpy $sgDirWhy "Type a folder, or click Browse to choose one."
  ${ElseIf} $2 == "\\"
  ${OrIf} $2 == "//"
    StrCpy $sgDirWhy "Save Garage can't be installed on a network drive. Pick a folder on this PC, like D:\Games\${APP}."
  ${ElseIf} $5 != 1
    StrCpy $sgDirWhy "Type the whole path of a folder, starting with its drive, like $7. Or click Browse to choose one."
  ${Else}
    ; written out in full: "." and "..", "/" and doubled "\" resolved
    System::Call 'kernel32::GetFullPathNameW(w r0, i ${NSIS_MAX_STRLEN}, w .r3, p 0) i .r2'
    ${If} $2 = 0
    ${OrIf} $2 >= ${NSIS_MAX_STRLEN}
      StrCpy $sgDirWhy "Windows can't use that as a folder. Type one like $7, or click Browse to choose one."
    ${Else}
      StrCpy $0 $3
      StrCpy $2 $0 "" -1
      StrLen $3 $0
      ${If} $2 == "\"
      ${AndIf} $3 > 3
        StrCpy $0 $0 -1
      ${EndIf}
      StrCpy $sgDirPath $0
      StrCpy $2 $0 "" 2
      ${StrFilter} "$2" "" "" '<>:"|?*' $3
    ${EndIf}
  ${EndIf}
  ${If} $sgDirWhy != ""
    Goto sgCheckDirDone
  ${EndIf}
  ${If} $sgPrev != ""
  ${AndIf} $0 == $sgPrev
    Goto sgCheckDirDone                 ; where Save Garage is now
  ${EndIf}
  StrLen $4 $0
  StrCpy $5 $0 3                        ; the drive, "D:\"
  System::Call 'kernel32::GetDriveTypeW(w r5) i .r6'
  ${If} $3 != $2
    StrCpy $sgDirWhy "A folder's name can't have < > : $\" | ? or * in it. Pick a folder like $7."
  ${ElseIf} $4 > ${MAX_DIR}
    StrCpy $sgDirWhy "That folder's path is too long for Save Garage's files. Pick a shorter one, like $7."
  ${ElseIf} $6 = 4                      ; DRIVE_REMOTE: a network drive
    StrCpy $sgDirWhy "Save Garage can't be installed on a network drive. Pick a folder on this PC, like D:\Games\${APP}."
  ${ElseIf} $6 < 2                      ; DRIVE_UNKNOWN, DRIVE_NO_ROOT_DIR
    StrCpy $5 $0 2
    StrCpy $sgDirWhy "There's no drive $5 on this PC. Pick a folder on a drive you have, like C:\Games\${APP}."
  ${ElseIf} $4 <= 3
    StrCpy $sgDirWhy "Save Garage needs a folder of its own, not the top of a drive.$\r$\n$\r$\nPick a folder you can write to without administrator rights, like $7."
  ${EndIf}
  ${If} $sgDirWhy != ""
    Goto sgCheckDirDone
  ${EndIf}
  ; where Windows keeps programs and itself: changes there need administrator rights, which the updater doesn't have
  StrCpy $5 ""
  StrCpy $1 $WINDIR
  Call sgInside
  ${If} $2 = 1
    StrCpy $5 "the Windows folder"
  ${EndIf}
  ${If} $5 == ""
    StrCpy $1 $PROGRAMFILES64
    Call sgInside
    ${If} $2 = 1
      StrCpy $5 "Program Files"
    ${EndIf}
  ${EndIf}
  ${If} $5 == ""
    StrCpy $1 $PROGRAMFILES32
    Call sgInside
    ${If} $2 = 1
      StrCpy $5 "Program Files"
    ${EndIf}
  ${EndIf}
  ${If} $5 != ""
    StrCpy $sgDirWhy "Save Garage can't go in $5. It updates itself, and changes there need administrator rights.$\r$\n$\r$\nPick a folder you can write to without administrator rights, like $7."
    Goto sgCheckDirDone
  ${EndIf}
  StrCpy $1 "${DATA_DIR}"
  Call sgInside
  ${If} $2 = 1
    StrCpy $sgDirWhy "That's where Save Garage keeps your saves and settings. Pick another folder for the program, like $7."
    Goto sgCheckDirDone
  ${EndIf}
  ; a Git work tree (.git in it or a folder above): the updater leaves those alone, so Save Garage would never update
  StrCpy $5 $0
  ${Do}
    ${If} ${FileExists} "$5\.git"
      StrCpy $sgDirWhy "That folder is in a Git repository, and Save Garage doesn't update itself there. Pick another folder, like $7."
      Goto sgCheckDirDone
    ${EndIf}
    StrLen $2 $5
    ${If} $2 <= 3
      ${ExitDo}
    ${EndIf}
    ${GetParent} "$5" $5
  ${Loop}
  ; what's in it: nothing, or an earlier Save Garage (the desktop app), which is updated
  ${If} ${FileExists} "$0\*.*"
    ${If} ${FileExists} "$0\Start Save Garage.bat"
      StrCpy $sgDirWhy "That folder has the zip version of Save Garage in it. Pick another folder, like $7. The zip version keeps working, with the same saves."
      Goto sgCheckDirDone
    ${EndIf}
    ${IfNot} ${FileExists} "$0\${EXE}"
    ${AndIfNot} ${FileExists} "$0\${UNINSTALLER}"
      FindFirst $1 $2 "$0\*.*"
      ${DoWhile} $2 != ""
        ${If} $2 != "."
        ${AndIf} $2 != ".."
          StrCpy $sgDirWhy "There are other files in $0.$\r$\n$\r$\nPick an empty folder or a new one, like $7."
          ${ExitDo}
        ${EndIf}
        FindNext $1 $2
      ${Loop}
      FindClose $1
      ${If} $sgDirWhy != ""
        Goto sgCheckDirDone
      ${EndIf}
    ${EndIf}
  ${ElseIf} ${FileExists} "$0"
    StrCpy $sgDirWhy "$0 is a file, not a folder. Pick a folder, like $7."
    Goto sgCheckDirDone
  ${EndIf}
  ; and whether this Windows user can write there: make the folder (and those above it that aren't there) and a file
  ; in it, then take away what was made
  StrCpy $5 $0                          ; the nearest folder that's there already
  ${DoUntil} ${FileExists} "$5\*.*"
    ${GetParent} "$5" $5
    StrLen $2 $5
    ${If} $2 < 3
      ${ExitDo}
    ${EndIf}
  ${Loop}
  StrCpy $6 0
  ClearErrors
  CreateDirectory "$0"
  ${IfNot} ${Errors}
  ${AndIf} ${FileExists} "$0\*.*"
    System::Call 'kernel32::GetTickCount() i .r3'
    StrCpy $3 "$0\.sg-setup-write-test-$3.tmp"
    ClearErrors
    FileOpen $4 "$3" w
    ${IfNot} ${Errors}
      FileWrite $4 "Save Garage setup"
      FileClose $4
      ClearErrors
      Delete "$3"
      ${IfNot} ${Errors}
        StrCpy $6 1
      ${EndIf}
    ${EndIf}
  ${EndIf}
  StrCpy $3 $0
  ${Do}
    StrLen $2 $3
    ${If} $3 == $5
    ${OrIf} $2 <= 3
      ${ExitDo}
    ${EndIf}
    RMDir "$3"
    ${GetParent} "$3" $3
  ${Loop}
  ${If} $6 != 1
    StrCpy $sgDirWhy "Setup can't write to $0.$\r$\n$\r$\nPick a folder you can write to without administrator rights, like $7. If it's one you can, antivirus or Windows' Controlled folder access may be blocking it: allow Save Garage's setup there."
  ${EndIf}
  sgCheckDirDone:
  Pop $7
  Pop $6
  Pop $5
  Pop $4
  Pop $3
  Pop $2
  Pop $1
  Pop $0
FunctionEnd

Section "Save Garage" SecApp
  SectionIn RO
  SetDetailsPrint textonly
  Call sgCloseApp
  Pop $0
  ${If} $0 = 1
    DetailPrint "Save Garage is still open, so nothing was changed."
    SetErrorLevel 4
    Abort
  ${EndIf}

  ; moving Save Garage to another folder (Change folder, or /D=): the new folder gets a whole copy, and the old one's
  ; is removed at the end; a newer engine or program there comes along
  StrCpy $R9 0
  ${If} $sgPrev != ""
  ${AndIf} $sgPrev != $INSTDIR
    StrCpy $R9 1
  ${EndIf}

  ; a folder with no Save Garage in it yet: what a failed copy leaves there is taken away (sgWriteUndo)
  StrCpy $sgFresh 0
  ${IfNot} ${FileExists} "$INSTDIR\${EXE}"
  ${AndIfNot} ${FileExists} "$INSTDIR\${UNINSTALLER}"
  ${AndIfNot} ${FileExists} "$INSTDIR\app\build.json"
    StrCpy $sgFresh 1
  ${EndIf}
  CreateDirectory "$INSTDIR"
  ${If} $sgKeepApp != 1
  ${OrIf} $R9 = 1
  ${AndIf} ${FileExists} "$INSTDIR\app\*.*"
    ; the old engine goes as a whole, so none of its files stay behind (the draft's [InstallDelete])
    DetailPrint "Removing the old version…"
    SetDetailsPrint none
    RMDir /r "$INSTDIR\app\engine"
    RMDir /r "$INSTDIR\app\ui"
    RMDir /r "$INSTDIR\app\vendor"
    RMDir /r "$INSTDIR\app\docs"
    RMDir /r "$INSTDIR\app\python"
    SetDetailsPrint textonly
  ${EndIf}

  DetailPrint "Copying Save Garage…"
  SetDetailsPrint none
  ; a file setup can't open sets the error flag (SetOverwrite try) rather than stopping setup with NSIS's own box: the
  ; whole copy is then asked about and tried again (sgWriteFailed). A file that stops part way still stops setup
  ; ($sgWriting tells sgWriteRetry, which offers to start again)
  SetOverwrite try
  StrCpy $sgWriting 1
  ${Do}
    ClearErrors
    SetOutPath "$INSTDIR"
    ${If} $sgKeepExe != 1
      File "${SOURCE_DIR}/${EXE}"
    ${ElseIf} $R9 = 1
      CopyFiles /SILENT "$sgPrev\${EXE}" "$INSTDIR"
    ${EndIf}
    File "${SOURCE_DIR}/WebView2Loader.dll"
    ${If} $sgKeepApp != 1
      File /r "${SOURCE_DIR}/app"
    ${ElseIf} $R9 = 1
      CreateDirectory "$INSTDIR\app"
      CopyFiles /SILENT "$sgPrev\app\*.*" "$INSTDIR\app"
    ${EndIf}
    ${IfNot} ${Errors}
      ${ExitDo}
    ${EndIf}
    SetDetailsPrint textonly
    DetailPrint "Setup can't write to $INSTDIR"
    Call sgWriteFailed
    Pop $0
    ${If} $0 != 1
      StrCpy $sgWriting 0
      Call sgWriteUndo
      StrCpy $sgAbortSub "Something on this PC stopped setup writing its files. Run setup again when it's allowed, or pick another folder."
      SetErrorLevel 5
      Abort
    ${EndIf}
    DetailPrint "Copying Save Garage…"
    SetDetailsPrint none
  ${Loop}
  StrCpy $sgWriting 0
  SetOverwrite on
  SetDetailsPrint textonly

  DetailPrint "Adding Save Garage to the Start menu…"
  SetOutPath "$INSTDIR"
  CreateShortcut "$SMPROGRAMS\${APP}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0 SW_SHOWNORMAL "" "${TAGLINE}"
  WinShell::SetLnkAUMI "$SMPROGRAMS\${APP}.lnk" "${APP_ID}"
  ${If} ${FileExists} "$DESKTOP\${APP}.lnk"
    ; one an earlier setup made: point it at this install again
    CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0 SW_SHOWNORMAL "" "${TAGLINE}"
    WinShell::SetLnkAUMI "$DESKTOP\${APP}.lnk" "${APP_ID}"
  ${EndIf}

  WriteUninstaller "$INSTDIR\${UNINSTALLER}"
  ; Apps & features, for this user. The version is the engine that's in app\ now (the newer one, if it was kept).
  Push $INSTDIR
  Call sgEngineVersion
  Pop $0
  ${If} $0 == ""
    StrCpy $0 "${VERSION}"
  ${EndIf}
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "$0"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "NotHGM"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${EXE},0"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\${UNINSTALLER}"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\${UNINSTALLER}" /S'
  WriteRegStr HKCU "${UNINST_KEY}" "URLInfoAbout" "${SITE}"
  WriteRegStr HKCU "${UNINST_KEY}" "HelpLink" "${SITE}/faq"
  WriteRegStr HKCU "${UNINST_KEY}" "Comments" "${TAGLINE}"
  ${GetTime} "" "L" $1 $2 $3 $4 $5 $6 $7
  WriteRegStr HKCU "${UNINST_KEY}" "InstallDate" "$3$2$1"
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $1 $2 $3
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" $1

  ${If} $R9 = 1
    ; the copy in the old folder, as the uninstaller removes it: only Save Garage's own files, and the folder if
    ; nothing else is left in it
    DetailPrint "Removing Save Garage from its old folder…"
    SetDetailsPrint none
    Delete "$sgPrev\${EXE}"
    Delete "$sgPrev\WebView2Loader.dll"
    ${If} ${FileExists} "$sgPrev\app\build.json"
    ${OrIf} ${FileExists} "$sgPrev\app\engine\main.py"
      RMDir /r "$sgPrev\app"
    ${EndIf}
    RMDir /r "$sgPrev\.update"
    Delete "$sgPrev\${UNINSTALLER}"
    RMDir "$sgPrev"
    SetDetailsPrint textonly
  ${EndIf}
  DetailPrint "Done"
SectionEnd

; The copy couldn't write a file it opened (SetOverwrite try set the error flag): what's blocking the folder, in words,
; and Retry or Cancel. Out (on the stack): 1 to try again. Silent: Cancel.
Function sgWriteFailed
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Setup can't write Save Garage's files to this folder:$\r$\n$\r$\n$INSTDIR$\r$\n$\r$\nSomething on this PC is blocking it, usually antivirus or Windows' Controlled folder access (Windows Security, Virus & threat protection, Ransomware protection). Allow Save Garage's setup there, or close Save Garage if it's open, then click Retry.$\r$\n$\r$\nOr click Cancel, then run setup again and pick another folder." /SD IDCANCEL IDRETRY sgWriteFailedRetry
  Push 0
  Return
  sgWriteFailedRetry:
  Push 1
FunctionEnd

; After a failed copy into a folder that had no Save Garage in it: take away what was written there, so the folder
; page takes that folder again (it refuses one with other files in it).
Function sgWriteUndo
  ${If} $sgFresh = 1
    SetOutPath "$TEMP"                  ; (not the folder itself: Windows keeps a process's own folder)
    Delete "$INSTDIR\${EXE}"
    Delete "$INSTDIR\WebView2Loader.dll"
    RMDir /r "$INSTDIR\app"
    RMDir "$INSTDIR"
  ${EndIf}
FunctionEnd

; A file stopped part way (NSIS's "^ErrorWriting" stop, which the section can't catch): what's blocking the folder,
; and Retry, which starts setup again on the same folder (/sgretry: it waits for this one to close), where another
; folder can be picked too. Once, from the progress page's leave or .onInstFailed, whichever comes first.
Function sgWriteRetry
  ${If} $sgWriting != 1
  ${OrIf} $sgWriteAsked = 1
    Return
  ${EndIf}
  StrCpy $sgWriteAsked 1
  StrCpy $sgAbortSub "Something on this PC stopped setup writing its files. Run setup again when it's allowed, or pick another folder."
  SetErrorLevel 5
  Call sgWriteUndo
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Save Garage isn't installed yet: something on this PC stopped setup writing its files in this folder:$\r$\n$\r$\n$INSTDIR$\r$\n$\r$\nThis is usually antivirus or Windows' Controlled folder access (Windows Security, Virus & threat protection, Ransomware protection). Allow Save Garage's setup there, then click Retry: setup starts again, and you can pick another folder on its folder page instead.$\r$\n$\r$\nYour saves and settings aren't in this folder, so they're safe. Cancel closes setup." /SD IDCANCEL IDRETRY +2
  Return
  Exec '"$EXEPATH" /sgretry /D=$INSTDIR'
  Quit
FunctionEnd

; The progress page, once the copy is done or has stopped.
Function sgProgressLeave
  IfAbort 0 +2
    Call sgWriteRetry
FunctionEnd

Function .onInstFailed
  Call sgWriteRetry
FunctionEnd

Function sgFinish
  Call sgPage
  ${If} $sgMode == "update"
    StrCpy $2 "Save Garage is updated"
    StrCpy $3 "You're on version ${VERSION} now. Your saves, backups and settings are as you left them."
  ${ElseIf} $sgMode == "install"
    StrCpy $2 "Save Garage is ready"
    StrCpy $3 "You'll find it in the Start menu."
  ${Else}
    StrCpy $2 "Save Garage is ready"
    StrCpy $3 "It's repaired, and your saves, backups and settings are as you left them."
  ${EndIf}
  !insertmacro sgText 132 24 184 10 "${SG_SMOKE}" 0 "Version ${VERSION}"
  !insertmacro sgText 132 35 184 24 "${SG_SHELL}" $sgFontTitle "$2"
  !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "$3"
  StrCpy $9 98
  ${If} $sgWebView2 != 1
    !insertmacro sgText 132 96 184 34 "${SG_SIGN_YELLOW_TEXT}" 0 "This PC doesn't have the Microsoft Edge WebView2 Runtime, so Save Garage opens in your web browser. Install the runtime to give Save Garage its own window."
    !insertmacro sgLink 132 130 184 10 "Get WebView2 from Microsoft" sgOpenWebView2
    StrCpy $9 146
  ${EndIf}
  !insertmacro sgCheckbox 132 $9 184 12 "Start Save Garage"
  StrCpy $sgCheckRun $0
  ${NSD_Check} $sgCheckRun
  IntOp $9 $9 + 15
  !insertmacro sgCheckbox 132 $9 184 12 "Put a shortcut on the desktop"
  StrCpy $sgCheckDesktop $0
  ${If} ${FileExists} "$DESKTOP\${APP}.lnk"
    ${NSD_Check} $sgCheckDesktop
  ${EndIf}
  !insertmacro sgLink 132 177 184 10 "savegarage.dev" sgOpenSite
  ${NSD_SetFocus} $sgCheckRun
  !insertmacro sgLastButton "Finish"
  nsDialogs::Show
  System::Call 'gdi32::DeleteObject(p $sgArt)'
FunctionEnd

Function sgFinishLeave
  SetOutPath "$INSTDIR"
  ${NSD_GetState} $sgCheckDesktop $0
  ${If} $0 = ${BST_CHECKED}
    CreateShortcut "$DESKTOP\${APP}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\${EXE}" 0 SW_SHOWNORMAL "" "${TAGLINE}"
    WinShell::SetLnkAUMI "$DESKTOP\${APP}.lnk" "${APP_ID}"
  ${ElseIf} ${FileExists} "$DESKTOP\${APP}.lnk"
    WinShell::UninstShortcut "$DESKTOP\${APP}.lnk"
    Delete "$DESKTOP\${APP}.lnk"
  ${EndIf}
  ${NSD_GetState} $sgCheckRun $0
  ${If} $0 = ${BST_CHECKED}
    Exec '"$INSTDIR\${EXE}"'
  ${EndIf}
FunctionEnd

Function sgOpenSite
  ExecShell "open" "${SITE}"
FunctionEnd

Function sgOpenWebView2
  ExecShell "open" "${WEBVIEW2_URL}"
FunctionEnd

; ------------------------------------------------------------------------------------------------------- uninstall
Function un.onInit
  SetShellVarContext current
  StrCpy $sgAppDir $INSTDIR
  Call un.sgMutexName
  Push $INSTDIR
  Call un.sgEngineVersion
  Pop $sgOld
  ${If} $sgOld == ""
    ReadRegStr $sgOld HKCU "${UNINST_KEY}" "DisplayVersion"
  ${EndIf}
  ; "/S /deletedata" also deletes the data folder; without it, the data stays
  StrCpy $sgDeleteData 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} "$0" "/deletedata" $1
  ${IfNot} ${Errors}
    StrCpy $sgDeleteData 1
  ${EndIf}
  ${IfNot} ${Silent}
    Call un.sgLoadLook
  ${EndIf}
FunctionEnd

Function un.onGUIEnd
  Call un.sgUnloadLook
FunctionEnd

Function un.sgConfirm
  Call un.sgPage
  ${If} $sgOld != ""
    !insertmacro sgText 132 24 184 10 "${SG_SMOKE}" 0 "Version $sgOld"
  ${EndIf}
  !insertmacro sgText 132 35 184 24 "${SG_SHELL}" $sgFontTitle "Remove Save Garage"
  !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "This removes Save Garage and its shortcuts."
  StrCpy $sgCheckData 0
  ${If} ${FileExists} "$LOCALAPPDATA\SaveGarage\*.*"
    ${GetSize} "$LOCALAPPDATA\SaveGarage" "/S=0K" $1 $2 $3
    Push $1
    Call un.sgSize
    Pop $1
    !insertmacro sgCheckbox 132 100 184 12 "Also delete my Save Garage data"
    StrCpy $sgCheckData $0
    !insertmacro sgText 144 114 172 42 "${SG_SMOKE}" 0 "Downloaded saves, backups, PS5 pairings and settings ($1). The zip version of Save Garage uses them too. Leave this unticked to keep them for next time."
  ${EndIf}
  SendMessage $mui.Button.Next ${WM_SETTEXT} 0 "STR:Remove"
  nsDialogs::Show
  System::Call 'gdi32::DeleteObject(p $sgArt)'
FunctionEnd

Function un.sgConfirmLeave
  ${If} $sgCheckData <> 0
    ${NSD_GetState} $sgCheckData $0
    ${If} $0 = ${BST_CHECKED}
      StrCpy $sgDeleteData 1
    ${Else}
      StrCpy $sgDeleteData 0
    ${EndIf}
  ${EndIf}
  Call un.sgRunning
  Pop $0
  ${If} $0 = 1
    MessageBox MB_YESNO|MB_ICONQUESTION "Save Garage is open, and it has to close before it can be removed.$\r$\n$\r$\nIf it's in the middle of something, Save Garage asks you before it closes. Close it now?" IDYES +2
      Abort
    StrCpy $sgAsked 1
  ${EndIf}
  StrCpy $sgHeadTitle "Removing Save Garage"
  StrCpy $sgHeadSub "This takes a few seconds."
FunctionEnd

Section "Uninstall"
  SetAutoClose true
  SetDetailsPrint textonly
  Call un.sgCloseApp
  Pop $0
  ${If} $0 = 1
    DetailPrint "Save Garage is still open, so nothing was removed."
    SetErrorLevel 4
    Abort
  ${EndIf}

  DetailPrint "Removing Save Garage…"
  SetDetailsPrint none
  ${If} ${FileExists} "$SMPROGRAMS\${APP}.lnk"
    WinShell::UninstShortcut "$SMPROGRAMS\${APP}.lnk"
    Delete "$SMPROGRAMS\${APP}.lnk"
  ${EndIf}
  ${If} ${FileExists} "$DESKTOP\${APP}.lnk"
    WinShell::UninstShortcut "$DESKTOP\${APP}.lnk"
    Delete "$DESKTOP\${APP}.lnk"
  ${EndIf}
  Delete "$INSTDIR\${EXE}"
  Delete "$INSTDIR\WebView2Loader.dll"
  ; app\ and the updater's .update\ (newer engine files and the previous version it keeps), only where they're ours
  ${If} ${FileExists} "$INSTDIR\app\build.json"
  ${OrIf} ${FileExists} "$INSTDIR\app\engine\main.py"
    RMDir /r "$INSTDIR\app"
  ${EndIf}
  RMDir /r "$INSTDIR\.update"
  Delete "$INSTDIR\${UNINSTALLER}"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${UNINST_KEY}"
  SetDetailsPrint textonly

  ${If} $sgDeleteData = 1
  ${AndIf} ${FileExists} "$LOCALAPPDATA\SaveGarage\*.*"
    DetailPrint "Deleting your Save Garage data…"
    SetDetailsPrint none
    ; the web view's own processes can hold its profile (desktop\webview2) for a moment after the app has gone
    StrCpy $1 0
    ${Do}
      RMDir /r "$LOCALAPPDATA\SaveGarage"
      ${IfNot} ${FileExists} "$LOCALAPPDATA\SaveGarage\*.*"
      ${OrIf} $1 >= 10
        ${ExitDo}
      ${EndIf}
      Sleep 500
      IntOp $1 $1 + 1
    ${Loop}
    SetDetailsPrint textonly
  ${EndIf}
  DetailPrint "Done"
SectionEnd

Function un.sgDone
  Call un.sgPage
  !insertmacro sgText 132 35 184 24 "${SG_SHELL}" $sgFontTitle "Save Garage is removed"
  ${If} ${FileExists} "$LOCALAPPDATA\SaveGarage\*.*"
    !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "Your saves, backups and settings are still in your user folder. If you install Save Garage again, it picks up where you left off."
    !insertmacro sgPath 132 98 184 10 "$LOCALAPPDATA\SaveGarage"
    !insertmacro sgLink 132 112 184 10 "Open that folder" un.sgOpenData
  ${ElseIf} $sgDeleteData = 1
    !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "Your Save Garage data was deleted too."
  ${Else}
    !insertmacro sgText 132 62 184 30 "${SG_HAZE}" $sgFontLead "It's no longer on this PC."
  ${EndIf}
  !insertmacro sgLastButton "Close"
  nsDialogs::Show
  System::Call 'gdi32::DeleteObject(p $sgArt)'
FunctionEnd

Function un.sgOpenData
  ExecShell "open" "$LOCALAPPDATA\SaveGarage"
FunctionEnd
