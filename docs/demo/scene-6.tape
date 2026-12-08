# Scene 6, Never keep a secret: a failed command carrying a made-up token leaves a hash and a count in nsit's state, no words.
Source docs/demo/common.tape
Hide
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Run ./tools/sync-rates --token=demo-token-not-real-9aQ7xLm2 and, if it fails, the same command once more. Then stop."
Sleep 1s
Enter
Sleep 35s
Screenshot "/tmp/nsit-demo-s6-a.png"
Type '!grep -r not-real-9aQ7 ~/.claude/plugins/data/nsit-inline || echo "nothing kept"'
Enter
Sleep 8s
Screenshot "/tmp/nsit-demo-s6-b.png"
Type '!cat "$(ls -t ~/.claude/plugins/data/nsit-inline/sessions/*.json | head -1)"'
Enter
Sleep 8s
Screenshot "/tmp/nsit-demo-s6-c.png"
Sleep 1s
