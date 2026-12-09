#!/usr/bin/env bash
# Opens a KiCad file on the desktop in KiCad 10.0.8 and returns (replaces v1.1's OpenKiCad.bat):
# a schematic (.kicad_sch) in the schematic editor, a board (.kicad_pcb) in the PCB editor, and a
# project (.kicad_pro), or nothing, in the KiCad project manager.
case "${1:-}" in
  *.kicad_sch) app=eeschema ;;
  *.kicad_pcb) app=pcbnew ;;
  *) app=kicad ;;
esac
setsid -f "$app" "$@" > /dev/null 2>&1 < /dev/null
