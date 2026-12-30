"""Zeroconf announcement: command lines and process handling (no mDNS, no network)."""

import sys
import time
import unittest

from musicamea.zeroconf import Announcer, instance_name, publish_command

TYPE = "_musicamea._tcp"


def only(tool):
    return lambda name: f"/usr/bin/{name}" if name == tool else None


class CommandTest(unittest.TestCase):
    def test_avahi_on_the_server(self):
        cmd = publish_command("-Living Room", TYPE, 8766, "abc", which=only("avahi-publish"))
        self.assertEqual(cmd[:7], ["/usr/bin/avahi-publish", "-s", "-f", "--", "-Living Room",
                                   TYPE, "8766"])
        self.assertEqual(cmd[7:], ["id=abc", "api=1"])  # what the iOS app reads

    def test_dns_sd_on_the_mac(self):
        cmd = publish_command("Wormhole (Mac)", TYPE, 8766, "abc", which=only("dns-sd"))
        self.assertEqual(cmd[:6], ["/usr/bin/dns-sd", "-R", "Wormhole (Mac)", TYPE, "local",
                                   "8766"])
        self.assertEqual(cmd[6:], ["id=abc", "api=1"])

    def test_no_tool(self):
        self.assertIsNone(publish_command("x", TYPE, 1, "abc", which=lambda _name: None))

    def test_name_fits_a_dns_label(self):
        self.assertEqual(instance_name("Küche"), "Küche")
        self.assertEqual(instance_name("a" + "ü" * 40), "a" + "ü" * 31)


class AnnouncerTest(unittest.TestCase):
    def announcer(self, code):
        self.names = []

        def command(name, _type, _port, _server_id):
            self.names.append(name)
            return [sys.executable, "-c", code]

        a = Announcer(TYPE, 8766, "abc", command=command)
        a.RETRY_S = 0.05
        self.addCleanup(a.stop)
        return a

    def wait_for(self, condition):
        end = time.monotonic() + 5
        while not condition():
            self.assertLess(time.monotonic(), end, "timed out")
            time.sleep(0.01)

    def test_rename_replaces_and_stop_ends_the_process(self):
        a = self.announcer("import time; time.sleep(60)")
        a.start("Kitchen")
        self.wait_for(lambda: a._proc is not None)
        first = a._proc
        a.start("Bedroom")
        self.wait_for(lambda: a._proc is not first)
        self.assertIsNotNone(first.poll())
        second = a._proc
        a.stop()
        self.assertIsNotNone(second.poll())
        self.assertEqual(self.names, ["Kitchen", "Bedroom"])

    def test_restarts_when_the_tool_exits(self):
        a = self.announcer("print('no daemon')")
        with self.assertLogs("musicamea.zeroconf", "WARNING") as logs:
            a.start("Kitchen")
            self.wait_for(lambda: len(logs.output) >= 2)
            a.stop()
        self.assertIn("no daemon", logs.output[0])

    def test_missing_tool_is_not_fatal(self):
        a = Announcer(TYPE, 8766, "abc", command=lambda *_args: None)
        with self.assertLogs("musicamea.zeroconf", "WARNING"):
            a.start("Kitchen")
        a.stop()


if __name__ == "__main__":
    unittest.main()
