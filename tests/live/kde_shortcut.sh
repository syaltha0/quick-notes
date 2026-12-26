#!/bin/sh
# KDE has to open the installed app with Ctrl+Alt+N, without any setup.
# kde_shortcut.sh <folder with the packages>, as root on a disposable Arch Linux.
set -eu
pacman -Syu --noconfirm --needed dbus kglobalacceld kservice kio xorg-server-xvfb xdotool openbox \
    noto-fonts procps-ng >/dev/null
pacman -U --noconfirm "$1/quick-notes-any.pkg.tar.zst" >/dev/null
useradd -m tester
cat >/tmp/session.sh <<'END'
set -eu
export XDG_RUNTIME_DIR=$(mktemp -d) DISPLAY=:7 QT_QPA_PLATFORM=xcb
export XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_SESSION_TYPE=x11
Xvfb :7 -screen 0 1280x720x24 >/dev/null 2>&1 &
sleep 2
openbox >/dev/null 2>&1 &
kbuildsycoca6 >/dev/null 2>&1 || true
"$(find /usr/lib -name kglobalacceld -type f | head -1)" &
sleep 4
xdotool key ctrl+alt+n
for _ in $(seq 60); do
    if xdotool search --onlyvisible --class quick-notes >/dev/null 2>&1; then break; fi
    sleep 0.25
done
sleep 1
xdotool type --delay 40 "opened by the shortcut"
xdotool key Return
sleep 2
grep -rx "opened by the shortcut" "$HOME/Quick Notes"
quick-notes --quit
END
su tester -c "dbus-run-session sh /tmp/session.sh"
echo "All good: KDE opens the app"
