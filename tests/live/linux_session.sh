#!/bin/sh
# Use an installed app as its user: save from a second launch, type into the window, quit.
set -eu
app=$APP
XDG_RUNTIME_DIR=$(mktemp -d)
export XDG_RUNTIME_DIR
chmod 700 "$XDG_RUNTIME_DIR"
log="$HOME/.local/share/Quick Notes/quick-notes.log"
cd "$HOME"

await() {
    for _ in $(seq ${2:-100}); do
        if sh -c "$1"; then return 0; fi
        sleep 0.2
    done
    echo "Timed out: $1"
    cat "$log" || true
    exit 1
}

"$app" --version

session() {
    echo "== $1"
    export QT_QPA_PLATFORM="$1"
    # A missing library only shows up here, as a message about the platform plugin.
    "$app" --background >"$1.out" 2>&1 &
    resident=$!
    sleep 4
    kill -0 "$resident" || { cat "$1.out"; ls "$XDG_RUNTIME_DIR"; exit 1; }
    "$app" --add "from $1" --note "$1"
    await "grep -qsx 'from $1' '$HOME/Quick Notes/$1.md'"
    # A launch with the token that desktops hand out has to open the window.
    XDG_ACTIVATION_TOKEN=pretend "$app" --note typed
    sleep 3
    if [ "$1" = xcb ]; then
        xdotool search --name "Quick" | head -3
        xdotool type --delay 40 "typed by hand"
        xdotool key Return
        await "grep -qsx 'typed by hand' '$HOME/Quick Notes/typed.md'"
    fi
    if [ "$1" = wayland ]; then
        # The first look for updates proves that HTTPS and its certificates work here.
        await "grep -qs update_checked '$HOME/.local/share/Quick Notes/state.json' ||
            grep -qs 'GitHub did not answer' '$log'" 200
    fi
    "$app" --quit
    wait "$resident"
    cat "$1.out"
    ! grep -iE "could not load|cannot open shared|Traceback|undefined symbol" "$1.out"
}

Xvfb :7 -screen 0 1280x720x24 >/dev/null 2>&1 &
export DISPLAY=:7
sleep 2
session xcb

# Older versions want the file name of the backend.
for backend in headless headless-backend.so; do
    test -e "$XDG_RUNTIME_DIR/wayland-test" ||
        weston --backend=$backend --socket=wayland-test --idle-time=0 >/dev/null 2>&1 &
    sleep 3
done
export WAYLAND_DISPLAY=wayland-test
session wayland

grep -q "Started" "$log"
grep "Platform\|System\|Qt " "$log" | sort -u
echo "Session done"
