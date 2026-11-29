#!/bin/bash
# JARVIS: installs (or reinstalls) the weekly launchd job that runs jarvis-sync-upstream.sh, Sundays at 10:00.
# If the Mac is asleep then, macOS runs it when it wakes. Remove with:
#   launchctl bootout gui/$(id -u)/com.jarvis.sync-upstream; rm ~/Library/LaunchAgents/com.jarvis.sync-upstream.plist
set -e
SCRIPT="$(cd "$(dirname "$0")" && pwd)/jarvis-sync-upstream.sh"
PLIST=~/Library/LaunchAgents/com.jarvis.sync-upstream.plist
chmod +x "$SCRIPT"
mkdir -p ~/Library/LaunchAgents
cat > "$PLIST" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.jarvis.sync-upstream</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$SCRIPT</string></array>
<key>StartCalendarInterval</key><dict><key>Weekday</key><integer>0</integer><key>Hour</key><integer>10</integer><key>Minute</key><integer>0</integer></dict>
<key>StandardOutPath</key><string>$HOME/.config/atticus/jarvis-sync.log</string>
<key>StandardErrorPath</key><string>$HOME/.config/atticus/jarvis-sync.log</string>
</dict></plist>
P
launchctl bootout gui/$(id -u)/com.jarvis.sync-upstream 2>/dev/null || true
launchctl bootstrap gui/$(id -u) "$PLIST"
echo "Weekly upstream sync installed (Sundays 10:00)."
