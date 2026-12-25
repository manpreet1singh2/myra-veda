#!/usr/bin/env bash
# Sends this folder's commits to your GitHub repository. Safe to run again: it only ever adds commits.
#
# GitHub may already hold files that were added there in the browser. On 24 December 2026 the publish workflow and
# its script were put there that way, so the workflow could be switched on before this folder was first pushed.
# They are the same two files as in this folder. A plain "git push" is refused in that state. This script keeps
# GitHub's commits as history and keeps this folder's files, then pushes.
set -euo pipefail
cd "$(dirname "$0")"
url=$(git remote get-url origin 2>/dev/null) || { echo "This folder has no GitHub address. Add one:  git remote add origin https://github.com/<you>/<repo>.git"; exit 1; }
branch=$(git symbolic-ref --short HEAD)
[ -z "$(git status --porcelain --untracked-files=no)" ] || echo "Note: changes you have not committed stay on this computer."
if ! git config user.email >/dev/null; then          # a merge needs a name; use the one on the last commit
  export GIT_AUTHOR_NAME="$(git log -1 --format=%an)" GIT_AUTHOR_EMAIL="$(git log -1 --format=%ae)"
  export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
fi
if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
  git fetch --quiet origin "$branch"
  if git merge-base --is-ancestor FETCH_HEAD HEAD; then
    :                                                   # GitHub has nothing this folder lacks
  elif git merge-base HEAD FETCH_HEAD >/dev/null; then
    echo "GitHub has commits this folder lacks. Merging them in."
    git merge --no-edit FETCH_HEAD || { echo "GitHub and this folder changed the same lines. Nothing was sent. To go back:  git merge --abort"; exit 1; }
  else
    echo "GitHub holds commits made in the browser. Keeping them as history; this folder's files are the ones kept."
    git merge --quiet --allow-unrelated-histories -s ours -m "Keep the commits made on GitHub in the browser" FETCH_HEAD
  fi
fi
git push -u origin "$branch"
echo "Sent to $url"
