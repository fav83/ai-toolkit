import base64
import fcntl
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vpn


ROWS = [
    dict(vpn="wireguard", country=country, city=city, hostname=server)
    for country, city, server in (
        ("Germany", "Berlin", "de-ber-wg-001"),
        ("Germany", "Berlin", "de-ber-wg-002"),
        ("Germany", "Frankfurt", "de-fra-wg-001"),
        ("UK", "London", "gb-lon-wg-001"),
        ("Slovakia", "Bratislava", "sk-bts-wg-001"),
    )
]


class VpnTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.install = vpn.Deployment("test-vpn", root)
        self.install.servers.mkdir()
        paths = patch.multiple(vpn, deployment=lambda: self.install,
                               PROFILE=root / "wg0.conf", DEVICE=root / "device.conf",
                               IMPORT_LOCKS=(root / "import.lock", root / "other.lock"))
        paths.start()
        self.addCleanup(paths.stop)
        self.command = patch.object(vpn, "command", return_value="").start()
        self.addCleanup(patch.stopall)
        self.key = base64.b64encode(bytes(range(32))).decode()
        vpn.write_private(vpn.PROFILE, f"[Interface]\nPrivateKey = {self.key}\nAddress = 10.0.0.3/32, fd00::3/128\n"
                          "[Peer]\nPublicKey = fixed\nEndpoint = 192.0.2.1:51820\n")
        self.previous = {"hostname": "sk-bts-wg-001"}
        self.install.location.write_text(json.dumps(self.previous))
        self.install.catalogue.write_text(json.dumps({"timestamp": int(time.time()), "servers": ROWS}))

    def test_device_file_contains_only_private_interface_and_ipv4(self):
        vpn.prepare_device()
        self.assertEqual(vpn.DEVICE.read_text(), f"[Interface]\nPrivateKey = {self.key}\nAddress = 10.0.0.3/32\n")
        self.assertEqual(vpn.DEVICE.stat().st_mode & 0o777, 0o600)
        self.assertIn("[Peer]", vpn.PROFILE.read_text())
        vpn.PROFILE.write_text(f"[Interface]\nPrivateKey = {self.key}!\nAddress = 10.0.0.3/32\n")
        with self.assertRaises(RuntimeError) as caught:
            vpn.prepare_device()
        self.assertNotIn(self.key, str(caught.exception))

    def test_country_city_and_exact_selection(self):
        for query, count in [(("DE",), 3), (("germany", "BERLIN"), 2), (("de-ber-wg-001",), 1),
                             (("gb",), 1), (("United Kingdom",), 1)]:
            self.assertEqual(len(vpn.hostnames(ROWS, vpn.select(ROWS, *query))), count)
        for query in (("DE", "London"), ("ZZ", None), ("de-ber-wg-999", None)):
            with self.assertRaises(RuntimeError):
                vpn.connect("running", *query)
        self.command.assert_not_called()

    def test_verify_rejects_direct_and_wrong_location_without_retry(self):
        for valid, hostname in ((False, "sk-bts-wg-001"), (True, "de-ber-wg-001"), (True, None)):
            self.command.reset_mock()
            self.command.return_value = json.dumps({"mullvad_exit_ip": valid, "mullvad_exit_ip_hostname": hostname})
            with self.assertRaises(RuntimeError):
                vpn.verify_exit({"sk-bts-wg-001"})
            self.command.assert_called_once()
            args = self.command.call_args.args
            self.assertEqual(args[args.index("--proxy") + 1], vpn.URL)
            self.assertEqual(args[args.index("--noproxy") + 1], "")

    def test_first_connection_needs_a_location_and_no_existing_state(self):
        self.install.location.unlink()
        with self.assertRaisesRegex(RuntimeError, "Choose a location"):
            vpn.connect("absent", None, None)
        self.command.assert_not_called()
        with patch.object(vpn, "verify_exit", return_value="de-ber-wg-001") as verify:
            vpn.connect("absent", "DE", "Berlin")
        verify.assert_called_once_with({"de-ber-wg-001", "de-ber-wg-002"})
        self.assertEqual(json.loads(self.install.location.read_text()), {"country": "Germany", "city": "Berlin"})

    def test_success_persists_and_identical_request_skips_recreation(self):
        with patch.object(vpn, "verify_exit", return_value="de-ber-wg-002") as verify:
            vpn.connect("running", "DE", "Berlin")
            expected = {"country": "Germany", "city": "Berlin"}
            self.assertEqual(json.loads(self.install.location.read_text()), expected)
            verify.assert_called_once_with({"de-ber-wg-001", "de-ber-wg-002"})
            self.command.reset_mock()
            vpn.connect("running", None, None)
            self.command.assert_not_called()

    def test_failure_restores_previous_selection_and_returns_failure(self):
        with patch.object(vpn, "start", side_effect=[RuntimeError("wrong exit"), "sk-bts-wg-001"]) as start:
            with self.assertRaisesRegex(RuntimeError, "Restored sk-bts-wg-001"):
                vpn.connect("running", "DE", None)
            self.assertEqual(start.call_args.args[0], self.previous)
        self.assertEqual(json.loads(self.install.location.read_text()), self.previous)

    def test_failed_rollback_or_failed_start_stops_the_proxy(self):
        for state, attempts in [("running", 2), ("exited", 1)]:
            with patch.object(vpn, "start", side_effect=RuntimeError("failed")) as start, patch.object(vpn, "stop") as stop:
                with self.assertRaisesRegex(RuntimeError, "Proxy stopped"):
                    vpn.connect(state, "DE", None)
                self.assertEqual(start.call_count, attempts)
                stop.assert_called_once()
        self.assertEqual(json.loads(self.install.location.read_text()), self.previous)

    def test_import_lock_firewall_and_clients_prevent_switch(self):
        with vpn.IMPORT_LOCKS[1].open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(RuntimeError, "import"):
                vpn.connect("running", "DE", None)
        for response in ("flickreels-metadata-https-egress", "established"):
            self.command.return_value = response
            with self.assertRaisesRegex(RuntimeError, "firewall|active clients"):
                vpn.connect("running", "DE", None)
        self.assertFalse(any("up" in call.args for call in self.command.call_args_list))

    def stage_refresh(self, contents):
        def update(*args, **kwargs):
            if "run" in args:
                self.assertIn(f"container:{self.install.container}", args)
                directory = Path(args[args.index("--mount") + 1].split(",")[1].removeprefix("src="))
                (directory / "mullvad.json").write_text(json.dumps(contents))
                (directory / "manifest.json").write_text('{"mullvad": {}}')
            return "image"
        self.command.side_effect = update

    def test_first_refresh_installs_manifest_and_new_locations(self):
        extra = dict(vpn="wireguard", country="Finland", city="Helsinki", hostname="fi-hel-wg-001")
        self.stage_refresh({"timestamp": int(time.time()), "servers": [*ROWS, extra]})
        with patch.object(vpn, "verify_exit"), patch.object(vpn, "listing"):
            vpn.refresh()
        self.assertTrue((self.install.servers / "manifest.json").exists())
        self.assertEqual(vpn.select(vpn.catalogue()[0], "FI"), {"country": "Finland"})

    def test_bad_refresh_preserves_cache(self):
        before = self.install.catalogue.read_bytes()
        for contents in ({"servers": ROWS, "timestamp": 100}, {"servers": [None]}, {"servers": []}):
            self.stage_refresh(contents)
            with patch.object(vpn, "verify_exit"), self.assertRaises(RuntimeError):
                vpn.refresh()
            self.assertEqual(self.install.catalogue.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
