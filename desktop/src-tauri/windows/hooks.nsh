; Capture hook directory at include-time (macro expansion uses a different __FILEDIR__).
!define RAE_HOOK_DIR "${__FILEDIR__}"

!macro NSIS_HOOK_POSTINSTALL
  DetailPrint "Installing bundled uv + Node.js LTS onto user PATH..."
  StrCpy $0 "$INSTDIR\resources\tools"
  IfFileExists "$0\uv\uv.exe" check_node try_alt
  check_node:
    IfFileExists "$0\node\node.exe" do_path try_alt
  try_alt:
    StrCpy $0 "$INSTDIR\tools"
    IfFileExists "$0\uv\uv.exe" 0 skip_path
    IfFileExists "$0\node\node.exe" do_path skip_path
  do_path:
    nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -File "${RAE_HOOK_DIR}\add-tools-path.ps1" -ToolsRoot "$0"'
    Pop $1
    DetailPrint "PATH update exit: $1"
    Goto path_done
  skip_path:
    DetailPrint "Bundled uv/Node not found under install dir — skipping PATH update"
  path_done:
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  DetailPrint "Removing bundled uv/Node from user PATH..."
  StrCpy $0 "$INSTDIR\resources\tools"
  IfFileExists "$0\uv\uv.exe" do_remove try_alt_rm
  try_alt_rm:
    StrCpy $0 "$INSTDIR\tools"
  do_remove:
    nsExec::ExecToLog 'powershell -NoProfile -ExecutionPolicy Bypass -File "${RAE_HOOK_DIR}\add-tools-path.ps1" -ToolsRoot "$0" -Remove'
    Pop $1
!macroend
