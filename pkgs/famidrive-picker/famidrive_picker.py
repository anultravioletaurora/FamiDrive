"""famidrive-picker SPEC_JSON

"Who's playing?": the screen a console with more than one player starts on.
It runs as greetd's greeter, inside a gamescope of its own, and is the
whole login: pick a player and greetd starts their session (the same
FamiDrive session a one-player console autologins into). Quitting ES-DE
ends a session, and greetd brings this back.

SPEC_JSON (session.nix): {"players": [{"user", "displayName",
"isGuest", "avatar"}], "session": [command...], "last": file remembering
who played last, "avatars": the folder of RomM pictures, "theme": the
ES-DE theme's folder or null, "powerOff": the command that turns the console
off, or null}.

Each player shows as their picture, cut to a circle: the one set in
their config (avatar), or else the one their session last fetched from
RomM (avatars/<user>.png, .jpg, .webp or .gif), or else their initial.

Left and right (D-pad, stick or arrow keys) to choose, A, Start or Enter
to play. Down to Power Off, below the players. It draws in ES-DE's look, in the theme's own fonts, like
famidrive-status.
"""

import json
import os
import re
import socket
import struct
import subprocess
import sys
from pathlib import Path
from typing import NotRequired, TypedDict

os.environ.setdefault("SDL_VIDEODRIVER", "x11")   # gamescope's Xwayland
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame  # noqa: E402
from pygame._sdl2 import controller  # noqa: E402

# Art Book Next's OLED colors (colors.xml, "oled-original"): a black
# background, its help text and help bar.
WHITE = (255, 255, 255)
BLACK = (0, 0, 0)
DIM = (153, 153, 153)        # helpTextColor 999999
PANEL = (0, 0, 0, 238)       # helpBackgroundColor 000000ee
ERROR = (255, 140, 120)
# One color per player, in order; the guest is grey.
COLORS = [(214, 92, 120), (84, 140, 214), (96, 176, 120), (226, 160, 72),
          (150, 110, 210), (72, 178, 184), (210, 120, 72), (170, 170, 90)]
GUEST = (110, 110, 110)
STICK = 16000                # how far the stick goes before it counts


class Player(TypedDict):
    user: str
    displayName: str
    isGuest: bool
    avatar: NotRequired[str | None]


class Spec(TypedDict):
    """SPEC_JSON, above."""
    players: list[Player]
    session: list[str]
    last: str
    avatars: NotRequired[str | None]
    theme: NotRequired[str | None]
    powerOff: NotRequired[list[str] | None]


class Reply(TypedDict, total=False):
    """A greetd reply (greetd-ipc(7)): "success", "error" or "auth_message"."""
    type: str
    description: str
    auth_message_type: str
    auth_message: str


def log(msg: str) -> None:
    print(f"famidrive-picker: {msg}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- greetd
#
# greetd's IPC: each message is a 32-bit length (native byte order) and
# then that much JSON, over the socket in $GREETD_SOCK.

class Greetd:
    def __init__(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(os.environ["GREETD_SOCK"])

    def ask(self, msg: dict[str, str | list[str]]) -> Reply:
        data = json.dumps(msg).encode()
        self.sock.sendall(struct.pack("=I", len(data)) + data)
        size: int = struct.unpack("=I", self._read(4))[0]
        reply: Reply = json.loads(self._read(size))
        return reply

    def _read(self, n: int) -> bytes:
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("greetd closed the connection")
            buf += chunk
        return buf


def start(user: str, session: list[str]) -> str | None:
    """Log `user` in and hand greetd their session. Returns an error
    message, or None once greetd has it (then this should exit)."""
    if "GREETD_SOCK" not in os.environ:
        log(f"not under greetd; would start {session} as {user}")
        return None
    g = Greetd()
    reply = g.ask({"type": "create_session", "username": user})
    # Players need no password (session.nix's PAM rule). Anything that
    # still asks for one can't be answered from a controller.
    while reply.get("type") == "auth_message":
        if reply.get("auth_message_type") in ("info", "error"):
            log(f"PAM: {reply.get('auth_message')}")
            reply = g.ask({"type": "post_auth_message_response"})
        else:
            g.ask({"type": "cancel_session"})
            return "This player needs a password, which can't be typed here."
    if reply.get("type") != "success":
        g.ask({"type": "cancel_session"})
        return reply.get("description") or "greetd couldn't log in."
    reply = g.ask({"type": "start_session", "cmd": session, "env": []})
    if reply.get("type") != "success":
        g.ask({"type": "cancel_session"})
        return reply.get("description") or "greetd couldn't start the session."
    return None


# ---------------------------------------------------------------- drawing

def theme_fonts(theme: str | None) -> tuple[Path | None, Path | None]:
    """(regular, light) font files the theme uses for game names and for
    descriptions. Art Book Next names them in theme.xml's <variables> as
    fontRegular and fontLight; other themes fall back to ES-DE's default."""
    if not theme:
        return None, None
    try:
        text = (Path(theme) / "theme.xml").read_text(errors="replace")
    except OSError:
        return None, None
    names = dict(re.findall(r"<(font\w+)>([^<]+)</font\w+>", text))
    regular = names.get("fontRegular")
    light = names.get("fontLight", regular)
    return (Path(theme) / regular if regular else None), (Path(theme) / light if light else None)


def font(path: Path | None, size: int) -> pygame.font.Font:
    try:
        if path:
            return pygame.font.Font(str(path), size)
    except (FileNotFoundError, OSError):
        pass
    return pygame.font.Font(None, int(size * 1.3))


def avatar_file(player: Player, folder: str | None) -> Path | None:
    """The picture to show for a player, or None for their initial."""
    avatar = player.get("avatar")
    if avatar and Path(avatar).is_file():
        return Path(avatar)
    if folder:
        for ext in ("png", "jpg", "webp", "gif"):
            p = Path(folder) / f"{player['user']}.{ext}"
            if p.is_file():
                return p
    return None


def circle_image(path: Path, size: int) -> pygame.Surface | None:
    """The image at path, its middle square scaled to size and cut to a
    circle. None if it can't be read."""
    try:
        img = pygame.image.load(str(path)).convert_alpha()
    except (pygame.error, OSError, FileNotFoundError) as e:
        log(f"picture {path}: {e}")
        return None
    side = min(img.get_size())
    crop = img.subsurface(((img.get_width() - side) // 2, (img.get_height() - side) // 2, side, side))
    face = pygame.transform.smoothscale(crop, (size, size))
    mask = pygame.Surface((size, size), pygame.SRCALPHA)
    pygame.draw.circle(mask, (255, 255, 255, 255), (size // 2, size // 2), size // 2)
    face.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    return face


def read(path: str) -> str:
    try:
        return Path(path).read_text().strip()
    except OSError:
        return ""


def main() -> None:
    spec: Spec = json.loads(Path(sys.argv[1]).read_text())
    players = spec["players"]
    last = read(spec["last"])
    selected = next((i for i, p in enumerate(players) if p["user"] == last), 0)

    pygame.init()
    controller.init()
    display = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    # A plain 32-bit canvas, copied to the display: with HDR on,
    # gamescope's surface is 10 bits per channel, and anti-aliased text
    # drawn straight onto it comes out as solid blocks (famidrive-status).
    screen = pygame.Surface(display.get_size(), 0, 32)
    pygame.display.set_caption("FamiDrive")
    pygame.mouse.set_visible(False)
    w, h = display.get_size()
    u = h / 1080   # layout unit: sizes below are for 1080p

    regular, light = theme_fonts(spec.get("theme"))
    title_f = font(regular, int(64 * u))
    initial_f = font(regular, int(110 * u))
    name_f = font(regular, int(40 * u))
    body_f = font(light, int(28 * u))
    help_f = font(regular, int(24 * u))

    pictures = {p["user"]: avatar_file(p, spec.get("avatars")) for p in players}
    faces: dict[tuple[str, int], pygame.Surface | None] = {}   # (user, diameter) -> circle, made once

    def face(p: Player, diameter: int) -> pygame.Surface | None:
        picture = pictures[p["user"]]
        if not picture:
            return None
        key = (p["user"], diameter)
        if key not in faces:
            faces[key] = circle_image(picture, diameter)
        return faces[key]

    background = pygame.Surface((w, h), 0, 32)
    background.fill(BLACK)

    pads: dict[int, controller.Controller] = {}
    # Which sticks are pushed, per controller and axis. One flag for all
    # of them let the other axis's wobble near the middle count as letting
    # go, so one push went past several players (first console, 2026-10-09).
    stick_held: set[tuple[int | None, int]] = set()
    error = ""
    busy = ""            # what's happening, while it happens
    power = spec.get("powerOff")
    on_power = False     # Power Off has the focus, not a player

    def choose() -> None:
        nonlocal error, busy
        if on_power and power:
            busy, error = "Turning off…", ""
            draw()
            r = subprocess.run(power, capture_output=True, text=True)
            if r.returncode != 0:
                log(f"power off: {r.stderr.strip()}")
                busy, error = "", "The console couldn't turn off."
            return
        p = players[selected]
        busy, error = "Starting…", ""
        draw()
        err = start(p["user"], spec["session"])
        if err is None:
            try:
                Path(spec["last"]).write_text(p["user"])
            except OSError:
                pass
            sys.exit(0)
        log(err)
        busy, error = "", err

    def move(step: int) -> None:
        nonlocal selected, error
        if not on_power:
            selected = (selected + step) % len(players)
        error = ""

    def focus_power(down: bool) -> None:
        nonlocal on_power, error
        on_power = bool(power) and down
        error = ""

    def draw() -> None:
        screen.blit(background, (0, 0))
        title = title_f.render("Who's playing?", True, WHITE)
        screen.blit(title, ((w - title.get_width()) // 2, int(h * 0.20)))

        size = int(220 * u)
        gap = int(90 * u)
        n = len(players)
        # Smaller circles if there are more players than fit.
        if n * size + (n - 1) * gap > w - int(200 * u):
            size = int((w - int(200 * u) - (n - 1) * gap) / n)
        row = n * size + (n - 1) * gap
        x = (w - row) // 2
        cy = int(h * 0.48)
        for i, p in enumerate(players):
            cx = x + size // 2
            r = size // 2
            on = i == selected and not on_power
            if on:
                r = int(r * 1.08)
                pygame.draw.circle(screen, WHITE, (cx, cy), r + int(10 * u))
                pygame.draw.circle(screen, BLACK, (cx, cy), r + int(4 * u))
            color = GUEST if p["isGuest"] else COLORS[i % len(COLORS)]
            if not on:
                color = (int(color[0] * 0.6), int(color[1] * 0.6), int(color[2] * 0.6))
            picture = face(p, 2 * r)
            if picture:
                screen.blit(picture, (cx - r, cy - r))
                if not on:   # dimmed like the others' colors
                    shade = pygame.Surface((2 * r, 2 * r), pygame.SRCALPHA)
                    pygame.draw.circle(shade, (0, 0, 0, 102), (r, r), r)
                    screen.blit(shade, (cx - r, cy - r))
            else:
                pygame.draw.circle(screen, color, (cx, cy), r)
                letter = initial_f.render(p["displayName"][:1].upper(), True, WHITE)
                screen.blit(letter, (cx - letter.get_width() // 2, cy - letter.get_height() // 2))
            name = name_f.render(p["displayName"], True, WHITE if on else DIM)
            screen.blit(name, (cx - name.get_width() // 2, cy + size // 2 + int(40 * u)))
            x += size + gap

        if power:
            # A button below the players, like ES-DE's selected row when
            # it has the focus: black text on white.
            label = body_f.render("Power Off", True, BLACK if on_power else DIM)
            bw, bh = label.get_width() + int(56 * u), label.get_height() + int(20 * u)
            bx, by = (w - bw) // 2, int(h * 0.80)
            if on_power:
                pygame.draw.rect(screen, WHITE, (bx, by, bw, bh), border_radius=bh // 2)
            else:
                pygame.draw.rect(screen, DIM, (bx, by, bw, bh), max(1, int(2 * u)), border_radius=bh // 2)
            screen.blit(label, (bx + (bw - label.get_width()) // 2, by + (bh - label.get_height()) // 2))

        line = busy or error
        if line:
            msg = body_f.render(line, True, ERROR if error and not busy else DIM)
            screen.blit(msg, ((w - msg.get_width()) // 2, int(h * 0.72)))

        # ES-DE's help bar, bottom right.
        hint = help_f.render("A   POWER OFF" if on_power else "A   PLAY", True, DIM)
        bar = pygame.Surface((hint.get_width() + int(48 * u), hint.get_height() + int(24 * u)), pygame.SRCALPHA)
        bar.fill(PANEL)
        bar.blit(hint, (int(24 * u), int(12 * u)))
        screen.blit(bar, (w - bar.get_width() - int(40 * u), h - bar.get_height() - int(40 * u)))

        display.blit(screen, (0, 0))
        pygame.display.flip()

    clock = pygame.time.Clock()
    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                return
            if busy:
                continue
            if event.type == pygame.CONTROLLERDEVICEADDED:
                try:
                    pads[event.device_index] = controller.Controller(event.device_index)
                except pygame.error as e:
                    log(f"controller {event.device_index}: {e}")
            elif event.type == pygame.CONTROLLERBUTTONDOWN:
                if event.button == pygame.CONTROLLER_BUTTON_DPAD_LEFT:
                    move(-1)
                elif event.button == pygame.CONTROLLER_BUTTON_DPAD_RIGHT:
                    move(1)
                elif event.button == pygame.CONTROLLER_BUTTON_DPAD_DOWN:
                    focus_power(True)
                elif event.button == pygame.CONTROLLER_BUTTON_DPAD_UP:
                    focus_power(False)
                elif event.button in (pygame.CONTROLLER_BUTTON_A, pygame.CONTROLLER_BUTTON_START):
                    choose()
            elif event.type == pygame.CONTROLLERAXISMOTION and event.axis in (
                    pygame.CONTROLLER_AXIS_LEFTX, pygame.CONTROLLER_AXIS_LEFTY):
                held = (getattr(event, "instance_id", None), event.axis)
                if abs(event.value) < STICK // 2:
                    stick_held.discard(held)
                elif abs(event.value) > STICK and held not in stick_held:
                    stick_held.add(held)
                    if event.axis == pygame.CONTROLLER_AXIS_LEFTX:
                        move(1 if event.value > 0 else -1)
                    else:
                        focus_power(event.value > 0)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_LEFT:
                    move(-1)
                elif event.key == pygame.K_RIGHT:
                    move(1)
                elif event.key == pygame.K_DOWN:
                    focus_power(True)
                elif event.key == pygame.K_UP:
                    focus_power(False)
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    choose()
        draw()
        clock.tick(30)


if __name__ == "__main__":
    main()
