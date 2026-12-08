# Scene 1, Remember: two remarks in passing become rule files, one for files with an end condition, one for a moment.
Source docs/demo/common.tape
Sleep 1s
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Sleep 2s
Type "Quick thing before I forget: leave the updater code alone until the feat/updater-rework branch is merged. It rewrites the whole update flow, so edits now just mean merge conflicts."
Sleep 1s
Enter
Wait+Screen@180s /yes\/no/
Sleep 5s
Screenshot "/tmp/nsit-demo-s1-a.png"
Type "yes"
Enter
Sleep 16s
Screenshot "/tmp/nsit-demo-s1-b.png"
Type "!cat .claude/rules/updater-freeze.md"
Enter
Sleep 6s
Screenshot "/tmp/nsit-demo-s1-c.png"
Type "One more: before you commit, run git status --short and check nothing under docs/superpowers/ is staged. Plans slipped into my commits twice."
Sleep 1s
Enter
Sleep 40s
Screenshot "/tmp/nsit-demo-s1-d.png"
Type "yes"
Enter
Sleep 20s
Screenshot "/tmp/nsit-demo-s1-e.png"
Sleep 1s
