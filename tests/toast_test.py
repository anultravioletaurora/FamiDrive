"""famidrive-toast: the theme's colors, placement and the queue, without a display.

    python3 toast_test.py path/to/famidrive_toast.py
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(sys.argv.pop(1)).resolve()
spec = importlib.util.spec_from_file_location("famidrive_toast", SCRIPT)
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)


class Theme(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_hex_colors(self):
        self.assertEqual(t.hex_color("111111ee"), (17, 17, 17, 238))
        self.assertEqual(t.hex_color("ffffff"), (255, 255, 255, 255))
        self.assertIsNone(t.hex_color("white"))
        self.assertIsNone(t.hex_color(None))

    def test_the_players_scheme_from_every_block_that_names_it(self):
        (self.dir / "colors.xml").write_text("""<theme>
          <colorScheme name="dark-original,custom"><variables>
            <statusBackgroundColor>111111ee</statusBackgroundColor><statusColor>ffffff</statusColor>
          </variables></colorScheme>
          <colorScheme name="oled-screenshots,oled-original"><variables>
            <statusBackgroundColor>000000ee</statusBackgroundColor><helpTextColor>999999</helpTextColor>
          </variables></colorScheme>
          <colorScheme name="dark-original,oled-original"><variables>
            <statusColor>eeeeee</statusColor>
          </variables></colorScheme>
        </theme>""")
        c = t.theme_colors(self.dir, "oled-original")
        self.assertEqual(c["panel"], (0, 0, 0, 238))
        self.assertEqual(c["text"], (238, 238, 238, 255))
        self.assertEqual(c["dim"], (153, 153, 153, 255))
        # Unknown scheme: the file's first block. No theme: ES-DE's dark look.
        self.assertEqual(t.theme_colors(self.dir, "nope")["panel"], (17, 17, 17, 238))
        self.assertEqual(t.theme_colors(None, None), t.DEFAULT_COLORS)

    def test_scheme_from_es_settings(self):
        (self.dir / "ES-DE/settings").mkdir(parents=True)
        (self.dir / "ES-DE/settings/es_settings.xml").write_text(
            '<string name="ThemeColorScheme" value="oled-original" />')
        self.assertEqual(t.color_scheme(self.dir), "oled-original")
        self.assertIsNone(t.color_scheme(self.dir / "missing"))

    def test_fonts_from_theme_xml(self):
        (self.dir / "theme.xml").write_text("<fontRegular>./f/R.ttf</fontRegular><fontLight>./f/L.ttf</fontLight>")
        self.assertEqual(t.theme_fonts(self.dir), (self.dir / "./f/R.ttf", self.dir / "./f/L.ttf"))
        self.assertEqual(t.theme_fonts(None), (None, None))


class Placement(unittest.TestCase):
    def test_each_corner(self):
        screen, size, m = (1920, 1080), (500, 100), 40
        self.assertEqual(t.place("top-left", screen, size, m), (40, 40))
        self.assertEqual(t.place("top-center", screen, size, m), (710, 40))
        self.assertEqual(t.place("middle-left", screen, size, m), (40, 490))
        # The bottom keeps clear of the theme's help bar.
        self.assertEqual(t.place("bottom-right", screen, size, m), (1380, 1080 - 100 - 88))

    def test_player_overrides_the_box(self):
        spec = {"default": {"position": "top-left", "hide": ["progress"]},
                "players": {"alice": {"position": "bottom-right"}, "bob": {"position": "sideways"}}}
        self.assertEqual(t.player_spec(spec, "alice"), {"position": "bottom-right", "hide": ["progress"]})
        self.assertEqual(t.player_spec(spec, "guest")["position"], "top-left")
        self.assertEqual(t.player_spec(spec, "bob")["position"], "bottom-right")


class Queue(unittest.TestCase):
    def titles(self, shown):
        return [t["title"] for t, _, _ in shown]

    def test_up_to_three_at_once_then_in_order(self):
        q = t.Queue()
        for n in "abcd":
            q.add({"kind": "notice", "title": n}, 0)
        self.assertEqual(self.titles(q.tick(0)), ["a", "b", "c"])
        self.assertEqual(self.titles(q.tick(4.1)), ["d"])
        self.assertEqual(q.tick(9), [])

    def test_a_long_progress_toast_holds_one_slot_not_all(self):
        q = t.Queue()
        q.add({"kind": "progress", "id": "pull", "title": "Downloading", "progress": 0.1}, 0)
        q.add({"kind": "notice", "title": "Saved"}, 1)
        self.assertEqual(self.titles(q.tick(1)), ["Downloading", "Saved"])
        q.add({"kind": "progress", "id": "pull", "title": "Downloading", "progress": 0.5}, 30)
        shown = q.tick(60)
        self.assertEqual(self.titles(shown), ["Downloading"])
        self.assertEqual((shown[0][0]["progress"], shown[0][2]), (0.5, None))   # stays while unfinished

    def test_progress_turns_into_success_in_place(self):
        q = t.Queue()
        q.add({"kind": "progress", "id": "pull", "title": "Downloading games", "progress": 0.6}, 0)
        q.tick(0)
        q.add({"kind": "success", "id": "pull", "title": "Library updated", "detail": "2 new games fetched from RomM"}, 10)
        (toast, _, left), = q.tick(10)
        self.assertEqual((toast["kind"], toast["title"]), ("success", "Library updated"))
        self.assertAlmostEqual(left, t.SECONDS["success"])
        self.assertEqual(q.tick(10 + t.SECONDS["success"] + 0.1), [])

    def test_a_success_is_always_the_checkmark(self):
        q = t.Queue()
        q.add({"kind": "progress", "id": "pull", "icon": "download", "title": "Downloading games"}, 0)
        q.tick(0)
        q.add({"kind": "success", "id": "pull", "title": "Library updated"}, 1)
        (toast, _, _), = q.tick(1)
        self.assertEqual(t.icon_name(toast), "check")
        self.assertEqual(t.icon_name({"kind": "success", "icon": "save"}), "check")
        self.assertEqual(t.icon_name({"kind": "progress"}), "download")
        self.assertEqual(t.icon_name({"kind": "notice", "icon": "save"}), "save")
        self.assertIn("check", t.ICONS)
        self.assertEqual(t.icon_name({"kind": "notice", "icon": "music"}), "music")
        self.assertIn("music", t.ICONS)

    def test_alerts_and_achievements_go_ahead_of_waiting_notices(self):
        q = t.Queue(slots=1)
        q.add({"kind": "notice", "title": "first"}, 0)
        q.tick(0)
        q.add({"kind": "notice", "title": "n1"}, 0)
        q.add({"kind": "notice", "title": "n2"}, 0)
        q.add({"kind": "alert", "title": "battery"}, 0)
        q.add({"kind": "achievement", "title": "unlock"}, 0)
        self.assertEqual([w["title"] for w in q.waiting], ["battery", "unlock", "n1", "n2"])

    def test_a_forgotten_progress_toast_goes(self):
        q = t.Queue()
        q.add({"kind": "progress", "id": "x", "title": "Stuck"}, 0)
        self.assertTrue(q.tick(100))
        self.assertEqual(q.tick(t.STALE_PROGRESS + 1), [])

    def test_waiting_progress_is_replaced_not_repeated(self):
        q = t.Queue(slots=1)
        q.add({"kind": "notice", "title": "first"}, 0)
        q.tick(0)
        q.add({"kind": "progress", "id": "p", "title": "1"}, 0)
        q.add({"kind": "progress", "id": "p", "title": "2"}, 0)
        self.assertEqual([w["title"] for w in q.waiting], ["2"])

    def test_hidden_kinds_and_unknown_kinds(self):
        q = t.Queue(hide=["progress"])
        self.assertFalse(q.add({"kind": "progress", "title": "x"}, 0))
        self.assertTrue(q.add({"kind": "sparkles", "title": "y"}, 0))
        self.assertEqual(q.tick(0)[0][0]["kind"], "notice")


class Stacking(unittest.TestCase):
    def test_up_from_the_bottom_down_from_the_top(self):
        screen, sizes = (1920, 1080), [(500, 100), (500, 150), (500, 80)]
        self.assertEqual(t.layout("bottom-right", screen, sizes, 40, 16),
                         [(1380, 892), (1380, 726), (1380, 630)])
        self.assertEqual(t.layout("top-left", screen, sizes, 40, 16),
                         [(40, 40), (40, 156), (40, 322)])
        self.assertEqual(t.layout("top-left", screen, [], 40, 16), [])


class Notifications(unittest.TestCase):
    def test_markup_stripped(self):
        self.assertEqual(t.strip_markup("<b>Cyberpunk</b> &amp; more"), "Cyberpunk & more")

    def test_a_plain_notification(self):
        self.assertEqual(t.from_notification("Heroic", 0, "", "Cyberpunk 2077", "Installed", {}, 7),
                         {"kind": "notice", "title": "Cyberpunk 2077", "detail": "Installed", "id": "fdo-7"})

    def test_critical_is_an_alert_and_value_is_progress(self):
        self.assertEqual(t.from_notification("x", 0, "", "Failed", "", {"urgency": ("y", 2)}, 1)["kind"], "alert")
        p = t.from_notification("x", 3, "", "Downloading", "", {"value": ("i", 40)}, 9)
        self.assertEqual((p["kind"], p["progress"], p["done"], p["id"]), ("progress", 0.4, False, "fdo-3"))

    def test_an_image_on_the_box_is_the_icon(self):
        with tempfile.NamedTemporaryFile(suffix=".png") as f:
            self.assertEqual(t.from_notification("x", 0, "file://" + f.name, "Hi", "", {}, 1)["icon"], f.name)
        self.assertNotIn("icon", t.from_notification("x", 0, "dialog-information", "Hi", "", {}, 1))


class Controllers(unittest.TestCase):
    def test_pads_and_batteries_from_sys(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            hid = root / "devices/hid0"
            (hid / "input/input5").mkdir(parents=True)
            (hid / "input/input5/name").write_text("Xbox Wireless Controller\n")
            (root / "class/input").mkdir(parents=True)
            (root / "class/input/js0").mkdir()
            os.symlink(hid / "input/input5", root / "class/input/js0/device")
            ps = root / "class/power_supply/xpadneo_battery"
            ps.mkdir(parents=True)
            (ps / "scope").write_text("Device\n")
            (ps / "capacity").write_text("15\n")
            os.symlink(hid, ps / "device")
            laptop = root / "class/power_supply/BAT0"
            laptop.mkdir()
            (laptop / "scope").write_text("System\n")
            # A DualSense: its motion sensors are a joystick too, and count
            # as the same controller.
            sense = root / "devices/uhid/0005:054C:0CE6.000E"
            for n, name in ((22, "DualSense Wireless Controller Motion Sensors"), (21, "DualSense Wireless Controller")):
                (sense / f"input/input{n}").mkdir(parents=True)
                (sense / f"input/input{n}/name").write_text(name + "\n")
                (root / f"class/input/js{n}").mkdir()
                os.symlink(sense / f"input/input{n}", root / f"class/input/js{n}/device")
            pads = t.connected_pads(root / "class")
            self.assertEqual(sorted(pads.values()), ["DualSense Wireless Controller", "Xbox Wireless Controller"])
            self.assertEqual(list(t.pad_batteries(root / "class").values()), [("Xbox Wireless Controller", 15)])
            # The menu: each pad with its own battery, or None.
            self.assertEqual(sorted(t.pad_status(root / "class")),
                             [("DualSense Wireless Controller", None), ("Xbox Wireless Controller", 15)])

    def test_connected_and_disconnected(self):
        a = {"/d/1": "8BitDo Ultimate 2"}
        b = {"/d/2": "Xbox Wireless Controller"}
        self.assertEqual([(x["kind"], x["title"], x["detail"]) for x in t.pad_changes(a, b)],
                         [("notice", "Controller connected", "Xbox Wireless Controller has connected"),
                          ("notice", "Controller disconnected", "8BitDo Ultimate 2 has disconnected")])

    def test_low_battery_once_until_charged(self):
        warned = set()
        self.assertEqual(len(t.battery_changes(warned, {"x": ("Pad", 18)})), 1)
        self.assertEqual(t.battery_changes(warned, {"x": ("Pad", 12)}), [])
        t.battery_changes(warned, {"x": ("Pad", 80)})
        self.assertEqual(len(t.battery_changes(warned, {"x": ("Pad", 19)})), 1)


class GuideMenu(unittest.TestCase):
    def test_in_a_game(self):
        menu = t.Menu()
        self.assertEqual(menu.command("down", True), {"open": False})   # nothing until it's open
        self.assertEqual(menu.command("open", True), {"open": True})
        self.assertEqual(menu.items, ["Resume", "Quit game"])
        menu.command("up", True)
        self.assertEqual(menu.sel, 0)
        for _ in range(3):
            menu.command("down", True)
        self.assertEqual(menu.sel, 1)

    def test_quit_asks_first(self):
        menu = t.Menu()
        menu.command("open", True)
        menu.command("down", True)
        self.assertEqual(menu.command("select", True), {"open": True})
        self.assertEqual((menu.view, menu.items, menu.sel), ("confirm", ["Cancel", "Quit"], 0))
        menu.command("select", True)   # Cancel: back on Quit game
        self.assertEqual((menu.view, menu.items[menu.sel]), ("main", "Quit game"))
        menu.command("select", True)
        menu.command("back", True)     # B backs out of the question, not the menu
        self.assertEqual((menu.open, menu.view), (True, "main"))
        menu.command("select", True)
        menu.command("down", True)
        # Quitting presses nothing for the game.
        self.assertEqual(menu.command("select", True), {"open": False, "do": "quit"})

    def test_modes(self):
        menu = t.Menu()
        # An emulator, an offline game: stopped while the menu is open.
        menu.command("open", True, mode="freeze")
        self.assertEqual(menu.note, "Game paused")
        self.assertEqual(menu.command("select", True), {"open": False})
        # An online game: left running, pads taken; nothing pressed for it.
        menu.command("open", True, mode="block")
        self.assertEqual(menu.note, "The game keeps running")
        self.assertEqual(menu.command("back", True), {"open": False})
        # Big Picture or the voice client: no note.
        menu.command("open", True, pausable=False)
        self.assertEqual(menu.note, "")
        # Out of a game, nothing to say.
        menu.command("open", False)
        self.assertEqual((menu.items, menu.note), (["Close"], ""))

    def test_back_and_close(self):
        menu = t.Menu()
        for cmd in ("back", "close", "select"):
            menu.command("open", False)
            self.assertEqual(menu.command(cmd, False), {"open": False})
        menu.command("open", True)
        menu.command("down", True)
        menu.command("select", True)
        self.assertEqual(menu.command("close", True), {"open": False})   # Guide closes from anywhere

    def test_recording(self):
        menu = t.Menu(recordings=True)
        menu.command("open", True)
        # Record first, as a button of its own; the menu opens on Resume.
        self.assertEqual(menu.items, ["Start recording", "Resume", "Quit game"])
        self.assertEqual(menu.items[menu.sel], "Resume")
        menu.command("up", True)
        self.assertEqual(menu.command("select", True), {"open": False, "do": "record"})
        # While one's under way, the same place stops it.
        menu.command("open", True, recording=True)
        self.assertEqual(menu.items, ["Stop recording", "Resume", "Quit game"])
        menu.command("up", True)
        self.assertEqual(menu.command("select", True), {"open": False, "do": "stop-recording"})
        # Out of a game too (the menu, Kodi), opening on Close.
        menu.command("open", False)
        self.assertEqual((menu.items, menu.items[menu.sel]), (["Start recording", "Close"], "Close"))
        # Quit game is still one down from Resume, and its question comes back to it.
        menu.command("open", True)
        menu.command("down", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")
        menu.command("select", True)
        menu.command("back", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")

    def test_voice(self):
        # Only when the console has voice chat and this session's client is running.
        menu = t.Menu(power_off=True)
        menu.command("open", True, voice_up=True)
        self.assertNotIn("Discord", menu.items)
        menu = t.Menu(power_off=True, voice=True)
        menu.command("open", True)
        self.assertNotIn("Discord", menu.items)
        # On the top row, in a game and out of one; still opens on Resume or Close.
        menu.command("open", True, voice_up=True)
        self.assertEqual(menu.items, ["Discord", "Resume", "Quit game", "Power off"])
        self.assertEqual(menu.items[menu.sel], "Resume")
        menu.command("up", True)
        self.assertEqual(menu.command("select", True), {"open": False, "do": "voice"})
        menu.command("open", False, voice_up=True)
        self.assertEqual((menu.items, menu.items[menu.sel]), (["Discord", "Close", "Power off"], "Close"))
        # Guide over the client lowers it instead of opening the menu.
        self.assertEqual(menu.command("open", True, voice_up=True, voice_shown=True),
                         {"open": False, "do": "voice-hide"})
        self.assertFalse(menu.open)

    def test_voice_beside_record(self):
        # Record and Discord side by side: left and right between them,
        # up from Resume to Record, down from either to Resume.
        menu = t.Menu(recordings=True, voice=True)
        menu.command("open", True, voice_up=True)
        self.assertEqual(menu.items, ["Start recording", "Discord", "Resume", "Quit game"])
        self.assertEqual(menu.row(), 2)
        menu.command("up", True)
        self.assertEqual(menu.items[menu.sel], "Start recording")
        menu.command("left", True)
        self.assertEqual(menu.items[menu.sel], "Start recording")
        menu.command("right", True)
        self.assertEqual(menu.items[menu.sel], "Discord")
        menu.command("right", True)
        menu.command("up", True)
        self.assertEqual(menu.items[menu.sel], "Discord")
        menu.command("down", True)
        self.assertEqual(menu.items[menu.sel], "Resume")
        menu.command("down", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")
        # Left and right do nothing off the row.
        menu.command("right", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")
        menu.command("up", True)
        menu.command("up", True)
        menu.command("right", True)
        self.assertEqual(menu.command("select", True), {"open": False, "do": "voice"})

    def test_voice_running_and_shown(self):
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            self.assertFalse(t.voice_running(run))
            (run / "famidrive-voice.pid").write_text(f"{os.getpid()}\n")
            self.assertTrue(t.voice_running(run))
            (run / "famidrive-voice.pid").write_text("not a pid")
            self.assertFalse(t.voice_running(run))
            self.assertFalse(t.voice_shown(run))
            (run / "famidrive-voice.shown").touch()
            self.assertTrue(t.voice_shown(run))

    def test_session_status(self):
        # What famidrive-api reads through the shared socket (#284).
        with tempfile.TemporaryDirectory() as d:
            run = Path(d)
            self.assertEqual(t.session_status("alice", run)["game"], None)
            self.assertFalse(t.session_status("alice", run)["inGame"])
            (run / "famidrive-game.pgid").write_text("123\n")
            (run / "famidrive-game.rom").write_text("snes\n/roms/snes/Some Game (USA).sfc\n")
            (run / "famidrive-voice.shown").touch()
            status = t.session_status("alice", run)
            self.assertEqual((status["player"], status["inGame"]), ("alice", True))
            self.assertEqual(status["game"], {"system": "snes", "rom": "/roms/snes/Some Game (USA).sfc"})
            self.assertEqual(status["voice"], {"running": False, "shown": True})
            json.dumps(status)

    def test_power_off(self):
        # Off unless the box gives a command for it (not on "Who's playing?").
        menu = t.Menu()
        menu.command("open", True)
        self.assertNotIn("Power off", menu.items)
        menu = t.Menu(recordings=True, power_off=True)
        # Last, in a game and out of one; the menu still opens on Resume or Close.
        menu.command("open", True)
        self.assertEqual(menu.items, ["Start recording", "Resume", "Quit game", "Power off"])
        self.assertEqual(menu.items[menu.sel], "Resume")
        menu.command("open", False)
        self.assertEqual((menu.items, menu.items[menu.sel]), (["Start recording", "Close", "Power off"], "Close"))
        # A asks first, on Cancel; Cancel and B both come back to Power off.
        menu.command("down", True)
        self.assertEqual(menu.command("select", False), {"open": True})
        self.assertEqual((menu.view, menu.asking, menu.items, menu.sel), ("confirm", "Power off", ["Cancel", "Power off"], 0))
        menu.command("select", False)
        self.assertEqual((menu.view, menu.items[menu.sel]), ("main", "Power off"))
        menu.command("select", False)
        menu.command("back", False)
        self.assertEqual((menu.open, menu.view, menu.items[menu.sel]), (True, "main", "Power off"))
        menu.command("select", False)
        menu.command("down", False)
        self.assertEqual(menu.command("select", False), {"open": False, "do": "power-off"})
        # Quit game's question still comes back to Quit game, and still quits.
        menu.command("open", True)
        menu.command("down", True)
        menu.command("select", True)
        self.assertEqual((menu.asking, menu.items), ("Quit game", ["Cancel", "Quit"]))
        menu.command("back", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")
        menu.command("select", True)
        menu.command("down", True)
        self.assertEqual(menu.command("select", True), {"open": False, "do": "quit"})

    def test_manual(self):
        menu = t.Menu(recordings=True)
        # Only for a game with one, below Resume.
        menu.command("open", True)
        self.assertNotIn("Manual", menu.items)
        menu.command("open", False, manual="/m.pdf")
        self.assertEqual(menu.items, ["Start recording", "Close"])
        menu.command("open", True, mode="freeze", manual="/m.pdf")
        self.assertEqual(menu.items, ["Start recording", "Resume", "Manual", "Quit game"])
        menu.command("down", True)
        self.assertEqual(menu.command("select", True), {"open": True})   # the game stays paused
        self.assertEqual((menu.view, menu.reader.path, menu.reader.page), ("manual", "/m.pdf", 0))
        menu.reader.pages = 3
        for _ in range(4):
            menu.command("right", True)
        self.assertEqual(menu.reader.page, 2)                 # not past the last
        # B goes back to the menu, on Manual; it opens again at the start.
        menu.command("back", True)
        self.assertEqual((menu.open, menu.view, menu.items[menu.sel]), (True, "main", "Manual"))
        menu.command("select", True)
        self.assertEqual(menu.reader.page, 0)
        # Guide closes it all, from the manual too.
        self.assertEqual(menu.command("close", True), {"open": False})
        # Quit game is still one down from Manual.
        menu.command("open", True, manual="/m.pdf")
        menu.command("down", True)
        menu.command("down", True)
        self.assertEqual(menu.items[menu.sel], "Quit game")

    def test_reading_a_manual_like_esdes_viewer(self):
        r = t.Reader("/m.pdf")
        r.command("right")                     # before the page count is known: one on
        self.assertEqual(r.page, 1)
        r.pages = 10
        r.command("left")
        r.command("left")
        self.assertEqual(r.page, 0)
        r.command("rt")
        self.assertEqual(r.page, 9)
        # The shoulders zoom; zoomed in, the d-pad moves around the page.
        r.command("rb")
        r.command("rb")
        self.assertEqual(t.Reader.ZOOMS[r.zoom], 2.0)
        r.command("right")
        r.command("down")
        self.assertEqual((r.page, r.x, r.y), (9, 0.75, 0.25))
        for _ in range(9):
            r.command("rb")
            r.command("up")
        self.assertEqual((t.Reader.ZOOMS[r.zoom], r.y), (2.5, 0.0))
        # A trigger goes to the first or last page, zoomed back out.
        r.command("lt")
        self.assertEqual((r.page, r.zoom, r.x, r.y), (0, 0, 0.5, 0.0))
        r.command("rb")
        r.command("lb")
        r.command("right")
        self.assertEqual(r.page, 1)            # zoomed out: the page again

    def test_the_running_games_manual_where_esde_keeps_it(self):
        with tempfile.TemporaryDirectory() as d:
            home, run = Path(d) / "home", Path(d) / "run"
            run.mkdir()
            self.assertIsNone(t.manual_for(home, run))    # no game
            roms = home / "ROMs"
            (roms / "gc").mkdir(parents=True)
            manuals = home / "ES-DE/downloaded_media/gc/manuals"
            manuals.mkdir(parents=True)
            (run / "famidrive-game.rom").write_text(f"gc\n{roms}/gc/Mario Party 4.iso\n")
            self.assertIsNone(t.manual_for(home, run))    # no manual
            (manuals / "Mario Party 4.pdf").write_bytes(b"%PDF")
            self.assertEqual(t.manual_for(home, run), manuals / "Mario Party 4.pdf")
            # A game in a subfolder; and folders the player moved in ES-DE.
            settings = home / "ES-DE/settings/es_settings.xml"
            settings.parent.mkdir(parents=True)
            settings.write_text('<string name="ROMDirectory" value="~/Games" />\n'
                                '<string name="MediaDirectory" value="/media/es" />\n')
            (run / "famidrive-game.rom").write_text(f"gc\n{home}/Games/gc/Hacks/Melee 20XX.iso\n")
            self.assertIsNone(t.manual_for(home, run))    # nothing in /media/es
            settings.write_text(f'<string name="ROMDirectory" value="~/Games" />\n'
                                f'<string name="MediaDirectory" value="{d}/media" />\n')
            pdf = Path(d) / "media/gc/manuals/Hacks/Melee 20XX.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF")
            self.assertEqual(t.manual_for(home, run), pdf)
            # A game outside the system's folder isn't one ES-DE has media for.
            (run / "famidrive-game.rom").write_text("gc\n/elsewhere/Melee 20XX.iso\n")
            self.assertIsNone(t.manual_for(home, run))

    def test_a_page_from_pdftoppm(self):
        self.assertEqual(t.ppm(b"P6\n2 1\n255\n" + bytes(range(6))), (2, 1, bytes(range(6))))
        self.assertIsNone(t.ppm(b"P6\n2 1\n255\n" + bytes(5)))     # cut short
        self.assertIsNone(t.ppm(b""))                                 # pdftoppm failed

    def test_no_recording_without_recordings(self):
        menu = t.Menu()
        menu.command("open", True, recording=True)
        self.assertNotIn("Stop recording", menu.items)

    def test_recording_is_the_recorders_state_file(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ)
            os.environ["XDG_RUNTIME_DIR"] = d
            try:
                self.assertFalse(t.recording())
                (Path(d) / "famidrive-record.json").write_text('{"pid": %d, "path": "/x.mp4"}' % os.getpid())
                self.assertTrue(t.recording())
                (Path(d) / "famidrive-record.json").write_text('{"pid": 999999999}')
                self.assertFalse(t.recording())
            finally:
                os.environ.clear()
                os.environ.update(env)

    def test_how_long_its_been_recording(self):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ)
            os.environ["XDG_RUNTIME_DIR"] = d
            try:
                self.assertIsNone(t.recording_since())
                state = Path(d) / "famidrive-record.json"
                state.write_text('{"pid": %d, "path": "/x.mp4", "started": 1000.5}' % os.getpid())
                self.assertEqual(t.recording_since(), 1000.5)
                state.write_text('{"pid": %d, "path": "/x.mp4"}' % os.getpid())   # from before it said
                self.assertEqual(t.recording_since(), state.stat().st_mtime)
            finally:
                os.environ.clear()
                os.environ.update(env)
        self.assertEqual([t.elapsed(x) for x in (0, 42.9, 62, 3723, -1)], ["0:00", "0:42", "1:02", "1:02:03", "0:00"])

    def test_the_dot_beside_stop_pulses_once_a_second(self):
        self.assertEqual([t.pulse(x) for x in (0, 0.4, 0.5, 0.9, 1.0, 1.7)], [1.0, 1.0, 0.35, 0.35, 1.0, 0.35])
        self.assertIn("record", t.ICONS)   # for the toast as it starts


class Look(unittest.TestCase):
    def test_opaque(self):
        self.assertEqual(t.opaque((10, 20, 30, 100)), (10, 20, 30, 150))
        self.assertEqual(t.opaque((10, 20, 30, 238)), (10, 20, 30, 255))

    def test_slide_eases_out(self):
        self.assertEqual((t.ease_out(0), t.ease_out(1), t.ease_out(2)), (0, 1, 1))
        steps = [t.ease_out((k + 1) / 10) - t.ease_out(k / 10) for k in range(10)]
        self.assertTrue(all(a > b > 0 for a, b in zip(steps, steps[1:])))   # slowing, never back


class Sockets(unittest.TestCase):
    def test_a_live_socket_is_left_alone_and_a_dead_one_replaced(self):
        import socket
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "x.sock"
            first = t.listen(path, 0o600)
            self.assertIsNotNone(first)
            self.assertIsNone(t.listen(path, 0o600))   # live: not taken over
            first.close()                               # dead file left behind
            second = t.listen(path, 0o600)
            self.assertIsNotNone(second)
            t.release([(path, os.stat(path).st_ino)])
            self.assertFalse(path.exists())
            second.close()
            del socket


class Sending(unittest.TestCase):
    def test_arguments(self):
        self.assertEqual(t.parse_send(["--kind", "progress", "--id", "p", "--progress", "1.5", "Pulling", "2", "of", "5"]),
                         {"kind": "progress", "id": "p", "progress": 1.0, "title": "Pulling", "detail": "2 of 5"})
        with self.assertRaises(SystemExit):
            t.parse_send(["--done"])

    def test_outside_a_session_it_reaches_the_tv_through_the_shared_folder(self):
        import socket
        import threading
        with tempfile.TemporaryDirectory() as d:
            shared = Path(d) / "shared"
            shared.mkdir()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            srv.bind(str(shared / "alice.sock"))
            srv.listen(1)
            got = []

            def accept():
                conn, _ = srv.accept()
                with conn:
                    got.append(conn.recv(65536))
            th = threading.Thread(target=accept)
            th.start()
            old_shared, old_env = t.SHARED, os.environ.get("XDG_RUNTIME_DIR")
            t.SHARED = shared
            os.environ["XDG_RUNTIME_DIR"] = str(Path(d) / "no-session")
            try:
                t.send({"kind": "progress", "title": "Downloading games"})
            finally:
                t.SHARED = old_shared
                if old_env is None:
                    os.environ.pop("XDG_RUNTIME_DIR", None)
                else:
                    os.environ["XDG_RUNTIME_DIR"] = old_env
            th.join(5)
            srv.close()
            self.assertIn(b"Downloading games", got[0])

    def test_no_daemon_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, str(SCRIPT), "Hello"], capture_output=True, text=True,
                               env={**os.environ, "XDG_RUNTIME_DIR": d})
        self.assertEqual(r.returncode, 0)
        self.assertIn("no toast daemon", r.stderr)


if __name__ == "__main__":
    unittest.main()
