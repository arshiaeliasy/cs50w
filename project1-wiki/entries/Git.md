# Git

**Git** is a distributed version control system written by Linus Torvalds in 2005 to manage
the Linux kernel. Every clone is a full copy of the repository, including its entire
history, so almost everything works offline.

## The three places

1. **Working tree** -- the files you edit.
2. **Staging area** (the index) -- changes you have marked for the next commit.
3. **Repository** -- the committed history.

A change travels through them in that order.

## Everyday commands

```bash
git status                  # what has changed
git add path/to/file        # stage a change
git commit -m "message"     # record a snapshot
git log --oneline           # list recent commits
git diff                    # unstaged changes
git diff --staged           # staged changes
```

## Branching

```bash
git switch -c feature/wiki-search   # create and switch
git switch main                     # go back
git merge feature/wiki-search       # merge into main
```

Branches in Git are just movable pointers to commits, which is why creating one is
instantaneous no matter how large the project is.

## Remotes

```bash
git remote add origin https://github.com/me50/USERNAME.git
git push -u origin main
git pull
```

## Why it matters for coursework

CS50W asks you to push each project to its own branch. That means one repository can hold
every assignment without their files colliding -- each branch carries its own history.

## See also

- [[CS50W]]
- [[Markdown]]
