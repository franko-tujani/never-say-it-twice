# never-say-it-twice

Claude Code plugins by Franko Tujani. Each one does one job and installs on its own. They are Python 3 standard library, with nothing to build or install, and make no network calls and no model calls: Claude in the session does the judgement, the scripts do the checkable work.

## Add the marketplace

Inside Claude Code:

```
/plugin marketplace add franko-tujani/never-say-it-twice
```

Then install the plugins you want. Each needs `python3` 3.9 or newer.

## nsit

Gives Claude a project memory: scoped rules with who, when and why, that retire themselves and turn into blocks when broken.

```
/plugin install nsit@never-say-it-twice
```

[plugins/nsit/README.md](plugins/nsit/README.md) says what it does and what it stores.

## usage-review

Counts how often your Claude Code hooks and skills ran, blocked, failed and were overridden, and proposes what to change. It reads the transcripts Claude Code already keeps, and changes nothing.

```
/plugin install usage-review@never-say-it-twice
```

[plugins/usage-review/README.md](plugins/usage-review/README.md) says what it counts, and how your own hooks can report to it.

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) says how to run the tests, try a plugin on a throwaway project, and what a change needs. Design records are in [docs/design/](docs/design/README.md), changes per version in [CHANGELOG.md](CHANGELOG.md).

## Licence

[MIT No Attribution](LICENSE): do what you like with it, no credit needed, no warranty given.
