#!/usr/bin/env bash
# ===========================================================================
#  Nepal Police OSINT Platform — TURNKEY ISO BUILDER
#
#  Builds ONE bootable ISO that contains the whole platform pre-baked:
#  OS (Ubuntu 24.04 noble) + Python venv + CPU PyTorch + 2.1GB ML models +
#  DuckDB + Ollama + the chat model. Boot a laptop from it (or a USB written
#  with it) and it comes straight up in a fullscreen kiosk browser pointed at
#  the platform — fully offline, no install, no network.
#
#      sudo ./build-iso.sh                 # build everything
#      sudo ./build-iso.sh <stage>         # run a single stage (resume)
#
#  Stages (run in order; each is idempotent and re-runnable):
#      deps        install host build tooling (debootstrap, xorriso, …)
#      bootstrap   debootstrap a minimal noble rootfs
#      provision   chroot: packages, app, ollama+model, cert, services, kiosk
#      squash      mksquashfs the rootfs + assemble the ISO tree
#      iso         pack the hybrid BIOS/UEFI ISO with grub-mkrescue
#      verify      sanity-check the ISO structure
#
#  Output:  $BUILD/nepal-police-osint.iso
#  Then:    sudo ./make-usb.sh /dev/sdX   (writes it + a persistence partition)
#
#  Design notes:
#    * Base MUST be noble — the prebuilt venv's CPU-torch wheels are compiled
#      for the host's Python 3.12; a different base would break them.
#    * Browsers in noble apt are snap stubs (won't run in a live image), so the
#      kiosk is `cage` (Wayland kiosk compositor) + Epiphany (real .deb, WebKit).
#    * The self-signed cert is trusted via the system CA store, so Epiphany
#      opens https://localhost:8000 with no warning.
# ===========================================================================
set -euo pipefail

APP="/root/hackathon"                       # source of the platform (this repo)
BUILD="${OSINT_ISO_BUILD:-/root/iso-build}" # scratch + output dir (outside APP)
ROOTFS="$BUILD/chroot"                       # the live filesystem we assemble
ISODIR="$BUILD/iso"                          # the ISO staging tree
OUT="$BUILD/nepal-police-osint.iso"
SUITE="noble"
MIRROR="${OSINT_MIRROR:-http://archive.ubuntu.com/ubuntu}"
MODEL="$(grep -E '^OSINT_AI_MODEL=' "$APP/.env" 2>/dev/null | cut -d= -f2- || true)"
MODEL="${MODEL:-qwen2.5:3b}"
KIOSK_URL="https://localhost:8000/"

step() { printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
ok()   { printf '   \033[1;32m✓\033[0m %s\n' "$*"; }
info() { printf '   • %s\n' "$*"; }
die()  { printf '\n\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "run as root (sudo $0)"

# --------------------------------------------------------------------------
stage_deps() {
  step "deps — host build tooling"
  local pkgs=(debootstrap squashfs-tools xorriso grub-pc-bin grub-efi-amd64-bin \
              mtools dosfstools ca-certificates rsync)
  local missing=()
  for p in "${pkgs[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
  if [ ${#missing[@]} -gt 0 ]; then
    info "installing: ${missing[*]}"; apt-get update -qq
    apt-get install -y --no-install-recommends "${missing[@]}"
  fi
  command -v grub-mkrescue >/dev/null || die "grub-mkrescue missing after install"
  ok "build tooling ready"
}

# --------------------------------------------------------------------------
stage_bootstrap() {
  step "bootstrap — debootstrap $SUITE rootfs"
  if [ -e "$ROOTFS/etc/os-release" ]; then
    ok "rootfs already bootstrapped ($ROOTFS) — skipping"; return
  fi
  mkdir -p "$ROOTFS"
  debootstrap --arch=amd64 --variant=minbase \
      --include=systemd-sysv,ca-certificates,locales \
      "$SUITE" "$ROOTFS" "$MIRROR"
  ok "rootfs bootstrapped"
}

# --------------------------------------------------------------------------
# Everything below runs INSIDE the chroot. We marshal it as one script so the
# whole provision is a single, re-readable unit.
write_chroot_provisioner() {
  cat > "$ROOTFS/root/provision.sh" <<CHROOT
#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
export LANG=C.UTF-8

# --- apt sources (noble + updates + security) ---------------------------
cat > /etc/apt/sources.list <<EOF
deb $MIRROR $SUITE main restricted universe multiverse
deb $MIRROR $SUITE-updates main restricted universe multiverse
deb $MIRROR $SUITE-security main restricted universe multiverse
EOF
apt-get update -qq

# --- live-boot, kernel, init, networking --------------------------------
apt-get install -y --no-install-recommends \
    linux-generic casper initramfs-tools \
    systemd-sysv dbus network-manager \
    curl wget less nano iproute2 sudo locales \
    plymouth plymouth-theme-ubuntu-text

# --- platform runtime native libs (mirror the Dockerfile) ---------------
apt-get install -y --no-install-recommends \
    python3 python3-venv \
    libgl1 libglib2.0-0 libsndfile1 libportaudio2 libespeak-ng1 ffmpeg

# --- kiosk stack: Wayland kiosk compositor + WebKit browser -------------
# (chromium/firefox in noble are snap stubs and won't run in a live image)
apt-get install -y --no-install-recommends \
    cage epiphany-browser xwayland \
    libgl1-mesa-dri mesa-vulkan-drivers \
    fonts-liberation fonts-dejavu-core seatd

systemctl enable seatd NetworkManager || true

# --- Ollama binary + libs are copied in from the host by stage_provision -
[ -x /usr/local/bin/ollama ] || { echo "ERROR: ollama binary missing in rootfs"; exit 1; }

# --- kiosk autologin user ----------------------------------------------
id npp >/dev/null 2>&1 || useradd -m -s /bin/bash -G video,render,input npp
usermod -aG seat npp 2>/dev/null || true   # seat group only exists with some seatd setups
passwd -d npp || true

# autologin npp on tty1
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/override.conf <<EOF
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin npp --noclear %I \$TERM
EOF

# launch the kiosk once npp logs in on tty1
cat > /home/npp/.bash_profile <<'EOF'
# Only on the real console, and only once.
if [ "\$(tty)" = "/dev/tty1" ] && [ -z "\${WAYLAND_DISPLAY:-}" ]; then
  exec /usr/local/bin/osint-kiosk
fi
EOF
chown npp:npp /home/npp/.bash_profile

# kiosk launcher: wait for the server, then run Epiphany fullscreen via cage
cat > /usr/local/bin/osint-kiosk <<'EOF'
#!/usr/bin/env bash
# Wait until the platform answers, showing a console heartbeat meanwhile.
echo "Nepal Police OSINT Platform — starting…"
for i in \$(seq 1 120); do
  if curl -fsk https://localhost:8000/api/sensors >/dev/null 2>&1; then break; fi
  printf '\r  bringing services up… %ss' "\$i"; sleep 1
done
echo
export XDG_RUNTIME_DIR="/run/user/\$(id -u)"
mkdir -p "\$XDG_RUNTIME_DIR"; chmod 700 "\$XDG_RUNTIME_DIR"
# cage = single-app Wayland kiosk; -d keeps it the only thing on screen.
exec cage -d -- epiphany-browser -a --profile=/home/npp/.epiphany "https://localhost:8000/"
EOF
chmod +x /usr/local/bin/osint-kiosk

# --- systemd services: ollama + the platform ---------------------------
cat > /etc/systemd/system/ollama.service <<EOF
[Unit]
Description=Ollama local LLM
After=network.target
[Service]
Environment=OLLAMA_HOST=127.0.0.1:11434
Environment=OLLAMA_MODELS=/var/lib/ollama
ExecStart=/usr/local/bin/ollama serve
Restart=always
[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/osint.service <<EOF
[Unit]
Description=Nepal Police OSINT Platform
After=network-online.target ollama.service
Wants=network-online.target
[Service]
WorkingDirectory=/root/hackathon
Environment=CUDA_VISIBLE_DEVICES=
Environment=OLLAMA_HOST=http://127.0.0.1:11434
Environment=OSINT_AI_MODEL=$MODEL
ExecStart=/root/hackathon/venv/bin/python main.py
Restart=on-failure
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF

mkdir -p /var/lib/ollama
systemctl enable ollama.service osint.service

# --- trust the platform's self-signed cert so Epiphany shows no warning --
if [ -f /root/hackathon/cert.pem ]; then
  cp /root/hackathon/cert.pem /usr/local/share/ca-certificates/osint.crt
  update-ca-certificates || true
fi

# --- niceties -----------------------------------------------------------
echo "nepal-police-osint" > /etc/hostname
echo "Nepal Police OSINT Platform — kiosk boots automatically. Console: tty2 (root)." > /etc/issue
# root console on tty2 for field support
echo "root:osint" | chpasswd || true
locale-gen en_US.UTF-8 || true

# --- rebuild initramfs WITH casper hooks --------------------------------
update-initramfs -c -k all

apt-get clean
rm -rf /var/lib/apt/lists/* /tmp/* /root/provision.sh
CHROOT
  chmod +x "$ROOTFS/root/provision.sh"
}

mount_chroot()   { for m in proc sys dev dev/pts; do mountpoint -q "$ROOTFS/$m" || mount --bind "/$m" "$ROOTFS/$m"; done; cp /etc/resolv.conf "$ROOTFS/etc/resolv.conf"; }
umount_chroot()  { for m in dev/pts dev sys proc; do mountpoint -q "$ROOTFS/$m" && umount -lf "$ROOTFS/$m" || true; done; }

stage_provision() {
  step "provision — packages, app, ollama, model, services, kiosk"
  trap umount_chroot EXIT
  mount_chroot

  info "copying platform → \$ROOTFS/root/hackathon (same path keeps the venv valid)"
  mkdir -p "$ROOTFS/root/hackathon"
  rsync -a --delete \
      --exclude '.git' --exclude '__pycache__' --exclude '*.pyc' \
      --exclude 'server.log' --exclude 'ollama.log' --exclude 'dist' \
      --exclude '*.iso' --exclude 'docker-bundle.zip' \
      "$APP/" "$ROOTFS/root/hackathon/"
  ok "platform copied ($(du -sh "$ROOTFS/root/hackathon" | cut -f1))"

  info "pre-pulling Ollama model '$MODEL' into the rootfs"
  mkdir -p "$ROOTFS/var/lib/ollama"
  if ! find "$ROOTFS/var/lib/ollama/models" -name '*.bin' -o -name 'sha256-*' 2>/dev/null | grep -q .; then
    command -v ollama >/dev/null || die "host needs ollama to pre-pull the model (it's installed per your notes)"
    OLLAMA_MODELS="$ROOTFS/var/lib/ollama" OLLAMA_HOST=127.0.0.1:11455 setsid ollama serve >/tmp/ollama-build.log 2>&1 < /dev/null &
    local opid=$!
    for _ in $(seq 1 30); do curl -fsS http://127.0.0.1:11455/api/tags >/dev/null 2>&1 && break; sleep 1; done
    OLLAMA_HOST=127.0.0.1:11455 ollama pull "$MODEL" || die "model pull failed"
    kill "$opid" 2>/dev/null || true
  fi
  ok "model baked ($(du -sh "$ROOTFS/var/lib/ollama" | cut -f1))"

  info "installing the host's Ollama binary into the rootfs (no download)"
  command -v ollama >/dev/null || die "host has no ollama to copy"
  mkdir -p "$ROOTFS/usr/local/bin" "$ROOTFS/usr/local/lib/ollama"
  cp -a "$(command -v ollama)" "$ROOTFS/usr/local/bin/ollama"
  # copy the runtime libs (libggml etc.) but skip the big CUDA dirs — CPU-only box
  [ -d /usr/local/lib/ollama ] && rsync -a --exclude 'cuda_v*' /usr/local/lib/ollama/ "$ROOTFS/usr/local/lib/ollama/"
  ok "ollama installed ($(du -sh "$ROOTFS/usr/local/lib/ollama" 2>/dev/null | cut -f1))"

  write_chroot_provisioner
  info "running in-chroot provisioner (apt installs, services, initramfs)…"
  chroot "$ROOTFS" /root/provision.sh

  umount_chroot; trap - EXIT
  ok "rootfs fully provisioned"
}

# --------------------------------------------------------------------------
stage_squash() {
  step "squash — filesystem.squashfs + ISO tree"
  rm -rf "$ISODIR"; mkdir -p "$ISODIR/casper" "$ISODIR/boot/grub" "$ISODIR/.disk"

  info "exporting kernel + initrd from the rootfs"
  cp "$(ls -1 "$ROOTFS"/boot/vmlinuz-* | sort -V | tail -1)" "$ISODIR/casper/vmlinuz"
  cp "$(ls -1 "$ROOTFS"/boot/initrd.img-* | sort -V | tail -1)" "$ISODIR/casper/initrd"

  info "compressing rootfs (zstd) — this is the long one"
  rm -f "$ISODIR/casper/filesystem.squashfs"
  mksquashfs "$ROOTFS" "$ISODIR/casper/filesystem.squashfs" \
      -comp zstd -Xcompression-level 19 -noappend -wildcards \
      -e 'proc/*' 'sys/*' 'dev/pts/*' 'tmp/*' 'var/lib/apt/lists/*' 'root/provision.sh'
  printf '%s' "$(du -sx --block-size=1 "$ROOTFS" | cut -f1)" > "$ISODIR/casper/filesystem.size"

  echo "Nepal Police OSINT Platform $(date +%Y-%m-%d 2>/dev/null || echo turnkey)" > "$ISODIR/.disk/info"

  cat > "$ISODIR/boot/grub/grub.cfg" <<'EOF'
set timeout=5
set default=0
menuentry "Nepal Police OSINT Platform (persistent)" {
    linux /casper/vmlinuz boot=casper persistent quiet splash ---
    initrd /casper/initrd
}
menuentry "Nepal Police OSINT Platform (fresh — no save)" {
    linux /casper/vmlinuz boot=casper quiet splash ---
    initrd /casper/initrd
}
menuentry "Safe console (no kiosk)" {
    linux /casper/vmlinuz boot=casper systemd.unit=multi-user.target nomodeset ---
    initrd /casper/initrd
}
EOF
  ok "ISO tree ready ($(du -sh "$ISODIR/casper/filesystem.squashfs" | cut -f1) squashfs)"
}

# --------------------------------------------------------------------------
stage_iso() {
  step "iso — pack hybrid BIOS/UEFI image"
  [ -f "$ISODIR/casper/filesystem.squashfs" ] || die "no squashfs — run the squash stage first"
  grub-mkrescue -o "$OUT" "$ISODIR" -- -volid NPP_OSINT
  ok "ISO written: $OUT ($(du -sh "$OUT" | cut -f1))"
}

# --------------------------------------------------------------------------
stage_verify() {
  step "verify — ISO structure"
  [ -f "$OUT" ] || die "no ISO at $OUT"
  info "El Torito / boot record:"; xorriso -indev "$OUT" -report_el_torito plain 2>/dev/null | sed 's/^/     /' | head -20
  info "squashfs integrity:"; unsquashfs -s "$ISODIR/casper/filesystem.squashfs" >/dev/null 2>&1 && ok "squashfs readable" || die "squashfs corrupt"
  info "key payload present in rootfs:"
  for p in root/hackathon/main.py root/hackathon/venv/bin/python var/lib/ollama \
           etc/systemd/system/osint.service usr/local/bin/osint-kiosk; do
    [ -e "$ROOTFS/$p" ] && ok "$p" || die "MISSING $p"
  done
  ok "ISO verified — boot-test on hardware/VM with a display for the final kiosk check"
}

# --------------------------------------------------------------------------
case "${1:-all}" in
  deps)       stage_deps ;;
  bootstrap)  stage_bootstrap ;;
  provision)  stage_provision ;;
  squash)     stage_squash ;;
  iso)        stage_iso ;;
  verify)     stage_verify ;;
  all)        stage_deps; stage_bootstrap; stage_provision; stage_squash; stage_iso; stage_verify
              printf '\n\033[1;32m✓ DONE → %s\033[0m\n' "$OUT" ;;
  *)          die "unknown stage '$1' (deps|bootstrap|provision|squash|iso|verify|all)" ;;
esac
