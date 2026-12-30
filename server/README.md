# Server: headless Debian VM on TrueNAS CORE

The MUSICA mea server (technical name: `musicamea`) and OwnTone run in a small Debian 13
(trixie) VM without a desktop. The VM gets its own LAN address, which multicast discovery needs (HomePods via mDNS, the turntable via SSDP).
You install from GitHub once; after that, updates come from the web UI.

| File | Purpose |
|---|---|
| `install.sh` | As root in the VM: packages, OwnTone, users, pipe, configs, services; re-runnable |
| `migrate-wormhole.sh` | Run by `install.sh`: moves a server installed under the old name `wormhole` (once) |
| `musicamea.service` | systemd unit (installed as `/etc/systemd/system/musicamea.service`) |
| `musicamea.env.example` | Settings, copied once to `/etc/musicamea/musicamea.env` |

On the VM: code in `/opt/musicamea` (a git clone owned by `musicamea`), OwnTone's config at
`/etc/owntone.conf` (rendered from `config/owntone.conf.in`), pipe at
`/var/lib/musicamea/library/turntable`.

## 1. Put the code on GitHub (once, on the Mac)

Create an **empty public** repository `MUSICA-mea-server` on github.com (no README, no license), then:

```bash
cd ~/Documents/git/"MUSICA mea server"
git remote add origin https://github.com/sGoette/MUSICA-mea-server.git
git push -u origin main
```

## 2. Create the VM (TrueNAS CORE web UI)

1. Download the **Debian 13 netinst ISO** for amd64 from https://www.debian.org/distrib/netinst
2. **Virtual Machines → Add**:
   - Guest OS **Linux**, name `musicamea`, boot method **UEFI**, VNC display **on**
   - **2 vCPUs** (1 works), **1024 MiB** memory
   - Disk: create a new zvol, type **VirtIO**, **10 GiB**
   - Network: adapter **VirtIO**, **attach NIC = your physical LAN interface** (bridged; the VM
     gets its own address from your router)
   - Installation media: upload or pick the ISO
3. Start the VM and open its **Display** (VNC) in the TrueNAS UI.

## 3. Install Debian headless

Normal installer. The important answers:
- Hostname **`musicamea`**: the web UI is then at `http://musicamea.local` (also on port 8766)
- **Root password**: set one (then you log in as `root`). If you leave it empty, `root` is
  disabled and the user you create next gets `sudo` instead (log in as that user, then
  `sudo -i`).
- **User account**: the installer always asks for one (name, username, password). Note it.
- **Software selection: untick "Debian desktop environment" and "GNOME"**; tick only
  **"SSH server"** (optional, for pasting commands from the Mac) and
  **"standard system utilities"**

After the reboot, remove the ISO from the VM's devices (CDROM).

If the **VNC picture is garbled** (lines shifted into each other): power off the VM, set the
Display device's resolution to **1024x768**, and/or choose **"Install"** (text) instead of
"Graphical install" in the boot menu.

If **keys come out wrong in the VNC console** (e.g. `-` gives `'` on a Swiss keyboard): VNC
sends US key positions. Run `loadkeys us` (permanently:
`sed -i 's/^XKBLAYOUT=.*/XKBLAYOUT="us"/' /etc/default/keyboard && setupcon`), or use the
VM's **Serial Shell** in TrueNAS or `ssh <user>@musicamea.local` from the Mac instead, where
copy-paste works too.

If the VM has **no network after the install** (card DOWN in `ip link`, no DHCP client:
`dhcpcd`/`dhclient` missing): first check in TrueNAS that its NIC's MAC address differs from
your other VMs'. Then, with your card name, router and a free address:
`ip link set enp0s4 up`, `ip addr add 192.0.2.50/24 dev enp0s4`,
`ip route add default via 192.0.2.1`, `echo nameserver 192.0.2.1 > /etc/resolv.conf`,
`apt-get update`, `apt-get install -y dhcpcd-base`,
`echo allow-hotplug enp0s4 >> /etc/network/interfaces`,
`echo iface enp0s4 inet dhcp >> /etc/network/interfaces`, `reboot`.

If you **don't know any password** after the install: in the boot menu press `e`, add
` rw init=/bin/bash` to the line starting with `linux`, boot with Ctrl+X, run
`passwd root`, then `sync` and `reboot -f`.

If the VM boots into a **UEFI shell** instead of Debian (a known snag with bhyve): type
`FS0:\EFI\debian\grubx64.efi` to boot once, then as root:
`mkdir -p /boot/efi/EFI/BOOT && cp /boot/efi/EFI/debian/grubx64.efi /boot/efi/EFI/BOOT/BOOTX64.EFI`

## 4. Install musicamea (VM console, as root)

Log in as `root`, or as your user and then `sudo -i` (if you left the root password empty).

```sh
apt-get update && apt-get install -y git
git clone https://github.com/sGoette/MUSICA-mea-server.git /opt/musicamea
/opt/musicamea/server/install.sh
```

It ends with the web UI address. Open it on the Mac or iPhone and:
- switch on the HomePods (an Apple TV asks for the PIN it shows; press **Pair**)
- in the Pro-Ject Control app (or Bubble UPnP, or `make turntable` on the Mac),
  choose the speaker **"MUSICA mea"**. To rename it: web UI → settings (gear icon) → Renderer.
  The app then lists it as a new device; select it once more.

On the iPhone, Safari → Share → **Add to Home Screen** makes the web UI an app.

## Updates

Web UI → settings (gear icon) → **Software** → *Check for updates* → *Update now*. musicamea
pulls the newest commit of `main` from GitHub and restarts itself; *Roll back* returns to the
previous version.

If the update touches `server/` or `config/owntone.conf.in`, the panel says so. Then run
once, in the VM console as root: `/opt/musicamea/server/install.sh`. It also adds settings that
are new in `musicamea.env.example` to `/etc/musicamea/musicamea.env`, keeping your values.

Console alternative (git refuses to run as root on a checkout owned by another user):
```sh
runuser -u musicamea -- /opt/musicamea/bin/musicamea update check   # or: apply / rollback
systemctl restart musicamea
```

Debian itself: `apt-get update && apt-get upgrade` now and then (as root).

### Moving a server installed as `wormhole` (once)

Servers installed before 2026-12-30 use the old technical name. Update them in the web UI, then
run in the VM console as root:

```sh
/opt/wormhole/server/install.sh
```

This moves the user, `/opt/wormhole`, `/etc/wormhole/wormhole.env` and `/var/lib/wormhole` to
`musicamea` and replaces the service; records, settings and speaker pairings stay. The music
stops meanwhile. Afterwards the paths in this guide apply. The hostname stays, so the web UI
keeps its address, and *Roll back* is not offered until the next update. Between the update and
`install.sh` the server keeps running under its old name, without the default "now playing"
picture.

## Settings, logs, troubleshooting

- Settings: `/etc/musicamea/musicamea.env`, then `systemctl restart musicamea`. The renderer name
  set in the web UI is kept in `/var/lib/musicamea/settings.json` and wins over
  `RENDERER_NAME`. Pipe or OwnTone keys (`PCM_PIPE`, `PIPE_*`, `OWNTONE_URL`, `LOG_LEVEL`):
  re-run `install.sh` instead.
- **Record library**: `/var/lib/musicamea/records/` (`records.db` + `covers/`, setting
  `RECORDS_DIR`). Outside `/opt/musicamea`, so reinstalling or updating keeps it. Backup: copy
  the folder (e.g. `tar czf records.tgz -C /var/lib/musicamea records`). Covers come from
  `COVER_SOURCES` (MusicBrainz, Apple's iTunes Search API); `musicamea records search ALBUM
  --artist A --source itunes` tries a source from the console.
- **Zeroconf**: the web API is announced as `_musicamea._tcp` (`ZEROCONF_TYPE`) on `WEB_PORT`,
  named like the renderer, so the iOS app finds the server without an address. TXT records:
  `id` (made once, kept in `settings.json`, so the app knows its server after a rename or a new
  address) and `api` (API version). Check on the server: `avahi-browse -rt _musicamea._tcp`; from
  a Mac: `dns-sd -B _musicamea._tcp`.
- Logs: `journalctl -u musicamea -f` · OwnTone: `/var/log/owntone.log`
- Status: `systemctl status owntone musicamea` · `/opt/musicamea/bin/musicamea info`
- "MUSICA mea" not visible in the turntable app, or no HomePods listed: check that the VM's NIC
  is attached to the LAN interface (bridged) and that it has an address in your LAN
  (`hostname -I`).

## OwnTone notes (verified 2026-11-13 with OwnTone 29.3; 29.4 since 2026-11-24)

- Installed from OwnTone's own Debian build (github.com/owntone/owntone-debian, version and
  sha256 pinned in `install.sh`); the stock config is kept as `/etc/owntone.conf.dist`.
- **HomePods on software 27+** need `user_agent = "AirPlay/999.0.0"` (template, section
  `airplay_shared`; OwnTone 29.4's default, in 29.3 it was in `general`).
  Otherwise they answer `403 Forbidden` to `GET /info` (OwnTone issue #2042).
- **musicamea starts the pipe itself** (`play_pipe()` in `src/musicamea/owntone.py`) when the
  **first audio** arrives; starting earlier left the HomePods silent with FLAC (~3 s to first
  data, longer than OwnTone's 2250 ms start buffer). Its queue item carries the "now playing"
  info; one autostarted by OwnTone has none (title = file name, no artwork).
- **Pipe autostart is on** all the same (`pipe_autostart = true`, since 2026-11-27): OwnTone
  29.4 reads the pipe's `.metadata` FIFO only then. musicamea writes the record chosen in the
  Records tab there (title, artist, cover), and the speakers and the Apple TV show it without
  a break in the music. OwnTone finds musicamea's pipe "already playing" and leaves it alone.
- **Apple TV text one update behind (workaround in musicamea):** with OwnTone 29.4 the Apple
  TV shows a mid-stream update's cover at once but its text only with the next update.
  musicamea sends every record change a second time after 3 s (`App._resend_later()` in
  `src/musicamea/web.py`, marked as a hack). Remove it once OwnTone or tvOS fixes this.
- **A speaker can pause everything** (e.g. an Apple TV falling asleep, seen with 29.3; with
  29.4's MediaRemote "now playing" it stays awake). Play in the web UI or Control Center
  resumes. After a *stop* from a speaker, OwnTone restarts the pipe on its own, as "turntable"
  without cover: Play in the web UI starts it again with the record's info.
- **Lossless from the turntable** (`LOSSLESS_STREAM_PORT=8146`): the Pro-Ject T2 W pushes MP3
  to every renderer and FLAC only to a list of brands, but serves FLAC 24 bit / 48 kHz on port
  8146 to anyone (undocumented). The renderer plays that instead when it answers as FLAC, else
  the pushed stream. Settings → Stream shows what is decoded.
- **PIN devices** (Apple TV): switch on → PIN shown → send the PIN alone → switch on again
  (OwnTone issue #1967). The web UI does this with its *Pair* button.
- **Local audio output is off** (`audio { type = "disabled" }`): the VM has no sound card, and
  OwnTone otherwise lists a speaker "Computer" (ALSA) that fails with
  `laudio: cannot find card '0'`.
- **Speakers you don't use** (e.g. Macs with AirPlay Receiver): hide them in the web UI's
  settings → Speakers. Stored by name in `/var/lib/musicamea/settings.json`.
- **"Now playing" artwork** (Apple TV and other AirPlay devices with a screen): musicamea sets
  `NOW_PLAYING_ARTWORK` as the pipe's queue item `artwork_url` (`file:` path) before pressing
  Play, because OwnTone sends metadata only when playback starts. OwnTone reads the file itself,
  so it must be readable by user `owntone`. It only uses per-track artwork with
  `artwork_individual = true` (in the template) and scales it to 600x600 for AirPlay. An image
  next to the pipe is *not* picked up for pipes (only for files).
- Pipe format: `pipe_sample_rate` 44100/48000/88200/96000, `pipe_bits_per_sample` 16/32,
  always stereo, host byte order. The pipe must be inside a library directory.

## Moving to TrueNAS SCALE later

VMs don't migrate from CORE (bhyve) to SCALE (KVM), but the VM's disk (zvol) does. Create a
new VM on SCALE with that disk, or a fresh Debian VM / LXC container and repeat step 4 (about
10 minutes). The only state outside `/etc/musicamea/musicamea.env` is OwnTone's speaker pairing:
pair the Apple TV again.
