#!/bin/sh
# KDE Plasma has to know the shortcut of the installed app, open it and give its window the focus.
# kde_shortcut.sh <folder with the packages>, as root on a disposable Arch Linux.
set -eu
pacman -Syu --noconfirm --needed dbus glib2 kwin kglobalacceld kservice kio mesa noto-fonts plasma-integration procps-ng \
    >/dev/null
pacman -U --noconfirm "$1/quick-notes-any.pkg.tar.zst" >/dev/null
# The container does not grant what this file asks for.
setcap -r /usr/bin/kwin_wayland
useradd -m tester
cat >/tmp/active.js <<'END'
print("ACTIVE " + (workspace.activeWindow ? workspace.activeWindow.resourceClass : "nothing"));
END
cat >/tmp/session.sh <<'END'
set -eu
export XDG_RUNTIME_DIR=$(mktemp -d) QT_QPA_PLATFORM=wayland LIBGL_ALWAYS_SOFTWARE=1
export XDG_CURRENT_DESKTOP=KDE KDE_FULL_SESSION=true KDE_SESSION_VERSION=6 XDG_SESSION_TYPE=wayland
export QT_LOGGING_RULES="kwin_scripting.debug=true;js.debug=true" QT_FORCE_STDERR_LOGGING=1
export WAYLAND_DISPLAY=wayland-kde
kwin_wayland --virtual --no-lockscreen --socket "$WAYLAND_DISPLAY" >/tmp/kwin.log 2>&1 &
sleep 8
call() { gdbus call --session --dest "$1" --object-path "$2" --method "$3" $4 $5; }
accel=org.kde.kglobalaccel
part=/component/quick_notes_desktop
echo "Known to KDE as:"
call $accel $part org.kde.kglobalaccel.Component.allShortcutInfos "" ""
# 201326670 is Ctrl+Alt+N in Qt's numbers.
call $accel $part org.kde.kglobalaccel.Component.allShortcutInfos "" "" | grep -q 201326670
call $accel $part org.kde.kglobalaccel.Component.invokeShortcut _launch ""
for _ in $(seq 60); do
    if grep -qs Started "$HOME/.local/share/Quick Notes/quick-notes.log"; then break; fi
    sleep 0.25
done
sleep 3
active() {
    call org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript /tmp/active.js "$1"
    call org.kde.KWin /Scripting org.kde.kwin.Scripting.start "" ""
    sleep 2
    grep ACTIVE /tmp/kwin.log | tail -1 | grep -q quick-notes
}
active first
echo "Opened with the focus"

# The usual case: the app already runs hidden, and the window comes from that process.
quick-notes --quit
sleep 2
quick-notes --background &
sleep 4
if active hidden; then echo "The hidden app has the focus"; exit 1; fi
call $accel $part org.kde.kglobalaccel.Component.invokeShortcut _launch ""
sleep 3
active second
echo "Shown again with the focus"
quick-notes --quit
END
su tester -c "dbus-run-session sh /tmp/session.sh" || {
    tail -40 /tmp/kwin.log
    exit 1
}
echo "All good: KDE opens the app"
