import json
import socket
import subprocess
import unittest
from unittest.mock import patch

from service import bridge


class BridgeTest(unittest.TestCase):
    def test_supported_arguments(self):
        for action, params, args in [
            ("vpn_status", {}, ["status"]),
            ("vpn_countries", {}, ["countries"]),
            ("vpn_cities", {"country": "Sweden"}, ["cities", "Sweden"]),
            ("vpn_servers", {"country": "SE", "city": "Malmö"}, ["servers", "SE", "Malmö"]),
            ("vpn_connect", {"country": "US"}, ["connect", "US"]),
            ("vpn_connect", {"city": "New York NY", "country": "US"}, ["connect", "US", "New York NY"]),
            ("vpn_connect", {"server": "sk-bts-wg-001"}, ["connect", "sk-bts-wg-001"]),
        ]:
            self.assertEqual(bridge.arguments(action, params), args)

    @patch("service.bridge.invoke")
    def test_invalid_inputs_never_run_helper(self, invoke):
        for action, params in [
            ("disconnect", {}), ("vpn_refresh", {}), ("vpn_connect", {}),
            ("vpn_connect", {"city": "Berlin"}), ("vpn_servers", {}),
            ("vpn_connect", {"country": "DE", "server": "de-ber-wg-001"}),
            ("vpn_status", {"path": "/etc/passwd"}), ("vpn_connect", {"server": "--help"}),
            ("vpn_cities", {"country": "DE; id"}), ("vpn_cities", {"country": ["DE"]}),
            ("vpn_cities", {"country": "--help"}), ("vpn_connect", {"country": "DE\nUS"}),
        ]:
            with self.assertRaises(ValueError):
                bridge.handle({"action": action, "params": params})
        invoke.assert_not_called()

    @patch("service.bridge.invoke")
    def test_verified_exit(self, invoke):
        invoke.side_effect = ["Connected to Mullvad via sk-bts-wg-001. HTTP proxy only.",
                              "Directory\nsk-bts-wg-001 Slovakia Bratislava"]
        result = bridge.handle({"action": "vpn_connect", "params": {"country": "SK"}})
        self.assertTrue(result["connected"])
        self.assertIn("Bratislava", result["text"])
        invoke.assert_called_with(["servers", "sk-bts-wg-001"])

    @patch("service.bridge.subprocess.run")
    def test_error_redaction(self, run):
        run.return_value = subprocess.CompletedProcess([], 1, "", "secret: active clients")
        client, service = socket.socketpair()
        with client, service:
            client.sendall(b'{"action":"vpn_status","params":{}}\n')
            bridge.serve(service)
            result = json.loads(client.recv(2048))
            self.assertFalse(result["ok"])
            self.assertIn("busy", result["text"])
            self.assertNotIn("secret", result["text"])

    @patch("service.bridge.time.sleep")
    @patch("service.bridge.subprocess.run")
    def test_only_lookups_retry_a_busy_lock(self, run, sleep):
        busy = subprocess.CompletedProcess([], 1, "", "Another VPN operation is in progress.")
        run.side_effect = [busy, subprocess.CompletedProcess([], 0, "Germany", ""), busy]
        self.assertEqual(bridge.invoke(["countries"]), "Germany")
        with self.assertRaisesRegex(RuntimeError, "busy"):
            bridge.invoke(["connect", "DE"])
        sleep.assert_called_once()
        self.assertEqual(run.call_count, 3)

    def test_bad_frames(self):
        for frame in [b"{\n", b"x" * 2050, b"[]\n", b"{}"]:
            client, service = socket.socketpair()
            with client, service:
                client.sendall(frame)
                client.shutdown(socket.SHUT_WR)
                bridge.serve(service)
                self.assertFalse(json.loads(client.recv(2048))["ok"])


if __name__ == "__main__":
    unittest.main()
