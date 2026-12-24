"""romm-agent: the parts that don't need a RomM server.

    python3 romm_agent_test.py path/to/romm_agent.py

Each test loads the agent fresh, as a player with their own home and
config, the way famidrive-launch and the session run it.
"""

import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

AGENT = Path(sys.argv.pop(1)).read_text()
EDEN_ROOT = "~/.local/share/eden/nand/user/save/0000000000000000"
PROFILES = ".local/share/eden/nand/system/save/8000000000000010/su/avators/profiles.dat"


def eden_profiles_dat(*uids):
    """A profiles.dat as Eden writes it: a 0x10 header, 8 users of 0xC8."""
    users = b""
    for uid in uids:
        users += uid + uid + bytes(8) + b"Eden".ljust(0x20, b"\0") + bytes(0x80)
    return bytes(0x10) + users + bytes(0xC8 * (8 - len(uids)))


class Box:
    """A player's home and a shared library, in a temp folder."""

    def __init__(self, base, name, **cfg):
        self.home = base / name
        self.home.mkdir(parents=True, exist_ok=True)
        self.data = base / "library"
        self.cfg = {
            "url": "https://romm.example.org", "tokenFile": "/dev/null",
            "owner": name, "displayName": name.title(), "deviceName": "box",
            "dataDir": str(self.data), "playerRoms": str(self.home / ".local/share/famidrive/roms"),
            "gamelistDir": str(self.home / "ES-DE/gamelists"),
            "systems": {
                "switch": {"rommPlatform": "switch", "saveSync": True, "emulator": "eden",
                           "saveLayout": {"kind": "eden-title-id", "root": EDEN_ROOT}},
                "gc": {"rommPlatform": "ngc", "saveSync": True, "emulator": "dolphin",
                       "extensions": [".iso", ".rvz", ".gcz", ".ciso"],
                       "saveLayout": {"kind": "dolphin-gci-folder", "root": "~/.local/share/dolphin-emu/GC"}},
                "snes": {"rommPlatform": "snes", "saveSync": True, "emulator": "retroarch-snes9x",
                         "saveLayout": {"kind": "retroarch-srm", "root": "~/.config/retroarch/saves"}},
            },
        }
        self.cfg.update(cfg)

    def agent(self):
        cfg = self.home / "romm.json"
        cfg.write_text(json.dumps(self.cfg))
        os.environ["HOME"] = str(self.home)
        os.environ["ROMM_AGENT_CONFIG"] = str(cfg)
        os.environ.pop("XDG_STATE_HOME", None)
        os.environ.pop("CREDENTIALS_DIRECTORY", None)
        g = {"__name__": "romm_agent"}
        exec(compile(AGENT, "romm_agent.py", "exec"), g)
        return g


class FakeRomm:
    """RomM's collection endpoints, for one user (id 1), in memory."""

    class Resp:
        def __init__(self, data):
            self.data = data

        def json(self):
            return self.data

        def raise_for_status(self):
            pass

    def __init__(self, collections, read_only=False):
        self.collections = collections
        self.read_only = read_only   # a token without collections.write
        self.writes = []

    def mine(self):
        return next(c for c in self.collections if c["is_favorite"] and c["user_id"] == 1)

    def get(self, url, **kw):
        if url.endswith("/api/users/me"):
            return self.Resp({"id": 1})
        assert url.endswith("/api/collections"), url
        return self.Resp(self.collections)

    def post(self, url, params, data, **kw):
        assert url.endswith("/api/collections"), url
        self.writes.append(("create", data["name"]))
        col = {"id": 9, "name": data["name"], "user_id": 1, "rom_ids": [],
               "is_favorite": params["is_favorite"] == "true", "is_public": params["is_public"] == "true"}
        self.collections.append(col)
        return self.Resp(col)

    def request(self, method, url, json, **kw):
        if self.read_only:
            import requests
            raise requests.HTTPError("403 Forbidden")
        col = next(c for c in self.collections if url.endswith(f"/api/collections/{c['id']}/roms"))
        assert col["user_id"] == 1
        self.writes.append((method, json["rom_ids"]))
        if method == "POST":
            col["rom_ids"] += [i for i in json["rom_ids"] if i not in col["rom_ids"]]
        else:
            col["rom_ids"] = [i for i in col["rom_ids"] if i not in json["rom_ids"]]
        return self.Resp(col)


class Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    # ------------------------------------------------------------ profile pictures

    def test_avatar_address(self):
        a = Box(self.base, "alice").agent()
        self.assertIsNone(a["avatar_url"]({"id": 7, "avatar_path": ""}))
        self.assertIsNone(a["avatar_url"]({"id": 7}))
        self.assertEqual(a["avatar_url"]({"id": 7, "avatar_path": "users/abc/profile/avatar.png"}),
                         "https://romm.example.org/api/users/7/avatar")

    # ------------------------------------------------------------ Eden profiles

    def test_eden_folder_name(self):
        # Eden names a user's save folder by the ID's high 64 bits, then its low.
        a = Box(self.base, "alice").agent()
        uid = bytes(range(16))
        self.assertEqual(a["eden_folder"](uid), "0F0E0D0C0B0A09080706050403020100")

    def test_eden_profile_read_from_eden(self):
        box = Box(self.base, "alice")
        p = box.home / PROFILES
        p.parent.mkdir(parents=True)
        p.write_bytes(eden_profiles_dat(bytes(range(16)), bytes(range(16, 32))))
        a = box.agent()
        self.assertEqual(a["eden_users"](), ["0F0E0D0C0B0A09080706050403020100",
                                             "1F1E1D1C1B1A19181716151413121110"])
        self.assertEqual(a["eden_profile"](), "0F0E0D0C0B0A09080706050403020100")
        # The user Eden runs games as wins.
        (box.home / ".config/eden").mkdir(parents=True)
        (box.home / ".config/eden/qt-config.ini").write_text("[System]\ncurrent_user\\default=false\ncurrent_user=1\n")
        self.assertEqual(box.agent()["eden_profile"](), "1F1E1D1C1B1A19181716151413121110")

    def test_eden_profile_override(self):
        box = Box(self.base, "alice", edenProfileId="aaaabbbbccccddddeeeeffff00001111")
        self.assertEqual(box.agent()["eden_profile"](), "AAAABBBBCCCCDDDDEEEEFFFF00001111")

    def test_eden_profile_made_for_new_player(self):
        a = Box(self.base, "alice").agent()
        a["cmd_eden_profile"]()
        raw = a["EDEN_PROFILES"].read_bytes()
        self.assertEqual(len(raw), 0x10 + 8 * 0xC8)
        self.assertEqual(raw[0x38:0x3D], b"Alice")
        users = a["eden_users"]()
        self.assertEqual(len(users), 1)
        # Derived from the RomM username: the same on each of their boxes.
        b = Box(self.base / "other-box", "alice").agent()
        b["cmd_eden_profile"]()
        self.assertEqual(b["eden_users"](), users)
        # An Eden that already has profiles is left alone.
        a["EDEN_PROFILES"].write_bytes(eden_profiles_dat(bytes(range(16))))
        a["cmd_eden_profile"]()
        self.assertEqual(a["eden_users"](), ["0F0E0D0C0B0A09080706050403020100"])

    # ------------------------------------------------------------ save archives

    def test_switch_save_moves_between_profiles(self):
        # One player, two boxes, a different Eden profile ID on each.
        one = Box(self.base / "one", "alice", edenProfileId="11111111111111111111111111111111")
        two = Box(self.base / "two", "alice", edenProfileId="22222222222222222222222222222222")
        a = one.agent()
        _, root, lay = a["layout"]("switch")
        (root / lay["profile"] / "01007EF00011E000/0").mkdir(parents=True)
        (root / lay["profile"] / "01007EF00011E000/0/game_data.sav").write_bytes(b"save")
        rels = [f"{lay['profile']}/01007EF00011E000"]
        digest = a["files_hash"](root, rels, lay)
        blob, manifest = a["pack"]("switch", {"title_id": "01007EF00011E000"}, root, rels, digest, lay)
        self.assertEqual(manifest["paths"], ["@profile/01007EF00011E000"])
        with tarfile.open(fileobj=io.BytesIO(blob)) as tar:
            self.assertNotIn("1111", " ".join(tar.getnames()))

        b = two.agent()
        _, root2, lay2 = b["layout"]("switch")
        b["unpack"](blob, root2, lay2)
        self.assertEqual((root2 / "22222222222222222222222222222222/01007EF00011E000/0/game_data.sav").read_bytes(), b"save")
        # The same save hashes the same on both boxes, so it isn't pushed again.
        self.assertEqual(b["files_hash"](root2, ["22222222222222222222222222222222/01007EF00011E000"], lay2), digest)
        # Archives that name a profile ID outright land in this box's too.
        self.assertEqual(b["from_archive"](lay2, "11111111111111111111111111111111/X"),
                         "22222222222222222222222222222222/X")

    def test_switch_device_saves_go_with_the_game(self):
        # Animal Crossing's island is a device save: the console's, under an
        # all-zero user, not the profile's. It travels as it is.
        box = Box(self.base, "alice", edenProfileId="AAAABBBBCCCCDDDDEEEEFFFF00001111")
        a = box.agent()
        _, root, lay = a["layout"]("switch")
        device = root / ("0" * 32) / "01006F8002326000"
        device.mkdir(parents=True)
        (device / "main.dat").write_bytes(b"island")
        mine = root / "AAAABBBBCCCCDDDDEEEEFFFF00001111" / "01006F8002326000"
        mine.mkdir(parents=True)
        (mine / "profile.dat").write_bytes(b"me")
        rels = a["save_paths"]("switch", {"title_id": "01006F8002326000"}, "x.nsp")
        self.assertEqual(sorted(rels), ["0" * 32 + "/01006F8002326000", "AAAABBBBCCCCDDDDEEEEFFFF00001111/01006F8002326000"])
        self.assertEqual(a["to_archive"](lay, rels[0] if rels[0].startswith("0") else rels[1]), "0" * 32 + "/01006F8002326000")
        self.assertEqual(a["from_archive"](lay, "0" * 32 + "/01006F8002326000/main.dat"), "0" * 32 + "/01006F8002326000/main.dat")
        self.assertEqual(a["from_archive"](lay, "@profile/01006F8002326000/profile.dat"),
                         "AAAABBBBCCCCDDDDEEEEFFFF00001111/01006F8002326000/profile.dat")

    def test_other_systems_keep_their_paths(self):
        a = Box(self.base, "alice").agent()
        _, _, lay = a["layout"]("snes")
        self.assertEqual(a["to_archive"](lay, "Game.srm"), "Game.srm")
        self.assertEqual(a["from_archive"](lay, "Game.srm"), "Game.srm")

    # ------------------------------------------------------------ the library and players

    def test_folder_rom_launches_its_game_file(self):
        # A multi-file ROM as RomM sends GameCube games: the game, its .m3u
        # (listing everything), a modded copy in hack/, and macOS litter.
        box = Box(self.base, "alice")
        a = box.agent()
        folder = box.data / "roms/gc/Mario Party 4"
        (folder / "hack").mkdir(parents=True)
        (folder / "Mario Party 4.iso").write_bytes(b"x" * 100)
        (folder / "hack/Mario Party 4 (DX).iso").write_bytes(b"x" * 500)
        (folder / "Mario Party 4.m3u").write_text("._.DS_Store\nhack/Mario Party 4 (DX).iso\nMario Party 4.iso\n")
        (folder / "._.DS_Store").write_bytes(b"x" * 1000)
        link = a["launchable"](folder, "gc")
        self.assertEqual(link, box.data / "roms/gc/Mario Party 4.iso")
        self.assertEqual(os.readlink(link), "Mario Party 4/Mario Party 4.iso")
        self.assertTrue((folder / "noload.txt").exists())
        self.assertEqual(a["launchable"](link, "gc"), link)       # a plain file is itself
        self.assertEqual(a["launchable"](folder, "gc"), link)     # again: same link

    def test_gamecube_ids_from_romm(self):
        a = Box(self.base, "alice").agent()
        self.assertEqual(a["romm_title_id"]("gc", "474D5045"), "GMPE")
        self.assertEqual(a["romm_title_id"]("gc", "GMPE01"), "GMPE01")
        self.assertEqual(a["romm_title_id"]("switch", "0100000000010000"), "0100000000010000")
        # A short one is completed from the disc; a full one from RomM is kept.
        a["derive_id"] = lambda system, path: "GMPE01"
        a["title_id"].__globals__["derive_id"] = a["derive_id"]
        self.assertEqual(a["title_id"]("gc", {"title_id": "474D5045"}, {}, "x.iso"), "GMPE01")
        self.assertEqual(a["title_id"]("gc", {"title_id": "GALE01"}, {}, "x.iso"), "GALE01")

    def test_single_file_in_its_own_folder(self):
        # RomM keeps "Mario Party 7/Mario Party 7.iso" as a single-file ROM
        # whose fs_name is the folder's.
        box = Box(self.base, "alice")
        a = box.agent()
        got = []
        a["fetch_rom"].__globals__["download"] = lambda s, path, dest, *rest, **kw: got.append((path, dest))
        rom = {"id": 222, "fs_name": "Mario Party 7", "has_multiple_files": False,
               "files": [{"file_name": "Mario Party 7.iso"}]}
        gc = box.data / "roms/gc"
        gc.mkdir(parents=True)
        (gc / "Mario Party 7").write_bytes(b"pulled before")
        dest = a["fetch_rom"](None, rom, "gc")
        self.assertEqual(dest, gc / "Mario Party 7.iso")
        self.assertEqual(dest.read_bytes(), b"pulled before")      # renamed, not fetched again
        self.assertEqual(got, [("/roms/222/content/Mario Party 7", gc / "Mario Party 7.iso")])
        # From RomM's ROM list, `files` comes empty: the ROM's own page has it.
        (gc / "Shrek Superslam").write_bytes(b"pulled before")
        a["fetch_rom"].__globals__["get"] = lambda s, path, **kw: type("R", (), {
            "json": lambda self: {"files": [{"file_name": "Shrek SuperSlam.iso"}]} if path == "/roms/245" else {}})()
        rom = {"id": 245, "fs_name": "Shrek Superslam", "has_multiple_files": False,
               "has_nested_single_file": True, "files": []}
        self.assertEqual(a["fetch_rom"](None, rom, "gc"), gc / "Shrek SuperSlam.iso")
        self.assertEqual((gc / "Shrek SuperSlam.iso").read_bytes(), b"pulled before")
        # A dot in the name isn't an extension; RomM's fs_extension says.
        (gc / "Super Smash Bros. Melee").write_bytes(b"pulled before")
        rom = {"id": 254, "fs_name": "Super Smash Bros. Melee", "fs_extension": "", "has_multiple_files": False,
               "files": [{"file_name": "Super Smash Bros. Melee.iso"}]}
        self.assertEqual(a["fetch_rom"](None, rom, "gc"), gc / "Super Smash Bros. Melee.iso")
        # A file named with its extension stays as it is.
        rom = {"id": 1, "fs_name": "Game.sfc", "fs_extension": "sfc", "has_multiple_files": False, "files": [{"file_name": "Game.sfc"}]}
        self.assertEqual(a["fetch_rom"](None, rom, "gc"), gc / "Game.sfc")

    def test_a_folder_with_extras_downloads_only_the_game(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        got = []
        g = a["fetch_rom"].__globals__
        g["download"] = lambda s, path, dest, sha1=None, size=None, params=None: got.append((path, dest.name, sha1, size, params))
        files = [{"id": 187, "file_name": "AC HD Texture Pack.zip", "sha1_hash": "aaa", "file_size_bytes": 90},
                 {"id": 188, "file_name": "Animal Crossing (USA) (Deluxe).iso", "sha1_hash": "bbb", "file_size_bytes": 34},
                 {"id": 189, "file_name": "Animal Crossing.ciso", "sha1_hash": "ccc", "file_size_bytes": 31}]
        rom = {"id": 186, "fs_name": "Animal Crossing", "fs_extension": "", "has_nested_single_file": True,
               "has_multiple_files": False, "sha1_hash": "ccc", "fs_size_bytes": 156, "files": files}
        dest = a["fetch_rom"](None, rom, "gc")
        self.assertEqual(dest.name, "Animal Crossing.ciso")
        self.assertEqual(got, [("/roms/186/content/Animal Crossing.ciso", "Animal Crossing.ciso", "ccc", 31,
                                {"file_ids": 189})])

    def test_a_folder_with_no_game_is_skipped(self):
        # A mod's files on their own, with no disc image: nothing to fetch.
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        got = []
        a["fetch_rom"].__globals__["download"] = lambda s, path, dest, *rest, **kw: got.append(dest)
        files = [{"id": 1, "file_name": "item.arc", "sha1_hash": "aaa", "file_size_bytes": 90},
                 {"id": 2, "file_name": "deluxe.xml", "sha1_hash": "bbb", "file_size_bytes": 3}]
        rom = {"id": 2892, "fs_name": "City Folk Deluxe", "fs_extension": "", "has_multiple_files": False,
               "has_nested_single_file": False, "sha1_hash": "", "fs_size_bytes": 93, "files": files}
        with self.assertRaisesRegex(RuntimeError, "no game file"):
            a["fetch_rom"](None, rom, "gc")
        self.assertEqual(got, [])

    def test_names_from_romm_stay_in_the_library(self):
        # RomM's names become paths: one that climbs out is skipped.
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        got = []
        a["fetch_rom"].__globals__["download"] = lambda s, path, dest, *rest, **kw: got.append(dest)
        for name in ("../../.bashrc", "a/b.sfc", "..", ""):
            rom = {"id": 1, "fs_name": name, "fs_extension": "sfc", "has_multiple_files": False}
            with self.assertRaisesRegex(RuntimeError, "isn't a file name"):
                a["fetch_rom"](None, rom, "snes")
        files = [{"id": 1, "file_name": "../Game.iso", "sha1_hash": "aaa", "file_size_bytes": 9}]
        rom = {"id": 2, "fs_name": "Game", "fs_extension": "", "has_multiple_files": False, "files": files}
        with self.assertRaisesRegex(RuntimeError, "isn't a file name"):
            a["fetch_rom"](None, rom, "gc")
        self.assertEqual(got, [])

    def test_hex_id_kept_from_an_earlier_pull_is_fixed(self):
        a = Box(self.base, "alice").agent()
        a["title_id"].__globals__["derive_id"] = lambda system, path: "GP7E01"
        self.assertEqual(a["title_id"]("gc", {"title_id": "47503745"}, {"title_id": "47503745"}, "x.iso"), "GP7E01")
        self.assertEqual(a["title_id"]("gc", {"title_id": "47503745"}, {"title_id": "GP7E01"}, "x.iso"), "GP7E01")

    def test_times_compared_as_times(self):
        a = Box(self.base, "alice").agent()
        self.assertTrue(a["same_time"]("2026-10-06T08:55:20.372044+00:00", "2026-10-06T03:55:20.372044-05:00"))
        self.assertFalse(a["same_time"]("2026-10-06T08:55:20+00:00", "2026-10-06T08:56:20+00:00"))
        self.assertFalse(a["same_time"](None, "2026-10-06T08:55:20+00:00"))

    def test_unpushed_local_save(self):
        box = Box(self.base, "alice")
        a = box.agent()
        card = box.home / ".local/share/dolphin-emu/GC/USA/Card A"
        card.mkdir(parents=True)
        (card / "01-GMPE-MARIPA4BOX0.gci").write_bytes(b"v1")
        _, root, lay = a["layout"]("gc")
        entry = {"title_id": "GMPE01"}
        digest = a["files_hash"](root, ["USA/Card A/01-GMPE-MARIPA4BOX0.gci"], lay)
        self.assertTrue(a["unpushed"]("gc", entry, root, lay, "x.iso"))     # never pushed
        entry["pushed"] = digest
        self.assertFalse(a["unpushed"]("gc", entry, root, lay, "x.iso"))    # RomM has it
        (card / "01-GMPE-MARIPA4BOX0.gci").write_bytes(b"v2")
        self.assertTrue(a["unpushed"]("gc", entry, root, lay, "x.iso"))     # played since

    def test_conflict_copy_uploaded_once(self):
        # RomM has a newer save from another box; this box's changed too.
        box = Box(self.base, "alice")
        a = box.agent()
        key = str(box.data / "roms/gc/Mario Party 4.iso")
        a["save_index"]({key: {"id": 216, "system": "gc", "title_id": "GMPE01"}})
        a["store_saves"]({key: {"pushed": "old", "server_updated_at": "2026-10-06T08:00:00+00:00"}})
        card = box.home / ".local/share/dolphin-emu/GC/USA/Card A"
        card.mkdir(parents=True)
        (card / "01-GMPE-MARIPA4BOX0.gci").write_bytes(b"mine")
        posts = []

        class Resp:
            def __init__(self, data):
                self.data = data

            def json(self):
                return self.data

            def raise_for_status(self):
                pass

        class Session:
            def post(self, url, params, **kw):
                posts.append(params["slot"])
                assert params["autocleanup"] == "true" and params["autocleanup_limit"] == 3, params
                return Resp({"updated_at": "2026-10-06T09:30:00+00:00"})
        g = a["cmd_save_push"].__globals__
        g["session"] = lambda: Session()
        g["device_id"] = lambda s: "dev"
        g["server_save"] = lambda s, dev, rom_id: {"updated_at": "2026-10-06T09:00:00+00:00"}
        a["cmd_save_push"]("gc", key, learn=False)
        a["cmd_save_push"]("gc", key, learn=False)      # the next reconcile
        self.assertEqual(posts, ["famidrive-conflict-box"])
        (card / "01-GMPE-MARIPA4BOX0.gci").write_bytes(b"mine, played more")
        a["cmd_save_push"]("gc", key, learn=False)      # changed again: a new copy
        self.assertEqual(posts, ["famidrive-conflict-box", "famidrive-conflict-box"])

    def test_no_sync_for_a_file_romm_never_sent(self):
        box = Box(self.base, "alice")
        a = box.agent()
        a["save_index"]({})
        g = a["cmd_save_push"].__globals__
        g["session"] = lambda: self.fail("no RomM call for a file RomM never sent")
        other = str(box.data / "roms/gc/Not from RomM.iso")
        a["cmd_save_pull"]("gc", other)
        a["cmd_save_push"]("gc", other)
        # A NAND title from RomM: its entry's saves are the Miis' (an app's).
        nand = str(box.data / "roms/gc/Mii Channel.nand")
        a["save_index"]({nand: {"id": 3100, "system": "gc", "title_id": None}})
        a["cmd_save_pull"]("gc", nand)
        a["cmd_save_push"]("gc", nand)

    def test_an_apps_toast_uses_its_title(self):
        box = Box(self.base, "alice", apps={"wii-miis": {"title": "Mii Channel", "rom": "Mii Channel"}})
        a = box.agent()
        self.assertEqual(a["game_name"]("app:wii-miis", {"id": 3074}), "Mii Channel")
        self.assertEqual(a["game_name"]("app:other", {}), "other")   # no title: its name, not "app:other"

    def test_save_state_follows_a_rename(self):
        box = Box(self.base, "alice")
        a = box.agent()
        gc = box.data / "roms/gc"
        new7, newm = str(gc / "Mario Party 7.iso"), str(gc / "Super Smash Bros. Melee.iso")
        a["save_index"]({new7: {"id": 222, "system": "gc", "title_id": "GP7E01"},
                         newm: {"id": 254, "system": "gc", "title_id": "GALE01"}})
        # State from before the rename: one from before ids were kept, one with.
        a["store_saves"]({str(gc / "Mario Party 7"): {"pushed": "a", "server_updated_at": "t7"},
                          str(gc / "Melee, old name"): {"id": 254, "pushed": "b", "server_updated_at": "tm"}})
        self.assertEqual(a["entry_for"](new7)["server_updated_at"], "t7")
        self.assertEqual(a["entry_for"](newm)["server_updated_at"], "tm")
        saves = a["load_saves"]()
        self.assertEqual(a["my_state"](saves, new7, 222)["pushed"], "a")
        self.assertNotIn(str(gc / "Mario Party 7"), saves)       # moved, not copied
        # The new name already has state of its own (a conflict copy pushed
        # before the fix): the sync from before the rename is merged in.
        news = str(gc / "Shrek Superslam.iso")
        a["save_index"]({news: {"id": 245, "system": "gc", "title_id": "G2RE52"}})
        a["store_saves"]({str(gc / "Shrek Superslam"): {"pushed": "old", "server_updated_at": "t1"},
                          news: {"conflict_pushed": "c"}})
        e = a["entry_for"](news)
        self.assertEqual((e["server_updated_at"], e["pushed"], e["conflict_pushed"]), ("t1", "old", "c"))

    def test_app_saves_round_trip(self):
        # Clone Hero: fixed files under the home, under a RomM entry found
        # by name, and pushed by reconcile like any ROM's.
        paths = [".config/unity3d/srylain Inc_/Clone Hero/scoredata.bin", ".clonehero/profiles.ini"]
        box = Box(self.base, "alice", apps={"clonehero": {
            "rom": "Clone Hero", "emulator": "clonehero",
            "saveLayout": {"kind": "files", "root": "~", "paths": paths}}})
        a = box.agent()
        for rel in paths:
            (box.home / rel).parent.mkdir(parents=True, exist_ok=True)
            (box.home / rel).write_text(f"mine: {rel}")
        uploads, searches = [], []

        class Resp:
            def __init__(self, data=None, content=b""):
                self.data, self.content = data, content

            def json(self):
                return self.data

            def raise_for_status(self):
                pass

        class Session:
            def post(self, url, params, files, **kw):
                uploads.append((params["rom_id"], params["slot"], files["saveFile"][1]))
                return Resp({"updated_at": "2026-10-06T10:00:00+00:00"})
        g = a["cmd_save_push"].__globals__
        g["session"] = lambda: Session()
        g["device_id"] = lambda s: "dev"
        g["server_save"] = lambda s, dev, rom_id: None
        g["all_roms"] = lambda s, params: searches.append(params) or [
            {"id": 7, "name": "Clone Hero Live"}, {"id": 9, "name": "Clone Hero"}]
        a["cmd_reconcile"]()
        a["cmd_reconcile"]()                     # unchanged: not sent again
        self.assertEqual([(r, s) for r, s, _ in uploads], [(9, "famidrive")])
        self.assertEqual(len(searches), 1)       # the id is kept
        # Another box: the archive unpacks to the same places.
        other = Box(self.base, "alice-elsewhere", apps=box.cfg["apps"])
        b = other.agent()
        g = b["cmd_save_pull"].__globals__
        g["session"] = lambda: Session()
        g["device_id"] = lambda s: "dev"
        g["app_id"] = lambda name: 9
        g["server_save"] = lambda s, dev, rom_id: {"id": 1, "updated_at": "2026-10-06T10:00:00+00:00"}
        g["get"] = lambda s, path, **kw: Resp(content=uploads[0][2])
        b["cmd_save_pull"]("clonehero", "app:clonehero")
        self.assertFalse(b["SNAPSHOT"].exists())   # no scan of the whole home
        for rel in paths:
            self.assertEqual((other.home / rel).read_text(), f"mine: {rel}")

    def test_gamelist_has_romms_metadata_and_keeps_the_players(self):
        box = Box(self.base, "alice")
        a = box.agent()
        melee = {"id": 254, "name": "Super Smash Bros. Melee", "summary": "Fight & win",
                 "metadatum": {"genres": ["Fighting", "Platform"], "developers": ["HAL Laboratory"],
                               "publishers": ["Nintendo"], "player_count": "1-4",
                               "first_release_date": 1006300800000, "average_rating": 94.37}}
        a["write_gamelist"]("gc", [(Path("Super Smash Bros. Melee.iso"), melee)])
        lib = box.data / "gamelists/gc/gamelist.xml"
        game = {c.tag: c.text for c in __import__("xml.etree.ElementTree").etree.ElementTree.parse(lib).getroot().find("game")}
        self.assertEqual(game["path"], "./Super Smash Bros. Melee.iso")
        self.assertEqual(game["desc"], "Fight & win")
        self.assertEqual((game["genre"], game["developer"], game["publisher"], game["players"]),
                         ("Fighting, Platform", "HAL Laboratory", "Nintendo", "1-4"))
        self.assertEqual((game["releasedate"], game["rating"]), ("20011121T000000", "0.94"))
        # The player's copy: an old scraped name, a favorite, play counts,
        # a game only they have, and a folder entry.
        mine = box.home / "ES-DE/gamelists/gc/gamelist.xml"
        mine.parent.mkdir(parents=True)
        mine.write_text("<gameList><game><path>./Super Smash Bros. Melee.iso</path><name>Melee (scraped)</name>"
                        "<favorite>true</favorite><playcount>12</playcount></game>"
                        "<game><path>./Homebrew.dol</path><name>Homebrew</name></game>"
                        "<folder><path>./Hacks</path><name>Hacks</name></folder></gameList>")
        merged = __import__("xml.etree.ElementTree").etree.ElementTree.fromstring(a["merge_gamelist"](lib, mine))
        games = {g.findtext("path"): g for g in merged.findall("game")}
        self.assertEqual(games["./Super Smash Bros. Melee.iso"].findtext("name"), "Super Smash Bros. Melee")
        self.assertEqual(games["./Super Smash Bros. Melee.iso"].findtext("favorite"), "true")
        self.assertEqual(games["./Super Smash Bros. Melee.iso"].findtext("playcount"), "12")
        self.assertEqual(len(games["./Super Smash Bros. Melee.iso"].findall("name")), 1)
        self.assertIn("./Homebrew.dol", games)
        self.assertEqual(merged.find("folder").findtext("name"), "Hacks")

    def test_media_in_esdes_layout_with_romms_cover_link_as_fallback(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        asked = []

        class Resp:
            def __init__(self, code, kind, body=b""):
                self.status_code, self.headers, self.content = code, {"content-type": kind}, body

            def raise_for_status(self):
                if self.status_code >= 400:
                    raise a["requests"].HTTPError(str(self.status_code))

        def fake_get(url, timeout=None, **kw):
            asked.append(url)
            if url.endswith("cover/big.png") or url.endswith("cover/small.png"):
                return Resp(404, "text/html")      # RomM lists it, has no file
            if "steamgriddb" in url:
                return Resp(200, "image/png", b"cover")
            return Resp(200, "image/jpeg", b"shot")

        class Session:
            get = staticmethod(fake_get)
        g = a["fetch_media"].__globals__
        g["requests"] = type("R", (), {"get": staticmethod(fake_get), "RequestException": Exception})
        rom = {"id": 254, "updated_at": "t1",
               "path_cover_large": "/assets/romm/resources/roms/19/254/cover/big.png?ts=x",
               "path_cover_small": "/assets/romm/resources/roms/19/254/cover/small.png?ts=x",
               "url_cover": "https://cdn2.steamgriddb.com/grid/abc.png",
               "merged_screenshots": ["/assets/romm/resources/roms/19/254/screenshots/0.jpg"]}
        a["fetch_media"](Session(), rom, "gc", Path("Super Smash Bros. Melee.iso"))
        media = box.data / "media/gc"
        self.assertEqual((media / "covers/Super Smash Bros. Melee.png").read_bytes(), b"cover")
        self.assertEqual((media / "screenshots/Super Smash Bros. Melee.jpg").read_bytes(), b"shot")
        self.assertNotIn("?ts", "".join(asked))
        asked.clear()
        a["fetch_media"](Session(), rom, "gc", Path("Super Smash Bros. Melee.iso"))
        self.assertEqual(asked, [])                 # unchanged in RomM: not fetched again

    def test_manuals_where_esdes_pdf_viewer_looks(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        g = a["fetch_manual"].__globals__
        files = [
            {"id": 1, "category": "game", "file_name": "Mario Party 4.iso"},
            {"id": 2, "category": "manual", "file_name": ".nfs.200553e1.8003"},   # seen on the first box
            {"id": 3, "category": "manual", "file_name": "Mario Party 4.pdf",
             "sha1_hash": "8a57", "file_size_bytes": 3},
        ]
        asked, got = [], []

        class Resp:
            content = b"up"

            def json(self):
                return {"files": files}

            def raise_for_status(self):
                pass

        def fake_get(s, path, **kw):
            asked.append(path)
            return Resp()

        def fake_download(s, path, dest, sha1=None, size=None, params=None):
            got.append((path, sha1, params))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"pdf")

        class Session:
            def get(self, url, timeout=None):
                asked.append(url)
                return Resp()
        g["get"], g["download"] = fake_get, fake_download
        manuals = box.data / "media/gc/manuals"
        rom = {"id": 216, "updated_at": "t1", "fs_name": "Mario Party 4", "fs_extension": ""}
        a["fetch_manual"](Session(), rom, "gc", Path("Mario Party 4.iso"))
        self.assertEqual((manuals / "Mario Party 4.pdf").read_bytes(), b"pdf")
        self.assertEqual(got, [("/roms/216/content/Mario Party 4.pdf", "8a57", {"file_ids": 3})])
        # Unchanged in RomM: not asked again.
        asked.clear()
        a["fetch_manual"](Session(), rom, "gc", Path("Mario Party 4.iso"))
        self.assertEqual(asked, [])
        # The manual/ folder's PDF gone, one uploaded on the game's page
        # instead: that one, from RomM's resources.
        files[:] = files[:2]
        rom = dict(rom, updated_at="t2", path_manual="roms/19/216/manual/216.pdf")
        a["fetch_manual"](Session(), rom, "gc", Path("Mario Party 4.iso"))
        self.assertEqual(asked[-1], "https://romm.example.org/assets/romm/resources/roms/19/216/manual/216.pdf")
        self.assertEqual((manuals / "Mario Party 4.pdf").read_bytes(), b"up")
        # No manual left in RomM: the one the pull wrote goes...
        a["fetch_manual"](Session(), dict(rom, updated_at="t3", path_manual=None), "gc", Path("Mario Party 4.iso"))
        self.assertFalse((manuals / "Mario Party 4.pdf").exists())
        # ...but not one ES-DE's scraper put there.
        (manuals / "Mario Party 4.pdf").write_bytes(b"scraped")
        a["fetch_manual"](Session(), dict(rom, updated_at="t4", path_manual=None), "gc", Path("Mario Party 4.iso"))
        self.assertEqual((manuals / "Mario Party 4.pdf").read_bytes(), b"scraped")
        # A single-file game can't have a manual/ folder: no request for its files.
        asked.clear()
        a["fetch_manual"](Session(), {"id": 254, "updated_at": "t1", "fs_name": "Melee.iso",
                                      "fs_extension": "iso"}, "gc", Path("Melee.iso"))
        self.assertEqual(asked, [])

    def test_firmware_file_romm_cant_serve_is_skipped(self):
        box = Box(self.base, "library", tokenFile=None, firmwarePlatforms=["wii"],
                  systems={"wii": {"rommPlatform": "wii"}})
        a = box.agent()
        g = a["cmd_firmware"].__globals__
        listed = [{"id": 15, "file_name": "README.md"},
                  {"id": 16, "file_name": "Wii System Menu 4.3U.zip"}]

        class Resp:
            def __init__(self, data):
                self.data = data

            def json(self):
                return self.data

        def fake_get(s, path, **kw):
            return Resp([{"id": 5, "fs_slug": "wii", "slug": "wii"}] if "platform_id" not in kw.get("params", {}) else listed)

        got = []

        def fake_download(s, path, dest, sha1=None, size=None, params=None):
            if dest.name == "README.md":
                raise g["requests"].HTTPError("404 Client Error: Not Found")
            got.append(dest.name)

        g["get"], g["download"], g["session"] = fake_get, fake_download, lambda: None
        err = io.StringIO()
        old, sys.stderr = sys.stderr, err
        try:
            a["cmd_firmware"]()
        finally:
            sys.stderr = old
        self.assertEqual(got, ["Wii System Menu 4.3U.zip"])
        self.assertIn("firmware README.md skipped", err.getvalue())

    def test_gamecube_saves_found_by_id(self):
        box = Box(self.base, "alice")
        a = box.agent()
        card = box.home / ".local/share/dolphin-emu/GC/USA/Card A"
        card.mkdir(parents=True)
        (card / "01-GMPE-MARIPA4BOX0.gci").write_bytes(b"s")
        (card / "01-GALE-SuperSmashBros0110290334.gci").write_bytes(b"s")
        self.assertEqual(a["save_paths"]("gc", {"title_id": "GMPE01"}, "x.iso"), ["USA/Card A/01-GMPE-MARIPA4BOX0.gci"])
        self.assertEqual(a["save_paths"]("gc", {"title_id": "GMPE"}, "x.iso"), ["USA/Card A/01-GMPE-MARIPA4BOX0.gci"])

    def test_rom_paths_from_a_players_folder(self):
        box = Box(self.base, "alice")
        a = box.agent()
        mine = box.home / ".local/share/famidrive/roms/snes/Game.sfc"
        self.assertEqual(a["library_path"](str(mine)), str(box.data / "roms/snes/Game.sfc"))
        self.assertEqual(a["library_path"](str(box.data / "roms/snes/Game.sfc")), str(box.data / "roms/snes/Game.sfc"))

    def test_save_state_is_per_player(self):
        alice, bob = Box(self.base, "alice"), Box(self.base, "bob")
        key = str(alice.data / "roms/snes/Game.sfc")
        a = alice.agent()
        a["save_index"]({key: {"id": 7, "system": "snes", "title_id": None}})
        a["store_saves"]({key: {"pushed": "abc", "learned": ["Game.srm"]}})
        self.assertEqual(a["entry_for"](key)["pushed"], "abc")
        self.assertTrue(str(a["SAVES"]).startswith(str(alice.home)))
        b = bob.agent()
        self.assertIsNone(b["entry_for"](key).get("pushed"))
        self.assertEqual(b["entry_for"](key)["id"], 7)

    def test_gamelists_merged_once_per_library_change(self):
        box = Box(self.base, "alice")
        a = box.agent()
        src = box.data / "gamelists/snes/gamelist.xml"
        src.parent.mkdir(parents=True)
        game = "<gameList><game><path>./a.sfc</path><name>{}</name></game></gameList>"
        src.write_text(game.format("v1"))
        a["cmd_gamelists"]()
        dest = box.home / "ES-DE/gamelists/snes/gamelist.xml"
        self.assertIn("<name>v1</name>", dest.read_text())
        # ES-DE's own edits (favorites, play counts) survive...
        dest.write_text("<gameList><game><path>./a.sfc</path><name>v1</name>"
                        "<favorite>true</favorite></game></gameList>")
        a["cmd_gamelists"]()
        self.assertIn("<favorite>true</favorite>", dest.read_text())
        # ...and the library's next one is merged in, keeping them.
        src.write_text(game.format("v2"))
        os.utime(src, (src.stat().st_atime, src.stat().st_mtime + 10))
        a["cmd_gamelists"]()
        self.assertIn("<name>v2</name>", dest.read_text())
        self.assertIn("<favorite>true</favorite>", dest.read_text())

    # ------------------------------------------------------------ favorites

    def favorites_box(self, favorites, collections, read_only=False):
        """A player with four GameCube games (ids 1-4), their ES-DE game
        list with `favorites` marked, and a RomM holding `collections`."""
        box = Box(self.base, "alice")
        a = box.agent()
        names = {1: "Melee.iso", 2: "Mario Party 4.iso", 3: "Pikmin.rvz", 4: "Wind Waker.iso"}
        a["save_index"]({str(box.data / "roms/gc" / n): {"id": i, "system": "gc"} for i, n in names.items()})
        mine = box.home / "ES-DE/gamelists/gc/gamelist.xml"
        mine.parent.mkdir(parents=True)
        mine.write_text("<gameList>" + "".join(
            f"<game><path>./{n}</path><name>{n}</name><playcount>{i}</playcount>"
            + ("<favorite>true</favorite>" if i in favorites else "") + "</game>"
            for i, n in names.items()) + "</gameList>")
        romm = FakeRomm(collections, read_only)
        a["cmd_favorites"].__globals__["session"] = lambda: romm
        return a, romm, mine, names

    def local_favorites(self, mine, names):
        import xml.etree.ElementTree as ET
        root = ET.parse(mine).getroot()
        by_name = {v: k for k, v in names.items()}
        return {by_name[g.findtext("path")[2:]] for g in root.findall("game") if g.findtext("favorite") == "true"}

    def test_first_favorites_sync_keeps_both_sides_and_makes_the_collection(self):
        # Another player's public favorites are listed too, and aren't hers.
        theirs = {"id": 8, "name": "Favorites", "is_favorite": True, "user_id": 2, "rom_ids": [3]}
        a, romm, mine, names = self.favorites_box({1}, [theirs])
        a["cmd_favorites"]()
        made = romm.mine()
        self.assertEqual((made["name"], made["is_favorite"], made["is_public"]), ("Favorites", True, False))
        self.assertEqual(made["rom_ids"], [1])
        self.assertEqual(theirs["rom_ids"], [3])
        self.assertEqual(self.local_favorites(mine, names), {1})
        # RomM's web page stars one: it comes to the TV, play counts kept.
        made["rom_ids"].append(4)
        a["cmd_favorites"]()
        self.assertEqual(self.local_favorites(mine, names), {1, 4})
        self.assertIn("<playcount>4</playcount>", mine.read_text())

    def test_favorites_changed_on_both_sides_both_stick(self):
        col = {"id": 5, "name": "Favorites", "is_favorite": True, "user_id": 1, "rom_ids": [1, 2, 999]}
        a, romm, mine, names = self.favorites_box({1, 2}, [col])
        a["cmd_favorites"]()   # agreed: 1 and 2
        # On the TV: 1 unstarred, 3 starred. On RomM: 2 unstarred, 4 starred.
        mine.write_text(mine.read_text().replace("<favorite>true</favorite></game><game><path>./Mario",
                                                 "</game><game><path>./Mario")
                        .replace("<playcount>3</playcount>", "<playcount>3</playcount><favorite>true</favorite>"))
        col["rom_ids"] = [1, 4, 999]
        a["cmd_favorites"]()
        self.assertEqual(sorted(col["rom_ids"]), [3, 4, 999])   # 999: a game this box doesn't have
        self.assertEqual(self.local_favorites(mine, names), {3, 4})

    def test_favorites_push_leaves_the_game_lists_to_es_de(self):
        col = {"id": 5, "name": "Favorites", "is_favorite": True, "user_id": 1, "rom_ids": [1]}
        a, romm, mine, names = self.favorites_box({1}, [col])
        a["cmd_favorites"]()
        col["rom_ids"] = [4]   # RomM: 1 unstarred, 4 starred
        mine.write_text(mine.read_text().replace("<playcount>2</playcount>",
                                                 "<playcount>2</playcount><favorite>true</favorite>"))
        before = mine.read_text()
        a["cmd_favorites"]("--push")
        self.assertEqual(mine.read_text(), before)
        self.assertEqual(sorted(col["rom_ids"]), [2, 4])
        # The next session start brings RomM's changes in, and keeps 2.
        a["cmd_favorites"]()
        self.assertEqual(self.local_favorites(mine, names), {2, 4})
        self.assertEqual(sorted(col["rom_ids"]), [2, 4])

    def test_without_collections_write_romms_favorites_still_come_in(self):
        col = {"id": 5, "name": "Favorites", "is_favorite": True, "user_id": 1, "rom_ids": [1, 2]}
        a, romm, mine, names = self.favorites_box({1, 2}, [col])
        a["cmd_favorites"]()
        romm.read_only = True
        col["rom_ids"] = [2, 4]   # RomM: 1 unstarred, 4 starred; the TV: 3 starred
        mine.write_text(mine.read_text().replace("<playcount>3</playcount>",
                                                 "<playcount>3</playcount><favorite>true</favorite>"))
        with self.assertRaises(Exception):
            a["cmd_favorites"]()
        self.assertEqual(self.local_favorites(mine, names), {2, 3, 4})
        # Starred again on the TV, 1 stays starred, session after session.
        mine.write_text(mine.read_text().replace("<playcount>1</playcount>",
                                                 "<playcount>1</playcount><favorite>true</favorite>"))
        for _ in range(2):
            with self.assertRaises(Exception):
                a["cmd_favorites"]()
            self.assertEqual(self.local_favorites(mine, names), {1, 2, 3, 4})
        # Once the token can write, both stars go up.
        romm.read_only = False
        a["cmd_favorites"]()
        self.assertEqual(sorted(col["rom_ids"]), [1, 2, 3, 4])

    def test_a_missing_game_list_unstars_nothing_in_romm(self):
        col = {"id": 5, "name": "Favorites", "is_favorite": True, "user_id": 1, "rom_ids": [1, 2]}
        a, romm, mine, names = self.favorites_box({1, 2}, [col])
        a["cmd_favorites"]()
        mine.unlink()
        a["cmd_favorites"]("--push")
        a["cmd_favorites"]()
        self.assertEqual(col["rom_ids"], [1, 2])
        self.assertEqual(romm.writes, [])

    def texture_zip(self, path, names):
        import zipfile
        with zipfile.ZipFile(path, "w") as z:
            for n in names:
                z.writestr(n, n.encode())

    def test_texture_packs_unpacked_with_or_without_their_id_folder(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        with_id, without, other = (self.base / n for n in ("a.zip", "b.zip", "c.zip"))
        self.texture_zip(with_id, ["GAFE01/tex1_64x64_aa.png", "GAFE01/sub/tex1_8x8_bb.png"])
        self.texture_zip(without, ["tex1_64x64_cc.png", "__MACOSX/._tex1_64x64_cc.png"])
        self.texture_zip(other, ["Riivolution/patch.xml"])
        dest = box.data / "textures/gc/GAFE01"
        self.assertTrue(a["unpack_textures"](with_id, dest / "A"))
        self.assertTrue((dest / "A/tex1_64x64_aa.png").exists())
        self.assertTrue((dest / "A/sub/tex1_8x8_bb.png").exists())
        self.assertTrue(a["unpack_textures"](without, dest / "B"))
        self.assertTrue((dest / "B/tex1_64x64_cc.png").exists())
        self.assertFalse(a["unpack_textures"](other, dest / "C"))
        self.assertFalse((dest / "C").exists())

    def test_texture_packs_follow_romm(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        zips = {}
        files = [{"id": 33013, "category": "mod", "file_name": "ac hd textures v17.zip", "sha1_hash": "s1"},
                 {"id": 33011, "category": "mod", "file_name": ".nfs.20051657.b4b8", "sha1_hash": "x"},
                 {"id": 189, "category": "game", "file_name": "Animal Crossing.ciso", "sha1_hash": "g"}]
        rom = {"id": 186, "fs_name": "Animal Crossing", "updated_at": "t1"}

        class Resp:
            def json(self):
                return {"files": files}
        g = a["sync_textures"].__globals__
        g["get"] = lambda s, path, **kw: Resp()
        g["download"] = lambda s, path, dest, sha1=None, size=None, params=None: (
            zips.setdefault("asked", []).append((path, params)),
            dest.parent.mkdir(parents=True, exist_ok=True),
            self.texture_zip(dest, ["GAFE01/tex1_1x1_" + sha1 + ".png"]))
        a["sync_textures"](None, rom, "gc", "GAFE01")
        pack = box.data / "textures/gc/GAFE01/ac hd textures v17"
        self.assertTrue((pack / "tex1_1x1_s1.png").exists())
        self.assertEqual(zips["asked"], [("/roms/186/content/ac hd textures v17.zip", {"file_ids": 33013})])
        a["sync_textures"](None, rom, "gc", "GAFE01")          # unchanged in RomM: nothing asked
        self.assertEqual(len(zips["asked"]), 1)
        files[0]["sha1_hash"] = "s2"                            # a new version of the pack
        a["sync_textures"](None, dict(rom, updated_at="t2"), "gc", "GAFE01")
        self.assertTrue((pack / "tex1_1x1_s2.png").exists())
        self.assertFalse((pack / "tex1_1x1_s1.png").exists())
        del files[0]                                            # gone from RomM
        a["sync_textures"](None, dict(rom, updated_at="t3"), "gc", "GAFE01")
        self.assertFalse((box.data / "textures/gc/GAFE01").exists())

    def test_texture_packs_linked_into_each_players_dolphin(self):
        box = Box(self.base, "alice")
        shared = box.data / "textures/gc/GAFE01/pack"
        shared.mkdir(parents=True)
        a = box.agent()
        mine = box.home / ".local/share/dolphin-emu/Load/Textures"
        (mine / "GAF").mkdir(parents=True)                      # set up by hand before
        (mine / "GAF/tex1_old.png").write_text("old")
        (mine / "GUG").mkdir()                                  # another game's: untouched
        a["cmd_textures"]()
        self.assertEqual(Path(os.readlink(mine / "GAFE01")), box.data / "textures/gc/GAFE01")
        self.assertFalse((mine / "GAF").exists())
        self.assertEqual((mine.parent / "Textures-before-romm/GAF/tex1_old.png").read_text(), "old")
        self.assertTrue((mine / "GUG").is_dir())
        import shutil
        shutil.rmtree(box.data / "textures/gc/GAFE01")          # the library dropped it
        a["cmd_textures"]()
        self.assertFalse(os.path.lexists(mine / "GAFE01"))

    def test_switch_mods_unpacked_in_an_sd_cards_layout(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        smash = "01006A800016E000"
        release, yuzu, other = (self.base / n for n in ("hdr.zip", "y.zip", "o.zip"))
        self.texture_zip(release, [  # HewDrawRemix's release zip, trimmed
            "Hewdraw Remix - 0.49.11-beta/atmosphere/contents/01006A800016E000/exefs/subsdk9",
            "Hewdraw Remix - 0.49.11-beta/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libarcropolis.nro",
            "Hewdraw Remix - 0.49.11-beta/ultimate/mods/hdr/info.toml",
            "Hewdraw Remix - 0.49.11-beta/README.txt"])
        self.texture_zip(yuzu, ["exefs/main.npdm", "romFs/Audio/a.bin"])
        self.texture_zip(other, ["notes/readme.txt"])
        dest = box.data / "mods/switch" / smash
        self.assertTrue(a["unpack_switch_mod"](release, dest / "HDR", smash))
        self.assertTrue((dest / "HDR/atmosphere/contents" / smash / "exefs/subsdk9").exists())
        self.assertTrue((dest / "HDR/ultimate/mods/hdr/info.toml").exists())
        self.assertFalse((dest / "HDR/README.txt").exists())
        self.assertTrue(a["unpack_switch_mod"](yuzu, dest / "Y", smash))
        self.assertTrue((dest / "Y/atmosphere/contents" / smash / "romfs/Audio/a.bin").exists())
        self.assertFalse(a["unpack_switch_mod"](other, dest / "O", smash))
        self.assertFalse((dest / "O").exists())

    def test_switch_mods_linked_into_each_players_eden(self):
        box = Box(self.base, "alice")
        smash = "01006A800016E000"
        mod = box.data / "mods/switch" / smash / "HDR"
        (mod / "atmosphere/contents" / smash / "exefs").mkdir(parents=True)
        (mod / "ultimate/mods/hdr").mkdir(parents=True)
        (mod / "ultimate/mods/hdr/info.toml").write_text("hdr")
        a = box.agent()
        eden = box.home / ".local/share/eden"
        (eden / "sdmc/ultimate/arcropolis").mkdir(parents=True)  # ARCropolis's own
        (eden / "sdmc/ultimate/mods/hdr").mkdir(parents=True)
        (eden / "sdmc/ultimate/mods/hdr/info.toml").write_text("mine")   # installed by hand before
        a["cmd_textures"]()
        self.assertEqual(Path(os.readlink(eden / "load" / smash / "HDR")), mod / "atmosphere/contents" / smash)
        self.assertEqual((eden / "sdmc/ultimate/mods/hdr/info.toml").read_text(), "hdr")
        self.assertFalse((eden / "sdmc/ultimate").is_symlink())
        self.assertEqual((eden / "sdmc/ultimate/mods/hdr/info.toml.before-romm").read_text(), "mine")
        self.assertTrue((eden / "sdmc/ultimate/arcropolis").is_dir())
        a["cmd_textures"]()                                      # again: nothing changes
        self.assertEqual((eden / "sdmc/ultimate/mods/hdr/info.toml").read_text(), "hdr")
        import shutil
        shutil.rmtree(box.data / "mods/switch" / smash)          # the library dropped it
        a["cmd_textures"]()
        self.assertFalse(os.path.lexists(eden / "load" / smash / "HDR"))
        self.assertFalse(os.path.lexists(eden / "sdmc/ultimate/mods/hdr/info.toml"))

    def test_skyline_mods_are_left_out_of_eden(self):
        box = Box(self.base, "alice")
        smash = "01006A800016E000"
        mod = box.data / "mods/switch" / smash / "HDR"
        (mod / "atmosphere/contents" / smash / "romfs/skyline/plugins").mkdir(parents=True)
        (mod / "ultimate/mods/hdr").mkdir(parents=True)
        (mod / "ultimate/mods/hdr/info.toml").write_text("hdr")
        plain = box.data / "mods/switch" / smash / "60fps"
        (plain / "atmosphere/contents" / smash / "exefs").mkdir(parents=True)
        a = box.agent()
        eden = box.home / ".local/share/eden"
        (eden / "load" / smash).mkdir(parents=True)
        (eden / "load" / smash / "HDR").symlink_to(mod / "atmosphere/contents" / smash)   # linked before
        a["cmd_textures"]()
        self.assertFalse(os.path.lexists(eden / "load" / smash / "HDR"))
        self.assertFalse(os.path.lexists(eden / "sdmc/ultimate/mods/hdr/info.toml"))
        self.assertTrue((eden / "load" / smash / "60fps").is_symlink())
    def test_a_retroarch_save_is_named_for_the_real_file_not_the_link(self):
        box = Box(self.base, "alice")
        a = box.agent()
        roms = box.home / "roms/snes"
        (roms / "Game").mkdir(parents=True)
        (roms / "Game/Game (USA).cue").write_text("FILE")
        (roms / "Game.cue").symlink_to("Game/Game (USA).cue")      # what ES-DE lists
        saves = box.home / ".config/retroarch/saves"
        saves.mkdir(parents=True)
        (saves / "Game (USA).srm").write_bytes(b"card")
        self.assertEqual(a["save_paths"]("snes", {}, str(roms / "Game.cue")), ["Game (USA).srm"])

    def test_ryujinx_games_get_every_mod_skyline_too(self):
        smash = "01006A800016E000"
        box = Box(self.base, "alice", ryujinxGames=[smash])
        mod = box.data / "mods/switch" / smash / "HDR"
        (mod / "atmosphere/contents" / smash / "romfs/skyline/plugins").mkdir(parents=True)
        (mod / "ultimate/mods/hdr").mkdir(parents=True)
        (mod / "ultimate/mods/hdr/info.toml").write_text("hdr")
        a = box.agent()
        a["cmd_textures"]()
        ryu = box.home / ".config/Ryujinx"
        self.assertEqual(Path(os.readlink(ryu / "mods/contents" / smash / "HDR")), mod / "atmosphere/contents" / smash)
        self.assertEqual((ryu / "sdcard/ultimate/mods/hdr/info.toml").read_text(), "hdr")
        self.assertFalse(os.path.lexists(box.home / ".local/share/eden/load" / smash / "HDR"))
        box.cfg["ryujinxGames"] = []                              # back to Eden
        a = box.agent()
        a["cmd_textures"]()
        self.assertFalse(os.path.lexists(ryu / "mods/contents" / smash / "HDR"))
        self.assertFalse(os.path.lexists(ryu / "sdcard/ultimate/mods/hdr/info.toml"))

    def test_ps2_bios_picked_in_pcsx2(self):
        box = Box(self.base, "alice")
        a = box.agent()
        fw = self.base / "fw-ps2"
        fw.mkdir()
        (fw / "README.md").write_text("firmware goes here")
        (fw / "SCPH-70004_BIOS_V12_EUR_200.BIN").write_bytes(bytes(4 * 1024 * 1024))
        (fw / "SCPH-70012_BIOS_V12_USA_200.BIN").write_bytes(bytes(4 * 1024 * 1024))
        (fw / "SCPH-70012_BIOS_V12_USA_200.NVM").write_bytes(bytes(1024))
        ini = box.home / ".config/PCSX2/inis/PCSX2.ini"
        ini.parent.mkdir(parents=True)
        ini.write_text("[Folders]\nBios = /lib/fw/ps2\n\n[Filenames]\nBIOS = old.bin\n[UI]\nX = 1\n")
        a["install_ps2_bios"](fw)
        text = ini.read_text()
        self.assertIn("BIOS = SCPH-70012_BIOS_V12_USA_200.BIN", text)
        self.assertNotIn("old.bin", text)
        self.assertIn("[UI]\nX = 1", text)
        ini.write_text("[Folders]\nBios = /lib/fw/ps2\n")
        a["install_ps2_bios"](fw)
        self.assertIn("[Filenames]\nBIOS = SCPH-70012", ini.read_text())
        empty = self.base / "fw-none"
        empty.mkdir()
        self.assertIsNone(a["pick_ps2_bios"](empty))
    def test_the_pull_knows_when_a_game_is_running(self):
        box = Box(self.base, "alice")
        a = box.agent()
        proc = self.base / "proc"
        for pid, args in {"10": [b"bash", b"/run/current-system/sw/bin/famidrive-launch", b"media", b"x.media"],
                          "11": [b"python3", b"romm-agent", b"pull"]}.items():
            (proc / pid).mkdir(parents=True)
            (proc / pid / "cmdline").write_bytes(b"\0".join(args) + b"\0")
        real = a["Path"]
        a["Path"] = lambda p, *r: real(str(proc) if p == "/proc" else p, *r)
        self.assertFalse(a["game_running"]())   # a film isn't a game
        (proc / "12").mkdir()
        (proc / "12" / "cmdline").write_bytes(b"\0".join([b"bash", b"/nix/store/x/bin/famidrive-launch", b"switch", b"g.nsp"]) + b"\0")
        self.assertTrue(a["game_running"]())
        a["Path"] = real

    def test_cleanup_keeps_noload_and_noload_is_left_alone(self):
        box = Box(self.base, "alice")
        a = box.agent()
        d = self.base / "game"
        (d / "dlc").mkdir(parents=True)
        (d / "dlc" / "noload.txt").write_text("")
        (d / "Game.nsp").write_bytes(b"x")
        before = (d / "dlc" / "noload.txt").stat().st_mtime_ns
        import time as _t
        _t.sleep(0.01)
        (d / "noload.txt").write_text("")
        m = (d / "noload.txt").stat().st_mtime_ns
        a["CFG"]["systems"]["switch"] = {"extensions": [".nsp"]}
        a["launchable"](d, "switch")
        self.assertEqual((d / "noload.txt").stat().st_mtime_ns, m)
        self.assertEqual((d / "dlc" / "noload.txt").stat().st_mtime_ns, before)
    def test_wii_nand_first_time_only(self):
        import zipfile
        box = Box(self.base, "alice")
        a = box.agent()
        fw = self.base / "fw-wii"
        fw.mkdir()
        with zipfile.ZipFile(fw / "Wii 4.3U.zip", "w") as z:
            z.writestr("Wii/title/00000001/00000002/content/title.tmd", b"menu")
            z.writestr("Wii/title/00010002/48414341/content/title.tmd", b"mii channel")
            z.writestr("Wii/shared2/sys/SYSCONF", b"template settings")
            z.writestr("Wii/shared2/menu/FaceLib/RFL_DB.dat", b"someone else's miis")
            z.writestr("Wii/title/00010000/52534245/data/save.bin", b"someone else's save")
            z.writestr("Wii/../escape", b"no")
        nand = box.home / ".local/share/dolphin-emu/Wii"
        (nand / "shared2/sys").mkdir(parents=True)
        (nand / "shared2/sys/SYSCONF").write_bytes(b"mine")
        a["install_wii_nand"](fw)
        self.assertEqual((nand / "title/00000001/00000002/content/title.tmd").read_bytes(), b"menu")
        self.assertTrue((nand / "title/00010002/48414341/content/title.tmd").exists())
        self.assertEqual((nand / "shared2/sys/SYSCONF").read_bytes(), b"mine")      # never replaced
        self.assertFalse((nand / "shared2/menu/FaceLib").exists())                 # Miis: synced, not copied
        self.assertFalse((nand / "title/00010000").exists())                       # saves: per game
        self.assertFalse((self.base / "escape").exists() or (nand.parent / "escape").exists())
        # A player who already has a System Menu keeps their NAND as it is.
        (nand / "title/00010002/48414341/content/title.tmd").unlink()
        a["install_wii_nand"](fw)
        self.assertFalse((nand / "title/00010002/48414341/content/title.tmd").exists())

    def test_wii_u_keys_with_a_header_and_bom_are_tidied(self):
        box = Box(self.base, "alice")
        a = box.agent()
        fw = self.base / "fw-wiiu-hdr"
        fw.mkdir()
        (fw / "keys.txt").write_bytes("\ufeffWii-U Title Keys\n----------------\n\n".encode() + b"d7b0" * 8 + b" # Game\n")
        cemu = box.home / ".local/share/Cemu/keys.txt"
        cemu.parent.mkdir(parents=True, exist_ok=True)
        cemu.write_bytes("\ufeffWii-U Title Keys\n".encode())   # an earlier, untidied install
        a["install_cemu_keys"](fw)
        lines = cemu.read_text().splitlines()
        self.assertEqual(lines, ["# Wii-U Title Keys", "# ----------------", "d7b0" * 8 + " # Game"])

    def test_ps3_disc_keys_go_where_rpcs3_looks(self):
        box = Box(self.base, "alice")
        a = box.agent()
        fw = self.base / "fw-ps3"
        fw.mkdir()
        (fw / "Game (USA).dkey").write_text("0123456789ABCDEF0123456789ABCDEF")
        (fw / "PS3UPDAT.PUP").write_bytes(b"firmware")
        a["install_ps3_disc_keys"](fw)
        keys = box.home / ".config/rpcs3/data/redump"
        self.assertEqual(sorted(p.name for p in keys.iterdir()), ["Game (USA).dkey"])

    def test_wii_u_keys_merge_into_cemus(self):
        box = Box(self.base, "alice")
        a = box.agent()
        fw = self.base / "fw-wiiu"
        fw.mkdir()
        A, B, C = "AAAA0000" * 4, "bbbb1111" * 4, "cccc2222" * 4
        (fw / "keys.txt").write_text(f"{A} # Game A\n{B} # Game B\n")
        cemu = box.home / ".local/share/Cemu/keys.txt"
        cemu.parent.mkdir(parents=True)
        cemu.write_text(f"# mine\n{C}\n{A.lower()} # already here\n")
        a["install_cemu_keys"](fw)
        lines = cemu.read_text().splitlines()
        self.assertEqual(lines[:3], ["# mine", C, f"{A.lower()} # already here"])
        self.assertIn(f"{B} # Game B", lines)
        self.assertEqual(sum(A.lower() in x.lower() for x in lines), 1)

    def test_gamecube_save_region_from_the_disc_header(self):
        box = Box(self.base, "alice")
        a = box.agent()
        def disc(name, gid, region, ciso=False):
            body = bytearray(0x460)
            body[0:6] = gid.encode()
            body[0x458:0x45C] = region.to_bytes(4, "big")
            if ciso:
                body = bytearray(b"CISO" + (0x200000).to_bytes(4, "little") + b"\x01") + bytearray(0x8000 - 9) + body
            p = self.base / name
            p.write_bytes(bytes(body))
            return str(p)
        # A hack: a German-letter ID on a US disc. Dolphin goes by the header.
        self.assertEqual(a["gc_region"](disc("dx.iso", "GMPDX2", 1), "GMPDX2"), "USA")
        self.assertEqual(a["gc_region"](disc("pal.iso", "GAFP01", 2), "GAFP01"), "EUR")
        self.assertEqual(a["gc_region"](disc("ac.ciso", "GAFE01", 1, ciso=True), "GAFE01"), "USA")
        # No readable header (RVZ, or a missing file): the ID's letter, every PAL language counted.
        rvz = self.base / "x.rvz"
        rvz.write_bytes(b"RVZ\x01" + bytes(100))
        self.assertEqual(a["gc_region"](str(rvz), "GZLD01"), "EUR")
        self.assertEqual(a["gc_region"](str(self.base / "gone.iso"), "GZLE01"), "USA")

    def test_the_pull_shows_its_progress_and_stays_quiet_otherwise(self):
        box = Box(self.base, "alice")
        a = box.agent()
        sent = []
        a["toast"] = lambda *args: sent.append(args)
        a["PULL"]["label"] = "Mario Party 4 Deluxe"
        a["pull_toast"](0.25)
        a["pull_toast"](0.5)   # within 2 s of the last: not shown
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][:6], ("--kind", "progress", "--id", "library-pull", "--progress", "0.250"))
        self.assertEqual(sent[0][-1], "Mario Party 4 Deluxe")

    def test_an_empty_save_is_not_a_save(self):
        box = Box(self.base, "alice")
        a = box.agent()
        root = box.home / "saves"
        (root / "card").mkdir(parents=True)
        (root / "Game.srm").write_bytes(b"")
        (root / "card/empty.gci").write_bytes(b"")
        self.assertTrue(a["save_is_empty"](root, ["Game.srm", "card", "missing.srm"]))
        (root / "card/real.gci").write_bytes(b"save")
        self.assertFalse(a["save_is_empty"](root, ["Game.srm", "card"]))

    def test_switch_dlc_needs_the_players_keys(self):
        box = Box(self.base, "alice")
        a = box.agent()
        game = box.data / "roms/switch/Game"
        (game / "dlc").mkdir(parents=True)
        (game / "dlc/Pack.nsp").write_bytes(b"PFS0" + bytes(12))
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            a["cmd_switch_dlc"](str(game / "Game.nsp"))       # no Eden keys yet
        self.assertEqual(json.loads(out.getvalue()), [])

    def test_an_archive_is_checked_by_size_not_romms_hash(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()

        class Resp:
            status_code = 200

            def __enter__(self):
                return self

            def __exit__(self, *e):
                pass

            def raise_for_status(self):
                pass

            def iter_content(self, n):
                yield b"zipbytes"

        class Session:
            def get(self, *a, **kw):
                return Resp()
        dest = self.base / "pack.zip"
        # RomM's hash is of what's inside: it never matches the zip's own.
        self.assertTrue(a["download"](Session(), "/x", dest, "inner-hash", 8))
        self.assertEqual(dest.read_bytes(), b"zipbytes")
        with self.assertRaises(RuntimeError):
            a["download"](Session(), "/x", self.base / "short.zip", "inner-hash", 9)
        with self.assertRaises(RuntimeError):               # a ROM's hash still counts
            a["download"](Session(), "/x", self.base / "game.iso", "not-its-hash", 8)

    def nsp(self, path, names):
        """A PFS0 header holding these file names (no file data needed)."""
        import struct
        table = b"".join(n.encode() + b"\0" for n in names)
        offs, at = [], 0
        for n in names:
            offs.append(at)
            at += len(n) + 1
        body = b"".join(struct.pack("<QQII", 0, 0, o, 0) for o in offs)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"PFS0" + struct.pack("<II", len(names), len(table)) + bytes(4) + body + table)

    def test_switch_game_comes_with_its_newest_update_and_dlc(self):
        box = Box(self.base, "library", tokenFile=None)
        box.cfg["systems"]["switch"]["extensions"] = [".nsp", ".xci"]
        box.cfg["systems"]["switch"]["contentCategories"] = ["update", "dlc"]
        a = box.agent()
        files = [
            {"id": 1, "category": "game", "file_name": "Mario Kart 8 Deluxe.nsp", "file_size_bytes": 7268, "sha1_hash": ""},
            {"id": 2, "category": "game", "file_name": "readme.txt", "file_size_bytes": 1, "sha1_hash": ""},
            {"id": 3, "category": "update", "file_name": "Mario Kart 8 Deluxe - update v3.0.4.nsp", "file_size_bytes": 48, "sha1_hash": ""},
            {"id": 4, "category": "update", "file_name": "Mario Kart 8 Deluxe - update v3.0.5.nsp", "file_size_bytes": 48, "sha1_hash": ""},
            {"id": 5, "category": "dlc", "file_name": "Mario Kart 8 Deluxe [Booster Course].nsp", "file_size_bytes": 9, "sha1_hash": ""},
            {"id": 6, "category": "mod", "file_name": "README.md", "file_size_bytes": 1, "sha1_hash": ""},
        ]
        got = []

        class Resp:
            def json(self):
                return {"files": files}
        g = a["fetch_rom"].__globals__
        g["get"] = lambda s, path, **kw: Resp()

        def fake_download(s, path, dest, sha1=None, size=None, params=None):
            got.append((dest.relative_to(box.data / "roms/switch"), sha1, params))
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(b"x")
        g["download"] = fake_download
        folder = box.data / "roms/switch/Mario Kart 8 Deluxe"
        (folder / "update").mkdir(parents=True)
        (folder / "update/Mario Kart 8 Deluxe - update v3.0.3.nsp").write_bytes(b"old")
        rom = {"id": 2832, "fs_name": "Mario Kart 8 Deluxe", "fs_extension": "", "has_nested_single_file": True}
        self.assertEqual(a["fetch_rom"](None, rom, "switch"), folder)
        self.assertEqual(sorted(str(p) for p, _, _ in got), [
            "Mario Kart 8 Deluxe/Mario Kart 8 Deluxe.nsp",
            "Mario Kart 8 Deluxe/dlc/Mario Kart 8 Deluxe [Booster Course].nsp",
            "Mario Kart 8 Deluxe/update/Mario Kart 8 Deluxe - update v3.0.5.nsp"])
        self.assertTrue(all(sha1 is None and params for _, sha1, params in got))   # no hash: by size, one file each
        self.assertFalse((folder / "update/Mario Kart 8 Deluxe - update v3.0.3.nsp").exists())  # replaced
        # Only an update in RomM, no game: not a game for ES-DE.
        files[:] = [f for f in files if f["category"] == "update"]
        with self.assertRaises(RuntimeError):
            a["fetch_rom"](None, dict(rom, id=2850, fs_name="Minecraft"), "switch")

    def test_switch_title_id_from_the_nsp_or_its_update(self):
        box = Box(self.base, "alice")
        a = box.agent()
        game = self.base / "lib/Mario Kart 8 Deluxe/Mario Kart 8 Deluxe.nsp"
        self.nsp(game, ["0a1b.nca", "0100152000022000000000000000000a.tik", "0100152000022000000000000000000a.cert"])
        self.assertEqual(a["switch_title_id"](game), "0100152000022000")
        # An XCI (no tickets): its update says, title ID + 0x800.
        xci = self.base / "lib/Bayonetta 2/Bayonetta 2.xci"
        xci.parent.mkdir(parents=True)
        xci.write_bytes(b"HEAD" + bytes(100))
        self.nsp(xci.parent / "update/Bayonetta 2 - update v1.1.0.nsp", ["01007AE00A70E8000000000000000004.tik"])
        self.assertEqual(a["switch_title_id"](xci), "01007AE00A70E000")
        # RomM's ID only counts when it's a game's own.
        self.assertEqual(a["title_id"]("switch", {"title_id": "0105661981816000"}, {}, game), "0100152000022000")

    def test_eden_reads_the_library_folder(self):
        box = Box(self.base, "alice")
        a = box.agent()
        cfg = box.home / ".config/eden/qt-config.ini"
        cfg.parent.mkdir(parents=True)
        cfg.write_text("[Core]\nx=1\n\n[UI]\nPaths\\gamedirs\\size=1\nPaths\\gamedirs\\1\\path=SDMC\nfoo=bar\n")
        a["cmd_eden_gamedir"]()
        text = cfg.read_text()
        lib = str(box.data / "roms/switch")
        self.assertIn("Paths\\gamedirs\\size=2\n", text)
        self.assertIn(f"Paths\\gamedirs\\2\\path={lib}\n", text)
        self.assertIn("Paths\\gamedirs\\2\\deep_scan=true\n", text)
        self.assertIn("Paths\\gamedirs\\1\\path=SDMC\n", text)
        self.assertNotIn("size=1", text)
        a["cmd_eden_gamedir"]()
        self.assertEqual(cfg.read_text(), text)          # once
        cfg.unlink()                                     # a new player: no config yet
        a["cmd_eden_gamedir"]()
        self.assertIn(f"Paths\\gamedirs\\1\\path={lib}", cfg.read_text())

    def test_a_checked_file_is_not_hashed_again_until_it_changes(self):
        box = Box(self.base, "library", tokenFile=None)
        a = box.agent()
        g = a["known_sha1"].__globals__
        calls = []
        real = g["sha1"]
        g["sha1"] = lambda p: calls.append(p) or real(p)
        box.data.mkdir(parents=True, exist_ok=True)
        game = box.data / "game.iso"
        game.write_bytes(b"one")
        first = a["known_sha1"](game)
        self.assertEqual(a["known_sha1"](game), first)
        self.assertEqual(len(calls), 1)                 # the second time from the cache
        game.write_bytes(b"two!")
        self.assertNotEqual(a["known_sha1"](game), first)
        self.assertEqual(len(calls), 2)                 # changed: hashed again

    def nca(self, key, tid):
        """An NCA's first 0x400 bytes, encrypted as Nintendo does."""
        import struct
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
        plain = bytearray(0x400)
        plain[0x200:0x204] = b"NCA3"
        struct.pack_into("<Q", plain, 0x210, int(tid, 16))
        return b"".join(Cipher(algorithms.AES(key), modes.XTS(n.to_bytes(16, "big"))).encryptor()
                        .update(bytes(plain[n * 0x200:(n + 1) * 0x200])) for n in range(2))

    def pfs(self, magic, entry_size, files):
        import struct
        table = b"".join(n.encode() + b"\0" for n, _ in files)
        entries, data, name_at = b"", b"", 0
        for n, blob in files:
            entries += struct.pack("<QQI", len(data), len(blob), name_at).ljust(entry_size, b"\0")
            data += blob
            name_at += len(n) + 1
        return magic + struct.pack("<II", len(files), len(table)) + bytes(4) + entries + table + data

    def test_switch_title_id_from_nca_headers(self):
        import struct
        box = Box(self.base, "alice")
        a = box.agent()
        key = bytes(range(32))
        # An NSP without tickets: the commonest ID ending in 000 wins.
        nsp = self.base / "Game.nsp"
        nsp.write_bytes(self.pfs(b"PFS0", 0x18, [("a.nca", self.nca(key, "0100F4C009322000")),
                                                 ("b.cnmt.nca", self.nca(key, "0100F4C009322000")),
                                                 ("c.nca", self.nca(key, "0100F4C009323001"))]))
        self.assertEqual(a["switch_title_id_from_ncas"](nsp, key), "0100F4C009322000")
        # An XCI, named .nsp: secure partition inside the root HFS0.
        secure = self.pfs(b"HFS0", 0x40, [("x.nca", self.nca(key, "010048701995E000"))])
        root = self.pfs(b"HFS0", 0x40, [("secure", secure)])
        head = bytearray(0x200)
        head[0x100:0x104] = b"HEAD"
        struct.pack_into("<Q", head, 0x130, 0x200)
        xci = self.base / "Tennis.nsp"
        xci.write_bytes(bytes(head) + root)
        self.assertEqual(a["switch_title_id_from_ncas"](xci, key), "010048701995E000")
        self.assertIsNone(a["switch_title_id_from_ncas"](nsp, bytes(32)))   # wrong key: nothing

    def test_eden_learns_one_game_not_the_profile(self):
        box = Box(self.base, "alice")
        a = box.agent()
        root = self.base / "save"
        (root / "PROFILE/0100000000010000").mkdir(parents=True)
        (root / "PROFILE/0100000000010000/s.bin").write_bytes(b"old")
        (root / "PROFILE/0100152000022000").mkdir()
        (root / "PROFILE/0100152000022000/s.bin").write_bytes(b"other game")
        before = a["snapshot"](root)
        import time
        time.sleep(0.01)
        (root / "PROFILE/0100000000010000/s.bin").write_bytes(b"new")
        os.utime(root / "PROFILE/0100000000010000/s.bin", None)
        self.assertEqual(a["learn_by_diff"](root, before, depth=2), ["PROFILE/0100000000010000"])

    def test_saves_state_is_never_half_written(self):
        box = Box(self.base, "alice")
        a = box.agent()
        a["store_saves"]({"x": {"pushed": "1"}})
        a["store_saves"]({"x": {"pushed": "2"}})
        self.assertEqual(a["load_saves"](), {"x": {"pushed": "2"}})
        self.assertEqual([p.name for p in a["STATE"].iterdir()], ["saves.json"])   # no temp files left

    def test_library_token_from_systemd(self):
        box = Box(self.base, "library", tokenFile=None)
        creds = self.base / "creds"
        creds.mkdir()
        (creds / "romm-token").write_text("rmm_secret\n")
        a = box.agent()
        os.environ["CREDENTIALS_DIRECTORY"] = str(creds)
        try:
            self.assertEqual(a["session"]().headers["Authorization"], "Bearer rmm_secret")
        finally:
            del os.environ["CREDENTIALS_DIRECTORY"]


if __name__ == "__main__":
    unittest.main(verbosity=2)
