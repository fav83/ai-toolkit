import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vpn


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addCleanup(vpn.deployment.cache_clear)
        self.enterContext(patch.object(vpn, "__file__", str(self.root / "vpn.py")))
        self.enterContext(patch.object(Path, "home", return_value=self.root))
        self.hostname = self.enterContext(patch.object(vpn.socket, "gethostname"))
        self.command = self.enterContext(patch.object(vpn, "command"))

    def configure(self, profile, host):
        vpn.deployment.cache_clear()
        self.hostname.return_value = host
        (self.root / "deployment.json").write_text(json.dumps({"profile": profile, "hostname": host}))

    def test_existing_state_and_compose_projects(self):
        for profile, host, project, folder in [
            ("cloud-box", "dev-cloud-box", "catalogue-vpn", "cb-vpn"),
            ("openclaw", "example-vm", "scout-vpn", "scout-vpn"),
        ]:
            with self.subTest(profile=profile):
                self.configure(profile, host)
                state = self.root / ".local/state" / folder
                self.assertEqual(vpn.deployment().location, state / "location.json")
                self.assertEqual(vpn.deployment().catalogue, state / "servers/mullvad.json")
                self.command.return_value = f"{project}-gluetun-1 running"
                self.assertEqual(vpn.state(), "running")
                args, kwargs = self.command.call_args
                self.assertEqual(args[args.index("-p") + 1], project)
                self.assertEqual(kwargs["env"]["MULLVAD_SERVER_DIR"], str(state / "servers"))
                self.assertEqual(kwargs["cwd"], self.root)

    def test_invalid_deployment_never_calls_docker(self):
        with self.assertRaisesRegex(RuntimeError, "Missing deployment"):
            vpn.state()
        for profile, host in [("cloud-box", "other"), ("openclaw", "dev-cloud-box"), ("other", "other")]:
            self.configure(profile, host)
            with self.assertRaisesRegex(RuntimeError, "Invalid Mullvad"):
                vpn.state()
        self.configure("openclaw", "example-vm")
        self.hostname.return_value = "different-vm"
        with self.assertRaisesRegex(RuntimeError, "another host"):
            vpn.state()
        self.command.assert_not_called()

    def test_refuses_other_project_container(self):
        self.configure("openclaw", "example-vm")
        self.command.return_value = "catalogue-vpn-gluetun-1 running"
        with self.assertRaisesRegex(RuntimeError, "Unexpected container"):
            vpn.state()


if __name__ == "__main__":
    unittest.main()
