"""Announce the web API on the LAN via zeroconf (Bonjour / mDNS), so apps find the server.

The system's mDNS daemon does the work: `avahi-publish` (Debian, package avahi-utils) or
`dns-sd` (macOS). Both announce for as long as they run, so one child process is kept running
while musicamea does. A responder of our own would compete with that daemon for port 5353.

TXT records, as the iOS app reads them: `id`, a stable identifier (the app recognises its server
by it after a rename or a new address), and `api`, the API version.
"""

import logging
import shutil
import subprocess
import threading
from typing import Callable, List, Optional

log = logging.getLogger(__name__)

NAME_MAX_BYTES = 63  # DNS label limit (RFC 6763, 4.1.1)
API_VERSION = 1  # raise it when a change to web.routes() breaks existing apps


def instance_name(name: str) -> str:
    """The name shown in service browsers: at most 63 bytes, never cut inside a character."""
    return name.encode("utf-8")[:NAME_MAX_BYTES].decode("utf-8", "ignore").strip()


def publish_command(name: str, service_type: str, port: int, server_id: str,
                    which: Callable[[str], Optional[str]] = shutil.which) -> Optional[List[str]]:
    """The command announcing the service on this system; None if there is no tool for it."""
    name = instance_name(name)
    txt = [f"id={server_id}", f"api={API_VERSION}"]
    tool = which("avahi-publish")
    if tool:  # -f: wait for the avahi daemon; --: the name may start with a dash
        return [tool, "-s", "-f", "--", name, service_type, str(port), *txt]
    tool = which("dns-sd")
    if tool:
        return [tool, "-R", name, service_type, "local", str(port), *txt]
    return None


class Announcer:
    """Keeps one service announced until stop(); restarts the tool if it exits."""

    RETRY_S = 10.0

    def __init__(self, service_type: str, port: int, server_id: str,
                 command: Callable[..., Optional[List[str]]] = publish_command):
        self.service_type, self.port, self.server_id = service_type, port, server_id
        self.command = command
        self.name = ""
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._lock = threading.Lock()  # stop() must not miss a process being started

    def start(self, name: str) -> None:
        """Announce under `name`, replacing the current announcement."""
        self.stop()
        self.name = name
        cmd = self.command(name, self.service_type, self.port, self.server_id)
        if cmd is None:
            log.warning("not announced via zeroconf: neither avahi-publish nor dns-sd found "
                        "(server: re-run install.sh)")
            return
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(cmd, self._stop),
                                        name="zeroconf", daemon=True)
        self._thread.start()
        log.info("zeroconf: announcing %r as %s on port %d", instance_name(name),
                 self.service_type, self.port)

    def stop(self) -> None:
        with self._lock:
            self._stop.set()
            if self._proc is not None and self._proc.poll() is None:
                self._proc.terminate()  # the daemon then withdraws the service
        if self._thread is not None:
            self._thread.join(timeout=3)
            self._thread = None

    def _run(self, cmd: List[str], stop: threading.Event) -> None:
        while not stop.is_set():
            last = ""
            try:
                with self._lock:
                    if stop.is_set():
                        return
                    proc = self._proc = subprocess.Popen(
                        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT)
                with proc:
                    for line in proc.stdout:
                        last = line.decode("utf-8", "replace").strip() or last
                        log.debug("zeroconf: %s", last)
                last = last or f"exit code {proc.returncode}"
            except OSError as exc:
                last = str(exc)
            if not stop.is_set():
                log.warning("zeroconf announcement ended (%s); again in %.0fs", last, self.RETRY_S)
                stop.wait(self.RETRY_S)
