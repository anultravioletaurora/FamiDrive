"""famidrive-api: the console's REST API, and the web client it serves (#284).

    famidrive-api SPEC.json

One documented, versioned way to read a console (and, later, to change
it), for the web client first and for anything else after it: the TV's
own Settings screen, Home Assistant, a CLI, a phone app (#285). This
first version only reads: what's on the TV, the controllers, the NixOS
generations, and the devices paired with it. Nothing it does changes the
console, so it can run on a console while the shape of the API settles.

Everything is under /api/v1/. The OpenAPI spec is at
/api/v1/openapi.json, and a page to try it at /api/v1/docs.

Pairing: a client asks for a code (POST /api/v1/pairing), the console
shows it on the TV as a toast, and the client sends it back with a name
for itself (POST /api/v1/pairing/{id}). It gets a token, sent from then
on as "Authorization: Bearer ...". Only a hash of each token is kept, in
STATE/devices.json. Seeing the TV is what proves a client is in the
room: a code lasts two minutes and five wrong tries, and asking again
puts a new one on the TV, where everyone sees it. Every other route
needs a token, from localhost too.

What's on the TV comes from the toast daemon, which runs in every
session on the TV (the player's, and "Who's playing?") and answers
{"status": true} on its shared socket in /run/famidrive-toast, which
this service's group (famidrive) can reach. A player's own runtime
folder, where the session keeps the rest, is theirs alone.

SPEC (JSON, from Nix): {"listen": address, "port": int, "tls": {"cert":
path, "key": path} or null, "state": folder, "web": the web client's
files or null, "toasts": "/run/famidrive-toast", "players": {user:
name}, "profiles": "/nix/var/nix/profiles", "disks": {label: folder}}.
"""

import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import sys
import time
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Literal, NotRequired, TypedDict

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

API = "/api/v1"
CODE_SECONDS = 120     # how long a pairing code on the TV lasts
CODE_TRIES = 5         # wrong codes before it's spent
EVENT_POLL = 2.0       # seconds between looks at the TV, for /events
SEEN_EVERY = 60.0      # how often a device's lastSeen is written


class Tls(TypedDict):
    cert: str
    key: str


class Spec(TypedDict, total=False):
    """SPEC, above."""
    listen: str
    port: int
    tls: Tls | None
    state: str
    web: str | None
    toasts: str
    players: dict[str, str]
    profiles: str
    disks: dict[str, str]


# --- What's on the TV ----------------------------------------------------------

class SessionStatus(TypedDict, total=False):
    """The toast daemon's answer to {"status": true}."""
    player: str
    inGame: bool
    game: NotRequired[dict[str, str] | None]
    recording: bool
    voice: dict[str, bool]


class Player(BaseModel):
    user: str = Field(description="The player's Linux account.")
    name: str = Field(description="Their name, as \"Who's playing?\" shows it.")


class Game(BaseModel):
    system: str = Field(description="The ES-DE system it's in, by its folder name (snes, n64).")
    name: str = Field(description="The game's file name, without its extension.")


class Voice(BaseModel):
    running: bool = Field(description="The player's voice chat client is running this session.")
    shown: bool = Field(description="It's on the TV right now, over whatever was there.")


class Controller(BaseModel):
    name: str
    battery: int | None = Field(None, description="Percent, for a controller that reports one.")


class Status(BaseModel):
    screen: Literal["off", "picker", "session"] = Field(
        description="Nothing on the TV (no session), \"Who's playing?\", or a player's session.")
    player: Player | None = None
    inGame: bool = False
    game: Game | None = None
    recording: bool = False
    voice: Voice | None = None
    controllers: list[Controller] = []


def ask_session(path: Path, timeout: float = 1.5) -> SessionStatus | None:
    """One toast daemon's status, or None when it doesn't answer (a stale
    socket, a daemon from before it could answer)."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(timeout)
            s.connect(str(path))
            s.sendall(b'{"status": true}\n')
            s.shutdown(socket.SHUT_WR)
            buf = b""
            while chunk := s.recv(65536):
                buf += chunk
    except OSError:
        return None
    try:
        answer: object = json.loads(buf.splitlines()[0]) if buf else None
    except ValueError:
        return None
    if not isinstance(answer, dict) or not isinstance(answer.get("player"), str):
        return None
    return SessionStatus(
        player=str(answer["player"]),
        inGame=answer.get("inGame") is True,
        game=_game(answer.get("game")),
        recording=answer.get("recording") is True,
        voice={k: v is True for k, v in (answer.get("voice") or {}).items()}
        if isinstance(answer.get("voice"), dict) else {},
    )


def _game(value: object) -> dict[str, str] | None:
    if isinstance(value, dict) and isinstance(value.get("system"), str) and isinstance(value.get("rom"), str):
        return {"system": value["system"], "rom": value["rom"]}
    return None


def connected_pads(sys_class: Path) -> list[Controller]:
    """Each controller the kernel has a joystick (jsN) for, once, with its
    battery where it reports one. The toast daemon's connected_pads and
    pad_batteries, read the same way: /sys is everyone's to read."""
    pads: dict[str, str] = {}
    for js in sorted((sys_class / "input").glob("js*")):
        try:
            dev = Path(os.path.realpath(js / "device"))
            name = (dev / "name").read_text().strip() or "Controller"
        except OSError:
            continue
        pads.setdefault(str(dev), name)
    batteries: dict[str, int] = {}
    for ps in sorted((sys_class / "power_supply").glob("*")):
        try:
            if (ps / "scope").read_text().strip() != "Device":
                continue
            cap = int((ps / "capacity").read_text().strip())
        except (OSError, ValueError):
            continue
        for under in Path(os.path.realpath(ps / "device")).glob("input/input*"):
            batteries[str(under.resolve())] = cap
    return [Controller(name=name, battery=batteries.get(dev)) for dev, name in sorted(pads.items(), key=lambda p: p[1])]


def tv_status(toasts: Path, players: dict[str, str], sys_class: Path) -> Status:
    """What's on the TV: a player's session if one answers, "Who's
    playing?" if only the greeter's does, or nothing."""
    answers = [a for p in sorted(toasts.glob("*.sock")) if (a := ask_session(p)) is not None] \
        if toasts.is_dir() else []
    pads = connected_pads(sys_class)
    mine = next((a for a in answers if a["player"] != "greeter"), None)
    if mine is None:
        screen: Literal["off", "picker"] = "picker" if answers else "off"
        return Status(screen=screen, controllers=pads)
    game = mine.get("game")
    voice = mine.get("voice") or {}
    user = mine["player"]
    return Status(
        screen="session",
        player=Player(user=user, name=players.get(user, user)),
        inGame=mine.get("inGame", False),
        game=Game(system=game["system"], name=Path(game["rom"]).stem) if game else None,
        recording=mine.get("recording", False),
        voice=Voice(running=voice.get("running", False), shown=voice.get("shown", False)) if voice else None,
        controllers=pads,
    )


# --- NixOS generations -------------------------------------------------------

class Generation(BaseModel):
    number: int
    created: float = Field(description="When it was built, in seconds since 1970.")
    nixos: str = Field(description="Its NixOS version.")
    current: bool = Field(description="What the console switched to last, and boots into.")
    booted: bool = Field(description="What it's running since it last started.")


def generations(profiles: Path, booted: Path = Path("/run/booted-system")) -> list[Generation]:
    """Every system generation, newest first: each is a boot menu entry."""
    try:
        current = os.readlink(profiles / "system")
    except OSError:
        current = ""
    try:
        booted_at = os.path.realpath(booted)
    except OSError:
        booted_at = ""
    out = []
    for link in profiles.glob("system-*-link"):
        m = re.fullmatch(r"system-(\d+)-link", link.name)
        if not m:
            continue
        try:
            created = link.lstat().st_mtime
        except OSError:
            continue
        try:
            nixos = (link / "nixos-version").read_text().strip()
        except OSError:
            nixos = ""
        out.append(Generation(number=int(m.group(1)), created=created, nixos=nixos,
                              current=link.name == current,
                              booted=bool(booted_at) and os.path.realpath(link) == booted_at))
    return sorted(out, key=lambda g: -g.number)


# --- Disks --------------------------------------------------------------------

class Disk(BaseModel):
    name: str = Field(description="What's on it, such as \"System, Library\": every folder in SPEC's disks on this filesystem.")
    total: int = Field(description="Bytes.")
    used: int = Field(description="Bytes.")
    free: int = Field(description="Bytes free for the console to use.")


def disks(folders: dict[str, str]) -> list[Disk]:
    """Each filesystem the console's folders are on, once, in the order
    the folders are given: the system first, then the library."""
    seen: dict[int, tuple[list[str], os.statvfs_result]] = {}
    for label, folder in folders.items():
        try:
            dev = os.stat(folder).st_dev
            st = os.statvfs(folder)
        except OSError:
            continue
        seen.setdefault(dev, ([], st))[0].append(label)
    return [Disk(name=", ".join(labels), total=st.f_blocks * st.f_frsize,
                 used=(st.f_blocks - st.f_bfree) * st.f_frsize, free=st.f_bavail * st.f_frsize)
            for labels, st in seen.values()]


# --- Paired devices -----------------------------------------------------------

class StoredDevice(TypedDict):
    id: str
    name: str
    role: str
    hash: str
    created: float
    lastSeen: float


class Device(BaseModel):
    id: str
    name: str = Field(description="What the client called itself when it paired.")
    role: Literal["player", "admin"] = Field(
        description="What it may do. Only reading, for now; changes will need admin.")
    created: float
    lastSeen: float
    you: bool = Field(False, description="The device asking.")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Devices:
    """STATE/devices.json: each paired device, with only its token's hash."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.devices: list[StoredDevice] = []
        try:
            data: object = json.loads(path.read_text())
        except (OSError, ValueError):
            data = []
        if isinstance(data, list):
            for d in data:
                if isinstance(d, dict) and all(isinstance(d.get(k), str) for k in ("id", "name", "role", "hash")):
                    self.devices.append(StoredDevice(
                        id=d["id"], name=d["name"], role=d["role"], hash=d["hash"],
                        created=float(d.get("created") or 0), lastSeen=float(d.get("lastSeen") or 0)))

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(self.devices, f, indent=2)
        os.replace(tmp, self.path)

    def add(self, name: str, now: float) -> tuple[StoredDevice, str]:
        token = secrets.token_urlsafe(32)
        device = StoredDevice(id=secrets.token_hex(6), name=name, role="player", hash=token_hash(token),
                              created=now, lastSeen=now)
        self.devices.append(device)
        self.save()
        return device, token

    def find(self, token: str) -> StoredDevice | None:
        h = token_hash(token)
        return next((d for d in self.devices if hmac.compare_digest(d["hash"], h)), None)

    def seen(self, device: StoredDevice, now: float) -> None:
        if now - device["lastSeen"] >= SEEN_EVERY:
            device["lastSeen"] = now
            self.save()

    def remove(self, device_id: str) -> bool:
        before = len(self.devices)
        self.devices = [d for d in self.devices if d["id"] != device_id]
        if len(self.devices) == before:
            return False
        self.save()
        return True


# --- Pairing ------------------------------------------------------------------

class Pending(TypedDict):
    id: str
    code: str
    expires: float
    tries: int


class PairingStarted(BaseModel):
    id: str
    expiresIn: int = Field(description="Seconds until the code on the TV stops working.")


class PairingAnswer(BaseModel):
    code: str = Field(description="The code shown on the TV.")
    name: str = Field(min_length=1, max_length=60, description="What to call this device, such as \"Sam's phone\".")


class Paired(BaseModel):
    token: str = Field(description="Send it as \"Authorization: Bearer ...\" from now on. It isn't shown again.")
    device: Device


def show_on_tv(toasts: Path, toast: dict[str, object]) -> int:
    """A toast on whatever's on the TV, through every shared socket; how
    many took it."""
    sent = 0
    for path in sorted(toasts.glob("*.sock")) if toasts.is_dir() else []:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(2)
                s.connect(str(path))
                s.sendall(json.dumps(toast).encode() + b"\n")
            sent += 1
        except OSError:
            pass
    return sent


# --- The app ------------------------------------------------------------------

class Console(BaseModel):
    name: str = Field(description="The console's hostname.")
    api: str = Field(description="This API's version.")
    nixos: str = Field(description="The NixOS version it's running.")


def to_device(d: StoredDevice, you: str | None = None) -> Device:
    role: Literal["player", "admin"] = "admin" if d["role"] == "admin" else "player"
    return Device(id=d["id"], name=d["name"], role=role, created=d["created"], lastSeen=d["lastSeen"],
                  you=d["id"] == you)


def create_app(spec: Spec, sys_class: Path = Path("/sys/class")) -> FastAPI:
    state = Path(spec.get("state") or "/var/lib/famidrive-api")
    toasts = Path(spec.get("toasts") or "/run/famidrive-toast")
    players = spec.get("players") or {}
    profiles = Path(spec.get("profiles") or "/nix/var/nix/profiles")
    web = spec.get("web")
    devices = Devices(state / "devices.json")
    pending: list[Pending] = []

    app = FastAPI(title="FamiDrive", version="1", openapi_url=f"{API}/openapi.json", docs_url=f"{API}/docs",
                  redoc_url=None)
    bearer = HTTPBearer(auto_error=False)

    def device(creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> StoredDevice:
        found = devices.find(creds.credentials) if creds else None
        if found is None:
            raise HTTPException(401, "Pair this device first", headers={"WWW-Authenticate": "Bearer"})
        devices.seen(found, time.time())
        return found

    Authed = Annotated[StoredDevice, Depends(device)]

    @app.get(f"{API}/console", tags=["console"])
    def get_console() -> Console:
        """Which console this is. No token needed: a client shows it before pairing."""
        try:
            nixos = (Path("/run/current-system") / "nixos-version").read_text().strip()
        except OSError:
            nixos = ""
        return Console(name=socket.gethostname(), api="1", nixos=nixos)

    @app.post(f"{API}/pairing", tags=["pairing"])
    def start_pairing() -> PairingStarted:
        """Put a pairing code on the TV."""
        now = time.time()
        code = f"{secrets.randbelow(10 ** 6):06d}"
        p = Pending(id=secrets.token_hex(8), code=code, expires=now + CODE_SECONDS, tries=0)
        shown = show_on_tv(toasts, {
            "kind": "notice", "icon": "info", "seconds": CODE_SECONDS, "id": "famidrive-pairing",
            "title": f"Pairing code: {code[:3]} {code[3:]}",
            "detail": "Enter it on the device you're pairing. It works for two minutes.",
        })
        if not shown:
            raise HTTPException(503, "Nothing is on the TV to show a code on. Turn the console's session on first.")
        pending[:] = [p]   # one at a time: asking again replaces the code
        return PairingStarted(id=p["id"], expiresIn=CODE_SECONDS)

    @app.post(f"{API}/pairing/{{pairing_id}}", tags=["pairing"])
    def finish_pairing(pairing_id: str, answer: PairingAnswer) -> Paired:
        """Trade the code from the TV for a token."""
        now = time.time()
        p = next((x for x in pending if x["id"] == pairing_id), None)
        if p is None or p["expires"] < now or p["tries"] >= CODE_TRIES:
            raise HTTPException(410, "That code has run out. Ask for a new one.")
        if not hmac.compare_digest(p["code"], re.sub(r"\D", "", answer.code)):
            p["tries"] += 1
            raise HTTPException(403, "That isn't the code on the TV.")
        pending.clear()
        stored, token = devices.add(answer.name.strip(), now)
        show_on_tv(toasts, {"kind": "notice", "icon": "check", "id": "famidrive-pairing",
                            "title": "Paired", "detail": f"{stored['name']} can see this console now."})
        return Paired(token=token, device=to_device(stored, stored["id"]))

    @app.get(f"{API}/status", tags=["console"])
    def get_status(_: Authed) -> Status:
        """What's on the TV, and the controllers."""
        return tv_status(toasts, players, sys_class)

    @app.get(f"{API}/events", tags=["console"], response_class=StreamingResponse)
    async def events(_: Authed, request: Request) -> StreamingResponse:
        """Server-Sent Events: a "status" event with the whole status each
        time it changes, the first one straight away. Read it with fetch,
        which can send the token, rather than EventSource, which can't."""
        async def stream() -> AsyncIterator[str]:
            last = ""
            while not await request.is_disconnected():
                status = await asyncio.to_thread(tv_status, toasts, players, sys_class)
                now = status.model_dump_json()
                if now != last:
                    last = now
                    yield f"event: status\ndata: {now}\n\n"
                else:
                    yield ": still here\n\n"
                await asyncio.sleep(EVENT_POLL)
        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get(f"{API}/generations", tags=["system"])
    def get_generations(_: Authed) -> list[Generation]:
        """The console's NixOS generations, newest first."""
        return generations(profiles)

    @app.get(f"{API}/disks", tags=["system"])
    def get_disks(_: Authed) -> list[Disk]:
        """How full the console's disks are."""
        return disks(spec.get("disks") or {"System": "/"})

    @app.get(f"{API}/devices", tags=["devices"])
    def get_devices(me: Authed) -> list[Device]:
        """The devices paired with this console."""
        return [to_device(d, me["id"]) for d in devices.devices]

    @app.delete(f"{API}/devices/{{device_id}}", tags=["devices"], status_code=204)
    def delete_device(device_id: str, _: Authed) -> Response:
        """Unpair a device, this one included. Its token stops working at once."""
        if not devices.remove(device_id):
            raise HTTPException(404, "No such device")
        return Response(status_code=204)

    @app.get(f"{API}/{{rest:path}}", include_in_schema=False)
    def no_route(rest: str) -> Response:
        raise HTTPException(404, "No such route")

    if web:
        root = Path(web).resolve()
        # TanStack Start's single-page build writes the page every route
        # starts from as _shell.html.
        shell = next((root / n for n in ("_shell.html", "index.html") if (root / n).is_file()), None)

        @app.get("/{path:path}", include_in_schema=False)
        def client(path: str) -> Response:
            """The web client: a file of its own, or the shell for any of its routes."""
            f = (root / path).resolve()
            if path and f.is_relative_to(root) and f.is_file():
                cache = "public, max-age=31536000, immutable" if "/assets/" in f"/{path}" else "no-cache"
                return FileResponse(f, headers={"Cache-Control": cache})
            if shell is None:
                raise HTTPException(404)
            return FileResponse(shell, headers={"Cache-Control": "no-cache"})

    return app


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        sys.exit(2)
    spec: Spec = json.loads(Path(sys.argv[1]).read_text())
    import uvicorn
    tls = spec.get("tls")
    uvicorn.run(create_app(spec), host=spec.get("listen") or "0.0.0.0", port=spec.get("port") or 8443,
                ssl_certfile=tls["cert"] if tls else None, ssl_keyfile=tls["key"] if tls else None,
                proxy_headers=False, server_header=False, log_level="info")


if __name__ == "__main__":
    main()
