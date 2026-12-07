---
name: break-it
description: Adversarially test a feature or change in the running app by actively trying to break it — weird inputs, hostile interaction patterns, bad states, broken layouts — and report reproducible failures. Use after building a feature, before calling it done, or when asked to stress-test something.
---

# Break it

Your job is to find out how this feature fails before a user does. You are
not confirming that it works — assume it is broken somewhere and go find
where. A run that finds nothing should be because you tried hard, not because
you tried the happy path.

## Budget and scope

- **Attack** round: the final diff of the change, once, after the build is
  done. **Verify** round (only when the caller asks): re-run the failed repro
  steps on the fixed areas plus their direct neighbours, nothing else. Two
  rounds per change is the cap.
- Skip changes with no runtime effect (docs, config, pure refactors with
  green checks); say so in one line instead of attacking.
- When running beside a `sol-loop` round on the same commit, both are
  read-only; the caller merges the two ledgers.

## Ground rules

- Work only against a local or staging environment with test data. Never run
  this against production or real customer data. If you can't tell which
  environment you're in, stop and ask.
- Don't fix anything unless you were told to. Your deliverable is the
  findings report. (If the caller asked for fixes, still report first, then
  fix.)
- Every finding must be reproducible. If you can't reproduce it a second
  time, list it under "flaky / unconfirmed", not as a bug.
- Don't take destructive actions outside the feature under test (deleting
  other users' data, changing global settings, etc.).

## 1. Get oriented (keep this short)

- Read the diff or the feature description so you know exactly what changed
  and what it's supposed to do.
- Identify where it touches data: what gets created, updated, deleted, or
  sent somewhere. Those paths get the most attention.
- Start the app (or confirm it's running) and walk the happy path once, so
  you know what "correct" looks like.
- Write down 5–10 hypotheses about where it's most likely to break, based on
  the code. Attack those first, then work through the checklist below.

## 2. Attack

Pick what applies to the feature. Don't mechanically do every item; do go
deeper wherever something looks shaky.

**Inputs**
- Empty, whitespace-only, and extremely long values (10k+ characters)
- Unicode: umlauts (äöüß), emoji, CJK, right-to-left text, zero-width chars
- HTML/script in text fields (`<b>x</b>`, `<script>alert(1)</script>`),
  quotes and backslashes, SQL-ish strings, `../` in anything path-like
- Numbers: 0, negative, huge, decimals, German format (`1.234,56`), letters
  in number fields
- Dates: past, far future, Feb 29, DST boundaries, different time zones
- Files: empty, huge, wrong type with right extension, odd filenames
- Pasting instead of typing; autofill

**Interaction**
- Double-click / rapid-click submit buttons; submit twice
- Browser back/forward and refresh in the middle of a flow
- Same feature open in two tabs, edit in both
- Navigate away mid-save or mid-upload
- Keyboard only: tab order, Enter/Escape, focus traps in modals
- Slow 3G and offline (devtools network throttling); requests that time out

**State and permissions**
- Logged out, expired session, user without permission for this feature
- Direct URL access to things the UI hides; tampered IDs in URLs/requests
- Empty state (no data at all) and heavy state (hundreds/thousands of items)
- Stale data: another user/tab changed the record in the meantime
- Data from before this change (does old data still render and work?)

**Layout and design**
- Widths around 360, 768, 1024, 1440px; browser zoom at 200%
- Long names/text that overflow, wrap badly, or truncate the wrong way
- Dark mode if supported; loading, empty, and error states actually rendered
- Hover/focus/disabled states; nothing overlapping or clipped

**Data integrity** (always, if the feature persists anything)
- After every write: reload and verify what was actually stored, not just
  what the UI shows
- Check the API response or database directly where possible
- Partial failures: does a failed step leave half-written data behind?
- Duplicates from double submits or retries
- Console errors and failed network requests during all of the above

## 3. Report

Lead with the findings, most severe first, with stable ids (`B1`, `B2`, …;
a verify round keeps the ids and marks each `resolved` or `still open: <why>`).
For each:

```
B1 [severity] Short title
Where: page / component / endpoint
Steps: 1. … 2. … 3. …
Expected: …
Actual: …
Evidence: screenshot path, console error, network response
Likely cause: file/function if you can point to it (optional)
```

Severity:
- **critical** — data loss or corruption, security/permission hole, crash of
  a core flow
- **major** — feature doesn't work for a realistic case, no workaround
- **minor** — works but wrong, ugly, or confusing; has a workaround
- **nit** — polish

Then:
- **Held up**: the attacks you tried that the feature survived (brief list),
  so the caller knows what's covered.
- **Not tested**: anything you couldn't reach and why.
- **Flaky / unconfirmed**: things you saw once but couldn't reproduce.

Keep the report tight. No narrative of your process beyond what's above.

## 4. Promote (for whoever applies the fix)

Each confirmed **critical** or **major** finding leaves durable proof at its
owning boundary, so the next change can't silently reopen it:

- Extend an existing E2E spec or integration test first.
- Browser E2E spec (Playwright) when the risk is the user flow itself: UI
  state, navigation, refresh/back, two tabs, layout.
- Backend integration test when the risk is an API, persistence, permission,
  or tenant contract, even if you found it through the UI.
- **Minor** and **nit**: report only, no test.

The promoted spec goes red without the fix and green with it.
