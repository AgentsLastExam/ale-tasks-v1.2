#!/usr/bin/env bash
# Opens the Task's KiCad project in KiCad 10.0.8 on the desktop and returns (replaces v1.1's
# OpenKiCad.bat). Pass another .kicad_pro to open that one instead.
here="$(cd "$(dirname "$0")" && pwd)"
project="${1:-$here/../input/project/SparkFun_Qwiic_Navigation.kicad_pro}"
setsid -f kicad "$project" > /dev/null 2>&1 < /dev/null
