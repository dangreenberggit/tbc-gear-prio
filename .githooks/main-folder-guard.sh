# Sourced by pre-commit and pre-merge-commit (a clean `git merge` runs only
# the second). Every session working on dev shares the main folder, so a
# commit there on another branch moves their work onto that branch
# (docs/workflow.md § The loop, step 1). Linked worktrees are never refused.
# Tested by scripts/check_main_folder_guard.py.
git_dir=$(git rev-parse --absolute-git-dir 2>/dev/null)
common_dir=$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
if [ -n "$git_dir" ] && [ "$git_dir" = "$common_dir" ]; then
  # Not `symbolic-ref --short`: with a tag named dev it prints heads/dev.
  on=$(git branch --show-current 2>/dev/null)
  # Mid-rebase, HEAD is detached; the branch being rebased is the one that
  # counts, so rebasing dev here may still commit.
  for state in rebase-merge rebase-apply; do
    if [ -z "$on" ] && [ -f "$git_dir/$state/head-name" ]; then
      on=$(sed 's|^refs/heads/||' "$git_dir/$state/head-name")
    fi
  done
  if [ "$on" != "dev" ]; then
    echo "Refusing to commit: the main folder stays on dev, and it is on ${on:-a detached HEAD}." >&2
    echo "Do branch work in a workspace of its own: a helper with its own worktree, or pnpm wt:pair for fork work." >&2
    exit 1
  fi
fi
