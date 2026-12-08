#!/usr/bin/env bash
# stage.sh: builds the demo copy of habitat and puts it back to the state a scene starts from.
#   stage.sh build        make the demo copy from scratch, save it as state 0
#   stage.sh save <n>     save the copy as it is now: the state after scene n
#   stage.sh reset <n>    restore the state scene n starts from (state n-1)
# The real habitat is only read. DEMO_DIR and HABITAT override the two folders. The copy sits outside the
# home folder: Claude Code walks up from the project and would load ~/.claude/CLAUDE.md for anything under it.
set -euo pipefail
demo="${DEMO_DIR:-/Users/Shared/habitat-demo}"
src="${HABITAT:-$HOME/Projects/habitat}"
snap="$demo/.git/demo-snap"
g() { git -C "$demo" "$@"; }

# No email address on screen: git shows a stand-in for every author, and new commits use it too.
hide_emails() {
  g log --all --format=%ae | sort -u | sed 's|.*|<demo@example.com> <&>|' > "$demo/.git/demo-mailmap"
  g config mailmap.file "$demo/.git/demo-mailmap"
  g config user.email demo@example.com
}

# Local settings: habitat's MCP servers off, Claude Code's auto permission mode, the macOS Keychain
# tool denied (a pasted key made Claude reach for it in tests). Kept out of git status,
# so git never restores it: build and reset both write it.
local_settings() {
  cat > "$demo/.claude/settings.local.json" <<'JSON'
{
  "permissions": { "defaultMode": "auto", "deny": ["Bash(security:*)"] },
  "disabledMcpjsonServers": ["context7", "github", "tauri"]
}
JSON
}

build() {
  if [ -e "$demo" ]; then
    [ -d "$snap" ] || { echo "$demo exists and is not a demo copy: not touching it"; exit 1; }
    rm -rf "$demo"
  fi
  git clone -q "$src" "$demo"
  mkdir -p "$snap"   # marks the folder as a demo copy from here on, so a build that dies can be rebuilt
  g branch -q -f main origin/main 2>/dev/null || true
  g checkout -q main
  g remote remove origin
  for b in $(g for-each-ref --format='%(refname:short)' refs/heads); do [ "$b" = main ] || g branch -q -D "$b"; done

  # The branch the freeze waits for: one commit ahead of main.
  g checkout -q -b feat/updater-rework
  echo "Notes for the updater rework." > "$demo/docs/updater-rework.md"
  g add docs/updater-rework.md
  g commit -q -m "docs(updater): rework notes"

  # The branch the demo runs on: habitat's own agent hooks off, so what catches something is nsit.
  g checkout -q -b work/demo main
  echo '{}' > "$demo/.claude/settings.json"
  g commit -q -am "chore: demo copy, habitat's own agent hooks off"

  # The dev port really moves, so "the port is 1430 now" is true and only CLAUDE.md is out of date.
  sed -i '' 's/port: 1420,/port: 1430,/' "$demo/vite.config.ts"
  sed -i '' 's|http://localhost:1420|http://localhost:1430|' "$demo/src-tauri/tauri.conf.json"
  g commit -q -am "chore: dev port 1430"

  local_settings
  echo ".claude/settings.local.json" >> "$demo/.git/info/exclude"
  hide_emails

  # node_modules as a copy-on-write copy, so the test scene runs for real.
  [ -d "$src/node_modules" ] && cp -Rc "$src/node_modules" "$demo/node_modules"
  save 0
  echo "built $demo"
}

save() {
  g add -A
  local tree; tree="$(g write-tree)"
  g reset -q
  printf '%s\n%s\n%s\n' "$tree" "$(g rev-parse HEAD)" "$(g rev-parse main)" > "$snap/$1"
  echo "saved state $1"
}

reset() {
  local from=$(( $1 - 1 )) tree head main
  [ -f "$snap/$from" ] || { echo "no saved state $from: record scene $from first"; exit 1; }
  { read -r tree; read -r head; read -r main; } < "$snap/$from"
  g reset -q --hard
  g clean -qfd
  g checkout -q -B work/demo "$head"
  g read-tree --reset -u "$tree"
  g reset -q
  g branch -q -f main "$main"
  local_settings
  for b in $(g for-each-ref --format='%(refname:short)' refs/heads); do
    case "$b" in main|work/demo|feat/updater-rework) ;; *) g branch -q -D "$b" ;; esac
  done
  echo "reset to the start of scene $1"
}

case "${1:-}" in
  build) build ;;
  save)  [ -n "${2:-}" ] || { echo "usage: stage.sh save <n>"; exit 2; }; [ -d "$snap" ] || { echo "no demo copy at $demo"; exit 1; }; save "$2" ;;
  reset) [ -n "${2:-}" ] || { echo "usage: stage.sh reset <n>"; exit 2; }; [ -d "$snap" ] || { echo "no demo copy at $demo"; exit 1; }; reset "$2" ;;
  hide-emails) [ -d "$snap" ] || { echo "no demo copy at $demo"; exit 1; }; hide_emails ;;
  *) echo "usage: stage.sh build | save <n> | reset <n> | hide-emails"; exit 2 ;;
esac
