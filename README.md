# MUSICA mea server

Turntable → UPnP renderer → PCM pipe → OwnTone → HomePods, controlled from a web UI
and the MUSICA mea iOS app. `musicamea` is the technical name: the Python package, the command,
the systemd service and the paths on the server; the GitHub repository is `MUSICA-mea-server`.
The plan lives in [.claude/STRATEGY.md](.claude/STRATEGY.md); test results go in `RESULTS.md`
(local only, git-ignored: it names devices and addresses from the home network).

## Layout

| Path | Runs on | Purpose |
|---|---|---|
| `src/musicamea/` | Mac **and** server | Python package (stdlib only): renderer, feed, OwnTone client, web API, record library + cover sources, updates, zeroconf announcement |
| `ui/` | Mac | Web UI sources: React + TypeScript (Vite), icons in `ui/public/`; `make ui` builds them |
| `src/musicamea/frontend/` | browser | The built web UI, committed: the server serves it as it is (no Node there) |
| `bin/musicamea` | Mac **and** server | Launcher: sets `PYTHONPATH`, so no install step is needed |
| `config/` | both | `local.env` = Mac settings; `owntone.conf.in` = OwnTone config template |
| `server/` | server | Debian VM: `install.sh`, systemd unit, settings example, setup guide |
| `tools/` | Mac only | Test stand-ins: `fake_turntable/`, OwnTone build for the Mac, `dev.sh` (`make dev`), icon generator |
| `tests/` | both | `unittest` tests (stdlib, no pytest needed) |
| `BACKLOG.md` | — | Features decided for later |
| `results/` | Mac | Raw logs/captures referenced from `RESULTS.md` (git-ignored) |
| `.claude/` | — | `CLAUDE.md` (structure + code style, loaded by Claude Code) and `STRATEGY.md` |

Rule of thumb: anything that runs on the server goes in `src/musicamea/` and reads its settings
from an env file (`config/local.env` on the Mac, `/etc/musicamea/musicamea.env` on the server):
never hard-code hosts, ports or paths. The same code is tested on the Mac first.

## On the Mac

```bash
make test             # unit tests
make turntable        # fake turntable (stands in for the Pro-Ject T2 W)
make owntone-build    # once: OwnTone into .local/owntone
make owntone-run      # OwnTone in the foreground
make web              # web UI + UPnP renderer "MUSICA mea (Mac)": http://localhost:8766
make dev              # both at once: OwnTone in the background, web UI; Ctrl+C stops both
make ui               # build the web UI (ui/) into src/musicamea/frontend/; commit both
make ui-dev           # web UI with live reload on :5173, API from make web / make dev
```

## On the server

A headless Debian 13 VM on TrueNAS CORE, installed from GitHub and updated from the web UI
(Software panel). Step-by-step: [server/README.md](server/README.md).
