#!/usr/bin/env bash
# Creates a fixed-size ext4 image file and mounts it permanently (via /etc/fstab).
# The music library then physically cannot grow beyond this size, on top of the
# soft limit (WAVEYARD_STORAGE_LIMIT_GB) that the app enforces and displays.
#
# Usage: sudo ./scripts/create-volume.sh [image] [mountpoint] [size] [uid:gid]
# Example: sudo ./scripts/create-volume.sh /srv/waveyard/music.img /srv/waveyard/music 10752M 1000:1000
set -euo pipefail

IMG=${1:-/srv/waveyard/music.img}
MNT=${2:-/srv/waveyard/music}
# A little more than the app limit, because ext4 itself needs some space.
SIZE=${3:-10752M}
OWNER=${4:-1000:1000}

if [[ $EUID -ne 0 ]]; then
    echo "Please run as root (sudo)." >&2
    exit 1
fi

if mountpoint -q "$MNT"; then
    echo "$MNT is already mounted, nothing to do."
    exit 0
fi

mkdir -p "$(dirname "$IMG")" "$MNT"

if [[ ! -f "$IMG" ]]; then
    echo "Creating $SIZE image at $IMG"
    fallocate -l "$SIZE" "$IMG"
    # -m 0: no blocks reserved for root, the whole volume is usable for music.
    mkfs.ext4 -q -m 0 -L waveyard-music "$IMG"
fi

if ! grep -qs " $MNT " /etc/fstab; then
    echo "$IMG $MNT ext4 loop,defaults,nofail 0 2" >>/etc/fstab
fi

mount "$MNT"
chown "$OWNER" "$MNT"
rmdir "$MNT/lost+found" 2>/dev/null || true
df -h "$MNT"
