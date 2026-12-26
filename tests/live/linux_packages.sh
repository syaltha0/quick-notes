#!/bin/sh
# Install a package the way its distribution does, use it on X11 and Wayland, then remove it.
# linux_packages.sh <deb|rpm|arch|appimage> <folder with the packages>
# Run as root on a disposable machine.
set -eu
kind=$1
packages=$2

if command -v apt-get >/dev/null; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -yqq --no-install-recommends ca-certificates dbus fonts-noto-core procps \
        weston xvfb xdotool >/dev/null
    # What every Ubuntu and Debian desktop has. The .deb has to ask for it by itself.
    test "$kind" = deb || apt-get install -yqq --no-install-recommends libegl1 libgl1 \
        libfontconfig1 libdbus-1-3 libglib2.0-0 libwayland-cursor0 libwayland-egl1 \
        libx11-xcb1 >/dev/null
elif command -v dnf >/dev/null; then
    dnf install -yq ca-certificates dbus-daemon google-noto-sans-fonts procps-ng util-linux \
        weston xorg-x11-server-Xvfb xdotool >/dev/null
    test "$kind" = rpm || dnf install -yq libglvnd-egl libglvnd-glx fontconfig dbus-libs glib2 \
        libwayland-cursor libwayland-egl libX11-xcb >/dev/null
elif command -v zypper >/dev/null; then
    zypper -nq install --no-recommends ca-certificates ca-certificates-mozilla dbus-1-daemon \
        google-noto-sans-fonts procps util-linux gawk weston xorg-x11-server-Xvfb xdotool >/dev/null
    test "$kind" = rpm || zypper -nq install --no-recommends libEGL1 libGL1 fontconfig \
        libdbus-1-3 libglib-2_0-0 libgthread-2_0-0 libgio-2_0-0 libwayland-cursor0 libwayland-egl1 libX11-xcb1 >/dev/null
else
    pacman -Syu --noconfirm --needed noto-fonts procps-ng weston xorg-server-xvfb xdotool \
        >/dev/null
    test "$kind" = arch || pacman -S --noconfirm --needed libglvnd fontconfig dbus glib2 \
        wayland libx11 >/dev/null
fi

app=/usr/bin/quick-notes
case $kind in
    deb) apt-get install -yqq --no-install-recommends "$packages/quick-notes_amd64.deb" ;;
    rpm)
        if command -v dnf >/dev/null; then
            dnf install -yq --nogpgcheck "$packages/quick-notes.x86_64.rpm"
        else
            zypper -nq install --no-recommends --allow-unsigned-rpm "$packages/quick-notes.x86_64.rpm"
        fi ;;
    arch) pacman -U --noconfirm "$packages/quick-notes-any.pkg.tar.zst" ;;
    appimage)
        mkdir -p /apps
        app=/apps/QuickNotes-x86_64.AppImage
        cp "$packages/QuickNotes-x86_64.AppImage" "$app"
        chmod 755 "$app"
        # Containers cannot mount. On a desktop the file mounts itself.
        export APPIMAGE_EXTRACT_AND_RUN=1 ;;
esac

useradd -m tester
test "$kind" != appimage || chown -R tester /apps
here=$(cd "$(dirname "$0")" && pwd)
su tester -c "APP='$app' KIND='$kind' APPIMAGE_EXTRACT_AND_RUN='${APPIMAGE_EXTRACT_AND_RUN:-}' sh '$here/linux_session.sh'"

case $kind in
    deb) apt-get remove -yqq quick-notes ;;
    rpm) rpm -e quick-notes ;;
    arch) pacman -R --noconfirm quick-notes ;;
    appimage) rm "$app" ;;
esac
test ! -e "$app"
test ! -e /usr/lib/quick-notes
test -s "/home/tester/Quick Notes/xcb.md"
echo "All good: $kind"
