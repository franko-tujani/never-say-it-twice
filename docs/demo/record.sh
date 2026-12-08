#!/usr/bin/env bash
# record.sh <n>|trust: puts the demo copy at the start of scene n, then renders docs/demo/scene-<n>.tape
# with vhs into ~/Projects/nsit/demo-out/takes/. The recorded shell gets a clean environment, so nothing
# from the session that starts the recording (a Claude Code session, say) shows up in the take.
# PATH is passed on as it is: scene 4 shows bun missing from a plain shell, so start this from a shell
# that does not have bun on its PATH.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; repo="$(cd "$here/../.." && pwd)"
out="${DEMO_OUT:-$HOME/Projects/nsit/demo-out}/takes"; mkdir -p "$out"
name="$1"
case "$name" in trust) tape="$here/trust.tape" ;; *) tape="$here/scene-$name.tape"; "$here/stage.sh" reset "$name" ;; esac
vhs="$(nix shell nixpkgs#vhs -c sh -c 'command -v vhs')"
cd "$repo"
env -i HOME="$HOME" USER="$USER" LANG="${LANG:-en_US.UTF-8}" TERM=xterm-256color TMPDIR="${TMPDIR:-/tmp}" \
  PATH="$(dirname "$vhs"):$PATH" \
  "$vhs" "$tape" -o "$out/$( [ "$name" = trust ] && echo trust || echo "scene-$name" ).mp4"
