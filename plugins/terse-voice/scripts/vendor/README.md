# Vendored parser

`parable.py` is `src/parable.py` from https://github.com/ldayton/Parable at commit
`5b23c838111f1c9c2cb3ef5f1e8170ebc2ce9abe`, unmodified. `LICENSE` is Parable's, from the same commit (MIT).

| File | SHA-256 |
|---|---|
| `parable.py` | `c5b1b1cc72910db56e2eaf2ccb49f97e48216a7f080e42be200bd390d36e7538` |
| `LICENSE` | `840e9bfb9542bb171ffadfd9bb059291e0eaf717ae979a2fbd9ab58cbf1b6650` |

Both were downloaded from `https://raw.githubusercontent.com/ldayton/Parable/<commit>/` and checked against
these sums.

## To update

1. Replace `parable.py` and `LICENSE` with the files of the new commit, unedited.
2. Record the commit and both checksums here.
3. Run the plugin's tests on Python 3.9: `cd plugins/terse-voice && /usr/bin/python3 -m unittest discover -s tests`.
4. Run the comparison of the hook's reader against the Go reader (see the design spec, section Tests).
