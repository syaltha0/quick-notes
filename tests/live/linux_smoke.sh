#!/bin/sh
# Install for the current user, then save notes through a running app on X11 and on Wayland.
set -eu

export XDG_RUNTIME_DIR="$(mktemp -d)"
chmod 700 "$XDG_RUNTIME_DIR"
python install_linux.py
test -s "$HOME/.local/share/icons/hicolor/scalable/apps/quick-notes.svg"
app="python $HOME/.local/share/quick-notes/main.py"

try_display() {
    echo "== $1"
    QT_QPA_PLATFORM=$1
    export QT_QPA_PLATFORM
    $app &
    resident=$!
    sleep 3
    $app --add "from $1" --note "$1"
    sleep 1
    grep -qx "from $1" "$HOME/Quick Notes/$1.md"
    $app --quit
    wait "$resident"

    # The app must also quit when it was started into its settings.
    timeout 20 $app --settings &
    resident=$!
    sleep 3
    $app --quit
    wait "$resident"
}

Xvfb :7 -screen 0 1280x720x24 >/dev/null 2>&1 &
DISPLAY=:7
export DISPLAY
sleep 2
try_display xcb

weston --backend=headless --socket=wayland-test --idle-time=0 >/dev/null 2>&1 &
WAYLAND_DISPLAY=wayland-test
export WAYLAND_DISPLAY
sleep 2
try_display wayland

grep -q "Entry saved" "$HOME/.local/share/Quick Notes/quick-notes.log"
cat "$HOME/.local/share/Quick Notes/quick-notes.log"

python install_linux.py --uninstall
test ! -e "$HOME/.local/share/quick-notes"
test -s "$HOME/Quick Notes/xcb.md"
echo "All good"
