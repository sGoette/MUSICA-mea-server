"""The move from the old technical name: server/migrate-wormhole.sh and the old entry points."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from musicamea import config
from musicamea.config import ROOT

SCRIPT = ROOT / "server/migrate-wormhole.sh"
NEW_URL = "https://github.com/sGoette/MUSICA-mea-server.git"

# Stand-ins for the commands that change the system. Users and groups are files in $STATE.
STUBS = {
    "id": '[ -e "$STATE/user.$2" ]',
    "getent": '[ -e "$STATE/group.$2" ]',
    "usermod": 'mv "$STATE/user.wormhole" "$STATE/user.musicamea"',
    "groupmod": 'mv "$STATE/group.wormhole" "$STATE/group.musicamea"',
    "systemctl": ":",
}

ENV = """\
# After editing: systemctl restart wormhole
RENDERER_NAME="My wormhole"
NOW_PLAYING_ARTWORK=src/wormhole/frontend/icons/now-playing.jpg
RECORDS_DIR=/var/lib/wormhole/records
PCM_PIPE=/var/lib/wormhole/library/turntable
RENDERER_IP=192.0.2.7
"""


class MigrateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "root"
        self.state = Path(tmp.name) / "state"
        bin_dir = Path(tmp.name) / "bin"
        for d in (self.root / "etc/systemd/system", self.root / "var/lib", self.root / "opt",
                  self.state, bin_dir):
            d.mkdir(parents=True)
        for name, body in STUBS.items():
            stub = bin_dir / name
            stub.write_text(f'#!/bin/sh\necho "{name} $*" >> "$STATE/calls"\n{body}\n')
            stub.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}",
                        STATE=str(self.state), MIGRATE_ROOT=str(self.root))

    def install_old(self) -> Path:
        repo = self.root / "opt/wormhole"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "remote", "add", "origin",
                        "https://github.com/sGoette/wormhole.git"], check=True)
        (repo / ".git/wormhole-previous-commit").write_text("abc\n")
        (self.root / "etc/systemd/system/wormhole.service").write_text("[Unit]\n")
        (self.root / "etc/wormhole").mkdir()
        (self.root / "etc/wormhole/wormhole.env").write_text(ENV)
        records = self.root / "var/lib/wormhole/records"
        records.mkdir(parents=True)
        (records / "records.db").write_text("records")
        for name in ("user.wormhole", "group.wormhole"):
            (self.state / name).touch()
        return repo

    def migrate(self, repo: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["/bin/sh", str(SCRIPT), str(repo)], env=self.env,
                              capture_output=True, text=True)

    def calls(self) -> str:
        return (self.state / "calls").read_text()

    def assert_moved(self) -> None:
        repo = self.root / "opt/musicamea"
        url = subprocess.run(["git", "-C", str(repo), "remote", "get-url", "origin"],
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(url, NEW_URL)
        self.assertFalse((repo / ".git/wormhole-previous-commit").exists())
        self.assertEqual((self.root / "var/lib/musicamea/records/records.db").read_text(),
                         "records")
        for old in ("opt/wormhole", "etc/wormhole", "var/lib/wormhole",
                    "etc/systemd/system/wormhole.service"):
            self.assertFalse((self.root / old).exists(), old)
        self.assertEqual(sorted(p.name for p in self.state.glob("*.*")),
                         ["group.musicamea", "user.musicamea"])

    def test_moves_everything(self):
        done = self.migrate(self.install_old())
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assert_moved()
        env = self.root / "etc/musicamea/musicamea.env"
        self.assertEqual(config.parse_env_file(env), {
            "RENDERER_NAME": "My wormhole",  # chosen by the user
            "NOW_PLAYING_ARTWORK": "src/musicamea/frontend/icons/now-playing.jpg",
            "RECORDS_DIR": "/var/lib/musicamea/records",
            "PCM_PIPE": "/var/lib/musicamea/library/turntable",
            "RENDERER_IP": "192.0.2.7"})
        self.assertIn("systemctl restart musicamea", env.read_text())
        self.assertEqual((env.parent / "wormhole.env.old").read_text(), ENV)
        # usermod refuses while the user has running processes.
        calls = self.calls()
        self.assertLess(calls.index("systemctl stop wormhole"), calls.index("usermod"))

    def test_second_run_changes_nothing(self):
        self.migrate(self.install_old())
        env = self.root / "etc/musicamea/musicamea.env"
        env.write_text("LOG_LEVEL=DEBUG\n")
        (self.state / "calls").unlink()
        done = self.migrate(self.root / "opt/musicamea")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(env.read_text(), "LOG_LEVEL=DEBUG\n")
        self.assertNotIn("systemctl", self.calls())
        self.assert_moved()

    def test_continues_after_an_interruption(self):
        repo = self.install_old()
        (self.root / "etc/systemd/system/wormhole.service").unlink()
        (self.state / "user.wormhole").rename(self.state / "user.musicamea")
        (self.root / "etc/wormhole").rename(self.root / "etc/musicamea")
        self.assertEqual(self.migrate(repo).returncode, 0)
        self.assert_moved()
        self.assertTrue((self.root / "etc/musicamea/musicamea.env").is_file())

    def test_new_server_is_left_alone(self):
        repo = self.root / "opt/musicamea"
        repo.mkdir()
        done = self.migrate(repo)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_refuses_two_installations_before_changing_anything(self):
        repo = self.install_old()
        (self.root / "var/lib/musicamea").mkdir()
        done = self.migrate(repo)
        self.assertEqual(done.returncode, 1)
        self.assertIn("both /var/lib/wormhole and /var/lib/musicamea exist", done.stderr)
        self.assertTrue((self.root / "etc/wormhole/wormhole.env").is_file())
        self.assertTrue((self.state / "user.wormhole").exists())


class OldEntryPointsTest(unittest.TestCase):
    """What an installed server runs between the update and install.sh."""

    def info(self, *command: str) -> str:
        with tempfile.TemporaryDirectory() as d:
            env_file = Path(d) / "wormhole.env"
            env_file.write_text("WEB_PORT=12345\n")
            env = {k: v for k, v in os.environ.items() if k not in ("MUSICAMEA_ENV", "WEB_PORT")}
            env.update(WORMHOLE_ENV=str(env_file), PYTHONPATH=str(ROOT / "src"))
            return subprocess.run([*command, "info"], env=env, capture_output=True, text=True,
                                  check=True).stdout

    def test_module(self):  # the running server re-executes itself like this
        self.assertIn("WEB_PORT=12345", self.info(sys.executable, "-m", "wormhole"))

    def test_launcher(self):  # wormhole.service
        self.assertIn("WEB_PORT=12345", self.info(str(ROOT / "bin/wormhole")))


if __name__ == "__main__":
    unittest.main()
