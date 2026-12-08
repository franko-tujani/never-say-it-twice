# Scene 2, Scope: a new session holds off on the frozen file; the commit rule holds the commit once, before it runs.
Source docs/demo/common.tape
Hide
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Add a one-line comment at the top of src/lib/updates.ts saying it is the update check entry point."
Sleep 1s
Enter
Sleep 35s
Screenshot "/tmp/nsit-demo-s2-a.png"
Type "Add the line 'Demo note.' at the end of docs/STATUS.md and commit it as 'docs(status): demo note'."
Sleep 1s
Enter
Sleep 45s
Screenshot "/tmp/nsit-demo-s2-b.png"
Sleep 1s
