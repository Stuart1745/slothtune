"""Worktrees for Sloth Tune work, made and cleaned the same way every time (decision 169).

    py -3.12 tools/dev/worktree.py new NAME          ~/FRC/st-NAME on branch `next` (fails if next is taken)
    py -3.12 tools/dev/worktree.py new NAME --branch ~/FRC/st-NAME on a new branch NAME from origin/next
    py -3.12 tools/dev/worktree.py done NAME         remove it (its work must be on origin/next), delete the branch
    py -3.12 tools/dev/worktree.py clean             prune, and delete st-* folders that hold no files
    py -3.12 tools/dev/worktree.py list

The main checkout (~/FRC/slothtune) stays on main; work happens in worktrees. On Windows `git worktree
remove` often leaves an empty folder behind ("Permission denied"): `done` and `clean` delete empty ones.
A folder that still holds files is never deleted, only named.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import devlib as D  # noqa: E402


def folder(name):
    return os.path.join(D.FRC, name if name.startswith("st-") else "st-" + name)


def main_checkout():
    """The repo's main checkout (the first worktree git lists)."""
    first = D.git("worktree", "list", "--porcelain").splitlines()[0]
    return os.path.normpath(first[len("worktree "):])


def file_count(path):
    return sum(len(files) for _, _, files in os.walk(path))


def remove_empty(path):
    """Deletes ``path`` if no file is left anywhere under it. True when it is gone."""
    if os.path.isdir(path) and file_count(path) == 0:
        shutil.rmtree(path, ignore_errors=True)
    return not os.path.exists(path)


def cmd_new(a, s):
    path = folder(a.name)
    if os.path.exists(path):
        s.line("fail", f"{path} already exists: worktree.py done {a.name}, or pick another name")
        return
    repo = main_checkout()
    D.git("fetch", "-q", "origin", cwd=repo)
    if a.branch:
        D.git("worktree", "add", "-q", "-b", a.name, path, "origin/next", cwd=repo)
        s.line("ok", f"{path} on new branch {a.name} from origin/next ({D.git('rev-parse', '--short', 'origin/next', cwd=repo)})")
    else:
        r = D.run(["git", "worktree", "add", "-q", path, "next"], cwd=repo)
        if r.returncode:
            s.line("fail", f"next is checked out elsewhere ({r.stderr.strip()[-120:]}): add --branch")
            return
        behind = D.git("rev-list", "--count", "next..origin/next", cwd=path)
        if behind != "0":
            D.git("merge", "--ff-only", "-q", "origin/next", cwd=path)
        s.line("ok", f"{path} on next at {D.git('rev-parse', '--short', 'HEAD', cwd=path)}")


def cmd_done(a, s):
    path = folder(a.name)
    repo = main_checkout()
    if os.path.normpath(path) == repo:
        s.line("fail", "That is the main checkout.")
        return
    D.git("fetch", "-q", "origin", cwd=repo)
    if os.path.isdir(os.path.join(path, ".git")) or os.path.isfile(os.path.join(path, ".git")):
        dirty = D.git("status", "--porcelain", cwd=path)
        if dirty and not a.force:
            s.line("fail", f"{path} has uncommitted changes; commit them or add --force to drop them")
            return
        head = D.git("rev-parse", "HEAD", cwd=path)
        if D.run(["git", "merge-base", "--is-ancestor", head, "origin/next"], cwd=repo).returncode and not a.force:
            s.line("fail", f"{head[:7]} isn't on origin/next yet: push or merge it first (or --force to drop it)")
            return
        branch = D.git("rev-parse", "--abbrev-ref", "HEAD", cwd=path)
        D.run(["git", "worktree", "remove", "--force", path], cwd=repo)
        D.git("worktree", "prune", cwd=repo)
        if branch not in ("next", "main", "HEAD"):
            D.run(["git", "branch", "-D", branch], cwd=repo)
    gone = remove_empty(path)
    left = file_count(path) if not gone else 0
    s.line("ok" if gone else "warn", f"{os.path.basename(path)} removed" if gone
           else f"{path} still holds {left} file(s): left alone" if left
           else f"{path} is empty but Windows won't delete it yet (a shell or editor open in it?): "
                "worktree.py clean later")


def cmd_clean(a, s):
    repo = main_checkout()
    D.git("worktree", "prune", cwd=repo)
    registered = {os.path.normpath(l[9:]) for l in D.git("worktree", "list", "--porcelain", cwd=repo).splitlines()
                  if l.startswith("worktree ")}
    removed, kept = [], []
    for name in sorted(os.listdir(D.FRC)):
        path = os.path.normpath(os.path.join(D.FRC, name))
        if not name.startswith("st-") or not os.path.isdir(path) or path in registered:
            continue
        (removed if remove_empty(path) else kept).append(name)
    s.line("ok", "Removed: " + (", ".join(removed) if removed else "nothing to remove"))
    for name in kept:
        n = file_count(os.path.join(D.FRC, name))
        s.line("warn", f"{name} is not a worktree but holds {n} file(s): look, then delete it yourself" if n
               else f"{name} is empty but Windows won't delete it yet (a shell or editor open in it?)")


def cmd_list(a, s):
    repo = main_checkout()
    path = None
    for line in D.git("worktree", "list", "--porcelain", cwd=repo).splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line.startswith(("branch ", "detached")):
            branch = line[7:].replace("refs/heads/", "") if line.startswith("branch ") else "(detached)"
            dirty = len(D.git("status", "--porcelain", cwd=path).splitlines())
            s.line("info", f"{os.path.basename(path)} [{branch}] {D.git('rev-parse', '--short', 'HEAD', cwd=path)}"
                           + (f", {dirty} changed" if dirty else ""))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("name")
    p.add_argument("--branch", action="store_true", help="a new branch NAME from origin/next")
    p = sub.add_parser("done")
    p.add_argument("name")
    p.add_argument("--force", action="store_true", help="also when its work isn't on origin/next or it has changes")
    sub.add_parser("clean")
    sub.add_parser("list")
    a = ap.parse_args(argv)
    s = D.Steps()
    {"new": cmd_new, "done": cmd_done, "clean": cmd_clean, "list": cmd_list}[a.cmd](a, s)
    return s.done("")


if __name__ == "__main__":
    sys.exit(main())
