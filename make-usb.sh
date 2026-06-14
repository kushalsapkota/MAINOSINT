#!/usr/bin/env bash
# ===========================================================================
#  Write the turnkey ISO to a USB stick AND add a persistence partition,
#  so enrolled faces / watchlist / DuckDB changes survive reboots.
#
#      sudo ./make-usb.sh /dev/sdX            # uses ./iso-build/nepal-police-osint.iso
#      sudo ./make-usb.sh /dev/sdX my.iso
#
#  ⚠ This ERASES the target device. Triple-check /dev/sdX with `lsblk` first.
#  Boot the stick and pick the "persistent" menu entry (the default).
# ===========================================================================
set -euo pipefail
DEV="${1:-}"
ISO="${2:-${OSINT_ISO_BUILD:-/root/iso-build}/nepal-police-osint.iso}"

[ "$(id -u)" -eq 0 ] || { echo "run as root"; exit 1; }
[ -b "$DEV" ] || { echo "usage: $0 /dev/sdX [image.iso]"; echo; lsblk -dpno NAME,SIZE,MODEL; exit 2; }
[ -f "$ISO" ] || { echo "ISO not found: $ISO (build it with ./build-iso.sh)"; exit 2; }

echo "About to ERASE $DEV ($(lsblk -dno SIZE "$DEV")) and write $(du -h "$ISO" | cut -f1) image."
read -rp "Type the device name again to confirm ($DEV): " c; [ "$c" = "$DEV" ] || { echo "aborted"; exit 1; }

echo "• unmounting any mounted partitions on $DEV"
for p in "$DEV"?*; do umount "$p" 2>/dev/null || true; done

echo "• writing ISO (dd)…"
dd if="$ISO" of="$DEV" bs=4M conv=fsync status=progress

echo "• adding a persistence partition in the free space"
# The ISO is a small fraction of the stick; turn the rest into casper-rw.
sync; partprobe "$DEV" 2>/dev/null || true
# Create a new partition spanning the remaining space (start after the ISO).
printf 'n\np\n\n\n\nw\n' | fdisk "$DEV" >/dev/null 2>&1 || true
partprobe "$DEV" 2>/dev/null || sleep 2
NEWP="$(lsblk -lnpo NAME "$DEV" | tail -1)"
echo "• formatting $NEWP as ext4 labelled 'casper-rw'"
mkfs.ext4 -F -L casper-rw "$NEWP" >/dev/null
sync
echo "✓ Done. Boot $DEV and choose the default (persistent) entry."
