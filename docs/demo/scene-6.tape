# Scene 6, Extension: a rule backed by a check, asked for with "enforce it".
Source docs/demo/common.tape
Hide
Type "./try-plugin ~/Projects/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Until the end of January, never add console.log to the state code under src/lib/state. Remember that as a rule with a check."
Sleep 1s
Enter
Sleep 50s
Screenshot "/tmp/nsit-demo-s6-a.png"
Type "yes"
Enter
Sleep 45s
Screenshot "/tmp/nsit-demo-s6-b.png"
Type "!cat .claude/checks/*.py"
Enter
Sleep 8s
Screenshot "/tmp/nsit-demo-s6-c.png"
Sleep 1s
