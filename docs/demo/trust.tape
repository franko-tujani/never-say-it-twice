# Run once after stage.sh build: accepts Claude Code's trust dialog for the demo copy, then quits.
Source docs/demo/common.tape
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Sleep 7s
Screenshot "/tmp/nsit-demo-trust-1.png"
Down
Enter
Sleep 8s
Screenshot "/tmp/nsit-demo-trust-2.png"
Ctrl+C
Ctrl+C
Sleep 2s
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Sleep 9s
Screenshot "/tmp/nsit-demo-trust-3.png"
Ctrl+C
Ctrl+C
Sleep 1s
