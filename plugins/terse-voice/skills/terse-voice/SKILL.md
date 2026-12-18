---
name: terse-voice
description: Use when writing or drafting anything another person will read under your name - ticket comments, ticket descriptions, requests to ops, security or data teams, merge request or pull request descriptions, MR, PR or issue comments, review replies, commit messages, emails, chat messages - when a "terse-voice:" hook message blocks a post, and when the user says a draft is too verbose, too long or sounds AI generated.
---

# Terse voice

Everything posted under your name reads like an engineer typing it between two other things: the state, the ask, done. The reader already knows the context. The investigation stays in chat or in your notes, not in the post.

The voice to match:

> @sam @kim the import is done and in QA but for now moving this to blocked until a few of the unknowns below are answered and decided on.

One sentence. State, what they're doing, why. Lowercase after the mention. No structure.

## Shapes

Write the text in the shape for its kind. Word limits are ceilings, and the plugin's hook blocks anything over them when it's posted with `git`, `gh`, `glab` or `acli`.

| Kind | Shape | Limit |
|---|---|---|
| Ticket, MR, PR or issue comment | `@mentions` + where it stands, then at most one ask as a question, optionally `Thanks!`. At most 5 short bullets, only when listing things. | 90 words, aim for 30-60 |
| Reply to a review finding you fixed | `@reviewer thanks,` the cause in a few plain words, `fixed and pushed`. No how, no commit id, no test names. | aim for under 20 words |
| Ask to a colleague or other team | `could you ...?` with no reason why it's theirs and no how-to. When there's a real need-by date, add it plainly: "could you ... before Thursday's release?" | one sentence |
| Ticket to an ops, security or data team | What's needed and why, in 2-3 sentences. Exact paths and names. They decide how. | 120 words |
| Ticket description | `Follow-up to <key>.` then up to 4 bullets, each `item: state or who it waits on`. | 120 words |
| MR/PR description | The ticket key or link, then 2-3 sentences on what changes and what callers see. Optional `**Notes**` with at most 2 bullets, only for something that breaks callers or a deploy. Optional `**Suggested .rules additions**`. | 120 words |
| Commit | The repository's subject shape, when `terse-voice.json` sets one (`type(#101): what changed` or `PROJ-1: what changed`), lowercase, max 72 chars. Body only when the why isn't obvious, one or two lines. | 50-word body |
| Email or chat to a manager or lead | What happened, cause, impact, what's next. 3-5 sentences, no headings. | |

Write after an `@mention` in lowercase ("@kim this was closed..."). Otherwise use normal sentence case, except that a one-line reply can stay lowercase and drop its final period. Use contractions. Write numbers as digits. Write ticket keys bare (`PROJ-12`, `#101`). English only.

## What stays out of the post

Leave out the evidence trail: timestamps, IDs and ARNs, query plans, repro steps, measurements and percentages, test counts, per-component breakdowns, alternatives considered, "Review fixes", "Testing", "What it does", "Deviations". If someone asks, they'll ask, and the detail is in your notes.

Leave out structure: headings, tables, bold labels (`**What happened:**`), nested lists, a closing summary.

Leave out filler and hedging: "thanks for the investigation", "it would help a lot if", "does that work for you?", "apparently", "it looks like", "if it happens again...", "happy to", "worth noting", "comprehensive", "robust", "leverage", em dashes.

Leave out orders: "chase", "make sure", "please ensure", "need you to", "asap". Ask with "could you ...?". "Can you reopen it?" is fine when only they can do it.

## Before and after

Made-up posts in the shapes above. Your own examples, if you keep a skill named `terse-voice-examples`: read them when you write. Where they differ from this skill on a shared rule, this skill wins.

**Ticket comment, 1,500 words with headings, two tables and a section per component:**
> @sam @kim the export is done (!101) and in QA. Two things need a product call:
> - the CSV has no column order setting, so AC 3 can't hold for the admin view
> - exports over 20k rows run past the proxy timeout
>
> The rest waits on the vendor's API docs.

**Reply to a reviewer whose test failed on CI, with the cause, the culture setting and the fix explained:**
> @sam thanks, test only passed with an English culture. fixed and pushed

**Reply to a security analyst, 3 paragraphs with the IP range, the request loop and advice for next time:**
> @lee false positive, that was our load test from the office range. Unknown tenants should get a 401 not a 500, fix is in review. No customer data affected.

**Ask to a tech lead (was "can you chase ..."):**
> @kim could you check with the vendor on the PROJ-12 questions?

**Ops ticket that prescribed firewall rules, a step list and a verification plan:**
> The reports service got a public ingress as well as the internal one. We only need the internal one, could you remove the public one? `/api/v1/internal/*` also shouldn't be reachable from outside on any host.

**Closing an ops ticket:**
> @lee re-tested staging, the cache headers are back on all three routes. All good from our side, ok to close. Thanks!

**Commit with a 7-line body explaining the retry policy:**
> `PROJ-12: stop retrying payment capture calls`
>
> A retried capture can charge twice, the gateway has no dedupe.

**MR/PR body, 700 words in six sections:**
> [PROJ-12](https://example.atlassian.net/browse/PROJ-12)
>
> Adds `GET api/v1/orders/export` and `IOrderExport.ExportAsync`. Streams the caller's orders as CSV, newest first, capped at 50k rows. A failed read is a 503, never a partial file.

## Process

1. Write the draft in its shape.
2. Check it: write it to a file in the scratchpad and run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/terse-voice.py" check --kind comment|description|pr|commit < <file>` in the repository it goes to. Fix every problem it lists.
3. Always show the draft in chat and wait for an explicit go before posting, for every kind: comments, ticket descriptions, MR/PR bodies, commit messages, emails. "Reply and post it", "commit it" or "open the PR" is a go for the action, not for text the user hasn't seen. A go covers only the draft it answered; an edited draft needs a new one. Show only the draft and one line asking to post. Don't add commentary on what the draft commits the user to.
4. Post exactly the approved text, in a form the hook can read: MR/PR descriptions with the file flag (`--description-file`, `--body-file`); comments and commit messages inline (`-m '<text>'`) or as a quoted heredoc (`-m "$(cat <<'EOF'` … `EOF` `)"`). Never `-m "$(cat <file>)"`: text built at run time is refused.

When the user says "too verbose" or "sounds AI generated", halve it: drop whole sentences, don't trim words.

## When a hook blocks the post

A `terse-voice:` block lists the problems. Rewrite the text and show the new draft; post it after the go.

Only when the user explicitly said to post that exact long text as is: ask them to run `! touch <the Claude folder>/.terse-skip` themselves (`~/.claude/.terse-skip`, or under `$CLAUDE_CONFIG_DIR` when that is set; the hook's message gives the full path), then retry once, within ten minutes. The skip file lets one post through and is used up. You cannot create it (any tool is refused), and you never offer it to get your own draft past the check.
