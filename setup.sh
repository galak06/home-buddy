#!/bin/bash
# One-time setup on a Mac: packages, phone address, OpenRouter key, the Sara app and its desktop icon.
# Run it again any time; it keeps what is already set unless you type a new value.
set -e
cd "$(dirname "$0")"
DIR="$PWD"

say_step() { printf "\n\033[1m%s\033[0m\n" "$1"; }

say_step "1/5  Checking the Mac"
[ "$(uname -s)" = Darwin ] || { echo "This needs macOS."; exit 1; }
[ "$(uname -m)" = arm64 ] || { echo "This needs an Apple silicon Mac (M1 or later): the wake word runs on mlx."; exit 1; }
PY=$(command -v python3.11 || true)
if [ -z "$PY" ]; then
  echo "Python 3.11 is missing. Install it with Homebrew:  brew install python@3.11   (or from python.org), then run ./setup.sh again."
  exit 1
fi
echo "OK: $PY"

say_step "2/5  Installing the packages (a few minutes the first time)"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
echo "OK"

touch .env && chmod 600 .env
get() { grep "^$1=" .env | cut -d= -f2- || true; }
put() { grep -v "^$1=" .env > .env.tmp || true; echo "$1=$2" >> .env.tmp; mv .env.tmp .env; chmod 600 .env; }

say_step "3/5  The phone"
echo "On the phone: open IP Webcam, turn on Audio mode, tap Start server, and type the address it shows."
OLD=$(get PHONE_ADDRESS)
read -r -p "Phone address${OLD:+ [$OLD]} (like http://192.168.1.20:8080): " PHONE
PHONE=${PHONE:-$OLD}
PHONE=${PHONE%/}
[ -n "$PHONE" ] || { echo "The phone address is needed."; exit 1; }
case "$PHONE" in http*) ;; *) PHONE="http://$PHONE" ;; esac
put PHONE_ADDRESS "$PHONE"
if curl -s -m 5 -o /dev/null "$PHONE/shot.jpg"; then echo "OK: the camera answers"; else echo "Warning: no answer from $PHONE. Check the phone is on the same Wi-Fi and the server is started."; fi

say_step "4/5  The OpenRouter key"
echo "Create one at https://openrouter.ai/keys (add a few dollars of credit first). It is saved only in .env on this Mac."
OLDKEY=$(get HOME_BUDDY_OPENROUTER_KEY)
read -r -s -p "Paste the key${OLDKEY:+ (Enter keeps the saved one)}: " KEY; echo
KEY=${KEY:-$OLDKEY}
[ -n "$KEY" ] || { echo "The key is needed."; exit 1; }
put HOME_BUDDY_OPENROUTER_KEY "$KEY"
echo "OK"

OLDROOM=$(get ROOM)
echo "Looking at the camera to see which room it is..."
GUESS=$(.venv/bin/python detect_room.py 2>/dev/null | tail -1 || true)
DEFAULT=${OLDROOM:-${GUESS:-מטבח}}
[ -n "$GUESS" ] && echo "She thinks it is: $GUESS"
read -r -p "Room, in Hebrew without ה (Enter for $DEFAULT): " ROOM
ROOM=${ROOM:-$DEFAULT}
put ROOM "$ROOM"
echo "OK: she lives in the $ROOM"

say_step "5/5  The Sara app and the desktop icon"
mkdir -p "$HOME/Applications"
rm -rf "$HOME/Applications/Sara.app"
TMP=$(mktemp -d)
sed "s|__DIR__|$DIR|" sara.applescript > "$TMP/sara.applescript"
osacompile -s -o "$HOME/Applications/Sara.app" "$TMP/sara.applescript"
rm -r "$TMP"
[ -e "$HOME/Desktop/Sara" ] || osascript -e "tell application \"Finder\" to make alias file to POSIX file \"$HOME/Applications/Sara.app\" at POSIX file \"$HOME/Desktop\"" > /dev/null
echo "OK"

printf "\n\033[1mDone.\033[0m Next:\n"
echo "  1. Mark the room areas once:  .venv/bin/python pick_zones.py"
echo "  2. Double-click Sara on the desktop. The first start downloads the models (a few minutes)."
echo "  3. Say \"שרה, מה שלומך?\" near the phone."
