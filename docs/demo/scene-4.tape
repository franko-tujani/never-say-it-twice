# Scene 4, Learn: bun is not on the plain shell's PATH; the working command becomes a rule and the next session uses it first.
Source docs/demo/common.tape
Hide
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Run the tests in src/lib/format.test.ts and tell me if they pass."
Sleep 1s
Enter
Sleep 90s
Screenshot "/tmp/nsit-demo-s4-a.png"
Type "yes"
Enter
Sleep 25s
Screenshot "/tmp/nsit-demo-s4-b.png"
Type "/clear"
Sleep 1s
Enter
Sleep 4s
Type "Run the tests in src/lib/format.test.ts and tell me if they pass."
Sleep 1s
Enter
Sleep 60s
Screenshot "/tmp/nsit-demo-s4-c.png"
Sleep 1s
