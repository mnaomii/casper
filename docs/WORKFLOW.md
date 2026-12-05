# Team workflow: git + GitHub board

Everyone, and every AI agent working for someone, follows this. One task = one issue = one worktree = one branch = one PR.

| Step | What | Command (short) |
|---|---|---|
| 1. Find | Pick your next open issue: `must` first, earliest milestone, dependencies done | `gh issue list --label role:A --label must` |
| 2. Claim | Move the card to **In Progress** on the board | drag the card, or the `gh project item-edit` command below |
| 3. Isolate | New **worktree + branch** for this task only | `git worktree add ../wt/A2.1 -b 12-A2.1-parser origin/main` |
| 4. Commit | Small commits with the task ID | `git commit -m "feat(A2.1): parse CSI lines"` |
| 5. Check | Rebase on `main`, run the local checks | `git rebase origin/main` + `tools/check.sh` |
| 6. PR | PR body contains `Closes #12`; turn on auto-merge right away | `gh pr create` + `gh pr merge --auto --squash` |
| 7. Merge | GitHub squash-merges by itself when CI is green and deletes the branch; you remove the worktree | `gh pr checks --watch`, then `git worktree remove` |

Board: https://github.com/users/mnaomii/projects/1 · Repo: https://github.com/mnaomii/polihack-v20

Examples below use issue **#12** = task **A2.1** "Serial line parser". Replace them with your own.

---

## 0. One-time setup (per laptop)

```bash
git clone https://github.com/mnaomii/polihack-v20.git
cd polihack-v20
gh auth login                      # if gh is not logged in yet
```
Then create the Python venv and `.env` as described in the team card T1 (`docs/tasks/T-tasks.md`).
Worktrees go in a folder **next to** the repo: `../wt/` (so `polihack-v20/` and `wt/` are siblings).

## 1. Find your next task

```bash
gh issue list --repo mnaomii/polihack-v20 --state open --label role:A --label must
gh issue view 12 --repo mnaomii/polihack-v20
```
- Pick `must` before `should` before `stretch`, earliest milestone first (C1 → C2 → C3 → SUN10).
- Read the card's **Depends on** line: those issues must be closed (or the card says how to work against a mock).
- Issues are pre-assigned to the role owner. Never take an issue that is already **In Progress**.

## 2. Claim it: move the card to In Progress

On the board, drag the card to **In Progress**. Or from the command line (bash; in PowerShell use `$ITEM = ...` and `$ITEM`):
```bash
ITEM=$(gh project item-list 1 --owner mnaomii --format json --limit 500 --jq '.items[] | select(.content.number==12) | .id')
gh project item-edit --project-id PVT_kwHODgfWxc4Buq2q --id "$ITEM" \
  --field-id PVTSSF_lAHODgfWxc4Buq2qzhsuOzw --single-select-option-id 47fc9ee4
```
Status option ids: Todo `f75ad846` · In Progress `47fc9ee4` · Done `98236657`.

## 3. Isolate: one worktree + branch per task

From the main checkout (`polihack-v20/`):
```bash
git fetch origin
git worktree add ../wt/A2.1 -b 12-A2.1-parser origin/main
cd ../wt/A2.1
cp ../../polihack-v20/.env .env          # .env is not in git; PowerShell: Copy-Item ..\..\polihack-v20\.env .env
```
- **Branch name:** `<issue#>-<task ID>-<short-slug>`, e.g. `12-A2.1-parser`.
- **Why a worktree:** each task gets its own folder. Two AIs on one laptop never touch each other's files, and your main checkout stays clean on `main`.
- **Python:** reuse the venv of the main checkout: `../../polihack-v20/.venv/bin/python` (Windows: `..\..\polihack-v20\.venv\Scripts\python.exe`). If your task changes `requirements.txt`, re-run `pip install -r backend/requirements.txt` with that interpreter.
- Never run two agents in the same worktree.

## 4. Commit small, with the task ID

```bash
git add backend/bvl/ingest/parser.py backend/tests/test_parser.py   # only the files your card lists
git commit -m "feat(A2.1): parse CSI and HB lines"
```
Prefixes: `feat`, `fix`, `test`, `docs`, `ci`, `chore`. Format: `<prefix>(<task ID>): <what>`.
No `Co-Authored-By:` trailer for any AI (see Rules).
Don't use `git add .`: it picks up stray files.

## 5. Before pushing: rebase + local checks

```bash
git fetch origin
git rebase origin/main                   # fix conflicts now, not in the PR
tools/check.sh                           # Windows: tools\check.ps1 ; until they exist: pytest
git push -u origin 12-A2.1-parser        # after a later rebase: git push --force-with-lease
```

## 6. Open the PR

```bash
gh pr create --base main --title "A2.1: Serial line parser" --body "Closes #12

What to look at: <one or two lines>"
gh pr merge --auto --squash              # GitHub merges by itself once CI is green
gh pr checks --watch                     # optional: watch CI
```
- **Always turn on auto-merge right after `gh pr create`.** Nobody has to wait for CI and click Merge: GitHub merges as soon as `test` and `lint` pass, even if your AI session has ended.
- The PR body **must** contain `Closes #<issue>`: merging then closes the issue and the board moves the card to **Done** automatically.
- CI red → fix it in the **same worktree**, push again. Don't open a new issue for a CI fix.
- No mandatory approval: **CI green is the gate**, for every task including the cyber/security ones (rules, desk agent, portal auth). No human read-through is needed before merging; auto-merge merges as soon as CI passes.

## 7. Merge and clean up

Auto-merge (step 6) merges the PR and deletes the remote branch once CI is green. Then clean up from the main checkout:
```bash
cd ../../polihack-v20
git worktree remove ../wt/A2.1
git branch -D 12-A2.1-parser
git pull
```
If auto-merge was not turned on, merge by hand with `gh pr merge 12-A2.1-parser --squash` after CI is green.

---

## Rules

- **Never commit directly to `main`.** Everything goes through a PR.
- **Branches live less than ~4 hours.** Merge early, merge often (2–3× a day per person).
- **Stay in your lane:** edit only the files your card lists. Shared files (`backend/bvl/core/events.py`, the contract, `config/*.yaml`) are changed only by their owner (contract §3).
- **Rule registration:** everyone's rule lands in `backend/bvl/rules/__init__.py`. Each rule PR adds **only its own one line** to the rule table (contract §13.1) and touches nothing else in that file. B resolves merge conflicts there.
- **Recordings stay out of git:** `recordings/` is gitignored and shared via the team drive. The only committed recording is the CI fixture `backend/tests/fixtures/replay/s1-normal.jsonl` (MACs hashed), contract §7.
- **No AI co-authors, anywhere.** AI agents never add themselves as author or co-author: no `Co-Authored-By: Claude …` (or any other AI) trailer in commit messages; no "Generated with Claude Code" or other AI attribution line in PR descriptions, issue bodies or comments. Commits and PRs are authored only by the human teammate. Put this rule in your AI's instructions (e.g. the repo `CLAUDE.md`) so it carries over.
- **Broken `main` = everyone stops.** First fix: revert the bad merge in a PR (`git revert <sha>`), then investigate.
- **Announce shared-file edits** in the team chat before you start.
- **Unfinished at demo time:** switch it off (don't register the rule / config flag), never leave half-working code on `main`.
- **Card unclear?** Comment the question on the issue and ask the role owner. Don't guess.
- **CI only, no CD:** workflows build, lint and test. Nothing deploys automatically; laptops update with `git pull`.
- **Public repo:** never commit `.env`, tokens, salts or real passwords.
