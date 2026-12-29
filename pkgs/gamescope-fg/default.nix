# Window focus without Steam (base-os.md "The real cost: window focus").
#
# gamescope runs in Steam mode (-e). In that mode it only shows windows
# carrying a STEAM_GAME app id, and which app is on top is chosen by the
# GAMESCOPECTRL_BASELAYER_APPID list on the root window, a job Steam
# normally does. Here this script does it. Found on the first console 2026-10-05:
# without it, ES-DE ran fine but gamescope showed a black screen, because
# nothing was "focusable".
#
#   gamescope-fg --frontend CMD...   ES-DE: tag its windows FRONTEND, make it the base layer
#   gamescope-fg CMD...              a game: tag its windows GAME and put it on top of
#                                    the frontend until CMD exits
#   gamescope-fg --steam APPID       a Steam game: launch it through the running Steam
#                                    client, put it on top, and wait until it exits
#   gamescope-fg --steam bigpicture  Steam's own UI (per-game Proton, launch options,
#                                    downloads), on top until it's closed
#   gamescope-fg --launcher ROM CMD...
#                                    a game another launcher starts (Heroic): the
#                                    status screen until its window is up
#   gamescope-fg --voice-start CMD...
#                                    starts CMD, tagged but not shown, fullscreens its
#                                    main window, and relaunches it if it quits
#   gamescope-fg --voice-show       puts it on top of whatever is on screen, a game
#                                    included, until Guide, Select + Start or its own
#                                    quit lowers it again; CMD keeps running either way
#   gamescope-fg --voice-hide       lowers it, back to what was under it
#
# Voice chat (#168) is the first thing that runs the whole session, shown
# only sometimes: the client starts with the session (--voice-start) and is
# meant to keep running, unlike a game. --voice-show leaves a
# famidrive-game.close that lowers it instead of killing it, the same way
# Big Picture's leaves one that asks Steam to close it instead.
#
# Its own window is forced fullscreen (gamescope treats a client's
# _NET_WM_STATE_FULLSCREEN request the same as any game's), so its in-app
# minimize/maximize/close controls aren't on screen to hit by accident. A
# player found that window's close button with no way back to the client
# once they did (#168); --voice-start now relaunches the client if it ever
# quits, so Settings' "Discord" always has one to show again.
#
# Only windows from the program's own session are tagged (each runs under
# setsid, matched by _NET_WM_PID). Found on the first console 2026-10-05: tagging
# every untagged window also caught Steam's hidden helper windows, which
# would then come up over a game.
#
# While a game runs, famidrive-quit (the Select + Start combo) finds it
# through $XDG_RUNTIME_DIR: famidrive-game.pgid holds a game's process
# group; famidrive-game.tree holds a Steam game's root process, whose
# whole tree gets closed (it isn't in a group of its own);
# famidrive-game.close holds a command to run instead of killing anything
# (Big Picture: closing it must not take the Steam client with it).
{ writeShellApplication, xprop, xwininfo, xrestop, wmctrl, procps, util-linux, gnugrep, coreutils, socat, famidrive-status, famidrive-padmouse }:

writeShellApplication {
  name = "gamescope-fg";
  runtimeInputs = [ xprop xwininfo xrestop wmctrl procps util-linux gnugrep coreutils socat famidrive-status famidrive-padmouse ];
  text = ''
    FRONTEND=1
    GAME=2
    STATUS=3   # famidrive-status, while a Steam game gets going
    VOICE=4    # Vesktop (voice.nix), hidden until --voice-show raises it
    run="''${XDG_RUNTIME_DIR:-/tmp/famidrive-$(id -u)}"
    mkdir -p "$run"

    base() { xprop -root -f GAMESCOPECTRL_BASELAYER_APPID 32c -set GAMESCOPECTRL_BASELAYER_APPID "$1"; }
    # The layers as base set them (xprop prints "2, 1"), or ES-DE alone
    # when none are set yet.
    layers() {
      local now
      now=$(xprop -root GAMESCOPECTRL_BASELAYER_APPID 2>/dev/null | awk -F' = ' '/ = / { gsub(" ", "", $2); print $2 }' || true)
      echo "''${now:-$FRONTEND}"
    }

    # The menu's music (the session plays the player's ES-DE/music through
    # mpv): paused while anything else is on screen, back when ES-DE is.
    music_paused() {
      [ -S "$run/famidrive-music.sock" ] || return 0
      printf '{"command": ["set_property", "pause", %s]}\n' "$1" \
        | socat - "UNIX-CONNECT:$run/famidrive-music.sock" > /dev/null 2>&1 || true
    }

    # Windows come and go between listing them and reading them. These
    # helpers never fail: under errexit, one window closing at the wrong
    # moment ended the whole script. Found on the first console 2026-10-05:
    # Cyberpunk's launcher windows did that, and ES-DE came back while
    # the game kept loading behind it.
    windows() {
      # gamescope's own 1x1 "steamcompmgr" window is never a candidate.
      xwininfo -root -children 2>/dev/null | awk '/^ +0x/ && !/"steamcompmgr"/ { print $1 }' || true
    }
    # A window's process: _NET_WM_PID when the app sets it, or else the X
    # server's own record of which client made the window (XRes, through
    # xrestop). Found on the first console 2026-10-06: Kodi never sets
    # _NET_WM_PID, so its window was never labelled and the screen stayed
    # black while it ran.
    window_pid() {
      local pid
      pid=$(xprop -id "$1" _NET_WM_PID 2>/dev/null | awk '/= / { print $3 }' || true)
      if [ -z "$pid" ]; then pid=$(xres_pid "$1"); fi
      echo "$pid"
    }
    xres_pid() {
      local wid line pid="" base=""
      wid=$(( $1 ))
      while IFS= read -r line; do
        case "$line" in
          *"( PID:"*) pid=''${line##*PID:}; pid=''${pid%%[!0-9]*} ;;
          *res_base*) base=$(( ''${line##*: } )) ;;
          *res_mask*)
            if [ -n "$pid" ] && [ "$(( wid & ~''${line##*: } ))" -eq "$base" ]; then
              echo "$pid"
              return
            fi
            ;;
        esac
      done < <(xrestop -b -m 1 2>/dev/null || true)
    }
    untagged() { ! xprop -id "$1" STEAM_GAME 2>/dev/null | grep -q " = "; }
    tag() { xprop -id "$1" -f STEAM_GAME 32c -set STEAM_GAME "$2" 2>/dev/null || true; }

    # descends PID ROOT: whether PID is ROOT or runs under it.
    descends() {
      p="$1"
      while [ -n "$p" ] && [ "$p" -gt 1 ]; do
        [ "$p" = "$2" ] && return 0
        p=$(awk '/^PPid:/ { print $2 }' "/proc/$p/status" 2>/dev/null || true)
      done
      return 1
    }

    # tag_session ID SID: label untagged windows whose process is in session
    # SID, or runs under its leader: a program can start a session of its
    # own. Found on the first console 2026-10-10: Heroic runs a GOG game through
    # umu and Steam's pressure-vessel container, which does, so Fallout:
    # New Vegas's launcher window was never labelled and the TV stayed
    # black.
    #
    # tag_session ID SID MARK: the same, plus windows whose process carries
    # MARK (FAMIDRIVE_LAUNCH=...) in its environment (marked). Found on the
    # first console 2026-12-04: Fortnite's processes, through Heroic, umu and
    # pressure-vessel, lost their parent on the way and were adopted by
    # gamescope's reaper, outside the launcher's session and tree. Its
    # window was never labelled, and the status screen stayed up over the
    # game. The environment is inherited through all of that, Wine too.
    tag_session() {
      for wid in $(windows); do
        untagged "$wid" || continue
        wpid=$(window_pid "$wid")
        [ -n "$wpid" ] || continue
        if [ "$(ps -o sid= -p "$wpid" 2>/dev/null | tr -d ' ')" = "$2" ] || descends "$wpid" "$2" \
            || { [ -n "''${3:-}" ] && marked "$wpid" "$3"; }; then
          tag "$wid" "$1"
        fi
      done
    }

    # marked PID MARK: whether PID was started with MARK (NAME=value) in its
    # environment. When PID's environment can't be read, its nearest
    # ancestor's that can: Fortnite's render process can't be read
    # (Easy Anti-Cheat), its parent can.
    marked() {
      local p="$1" env
      while [ -n "$p" ] && [ "$p" -gt 1 ]; do
        if env=$(tr '\0' '\n' 2>/dev/null < "/proc/$p/environ"); then
          grep -qxF "$2" <<< "$env"
          return
        fi
        p=$(awk '/^PPid:/ { print $2 }' "/proc/$p/status" 2>/dev/null || true)
      done
      return 1
    }

    # follow_modal ID: show a Wine app's modal dialog. The dialog is a
    # top-level window of its own, not transient for its owner, and Wine
    # disables the owner (WS_DISABLED in _WINE_HWND_STYLE) while it's up.
    # gamescope shows one window per app id and still picked the disabled
    # owner. Found on the first console 2026-10-14: Battle.net's install and
    # game settings dialogs took the d-pad but never came on screen
    # (#221). So while the window gamescope shows for ID is disabled, name
    # an enabled one of ID's in GAMESCOPECTRL_BASELAYER_WINDOW, the way
    # Steam picks a window, and take it off again once that window closes
    # or something else (voice chat) is on top.
    pinned=""
    unpin() {
      [ -n "$pinned" ] || return 0
      xprop -root -remove GAMESCOPECTRL_BASELAYER_WINDOW 2>/dev/null || true
      pinned=""
    }
    disabled() {
      local style
      style=$(xprop -id "$1" _WINE_HWND_STYLE 2>/dev/null | awk '/= / { print $3 }' || true)
      [ -n "$style" ] && [ $(( style & 0x08000000 )) -ne 0 ]
    }
    follow_modal() {
      local top focused wid info
      top=$(xprop -root GAMESCOPECTRL_BASELAYER_APPID 2>/dev/null | awk '/= / { sub(",", "", $3); print $3 }' || true)
      if [ "$top" != "$1" ]; then unpin; return 0; fi
      if [ -n "$pinned" ] && ! xwininfo -id "$pinned" 2>/dev/null | grep -q IsViewable; then unpin; fi
      focused=$(xprop -root GAMESCOPE_FOCUSED_WINDOW 2>/dev/null | awk '/= / { print $3 }' || true)
      [ -n "$focused" ] && [ "$focused" != 0 ] || return 0
      xprop -id "$focused" STEAM_GAME 2>/dev/null | grep -q "= $1$" || return 0
      disabled "$focused" || return 0
      for wid in $(windows); do
        [ $(( wid )) -ne "$focused" ] || continue
        xprop -id "$wid" STEAM_GAME 2>/dev/null | grep -q "= $1$" || continue
        xprop -id "$wid" _WINE_HWND_STYLE 2>/dev/null | grep -q "= " || continue
        disabled "$wid" && continue
        info=$(xwininfo -id "$wid" 2>/dev/null || true)
        grep -q IsViewable <<< "$info" || continue
        grep -q "Override Redirect State: yes" <<< "$info" && continue
        grep -qE "Width: 1$" <<< "$info" && continue
        xprop -root -f GAMESCOPECTRL_BASELAYER_WINDOW 32c -set GAMESCOPECTRL_BASELAYER_WINDOW "$(( wid ))" 2>/dev/null || true
        pinned="$wid"
        return 0
      done
    }

    if [ "''${1:-}" = "--frontend" ]; then
      shift
      setsid "$@" &
      pid=$!
      # Wait for the frontend's window, then make it what gamescope shows.
      for _ in $(seq 1 100); do
        tag_session "$FRONTEND" "$pid"
        xprop -root GAMESCOPE_FOCUSABLE_APPS 2>/dev/null | grep -qE "[ ,]$FRONTEND(,|$)" && break
        sleep 0.2
      done
      base "$FRONTEND"
      wait "$pid"
      exit $?
    fi

    # Everything else (a game, Steam, Big Picture, the Media app) covers
    # ES-DE until it's gone, so the menu's music waits too.
    music_paused true
    trap 'music_paused false' EXIT

    # The status screen (pkgs/famidrive-status): shown from the moment
    # the game is picked until its window is up, with what Steam (or
    # another launcher) is doing: updating, processing shaders, waiting on
    # a prompt, setting the game up, starting. This writes the state;
    # famidrive-status draws it.
    status_pid=""
    status_file="$run/famidrive-status.json"
    status() {
      printf '{"state": "%s", "detail": "%s"}\n' "$1" "''${2:-}" > "$status_file.new"
      mv "$status_file.new" "$status_file"
    }
    status_stop() {
      if [ -n "$status_pid" ]; then kill "$status_pid" 2>/dev/null || true; fi
      status_pid=""
      rm -f "$status_file"
    }
    # Whatever label the window already has: it's in the same session as
    # the outer gamescope-fg, whose loop may label it GAME first. Found on
    # the first console 2026-10-05: then the status screen stayed hidden and
    # Street Fighter 6 showed Steam's own shader dialog instead.
    status_tag() {
      for wid in $(windows); do
        if [ "$(window_pid "$wid")" = "$status_pid" ] \
            && ! xprop -id "$wid" STEAM_GAME 2>/dev/null | grep -q "= $STATUS$"; then
          tag "$wid" "$STATUS"
        fi
      done
    }
    ${builtins.readFile ./steam-client.sh}
    focusable() { xprop -root GAMESCOPE_FOCUSABLE_APPS 2>/dev/null | grep -qE "[ ,]$1(,|$)"; }

    if [ "''${1:-}" = "--steam" ] && [ "''${2:-}" = "bigpicture" ]; then
      echo "steam steam://close/bigpicture" > "$run/famidrive-game.close"
      SDL_GAMECONTROLLER_IGNORE_DEVICES="''${FAMIDRIVE_STEAM_SDL_IGNORE:-}" steam steam://open/bigpicture
      base "769,$FRONTEND"   # 769: the app id Steam gives its own windows
      bp_shown() {
        wid=$(xwininfo -root -children 2>/dev/null | awk '/"Steam Big Picture Mode"/ { print $1; exit }' || true)
        [ -n "$wid" ] && xwininfo -id "$wid" 2>/dev/null | grep -q IsViewable
      }
      for _ in $(seq 1 120); do bp_shown && break; sleep 0.5; done
      # Closing Big Picture (its own Exit, or Select + Start) hides the window.
      while bp_shown; do sleep 1; done
      rm -f "$run/famidrive-game.close"
      base "$FRONTEND"
      exit 0
    fi

    if [ "''${1:-}" = "--steam" ]; then
      appid="$2"
      log="$HOME/.local/share/Steam/logs/console_log.txt"
      bootstrap="$HOME/.local/share/Steam/logs/bootstrap_log.txt"
      # Games in the default library only; others don't get the update retry.
      manifest="$HOME/.local/share/Steam/steamapps/appmanifest_$appid.acf"
      seen=$(wc -l < "$log" 2>/dev/null || echo 0)
      # Put the game on top and stay until it's gone: until none of its
      # Steam processes (`SteamLaunch AppId=N --`) is left. Not the game's
      # install script, whose launcher is `SteamLaunch AppId=N Install=1`. Not one pid: Steam
      # may swap the process it started for another. Found on the first console
      # 2026-10-05: Cyberpunk's went through three in its first 40 s, and
      # following only the first handed the screen back to ES-DE while the
      # game played on behind it.
      follow() {
        # The status screen stays until the game's own window is up (or
        # three minutes, if a game never opens one gamescope can show).
        base "$appid,$GAME,$STATUS,769,$FRONTEND"   # Steam's windows above ES-DE, below the game
        [ -n "$status_pid" ] && status launching
        misses=0
        waited=0
        while [ "$misses" -lt 3 ]; do
          if [ -n "$status_pid" ]; then
            status_tag
            waited=$((waited + 1))
            if focusable "$appid" || [ "$waited" -ge 180 ]; then
              status_stop
            fi
          fi
          pid=$(pgrep -o -f "SteamLaunch AppId=$appid( --|$)" || true)
          if [ -z "$pid" ]; then
            misses=$((misses + 1))
          else
            misses=0
            echo "$pid" > "$run/famidrive-game.tree"
          fi
          # Steam's game windows normally come labelled with the app id. Any
          # that don't get it from the SteamGameId their process was started with.
          for wid in $(windows); do
            untagged "$wid" || continue
            wpid=$(window_pid "$wid")
            [ -n "$wpid" ] || continue
            tr '\0' '\n' < "/proc/$wpid/environ" 2>/dev/null | grep -qx "SteamGameId=$appid" && tag "$wid" "$appid"
          done
          sleep 1
        done
        rm -f "$run/famidrive-game.tree"
        base "$FRONTEND"
      }

      # Picked again while it's still running (say ES-DE came back over
      # it): bring it back instead of asking Steam, which would refuse.
      pid=$(pgrep -o -f "SteamLaunch AppId=$appid( --|$)" || true)
      if [ -n "$pid" ]; then
        follow
        exit 0
      fi

      # The windows of a game's first-time setup, labelled as the game so
      # they're shown and can be answered. Found on the first console
      # 2026-10-06: Star Wars Jedi: Survivor's install script runs the EA
      # app's installer, which waits on a "Let's go" button. Its window
      # carries no app id, so gamescope never showed it, and ES-DE came back
      # after three minutes over a setup still waiting.
      tag_install() {
        for wid in $(windows); do
          untagged "$wid" || continue
          xwininfo -id "$wid" 2>/dev/null | grep -q IsViewable || continue
          wpid=$(window_pid "$wid")
          [ -n "$wpid" ] || continue
          if descends "$wpid" "$1"; then tag "$wid" "$appid"; fi
        done
      }
      # The controller as a mouse and keyboard while Steam waits on a prompt
      # or a game's first-time setup (famidrive-padmouse): Steam's own
      # dialogs (a EULA, a cloud conflict) take only a mouse. Found on the first console 2026-10-07:
      # GTA V Enhanced's EULA couldn't be accepted with a controller.
      pointer_pid=""
      pointer() {
        if [ "$1" = on ] && [ -z "$pointer_pid" ]; then
          famidrive-padmouse & pointer_pid=$!
        elif [ "$1" = off ] && [ -n "$pointer_pid" ]; then
          kill "$pointer_pid" 2>/dev/null || true
          pointer_pid=""
        fi
      }
      trap 'pointer off; status_stop; music_paused false' EXIT

      # This game's launch steps since the launch. Read whole, not piped into
      # grep -q, which under pipefail can fail on tail's SIGPIPE.
      since() { tail -n +"$((seen + 1))" "$log" 2>/dev/null | grep -F "GameAction [AppID $appid, " || true; }
      # While Steam gets the game going, the status screen is on top, then
      # Steam's own windows, then ES-DE. When Steam asks something (a
      # first-launch "which version?" picker, a EULA, the controller
      # prompt), its windows go on top instead, so the question can be
      # answered.
      status asking
      famidrive-status "$appid" "$status_file" &
      status_pid=$!
      base "$STATUS,769,$FRONTEND"
      SDL_GAMECONTROLLER_IGNORE_DEVICES="''${FAMIDRIVE_STEAM_SDL_IGNORE:-}" steam -applaunch "$appid"

      # -applaunch only hands the game to the running Steam client and
      # returns. Wait for Steam's launcher (`reaper SteamLaunch AppId=N`),
      # or for Steam to log that the launch failed.
      #
      # No overall time limit: Steam may be updating the game or itself,
      # processing its shaders, or running its first-time setup (which can wait on
      # someone answering it). Found on the first console 2026-10-05: shader processing
      # alone took up to 5 min 41 s, past the old five-minute limit, and
      # ES-DE came back over a launch that was still going. The only limit
      # is on silence: two minutes with no new launch step logged and no
      # game (it died before its launcher was seen). Select + Start gives
      # up at any time. In seconds, not rounds of the loop: found on the first console 2026-10-12, each round
      # took well over its half second, and two minutes came out past five.
      #
      # Steam answering at all is checked sooner: it logs a launch step
      # within seconds of being asked. Found on the first console 2026-10-12:
      # a Steam that took the request through its pipe and never acted on
      # it, for every game, until it was restarted. A Steam that's only
      # just started (or that -applaunch started) gets longer, for its
      # own startup and update check.
      steam_pid=$(pgrep -o -u "$(id -u)" -x steam || true)
      steam_age=$(ps -o etimes= -p "''${steam_pid:-0}" 2>/dev/null | tr -d ' ' || true)
      if [ "''${steam_age:-0}" -ge 60 ]; then answer_limit=30; else answer_limit=180; fi
      asked=$SECONDS
      pid=""
      retried=""
      quiet=$SECONDS
      last=""
      restarted=""
      bootstrap_size=""
      while [ $((SECONDS - quiet)) -lt 120 ]; do
        steps=$(since)
        client=""
        if [ -z "$steps" ]; then
          # Until Steam's first step only answer_limit counts. The two
          # minutes of silence below used to end the wait first, so a
          # Steam that had just started never got its longer limit.
          quiet=$SECONDS
          # Steam updating itself takes the request and then loses it: it
          # restarts with the arguments it was first started with. Found on
          # the second console 2026-12-29: That's not my Neighbor was picked
          # during a 434 MB update, and ES-DE came back two minutes later
          # with Steam up and never asked. So wait for the update, for as
          # long as its log keeps growing, then ask the new client.
          if client_updating "$bootstrap"; then
            client=1
            answer_limit=180
            size=$(stat -c %s "$bootstrap" 2>/dev/null || echo 0)
            if [ "$size" != "$bootstrap_size" ]; then
              bootstrap_size="$size"
              asked=$SECONDS
            fi
          fi
          started=$(client_restarted "$log" "$seen" "$appid")
          if [ -z "$started" ]; then
            restarted=""
          elif [ -z "$restarted" ]; then
            # A few seconds first, for a request still waiting in its pipe.
            restarted=$SECONDS
          elif [ $((SECONDS - restarted)) -ge 5 ]; then
            echo "gamescope-fg: Steam restarted without $appid; asking again" >&2
            seen="$started"
            restarted=""
            answer_limit=180
            asked=$SECONDS
            SDL_GAMECONTROLLER_IGNORE_DEVICES="''${FAMIDRIVE_STEAM_SDL_IGNORE:-}" steam -applaunch "$appid"
            continue
          fi
        fi
        if [ -z "$steps" ] && [ $((SECONDS - asked)) -ge "$answer_limit" ]; then
          echo "gamescope-fg: Steam didn't answer -applaunch $appid in ''${answer_limit}s; see $log" >&2
          status failed "Steam isn't answering. Quit from ES-DE's menu to restart it, then try again."
          base "$STATUS,$FRONTEND"
          for _ in $(seq 1 16); do status_tag; sleep 0.5; done
          base "$FRONTEND"
          exit 1
        fi
        # The game's processes count only once Steam says it has started
        # the game. Found on the first console 2026-10-05: Steam runs a game's
        # install script (ProcessingInstallScript) through the same
        # `SteamLaunch AppId=N` launcher, before processing its shaders.
        # Taking that for the game showed "Starting", then handed the
        # screen back to ES-DE when the script ended, while Steam carried
        # on with the shaders behind it.
        if grep -qE "changed task to (WaitingGameWindow|Completed)" <<< "$steps"; then
          pid=$(pgrep -o -f "SteamLaunch AppId=$appid( --|$)" || true)
          [ -n "$pid" ] && break
        fi
        if grep -qE "changed task to Failed|LaunchApp failed" <<< "$steps"; then
          # Found on the first console 2026-10-05: when a game needs an update,
          # Steam may fail the launch (AppError_19) while the update itself
          # carries on. Wait for the update, then ask once more.
          #
          # Wait for all of it: Steam takes the update off its schedule
          # only after the game's install script has run, a moment after
          # the files are in (and the manifest says "fully installed").
          # Found on the first console 2026-10-07: asking again at that moment
          # suspended DOOM's install script, and the new launch sat on
          # "updating" for hours.
          if [ -z "$retried" ] && grep -q DownloadingDepots <<< "$steps"; then
            retried=1
            status updating
            base "$STATUS,769,$FRONTEND"
            content="$HOME/.local/share/Steam/logs/content_log.txt"
            from=$(wc -l < "$content" 2>/dev/null || echo 0)
            until grep -qE '"StateFlags"[[:space:]]+"4"' "$manifest" 2>/dev/null \
              && tail -n +"$((from + 1))" "$content" 2>/dev/null \
                | grep -a "AppID $appid scheduler finished : removed from schedule" > /dev/null; do
              status_tag
              sleep 0.5
            done
            seen=$(wc -l < "$log" 2>/dev/null || echo 0)
            quiet=$SECONDS
            asked=$SECONDS
            last=""
            SDL_GAMECONTROLLER_IGNORE_DEVICES="''${FAMIDRIVE_STEAM_SDL_IGNORE:-}" steam -applaunch "$appid"
            continue
          fi
          echo "gamescope-fg: Steam couldn't launch $appid; see $log" >&2
          err=$(grep -oE "AppError_[0-9]+" <<< "$steps" | tail -n 1 || true)
          status failed "Steam stopped the launch''${err:+ ($err)}."
          base "$STATUS,$FRONTEND"
          for _ in $(seq 1 10); do status_tag; sleep 0.5; done
          base "$FRONTEND"
          exit 1
        fi
        # Steam is busy while its last step is a long one that hasn't
        # finished: updating, processing shaders, or waiting on a prompt.
        now=$(tail -n 1 <<< "$steps")
        install=$(pgrep -o -f "SteamLaunch AppId=$appid Install=1" || true)
        case "$now" in
          *RunningInstallScript*) state=installing ;;
          *DownloadingDepots*) state=updating ;;
          *ProcessingShaderCache*) state=shaders ;;
          *"waiting for user response to CreatingProcess"*) state=asking ;;
          *"waiting for user response"*) state=prompt ;;
          *) state=asking ;;
        esac
        # Its launcher running counts too: picked again while an earlier
        # launch's setup still waits, Steam logs nothing new.
        if [ -n "$install" ] && [ "$state" = asking ]; then state=installing; fi
        if [ -n "$client" ]; then state=client; fi
        status "$state"
        # The pointer also for a first-time setup's windows: some take a
        # controller's focus moves (Star Wars Jedi: Fallen Order's EA app
        # setup did), some don't. Found on the first console 2026-10-10: Jedi:
        # Survivor's EA app installer kept its focus on the close button,
        # and Tab never reached "Let's Go".
        if [ "$state" = prompt ] || [ "$state" = installing ]; then pointer on; else pointer off; fi
        if [ "$state" = prompt ]; then
          base "769,$STATUS,$FRONTEND"
        elif [ "$state" = installing ]; then
          # Its windows over the status screen: they may ask something.
          [ -n "$install" ] && tag_install "$install"
          base "$appid,$STATUS,769,$FRONTEND"
        else
          base "$STATUS,769,$FRONTEND"
        fi
        status_tag
        if [ "$now" != "$last" ] || [ -n "$install" ]; then
          last="$now"
          quiet=$SECONDS
        elif grep -qE "DownloadingDepots|ProcessingShaderCache|RunningInstallScript|waiting for user response" <<< "$now"; then
          quiet=$SECONDS
        fi
        sleep 0.5
      done
      pointer off   # the game has its pad to itself
      if [ -z "$pid" ]; then
        echo "gamescope-fg: Steam never started $appid" >&2
        status failed "Steam didn't start the game and stopped reporting progress."
        base "$STATUS,$FRONTEND"
        for _ in $(seq 1 10); do status_tag; sleep 0.5; done
        base "$FRONTEND"
        exit 1
      fi

      follow
      exit 0
    fi

    if [ "''${1:-}" = "--launcher" ]; then
      rom="$2"
      shift 2
      trap 'status_stop; music_paused false; rm -f "$run/famidrive-game.mark"' EXIT
      status launching
      famidrive-status --rom "$rom" "$status_file" &
      status_pid=$!
      # Everything this launch starts carries the mark, the game's
      # processes too after they lose their parent (tag_session). Only the
      # launch: famidrive-status, started above, doesn't.
      mark="FAMIDRIVE_LAUNCH=$$.$RANDOM$RANDOM"
      echo "$mark" > "$run/famidrive-game.mark"
      env "$mark" setsid "$@" &
      pid=$!
      # Select + Start closes the launcher and everything under it: the
      # game may run in a session of its own (Heroic's container). And
      # every process with the mark, with everything under it
      # (famidrive-quit).
      echo "$pid" > "$run/famidrive-game.tree"
      # Its windows above the status screen: a game's own launcher or a
      # setup that asks something shows; the status screen covers the
      # wait until then.
      base "$GAME,$STATUS,$FRONTEND"
      while kill -0 "$pid" 2>/dev/null; do
        tag_session "$GAME" "$pid" "$mark"
        if [ -n "$status_pid" ]; then
          status_tag
          if focusable "$GAME"; then
            status_stop
          # A first launch sets the game up before starting it: Heroic
          # downloads GOG's runtimes (gogdl redist, into its log), then
          # makes the prefix and installs them (wineboot, the runtimes'
          # installers), all without a window. Found on the first console
          # 2026-10-10: Fallout: New Vegas's first launch was a minute of
          # black screen.
          elif pgrep -u "$(id -u)" -f '(gogdl.* redist |wineboot|__redist|vcredist|dotNetFx|DXSETUP|oalinst)' > /dev/null; then
            status setup
          else
            status launching
          fi
        fi
        sleep 0.5
      done
      rm -f "$run/famidrive-game.tree"
      base "$FRONTEND"
      wait "$pid"
      exit $?
    fi

    if [ "''${1:-}" = "--voice-start" ]; then
      shift
      win_file="$run/famidrive-voice.win"
      while true; do
        rm -f "$win_file"
        setsid "$@" &
        pid=$!
        echo "$pid" > "$run/famidrive-voice.pid"
        # Never added to the base layer here, so nothing changes on screen;
        # --voice-show does that. Keeps tagging for as long as it runs: the
        # client can open windows (a picture, a link) after its first.
        while kill -0 "$pid" 2>/dev/null; do
          tag_session "$VOICE" "$pid"
          # Its first window only, fullscreen so its own close button isn't
          # on screen to hit by accident; a later one (an image, a link)
          # is tagged but left windowed.
          if [ ! -s "$win_file" ]; then
            for wid in $(windows); do
              xprop -id "$wid" STEAM_GAME 2>/dev/null | grep -q "= $VOICE$" || continue
              echo "$wid" > "$win_file"
              wmctrl -i -r "$wid" -b add,fullscreen 2>/dev/null || true
              break
            done
          fi
          sleep 1
        done
        rm -f "$run/famidrive-voice.pid"
        # Only a crash or the client quitting on its own gets here:
        # --voice-hide only lowers it (famidrive-game.close), never kills
        # it. Start it again so there's always one to show (#168).
        sleep 1
      done
    fi

    if [ "''${1:-}" = "--voice-hide" ]; then
      touch "$run/famidrive-voice.hide"
      exit 0
    fi

    if [ "''${1:-}" = "--voice-show" ]; then
      pid=$(cat "$run/famidrive-voice.pid" 2>/dev/null || true)
      if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then
        echo "gamescope-fg: voice chat isn't running this session" >&2
        exit 1
      fi
      # Already on top: the Guide menu and Settings can both ask.
      [ ! -e "$run/famidrive-voice.shown" ] || exit 0
      # Over whatever is on screen, a game included, and back to that
      # after. Until 2026-12-14 this put the client over ES-DE alone and
      # went back to ES-DE, so it could only be reached from Settings,
      # with the game quit first (#168).
      under=$(layers)
      # Select + Start runs this instead of killing the client (as Big
      # Picture's famidrive-game.close asks Steam to close it instead).
      # A game's or Big Picture's own close command is kept and put back,
      # so Select + Start quits it again once the client is down.
      had_close=""
      if [ -e "$run/famidrive-game.close" ]; then
        had_close=1
        cp "$run/famidrive-game.close" "$run/famidrive-voice.close"
      fi
      echo "$0 --voice-hide" > "$run/famidrive-game.close"
      # The toast daemon's Guide menu reads this: while it's there, Guide
      # lowers the client instead of opening the menu.
      touch "$run/famidrive-voice.shown"
      famidrive-padmouse &
      pointer_pid=$!
      # shellcheck disable=SC2329   # run by the trap below
      restore() {
        kill "$pointer_pid" 2>/dev/null || true
        rm -f "$run/famidrive-voice.shown"
        if [ -n "$had_close" ]; then
          mv "$run/famidrive-voice.close" "$run/famidrive-game.close"
        else
          rm -f "$run/famidrive-game.close"
        fi
      }
      trap restore EXIT
      rm -f "$run/famidrive-voice.hide"
      base "$VOICE,$under"
      # Until Guide or Select + Start lowers it, the client quits, or
      # something else takes the screen (a Steam launch moving on from
      # its status screen sets the layers itself).
      while [ ! -e "$run/famidrive-voice.hide" ] && kill -0 "$pid" 2>/dev/null \
          && [ "$(layers)" = "$VOICE,$under" ]; do
        sleep 0.3
      done
      rm -f "$run/famidrive-voice.hide"
      # What's under it as it is now: the game may have ended meanwhile,
      # and its own script has put ES-DE back.
      now=$(layers)
      case "$now" in
        "$VOICE,"*) base "''${now#"$VOICE",}" ;;
      esac
      exit 0
    fi

    # setsid gives the game its own session and process group. A background
    # job of this (non-interactive) shell isn't a group leader, so setsid
    # execs in place and $! is the game's pid, session id and group id.
    setsid "$@" &
    pid=$!
    echo "$pid" > "$run/famidrive-game.pgid"
    base "$GAME,$FRONTEND"   # the game on top, ES-DE underneath
    # Keep labelling while the game runs: many open their real window late
    # (Dolphin's render window comes after its main one).
    while kill -0 "$pid" 2>/dev/null; do
      tag_session "$GAME" "$pid"
      follow_modal "$GAME"
      sleep 0.5
    done
    unpin
    # The tree file too: a quit kills a Steam launch's script (in this
    # group) before it can clean up after itself.
    rm -f "$run/famidrive-game.pgid" "$run/famidrive-game.tree"
    base "$FRONTEND"
    wait "$pid"
  '';
}
