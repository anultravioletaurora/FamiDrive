# What Steam's own logs say about the client itself, for gamescope-fg
# --steam. In a file of its own so tests/gamescope_fg_test.py can run it
# without a TV.

# client_updating BOOTSTRAP_LOG: whether Steam is still updating itself
# before it starts. Only the newest start counts. A client that's already
# up downloads its next update in the background and still takes launches,
# so what follows "Background update loop" doesn't count.
client_updating() {
  awk '
    / Startup - / { busy = 0; up = 0 }
    / Background update loop / { busy = 0; up = 1 }
    / (Verification complete|Nothing to do)/ { busy = 0 }
    !up && / (Downloading update|Download complete|Found pending update|Installing update|Extracting package|Update complete)/ { busy = 1 }
    END { exit !busy }
  ' "$1" 2>/dev/null
}

# client_restarted CONSOLE_LOG SEEN APPID: the line on which a client that
# was never asked for APPID logged its start, if there is one after line
# SEEN. Prints nothing when that client was started with -applaunch APPID,
# or has been handed it since. A client logs its own start with
# -srt-logger-opened; a command handed to a running one doesn't have it.
client_restarted() {
  awk -v seen="$2" -v ask="'-applaunch' '$3'" '
    NR <= seen || !/ ExecCommandLine: / { next }
    index($0, ask) { at = 0; next }
    /-srt-logger-opened/ { at = NR }
    END { if (at) print at }
  ' "$1" 2>/dev/null || true
}
