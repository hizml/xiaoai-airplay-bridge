#!/bin/sh
set -eu
rm -f /run/dbus/dbus.pid /run/avahi-daemon/pid
dbus-uuidgen --ensure
dbus-daemon --system
avahi-daemon --daemonize --no-chroot
exec python3 -Bu /bridge/manager.py
