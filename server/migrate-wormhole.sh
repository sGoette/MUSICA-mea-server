#!/bin/sh
# One-time move from the old technical name "wormhole" (until 2026-12) to "musicamea".
# Run by install.sh as root, with the checkout as argument; does nothing on a server that is
# already moved or was installed new. Every step checks its own state, so a run that was
# interrupted continues with the next one.
#
#   user + group   wormhole                    -> musicamea (same uid: files keep their owner)
#   data           /var/lib/wormhole           -> /var/lib/musicamea (records, settings, pipe)
#   settings       /etc/wormhole/wormhole.env  -> /etc/musicamea/musicamea.env (paths adjusted,
#                                                 the original kept as wormhole.env.old)
#   service        wormhole.service            -> removed; install.sh sets up musicamea.service
#   checkout       /opt/wormhole               -> /opt/musicamea
#   git remote     sGoette/wormhole            -> sGoette/MUSICA-mea-server
#
# The VM's hostname stays, so the web UI keeps its address.
set -eu

REPO=$1
R=${MIGRATE_ROOT:-}  # tests: a directory standing in for /
NEW_URL=https://github.com/sGoette/MUSICA-mea-server.git
UNIT=$R/etc/systemd/system/wormhole.service

die() { printf 'error: %s\n' "$*" >&2; exit 1; }
has_user() { id -u "$1" >/dev/null 2>&1; }
has_group() { getent group "$1" >/dev/null 2>&1; }

# Refuse before touching anything: never merge two installations.
for dir in /etc /var/lib; do
    if [ -e "$R$dir/wormhole" ] && [ -e "$R$dir/musicamea" ]; then
        die "both $dir/wormhole and $dir/musicamea exist; move one away, then run this again"
    fi
done
if [ "$REPO" = "$R/opt/wormhole" ] && [ -e "$R/opt/musicamea" ]; then
    die "/opt/musicamea exists already; move it away, then run this again"
fi
if has_user wormhole && has_user musicamea; then
    die "both users wormhole and musicamea exist; remove the unused one, then run this again"
fi

if [ -e "$UNIT" ]; then
    # Both use the pipe, and usermod refuses while the user has running processes.
    systemctl stop wormhole owntone
    systemctl disable --quiet wormhole
    rm -f "$UNIT"
    systemctl daemon-reload
    echo "old service wormhole removed"
fi

if has_user wormhole; then
    usermod --login musicamea --home /var/lib/musicamea wormhole
    echo "user wormhole is now musicamea"
fi
if has_group wormhole; then
    groupmod --new-name musicamea wormhole
fi

if [ -e "$R/var/lib/wormhole" ]; then
    mv "$R/var/lib/wormhole" "$R/var/lib/musicamea"
    echo "/var/lib/wormhole is now /var/lib/musicamea"
fi

if [ -e "$R/etc/wormhole" ]; then
    mv "$R/etc/wormhole" "$R/etc/musicamea"
fi
OLD_ENV=$R/etc/musicamea/wormhole.env
NEW_ENV=$R/etc/musicamea/musicamea.env
if [ -f "$OLD_ENV" ]; then
    # Values: only our own paths. Comments: the name everywhere (commands, file names).
    cp -p "$OLD_ENV" "$NEW_ENV"
    sed -e '/^[[:space:]]*#/s/wormhole/musicamea/g' \
        -e 's|/var/lib/wormhole|/var/lib/musicamea|g' \
        -e 's|/opt/wormhole|/opt/musicamea|g' \
        -e 's|src/wormhole/|src/musicamea/|g' "$OLD_ENV" > "$NEW_ENV"
    mv "$OLD_ENV" "$OLD_ENV.old"
    echo "settings are now in /etc/musicamea/musicamea.env"
fi

if [ "$REPO" = "$R/opt/wormhole" ]; then
    mv "$REPO" "$R/opt/musicamea"
    REPO=$R/opt/musicamea
    echo "/opt/wormhole is now /opt/musicamea (run install.sh from there from now on)"
fi

# By file, not `git -C`: git refuses to work as root in a checkout that belongs to a user.
GIT_CONFIG=$REPO/.git/config
if [ -f "$GIT_CONFIG" ]; then
    case "$(git config --file "$GIT_CONFIG" remote.origin.url || true)" in
        */sGoette/wormhole|*/sGoette/wormhole.git)
            git config --file "$GIT_CONFIG" remote.origin.url "$NEW_URL"
            echo "updates now come from $NEW_URL" ;;
    esac
    # A rollback to a version from before the move could not start any more.
    rm -f "$REPO/.git/wormhole-previous-commit"
fi
