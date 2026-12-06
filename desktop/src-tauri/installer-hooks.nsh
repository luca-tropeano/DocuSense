; Hook richiamati dal template NSIS generato da Tauri.
; Fermano PostgreSQL, Ollama e il backend prima di sovrascrivere i file
; durante un aggiornamento o prima della disinstallazione.

!macro NSIS_HOOK_PREINSTALL
  IfFileExists "$INSTDIR\docusense-desktop.exe" 0 ds_preinstall_done
    ExecWait '"$INSTDIR\docusense-desktop.exe" --stop-services'
    Sleep 1000
  ds_preinstall_done:
!macroend

!macro NSIS_HOOK_PREUNINSTALL
  IfFileExists "$INSTDIR\docusense-desktop.exe" 0 ds_preuninstall_done
    ExecWait '"$INSTDIR\docusense-desktop.exe" --stop-services'
    Sleep 1000
  ds_preuninstall_done:
!macroend
