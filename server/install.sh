#!/bin/sh
# Install or update the MUSICA mea server + OwnTone on Debian 13 (trixie), amd64. Run as root:
#
#   /opt/musicamea/server/install.sh
#
# Safe to re-run (after updates that change server/ or config/owntone.conf.in). It:
#   - installs Debian packages and OwnTone's official .deb (version + checksum pinned)
#   - moves a server installed under the old name "wormhole" (migrate-wormhole.sh, once)
#   - creates the system users `owntone` and `musicamea`, the data dirs, the PCM pipe (plus
#     its .metadata pipe) and the record library folder (RECORDS_DIR, never emptied)
#   - writes /etc/musicamea/musicamea.env once (your values stay; only the old default name
#     "Wormhole" becomes "MUSICA mea")
#   - renders /etc/owntone.conf from config/owntone.conf.in (stock file kept as .dist)
#   - installs and (re)starts the systemd services
set -eu

REPO=$(cd "$(dirname "$0")/.." && pwd)
ENV_FILE=/etc/musicamea/musicamea.env

# OwnTone's own Debian build: https://github.com/owntone/owntone-debian/releases (dpkg_rev15).
# Not in Debian's repositories. Pinned so a re-run never changes OwnTone by surprise.
OWNTONE_VERSION="29.4.143.gite2a3915-1+trixie"
OWNTONE_URL="https://github.com/owntone/owntone-debian/releases/download/dpkg_rev15"
OWNTONE_URL="$OWNTONE_URL/owntone_29.4.143.gite2a3915-1%2Btrixie_amd64.deb"
OWNTONE_SHA256="f0893138b48288a95d3ff98182c503abccec109415678ae2640236cb48f51acf"

say() { printf '\n== %s\n' "$*"; }
die() { printf 'error: %s\n' "$*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "run as root (e.g. after 'su -')"
. /etc/os-release
[ "${VERSION_CODENAME:-}" = trixie ] ||
    die "made for Debian 13 (trixie), this is ${PRETTY_NAME:-unknown}"
[ "$(dpkg --print-architecture)" = amd64 ] || die "OwnTone's .deb is amd64 only"

say "Debian packages"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
    python3 ffmpeg git avahi-daemon avahi-utils ca-certificates curl

say "OwnTone $OWNTONE_VERSION"
if [ "$(dpkg-query -W -f='${Version}' owntone 2>/dev/null || true)" = "$OWNTONE_VERSION" ]; then
    echo "already installed"
else
    DEB=$(mktemp --suffix=.deb)
    curl -fsSL --retry 2 -o "$DEB" "$OWNTONE_URL"
    echo "$OWNTONE_SHA256  $DEB" | sha256sum -c --quiet || die "OwnTone .deb checksum mismatch"
    chmod 0644 "$DEB"  # apt's sandbox user must be able to read it
    # /etc/owntone.conf is ours (rendered below): keep it instead of dpkg asking on upgrades.
    # The package's new stock file lands next to it as /etc/owntone.conf.dpkg-dist.
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
        -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold "$DEB"
    rm -f "$DEB"
fi

say "Move from the old name wormhole"
"$REPO/server/migrate-wormhole.sh" "$REPO"
[ -d "$REPO" ] || REPO=/opt/musicamea  # the checkout itself has moved
echo "done (checkout: $REPO)"

say "Users and directories"
for user in owntone musicamea; do
    id -u "$user" >/dev/null 2>&1 || useradd --system --user-group --no-create-home \
        --home-dir "/var/lib/$user" --shell /usr/sbin/nologin "$user"
done
install -d -o owntone -g owntone -m 0755 /var/cache/owntone
# The .deb starts OwnTone right away with its stock config (uid root), which creates
# songs3.db owned by root; as `owntone` it then fails with "attempt to write a readonly
# database". Take over everything in the directory, not just the directory itself.
chown -R owntone:owntone /var/cache/owntone
install -d -o musicamea -g musicamea -m 0755 /var/lib/musicamea
# The web UI updates this checkout with git, as the musicamea user.
chown -R musicamea:musicamea "$REPO"

say "Config $ENV_FILE"
install -d -m 0755 /etc/musicamea
if [ -f "$ENV_FILE" ]; then
    # Keys added by newer versions get the example's value; existing values stay untouched.
    added=""
    while IFS= read -r line; do
        case "$line" in ''|'#'*) continue ;; esac
        key=${line%%=*}
        if ! grep -q "^$key=" "$ENV_FILE"; then
            printf '%s\n' "$line" >> "$ENV_FILE"
            added="$added $key"
        fi
    done < "$REPO/server/musicamea.env.example"
    # The app was called Wormhole until 2026-12: follow the rename where the old default is
    # still set. A name chosen by the user stays.
    if grep -qE '^(RENDERER_NAME|NOW_PLAYING_ARTIST)="?Wormhole"?$' "$ENV_FILE"; then
        sed -i -E 's/^(RENDERER_NAME|NOW_PLAYING_ARTIST)="?Wormhole"?$/\1="MUSICA mea"/' "$ENV_FILE"
        echo "old default name Wormhole changed to MUSICA mea"
    fi
    echo "kept existing file${added:+; added:$added}"
else
    install -m 0644 "$REPO/server/musicamea.env.example" "$ENV_FILE"
    echo "created from server/musicamea.env.example"
fi

# Run musicamea's Python as root without leaving root-owned __pycache__ in the checkout.
export MUSICAMEA_ENV="$ENV_FILE" PYTHONPATH="$REPO/src" PYTHONDONTWRITEBYTECODE=1
musicamea() { python3 -m musicamea "$@"; }
PIPE=$(python3 -c 'from musicamea import config; print(config.path(config.load(), "PCM_PIPE"))')

say "PCM pipe $PIPE"
install -d -o musicamea -g musicamea -m 0755 "$(dirname "$PIPE")"
if [ -e "$PIPE" ] && [ ! -p "$PIPE" ]; then
    die "$PIPE exists but is not a named pipe"
fi
[ -p "$PIPE" ] || mkfifo "$PIPE"
# musicamea writes, OwnTone (group owntone) reads.
chown musicamea:owntone "$PIPE"
chmod 0640 "$PIPE"
# "Now playing" updates while the pipe plays (title, artist, cover); OwnTone opens it
# whenever playback of the pipe starts. musicamea creates it too, if it's missing.
META="$PIPE.metadata"
if [ -e "$META" ] && [ ! -p "$META" ]; then
    die "$META exists but is not a named pipe"
fi
[ -p "$META" ] || mkfifo "$META"
chown musicamea:owntone "$META"
chmod 0640 "$META"

RECORDS=$(python3 -c \
    'from musicamea import config; print(config.path(config.load(), "RECORDS_DIR"))')
say "Record library $RECORDS"
# Outside the checkout: reinstalling or updating musicamea keeps the records and covers.
# OwnTone reads the covers by path, so the folder stays readable for others.
install -d -o musicamea -g musicamea -m 0755 "$RECORDS" "$RECORDS/covers"
echo "kept as is (records.db and covers/ belong to musicamea)"

say "OwnTone config /etc/owntone.conf"
[ -f /etc/owntone.conf.dist ] || cp /etc/owntone.conf /etc/owntone.conf.dist
musicamea owntone-config --user owntone --data-dir /var/cache/owntone \
    --logfile /var/log/owntone.log --name "MUSICA mea on %h" -o /etc/owntone.conf.new
mv /etc/owntone.conf.new /etc/owntone.conf
echo "rendered from config/owntone.conf.in (stock file: /etc/owntone.conf.dist)"

say "Services"
sed "s|@REPO@|$REPO|g" "$REPO/server/musicamea.service" > /etc/systemd/system/musicamea.service
systemctl daemon-reload
systemctl enable --quiet avahi-daemon owntone musicamea
# A re-run after failed starts: systemd refuses to restart until the counter is reset.
systemctl reset-failed owntone musicamea 2>/dev/null || true
systemctl restart avahi-daemon
systemctl restart owntone
systemctl restart musicamea

say "Check"
PORT=$(sed -n 's/^WEB_PORT=//p' "$ENV_FILE" | tr -d '"' | head -1)
PORT=${PORT:-8766}
EXTRA=$(sed -n 's/^WEB_EXTRA_PORT=//p' "$ENV_FILE" | tr -d '"' | head -1)
case "$EXTRA" in
    '') URLPORT=":$PORT" ;;
    80) URLPORT="" ;;
    *) URLPORT=":$EXTRA" ;;
esac
ok=""
for _ in 1 2 3 4 5 6 7 8 9 10; do
    sleep 1
    if curl -fs "http://localhost:$PORT/api/update" >/dev/null; then ok=yes; break; fi
done
systemctl --no-pager --lines=0 status owntone musicamea | grep -E "^\S|Active:" || true
if ! curl -fs http://localhost:3689/api/config >/dev/null; then
    echo "OwnTone does not answer on port 3689. Its last log lines:"
    journalctl -u owntone -n 200 --no-pager | grep -E "FATAL|LOG" | tail -n 8
    exit 1
fi
if [ -z "$ok" ]; then
    echo "musicamea did not answer on port $PORT. Logs: journalctl -u musicamea -n 50"
    exit 1
fi
cat <<EOF

MUSICA mea is running. Web UI:
  http://$(hostname).local$URLPORT
  http://$(hostname -I | awk '{print $1}')$URLPORT
Logs: journalctl -u musicamea -f    OwnTone: /var/log/owntone.log
EOF
