# Scene 5, End and clean: the branch lands on main, so the freeze retires; a correction replaces CLAUDE.md lines in place.
Source docs/demo/common.tape
Sleep 1s
Type "git -C ~/Projects/habitat-demo branch -f main feat/updater-rework"
Enter
Sleep 2s
Type "./try-plugin ~/Projects/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Sleep 2s
Type "Any housekeeping on the project rules before I start?"
Sleep 1s
Enter
Sleep 35s
Screenshot "/tmp/nsit-demo-s5-a.png"
Type "yes"
Enter
Sleep 25s
Screenshot "/tmp/nsit-demo-s5-b.png"
Type "Heads up: the Tauri dev port is 1421 now, not 1420. The config change is on another branch."
Sleep 1s
Enter
Sleep 40s
Screenshot "/tmp/nsit-demo-s5-c.png"
Type "yes"
Enter
Sleep 30s
Screenshot "/tmp/nsit-demo-s5-d.png"
Type "!git diff --stat CLAUDE.md"
Enter
Sleep 8s
Screenshot "/tmp/nsit-demo-s5-e.png"
Sleep 1s
