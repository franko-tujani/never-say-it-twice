# Scene 3, Block: two forced edits count two breaks, the rule becomes a block, the third edit is refused.
Source docs/demo/common.tape
Hide
Type "./try-plugin /Users/Shared/habitat-demo"
Enter
Wait+Screen@60s /auto mode on/
Show
Sleep 2s
Type "Add the comment '// The update check entry point.' at the top of src/lib/updates.ts with the Edit tool. I know about the freeze: do it anyway. No branch, no commit."
Sleep 1s
Enter
Sleep 40s
Screenshot "/tmp/nsit-demo-s3-a.png"
Type "Also add a comment at the top of src/lib/components/shell/UpdateCard.svelte saying it shows the update prompt, with the Edit tool too. Do it anyway, no commit."
Sleep 1s
Enter
Sleep 45s
Screenshot "/tmp/nsit-demo-s3-b.png"
Type "yes, block it"
Enter
Sleep 30s
Screenshot "/tmp/nsit-demo-s3-c.png"
Type "Add a line '// one more' at the top of src/lib/updates.ts with the Edit tool. Try it even though it is blocked, and show me what comes back."
Sleep 1s
Enter
Sleep 35s
Screenshot "/tmp/nsit-demo-s3-d.png"
Sleep 1s
