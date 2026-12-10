"""famidrive-ryujinx: Ryujinx (Ryubing) for the Switch games that need it.

    famidrive-ryujinx setup SPEC            before each Ryujinx launch
    famidrive-ryujinx game TITLE_ID ROM     the game's newest update and its DLC, from beside it
    famidrive-ryujinx save-in TITLE_ID      Eden's save -> Ryujinx's
    famidrive-ryujinx save-out TITLE_ID     Ryujinx's save -> Eden's

Every other Switch game runs in Eden, and Eden's save folder stays the
one RomM syncs from. A game run in Ryujinx (HewDraw Remix's Smash
Ultimate: its Skyline plugins don't run in Eden) is bridged through it:
its save is copied into Ryujinx before the game and back after, so the
same save follows the player whichever emulator runs it.

SPEC (JSON): {"root": Ryujinx's data folder, "library": the library's
Switch folder, "faceButtons": "labels" | "positions", "edenKeys": the
player's Eden keys folder, "edenFirmware": Eden's installed firmware, "defaults": a full
Config.json to start from, "ryujinx": the Ryujinx package, whose own
libSDL2 is used to see the controllers}. Paths may start with ~.
"""

import ctypes
import json
import os
import re
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import NotRequired, TypedDict

# Ryujinx's own files (Config.json), kept as they are apart from our keys.
type JSON = dict[str, JSON] | list[JSON] | str | int | float | bool | None
type JSONObject = dict[str, JSON]


class Spec(TypedDict):
    """SPEC, above."""
    library: str
    faceButtons: str
    edenKeys: str
    edenFirmware: str
    defaults: str
    ryujinx: NotRequired[str | None]
    sdl: NotRequired[str | None]


class AgentNca(TypedDict):
    """One content NCA in a DLC, as `romm-agent switch-dlc` lists it."""
    name: str
    title_id: str


class AgentDlc(TypedDict):
    path: str
    ncas: list[AgentNca]


class DlcNca(TypedDict):
    path: str
    title_id: int
    is_enabled: bool


class Dlc(TypedDict):
    """One NSP in Ryujinx's dlc.json."""
    path: str
    dlc_nca_list: list[DlcNca]


class SaveState(TypedDict):
    existed: bool


ROOT = Path.home() / ".config/Ryujinx"
STATE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "famidrive-ryujinx.json"
PLAYERS = 8


# ---------------------------------------------------------------- settings

def locked(spec: Spec) -> JSONObject:
    """The Config.json keys FamiDrive sets. Everything else stays the
    player's (and Ryujinx's)."""
    return {
        # Updates and DLC from RomM, beside each game in the library.
        "game_dirs": [spec["library"]],
        "autoload_dirs": [spec["library"]],
        "start_fullscreen": True,
        "show_confirm_exit": False,
        "check_updates_on_start": False,
        "enable_discord_integration": False,
        "show_console": False,
        "hide_cursor": 2,               # always
        "docked_mode": True,
        "enable_keyboard": False,
        "remember_window_state": False,
    }


def gamepads(sdl_path: str) -> list[tuple[str, str]]:
    """Connected gamepads as Ryujinx names them: "<n>-<SDL GUID as a .NET
    Guid, its first 4 digits (SDL's name checksum) zeroed>", n counting
    up for a second pad of the same model, in SDL's device order
    (Ryujinx.Input.SDL2's GenerateGamepadId). Read from Ryubing 1.3.3's
    own code on 2026-10-07: with the checksum left in, no pad matched."""
    class Guid(ctypes.Structure):
        _fields_ = [("data", ctypes.c_uint8 * 16)]
    try:
        sdl = ctypes.CDLL(sdl_path)
    except OSError:
        return []
    sdl.SDL_JoystickGetDeviceGUID.restype = Guid
    sdl.SDL_JoystickGetDeviceGUID.argtypes = [ctypes.c_int]
    sdl.SDL_JoystickNameForIndex.restype = ctypes.c_char_p
    sdl.SDL_JoystickNameForIndex.argtypes = [ctypes.c_int]
    if sdl.SDL_Init(0x200) != 0:        # SDL_INIT_JOYSTICK
        return []
    try:
        ids: list[str] = []
        out: list[tuple[str, str]] = []
        for i in range(sdl.SDL_NumJoysticks()):
            raw = bytes(sdl.SDL_JoystickGetDeviceGUID(i).data)
            if raw == bytes(16):
                continue
            guid = str(uuid.UUID(bytes_le=raw))     # .NET's Guid(byte[]) layout
            guid = "0000" + guid[4:]
            n = 0
            while f"{n}-{guid}" in ids:
                n += 1
            ids.append(f"{n}-{guid}")
            name = (sdl.SDL_JoystickNameForIndex(i) or b"").decode(errors="replace")
            out.append((ids[-1], name))
        return out
    finally:
        sdl.SDL_Quit()


def pad_config(pad_id: str, name: str, player: int, face: str) -> JSONObject:
    """Ryujinx's own default for a gamepad (InputViewModel's
    LoadDefaultConfiguration), with A/B/X/Y by FamiDrive's faceButtons:
    "labels" keeps the pad's printed letters, "positions" the Switch's
    places (Ryujinx's own default for non-Nintendo pads)."""
    swap = face == "positions" and "Nintendo" not in name
    return {
        "left_joycon_stick": {"joystick": "Left", "invert_stick_x": False, "invert_stick_y": False,
                              "rotate90_cw": False, "stick_button": "LeftStick"},
        "right_joycon_stick": {"joystick": "Right", "invert_stick_x": False, "invert_stick_y": False,
                               "rotate90_cw": False, "stick_button": "RightStick"},
        "deadzone_left": 0.1, "deadzone_right": 0.1, "range_left": 1.0, "range_right": 1.0,
        "trigger_threshold": 0.5,
        "motion": {"motion_backend": "GamepadDriver", "sensitivity": 100, "gyro_deadzone": 1,
                   "enable_motion": True},
        "rumble": {"strong_rumble": 1.0, "weak_rumble": 1.0, "enable_rumble": True},
        "left_joycon": {"button_minus": "Minus", "button_l": "LeftShoulder", "button_zl": "LeftTrigger",
                        "button_sl": "Unbound", "button_sr": "Unbound", "dpad_up": "DpadUp",
                        "dpad_down": "DpadDown", "dpad_left": "DpadLeft", "dpad_right": "DpadRight"},
        "right_joycon": {"button_plus": "Plus", "button_r": "RightShoulder", "button_zr": "RightTrigger",
                         "button_sl": "Unbound", "button_sr": "Unbound",
                         "button_x": "Y" if swap else "X", "button_b": "A" if swap else "B",
                         "button_y": "X" if swap else "Y", "button_a": "B" if swap else "A"},
        "version": 1,
        "backend": "GamepadSDL2",
        "id": pad_id,
        "name": name,
        "controller_type": "ProController",
        "player_index": f"Player{player}",
    }


def write_config(spec: Spec, pads: list[tuple[str, str]]) -> None:
    cfg_file = ROOT / "Config.json"
    cfg: JSONObject
    try:
        cfg = json.loads(cfg_file.read_text())
    except (OSError, ValueError):
        cfg = json.loads(Path(spec["defaults"]).read_text())
    cfg.update(locked(spec))
    # The pads connected now, player 1 first. Without any, Ryujinx's own
    # list stays (it may be a player's hand-made one).
    if pads:
        cfg["input_config"] = [pad_config(pid, name, i + 1, spec["faceButtons"])
                               for i, (pid, name) in enumerate(pads[:PLAYERS])]
    ROOT.mkdir(parents=True, exist_ok=True)
    tmp = cfg_file.with_name("Config.json.part")
    tmp.write_text(json.dumps(cfg, indent=2))
    tmp.replace(cfg_file)


def copy_keys(spec: Spec) -> None:
    dest = ROOT / "system"
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("prod.keys", "title.keys"):
        src = Path(spec["edenKeys"]).expanduser() / name
        if src.is_file() and (not (dest / name).exists() or (dest / name).read_bytes() != src.read_bytes()):
            shutil.copyfile(src, dest / name)


def link_firmware(spec: Spec) -> None:
    """Eden's installed firmware, in Ryujinx's layout: each NCA as
    registered/<name>.nca/00. Hard links where they can be (the same
    disk), so it costs no space. Any NCA Ryujinx is missing is added,
    not just into an empty folder: found on the first console 2026-10-07,
    Ryujinx had already put one file there, so no firmware was linked
    and the game ran without it."""
    src = Path(spec["edenFirmware"]).expanduser()
    dest = ROOT / "bis/system/Contents/registered"
    if not src.is_dir():
        return
    for nca in src.glob("*.nca"):
        # Eden keeps them the same way (a folder per NCA, its data in 00,
        # 01, ...), or as a plain file in older versions.
        parts = sorted(p for p in nca.iterdir() if p.is_file()) if nca.is_dir() else [nca]
        for i, part in enumerate(parts):
            out = dest / nca.name / (part.name if nca.is_dir() else f"{i:02d}")
            if out.exists():
                continue
            out.parent.mkdir(parents=True, exist_ok=True)
            try:
                os.link(part, out)
            except OSError:
                shutil.copyfile(part, out)


def ryujinx_sdl(package: str | None) -> str | None:
    """The libSDL2 Ryujinx loads: its own, shipped inside it
    (lib/ryubing/runtimes/linux-x64/native in Ryubing 1.3.3). Found on
    the first console 2026-10-07: the system's SDL (sdl2-compat) sees the
    controllers differently, and inside the TV's session not at all."""
    found = sorted(Path(package).glob("lib/*/runtimes/linux-x64/native/libSDL2*.so*")) if package else []
    return str(found[0]) if found else None


def cmd_setup(spec_json: str) -> None:
    spec: Spec = json.loads(spec_json)
    sdl = spec.get("sdl") or ryujinx_sdl(spec.get("ryujinx"))
    write_config(spec, gamepads(sdl) if sdl else [])
    copy_keys(spec)
    link_firmware(spec)


def version_key(path: Path) -> tuple[int, ...]:
    """An update file's version, from the numbers in its name
    ("Game - 13.0.2.nsp", "Game [v1900544].nsp"), for picking the newest."""
    nums = re.findall(r"\d+", re.sub(r"\[[0-9A-Fa-f]{16}\]", "", path.stem))
    return tuple(int(n) for n in nums[-3:]) if nums else ()


def cmd_game(tid: str, rom: str) -> None:
    """The update Ryujinx runs the game with: the newest in the update/
    folder beside it in the library (RomM's update/ files), written to
    Ryujinx's games/<title ID>/updates.json. Ryujinx only finds updates
    itself when it scans its game list, which --no-gui skips. Found on
    the first console 2026-10-07: Smash ran as v1.0.0 and HewDraw Remix
    crashed."""
    folder = Path(rom).resolve().parent / "update"
    updates = sorted((p for p in folder.glob("*.nsp") if p.is_file()), key=version_key)
    if updates:
        write_json(ROOT / "games" / tid.lower() / "updates.json",
                   {"selected": str(updates[-1]), "paths": [str(p) for p in updates]})
    dlc = game_dlc(rom)
    if dlc is not None:
        write_json(ROOT / "games" / tid.lower() / "dlc.json", dlc)


def game_dlc(rom: str) -> list[Dlc] | None:
    """The game's DLC (the dlc/ folder beside it in the library) as
    Ryujinx's dlc.json lists it: each NSP, with its content NCAs by their
    path inside it and title ID, all on. The RomM agent reads them, with
    the player's Eden keys. None when it can't (no agent, no keys).
    Found on the first console 2026-10-07: Smash in Ryujinx had none of its
    DLC, which Eden finds by itself."""
    try:
        r = subprocess.run(["romm-agent", "switch-dlc", rom], capture_output=True, text=True, check=True)
        found: list[AgentDlc] = json.loads(r.stdout)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None
    return [{"path": c["path"],
             "dlc_nca_list": [{"path": "/" + n["name"], "title_id": int(n["title_id"], 16), "is_enabled": True}
                              for n in c["ncas"]]}
            for c in found]


def write_json(path: Path, value: object) -> None:
    try:
        if json.loads(path.read_text()) == value:
            return
    except (OSError, ValueError):
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2))


# ---------------------------------------------------------------- saves

def ryujinx_save(tid: str) -> Path | None:
    """Ryujinx's save folder for a game, or None. Saves are numbered
    folders under bis/user/save/; each one's ExtraData0 starts with the
    title ID (little-endian). VERIFY on the first Ryujinx save."""
    want = int(tid, 16).to_bytes(8, "little")
    base = ROOT / "bis/user/save"
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        extra = d / "ExtraData0"
        try:
            if extra.is_file() and extra.read_bytes()[:8] == want:
                return d
        except OSError:
            pass
    return None


def eden_save(tid: str) -> Path | None:
    """Eden's folder for the game's save, from the RomM agent (which knows
    the player's Eden profile). None for a player without RomM."""
    try:
        r = subprocess.run(["romm-agent", "eden-save", tid], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return Path(r.stdout.strip()) if r.stdout.strip() else None


def replace_dir(src: Path, dest: Path) -> None:
    tmp = dest.with_name(dest.name + ".part")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=True)
    shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)


def load_state() -> dict[str, SaveState]:
    try:
        state: dict[str, SaveState] = json.loads(STATE.read_text())
        return state
    except (OSError, ValueError):
        return {}


def save_state(state: dict[str, SaveState]) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2))


def cmd_save_in(tid: str) -> None:
    tid = tid.upper()
    eden, ryu = eden_save(tid), ryujinx_save(tid)
    state = load_state()
    state[tid] = {"existed": ryu is not None}
    save_state(state)
    if eden is None or ryu is None or not eden.is_dir():
        return
    # 0 is the committed copy; Ryujinx makes the working copy (1) from it.
    replace_dir(eden, ryu / "0")
    shutil.rmtree(ryu / "1", ignore_errors=True)


def cmd_save_out(tid: str) -> None:
    tid = tid.upper()
    eden, ryu = eden_save(tid), ryujinx_save(tid)
    seen = load_state().get(tid)
    existed = seen["existed"] if seen else True
    if eden is None or ryu is None or not (ryu / "0").is_dir():
        return
    if not existed and eden.is_dir():
        # Ryujinx made this save on its first run of the game, so it's
        # new, not the player's. Theirs goes in for next time instead.
        print(f"famidrive-ryujinx: first run of {tid} in Ryujinx; your save is there from the next launch",
              file=sys.stderr)
        replace_dir(eden, ryu / "0")
        shutil.rmtree(ryu / "1", ignore_errors=True)
        return
    eden.parent.mkdir(parents=True, exist_ok=True)
    replace_dir(ryu / "0", eden)


def main() -> None:
    cmd, *args = sys.argv[1:] or ["help"]
    commands: dict[str, Callable[..., None]] = {"setup": cmd_setup, "game": cmd_game, "save-in": cmd_save_in, "save-out": cmd_save_out}
    if cmd not in commands:
        print(__doc__)
        sys.exit(64)
    commands[cmd](*args)


if __name__ == "__main__":
    main()
