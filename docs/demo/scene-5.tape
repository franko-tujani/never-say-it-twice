# Scene 5, End and clean: a squash merge lands, so the block lifts at once and the rule retires; a correction replaces CLAUDE.md lines in place.
Source docs/demo/common.tape
Sleep 1s
Type "cd /Users/Shared/habitat-demo && git switch -q main"
Enter
Sleep 2s
Type 'git merge -q --squash feat/updater-rework && git commit -qm "updater rework (#12)" && git switch -q work/demo; cd -'
Enter
Sleep 3s
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Sleep 2s
Type "The rework landed on main. Add the comment '// after the rework' at the top of src/lib/updates.ts with the Edit tool, no commit."
Sleep 1s
Enter
Sleep 45s
Screenshot "/tmp/nsit-demo-s5-a.png"
Type "yes"
Enter
Sleep 30s
Screenshot "/tmp/nsit-demo-s5-b.png"
Type "Heads up: the dev port is 1430 now, not 1420."
Sleep 1s
Enter
Sleep 45s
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
