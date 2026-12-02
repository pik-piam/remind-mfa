---
name: pr-writing
description: Write and open a pull request for remind-mfa in the maintainer's style (Conventional Commits title, brief "Summary" bullets, no attribution). Use when asked to open, create or describe a PR.
---

# Writing a PR for remind-mfa

## Title

Conventional Commits with the types `feat`, `fix`, `docs` or `chore`, in lower case and imperative mood,
without a final period. Examples:
- `feat: add losses process to cement`
- `feat: unify approaching time of the data blender`
- `fix: fix structure split target summing to zero for regions without known structure types`

## Body

Keep it short. Small changes need only one to three bullet points.

```markdown
## Summary
- What changed, as full sentences in present tense ("Cement gets ...", "X is renamed to Y.").
- Name processes, flows, parameters, files and config keys in backticks, e.g. `losses => sysenv`.
- State whether results change. If they do not, say so in one sentence.

## Why
Only if the reason is not obvious from the summary. One short paragraph.

## Note
Only for side effects the reviewer must know, e.g. regenerated docs or a dependency on another PR.
```

Rules:
- Describe the final state of the change, not the history of the work on it (no reverted attempts, no
  check runs, no test counts).
- Plain, factual language. No praise, no filler, no emojis.
- Do not add any attribution line or "Generated with" footer, and no co-author line in the PR body.
- Do not add a note that docs are still to be updated.

## Opening the PR

Branches are pushed to the fork `origin` (e.g., `bennet21/remind-mfa`), while PRs target `upstream`
(`pik-piam/remind-mfa`). `gh` has no default repository set, so always pass both explicitly:

```bash
gh pr create --repo pik-piam/remind-mfa --base main --head bennet21:<branch> \
  --title "<type>: <title>" --body "$(cat <<'EOF'
## Summary
- ...
EOF
)"
```

Before creating the PR, check that the branch is committed and pushed (`git status -sb`) and that no PR
exists yet (`gh pr list --repo pik-piam/remind-mfa --head <branch>`). Do not commit or push without being
asked.
