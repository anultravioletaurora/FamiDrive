"""gamescope-fg: what it reads from Steam's logs about the client itself.

    python3 gamescope_fg_test.py path/to/steam-client.sh

The log lines are the second console's from 2026-12-29, cut down, with a
made-up home folder.
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(sys.argv.pop(1)).resolve()

STEAM = "'/home/alice/.local/share/Steam/steamrt64/steam'"
OWN_START = f"""[2026-12-29 17:40:27] ExecCommandLine: "{STEAM} '-steam-lifetime-fd=3' '-srt-logger-opened' '-silent'"\n"""
ASKED_START = f"""[2026-12-29 17:40:27] ExecCommandLine: "{STEAM} '-srt-logger-opened' '-applaunch' '3431040'"\n"""
HANDED = """[2026-12-29 17:42:03] ExecCommandLine: "'~/.steam/root/ubuntu12_32/steam' '-applaunch' '3431040'"\n"""
OTHER = """[2026-12-29 17:42:03] ExecCommandLine: "'~/.steam/root/ubuntu12_32/steam' '-applaunch' '343'"\n"""
CLOSE = """[2026-12-29 17:27:21] ExecCommandLine: "'~/.steam/root/ubuntu12_32/steam' 'steam://close/bigpicture'"\n"""

START = "\n\n[2026-12-29 17:38:31] Startup - updater built Oct 21 2026 21:09:45\n"
VERIFIED = "[2026-12-29 17:38:31] Verifying installation...\n[2026-12-29 17:38:31] Verification complete\n"
DOWNLOAD = "[2026-12-29 17:39:42] Downloading update (433,713 of 434,040 KB)...\n"
INSTALL = "[2026-12-29 17:39:42] Found pending update\n[2026-12-29 17:39:56] Installing update...\n"
RESTART = "[2026-12-29 17:40:22] Update complete, launching Steam...\n[2026-12-29 17:40:22] Shutdown\n"
BACKGROUND = "[2026-12-29 17:21:32] Background update loop checking for update. . .\n"


class Logs(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.log = Path(tmp.name) / "log.txt"

    def run_sh(self, call: str, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["bash", "-euo", "pipefail", "-c", f'. "$1"; shift; {call} "$@"', "test",
                               str(SCRIPT), str(self.log), *args], capture_output=True, text=True)


class Updating(Logs):
    def updating(self, text: str) -> bool:
        self.log.write_text(text)
        return self.run_sh("client_updating").returncode == 0

    def test_downloading_then_installing(self) -> None:
        self.assertTrue(self.updating(START + DOWNLOAD))
        self.assertTrue(self.updating(START + DOWNLOAD + INSTALL))
        self.assertTrue(self.updating(START + DOWNLOAD + INSTALL + RESTART))

    def test_download_after_verifying(self) -> None:
        # The move to the 64-bit client: verified, then a whole new download.
        self.assertTrue(self.updating(START + VERIFIED + DOWNLOAD))

    def test_done_once_the_new_client_starts(self) -> None:
        self.assertFalse(self.updating(START + DOWNLOAD + INSTALL + RESTART + START + VERIFIED))

    def test_plain_start(self) -> None:
        self.assertFalse(self.updating(START + VERIFIED))

    def test_background_download_still_takes_launches(self) -> None:
        self.assertFalse(self.updating(START + VERIFIED + BACKGROUND + DOWNLOAD))

    def test_no_log(self) -> None:
        self.assertNotEqual(self.run_sh("client_updating").returncode, 0)


class Restarted(Logs):
    def restarted(self, text: str, seen: int = 0) -> str:
        self.log.write_text(text)
        done = self.run_sh("client_restarted", str(seen), "3431040")
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_started_without_the_game(self) -> None:
        self.assertEqual(self.restarted(CLOSE + OWN_START), "2")

    def test_only_after_the_launch(self) -> None:
        self.assertEqual(self.restarted(OWN_START + CLOSE, seen=1), "")

    def test_started_with_the_game(self) -> None:
        self.assertEqual(self.restarted(ASKED_START), "")

    def test_handed_the_game_after_starting(self) -> None:
        self.assertEqual(self.restarted(OWN_START + HANDED), "")

    def test_another_games_request_doesnt_count(self) -> None:
        self.assertEqual(self.restarted(OWN_START + OTHER), "1")

    def test_no_log(self) -> None:
        done = self.run_sh("client_restarted", "0", "3431040")
        self.assertEqual((done.returncode, done.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
