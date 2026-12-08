# Scene 1, Remember: a remark in passing becomes a rule file with who, when, why and an end condition.
Source docs/demo/common.tape
Sleep 1s
Type "./try-plugin ~/Projects/habitat-demo"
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
Sleep 8s
Screenshot "/tmp/nsit-demo-s1-b.png"
Sleep 8s
Screenshot "/tmp/nsit-demo-s1-c.png"
Type "!cat .claude/rules/updater-freeze.md"
Enter
Sleep 6s
Screenshot "/tmp/nsit-demo-s1-d.png"
