"""famidrive-api: pairing, tokens, the TV's status, generations and the web
client, against made-up folders and a stand-in toast daemon, no network.

    python3 api_test.py path/to/famidrive_api.py
"""

import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path

SCRIPT = Path(sys.argv.pop(1)).resolve()
spec = importlib.util.spec_from_file_location("famidrive_api", SCRIPT)
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)

from fastapi.testclient import TestClient  # noqa: E402


class FakeDaemon:
    """A toast daemon's shared socket: keeps the toasts it's sent, and
    answers {"status": true} with `status` (or nothing, when it's None)."""

    def __init__(self, path: Path, status: dict | None) -> None:
        self.toasts: list[dict] = []
        self.status = status
        self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.srv.bind(str(path))
        self.srv.listen()
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self) -> None:
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            with conn:
                buf = b""
                conn.settimeout(1)
                try:
                    while chunk := conn.recv(65536):
                        buf += chunk
                except OSError:
                    pass
                for line in buf.splitlines():
                    msg = json.loads(line)
                    if msg.get("status") is True:
                        if self.status is not None:
                            conn.sendall(json.dumps(self.status).encode() + b"\n")
                    else:
                        self.toasts.append(msg)

    def close(self) -> None:
        self.srv.close()


class Api(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        # AF_UNIX paths are short: keep the sockets' folder near the root.
        self.sock_tmp = tempfile.TemporaryDirectory(dir="/tmp")
        d = Path(self.tmp.name)
        self.toasts = Path(self.sock_tmp.name)
        self.sys = d / "sys"
        (self.sys / "input").mkdir(parents=True)
        (self.sys / "power_supply").mkdir(parents=True)
        self.profiles = d / "profiles"
        self.profiles.mkdir()
        self.web = d / "web"
        (self.web / "assets").mkdir(parents=True)
        (self.web / "_shell.html").write_text("<html>shell</html>")
        (self.web / "assets" / "app-123.js").write_text("console.log(1)")
        self.state = d / "state"
        self.daemons: list[FakeDaemon] = []
        self.client = TestClient(a.create_app({
            "state": str(self.state), "toasts": str(self.toasts), "players": {"alice": "Alice"},
            "profiles": str(self.profiles), "web": str(self.web),
        }, sys_class=self.sys))

    def tearDown(self) -> None:
        for daemon in self.daemons:
            daemon.close()
        self.tmp.cleanup()
        self.sock_tmp.cleanup()

    def daemon(self, name: str, status: dict | None) -> FakeDaemon:
        d = FakeDaemon(self.toasts / f"{name}.sock", status)
        self.daemons.append(d)
        return d

    def pair(self, name: str = "Sam's phone") -> str:
        tv = self.daemons[0] if self.daemons else self.daemon("greeter", {"player": "greeter"})
        started = self.client.post("/api/v1/pairing").json()
        code = next(t for t in reversed(tv.toasts) if t["title"].startswith("Pairing code"))["title"].split(": ")[1]
        r = self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": code, "name": name})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["token"]

    def auth(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def test_console_needs_no_token(self) -> None:
        r = self.client.get("/api/v1/console")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["api"], "1")

    def test_everything_else_needs_one(self) -> None:
        for path in ("/api/v1/status", "/api/v1/generations", "/api/v1/disks", "/api/v1/devices", "/api/v1/events"):
            self.assertEqual(self.client.get(path).status_code, 401, path)
            self.assertEqual(self.client.get(path, headers=self.auth("made-up")).status_code, 401, path)

    def test_pairing(self) -> None:
        tv = self.daemon("alice", {"player": "alice"})
        started = self.client.post("/api/v1/pairing").json()
        self.assertEqual(started["expiresIn"], a.CODE_SECONDS)
        toast = tv.toasts[-1]
        code = toast["title"].split(": ")[1]
        self.assertRegex(code, r"^\d{3} \d{3}$")   # read off the TV in two halves
        # A wrong code counts against it; the right one, spaces and all, pairs.
        r = self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": "000000" if code != "000 000" else "111111", "name": "Sam's phone"})
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": code, "name": " Sam's phone "})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual((body["device"]["name"], body["device"]["role"], body["device"]["you"]), ("Sam's phone", "player", True))
        self.assertEqual(tv.toasts[-1]["title"], "Paired")
        # Spent: a second go with the same code doesn't pair another device.
        r = self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": code, "name": "Again"})
        self.assertEqual(r.status_code, 410)
        # Only the token's hash is kept, and only the console's account can read it.
        stored = (self.state / "devices.json").read_text()
        self.assertNotIn(body["token"], stored)
        self.assertEqual(os.stat(self.state / "devices.json").st_mode & 0o777, 0o600)
        self.assertEqual(self.client.get("/api/v1/devices", headers=self.auth(body["token"])).status_code, 200)

    def test_too_many_tries_spend_the_code(self) -> None:
        self.daemon("greeter", {"player": "greeter"})
        started = self.client.post("/api/v1/pairing").json()
        code = self.daemons[0].toasts[-1]["title"].split(": ")[1].replace(" ", "")
        wrong = "%06d" % ((int(code) + 1) % 10 ** 6)
        for _ in range(a.CODE_TRIES):
            self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": wrong, "name": "x"})
        r = self.client.post(f"/api/v1/pairing/{started['id']}", json={"code": code, "name": "x"})
        self.assertEqual(r.status_code, 410)

    def test_asking_again_replaces_the_code(self) -> None:
        self.daemon("greeter", {"player": "greeter"})
        first = self.client.post("/api/v1/pairing").json()
        code = self.daemons[0].toasts[-1]["title"].split(": ")[1]
        self.client.post("/api/v1/pairing")
        r = self.client.post(f"/api/v1/pairing/{first['id']}", json={"code": code, "name": "x"})
        self.assertEqual(r.status_code, 410)

    def test_no_tv_no_code(self) -> None:
        self.assertEqual(self.client.post("/api/v1/pairing").status_code, 503)

    def test_status(self) -> None:
        token = self.pair()   # through the greeter: "Who's playing?"
        self.assertEqual(self.client.get("/api/v1/status", headers=self.auth(token)).json()["screen"], "picker")
        self.daemon("alice", {"player": "alice", "inGame": True, "recording": False,
                              "game": {"system": "snes", "rom": "/roms/snes/Some Game (USA).sfc"},
                              "voice": {"running": True, "shown": False}})
        # A stale socket that doesn't answer is passed over.
        self.daemon("bob", None)
        s = self.client.get("/api/v1/status", headers=self.auth(token)).json()
        self.assertEqual(s["screen"], "session")
        self.assertEqual(s["player"], {"user": "alice", "name": "Alice"})
        self.assertEqual(s["game"], {"system": "snes", "name": "Some Game (USA)"})
        self.assertEqual(s["voice"], {"running": True, "shown": False})

    def test_status_with_nothing_on(self) -> None:
        self.daemon("greeter", {"player": "greeter"})
        token = self.pair()
        self.daemons[0].status = None
        self.assertEqual(self.client.get("/api/v1/status", headers=self.auth(token)).json()["screen"], "off")

    def test_controllers(self) -> None:
        dev = self.sys / "devices" / "pad" / "input" / "input7"
        dev.mkdir(parents=True)
        (dev / "name").write_text("Xbox Wireless Controller\n")
        (self.sys / "input" / "js0").mkdir()
        os.symlink(dev, self.sys / "input" / "js0" / "device")
        ps = self.sys / "power_supply" / "battery-pad"
        ps.mkdir()
        (ps / "scope").write_text("Device\n")
        (ps / "capacity").write_text("42\n")
        os.symlink(self.sys / "devices" / "pad", ps / "device")
        self.assertEqual([c.model_dump() for c in a.connected_pads(self.sys)],
                         [{"name": "Xbox Wireless Controller", "battery": 42}])

    def test_generations(self) -> None:
        for n in (41, 42):
            g = Path(self.tmp.name) / f"gen{n}"
            g.mkdir()
            (g / "nixos-version").write_text(f"26.11.{n}\n")
            os.symlink(g, self.profiles / f"system-{n}-link")
        os.symlink("system-42-link", self.profiles / "system")
        gens = a.generations(self.profiles, booted=self.profiles / "system-41-link")
        self.assertEqual([(g.number, g.nixos, g.current, g.booted) for g in gens],
                         [(42, "26.11.42", True, False), (41, "26.11.41", False, True)])

    def test_disks(self) -> None:
        # Folders on one filesystem are one disk, named for all of them.
        lib = Path(self.tmp.name) / "library"
        lib.mkdir()
        listed = a.disks({"System": "/", "Library": str(lib), "Gone": "/nonexistent/folder"})
        names = [d.name for d in listed]
        self.assertIn("System", names[0])
        self.assertNotIn("Gone", ", ".join(names))
        for d in listed:
            self.assertGreater(d.total, 0)
            self.assertLessEqual(d.used + d.free, d.total)
        token = self.pair()
        self.assertEqual(self.client.get("/api/v1/disks").status_code, 401)
        self.assertTrue(self.client.get("/api/v1/disks", headers=self.auth(token)).json())

    def test_devices_and_unpairing(self) -> None:
        mine = self.pair("Sam's phone")
        other = self.pair("The laptop")
        listed = self.client.get("/api/v1/devices", headers=self.auth(mine)).json()
        self.assertEqual([(d["name"], d["you"]) for d in listed], [("Sam's phone", True), ("The laptop", False)])
        laptop = listed[1]["id"]
        self.assertEqual(self.client.delete(f"/api/v1/devices/{laptop}", headers=self.auth(mine)).status_code, 204)
        self.assertEqual(self.client.get("/api/v1/devices", headers=self.auth(other)).status_code, 401)
        self.assertEqual(self.client.delete(f"/api/v1/devices/{laptop}", headers=self.auth(mine)).status_code, 404)

    def test_web_client(self) -> None:
        # Its own files, and the shell for any route it has; never outside its folder.
        r = self.client.get("/assets/app-123.js")
        self.assertEqual((r.status_code, r.text), (200, "console.log(1)"))
        self.assertIn("immutable", r.headers["cache-control"])
        for path in ("/", "/devices", "/pair"):
            self.assertEqual(self.client.get(path).text, "<html>shell</html>", path)
        self.assertNotIn("secret", self.client.get("/../state/devices.json").text)
        # A route under the API that doesn't exist is the API's 404, not the shell.
        self.assertEqual(self.client.get("/api/v1/nothing").status_code, 404)

    def test_openapi(self) -> None:
        paths = self.client.get("/api/v1/openapi.json").json()["paths"]
        self.assertIn("/api/v1/status", paths)
        self.assertIn("/api/v1/pairing/{pairing_id}", paths)
        self.assertNotIn("/{path}", paths)


if __name__ == "__main__":
    unittest.main()
