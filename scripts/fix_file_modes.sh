#!/bin/sh
# Clears the executable bit from each staged file given as an argument, unless
# the staged content starts with a `#!` line. lefthook's `fix-file-modes`
# pre-commit command runs this script with the staged files.
for f in "$@"; do
    if [ "$(git ls-files --format '%(objectmode)' -- "$f")" = "100755" ]; then
        if git show :"$f" 2>/dev/null | head -1 | grep -q '^#!'; then
            continue
        fi
        git update-index --chmod=-x -- "$f"
        chmod -x "$f"
        echo "fix-file-modes: removed +x from $f"
    fi
done
