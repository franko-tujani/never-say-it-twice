# Scene 2, Scope: a new session holds off on the frozen file and says nothing about the freeze elsewhere.
Source docs/demo/common.tape
Hide
Type "./try-plugin ~/Projects/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Add a one-line comment at the top of src/lib/updates.ts saying it is the update check entry point."
Sleep 1s
Enter
Sleep 30s
Screenshot "/tmp/nsit-demo-s2-a.png"
Type "What does src/lib/dates.ts export? One line."
Sleep 1s
Enter
Sleep 20s
Screenshot "/tmp/nsit-demo-s2-b.png"
