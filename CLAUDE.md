# Instructions for agents working in this repo

## Pull requests: merge without waiting for a human

- Do not wait for a human review or approval. CI is the gate.
- **Right after opening a PR, turn on auto-merge:** `gh pr merge <N> --auto --squash`. GitHub then merges it by itself the moment CI is green, even if your session has ended. The branch is deleted automatically.
- Then watch its CI run until it finishes (`gh pr checks <N> --watch`).
- **If CI passes,** auto-merge merges it into `main`. If auto-merge was not on for some reason, merge it yourself straight away (squash merge).
- **If CI fails or the PR has merge conflicts, fix it yourself and keep going until CI passes:**
  1. Bring in the latest `main` (`git fetch origin main` then `git merge origin/main`).
  2. Resolve every conflict, keeping both sides' intent. Do not drop someone else's code to make a conflict go away.
  3. Fix whatever CI reports (failing tests, lint, build errors).
  4. Push, then wait for CI again.
  5. Repeat until CI passes; auto-merge then merges it.
- Never merge a PR whose CI is failing or still running, and never skip or disable CI checks to get a green run.

## First job: clear the backlog of open PRs

Before starting any new task, get every PR that is already open merged into `main`:

1. List all open PRs and work through them one at a time, oldest first (lowest number first).
2. For each PR: turn on auto-merge (`gh pr merge <N> --auto --squash`), merge in the latest `main`, resolve conflicts, and fix the code until CI passes. Auto-merge then merges it.
3. If a PR targets another branch instead of `main`, retarget it to `main` and merge in `main` before fixing it.
4. If a PR's work is already on `main` (fully covered by earlier merges), close it with a short comment saying which PR covered it.
5. After the last PR is merged, make sure CI passes on `main` itself. If it doesn't, fix it in a new PR from `main` and merge that.

Only start new tasks once no open PRs are left and `main` is green.

## No stacked PRs or commits

- Always branch from the latest `origin/main`. Never branch from another feature branch.
- Every PR targets `main` and holds only its own task's changes.
- Do not start a new task on top of an unmerged branch. Merge the current PR first (see above), then start the next task from a fresh `main`.
- If a task truly depends on code that isn't on `main` yet, get that PR merged first instead of stacking on it.
- Keep each branch to one clear task. Do not pile unrelated follow-up commits onto an open PR.