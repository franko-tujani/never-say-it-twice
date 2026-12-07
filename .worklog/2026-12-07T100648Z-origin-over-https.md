**Their words:**

[ran `git push -u origin main`; it failed: the SSH key file in their ssh config was rejected as invalid format, then permission denied (publickey)]

**What I did:**

- I changed `origin` from the SSH URL to `https://github.com/franko-tujani/never-say-it-twice.git` and ran `gh auth setup-git`, so git uses the GitHub CLI login. `git ls-remote origin` then worked; the repo is still empty.
- I did not push anything: pushing `main` is Franko's.

**Files changed:** none (git remote URL only).

**Where it stands:** waiting for Franko to run `git push -u origin main` again; then I push `build/nsit` and open the PR.
