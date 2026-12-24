---
name: minimal-skill
description: "Use when checking that the audit finds nothing to fix: a three-step skill with one example."
---

# Minimal skill

1. Read the input file named on the command line.
2. Check every row against the header.
3. Report the mismatches, one per line.

## Example

Expected output:

```
row 4: expected 2026-01-01, found 01/01/2026
```
