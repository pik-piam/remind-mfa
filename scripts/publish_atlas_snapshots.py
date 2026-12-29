"""
Publish snapshots of the private ATLAS repos to their public counterparts.

    uv run scripts/publish_atlas_snapshots.py                          # build, push, update submodules
    uv run scripts/publish_atlas_snapshots.py --overwrite-last-commit  # replace the last snapshot
"""

import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Annotated

import typer

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PRIVATE_URL = "https://github.com/pik-piam/{name}.git"
PUBLIC_URL = "https://github.com/pik-piam/{name}-public.git"
PUBLIC_BRANCH = "main"
PATCH_DIR = Path(__file__).resolve().parent / "atlas_snapshot_patches"
# Snapshots are committed as https://github.com/apps/pik-piam-bot
BOT_NAME = "pik-piam-bot[bot]"
BOT_EMAIL = "335062343+pik-piam-bot[bot]@users.noreply.github.com"

# Private repo name -> (branch to publish, submodule path in remind-mfa, paths left out).
# ATLAS-Trade's .dvc/config only points at the (excluded) pipeline data on a personal machine.
REPOS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "ATLAS-Trade": ("transience-publication", "ATLAS-Trade", ("data", ".dvc/config")),
    "ATLAS-Trade_data-pipeline": ("transience-publication", "ATLAS_Trade_data_pipeline", ()),
}


def git(*args: str, cwd: Path, stdin: str | None = None) -> str:
    """Runs `git <args>` in `cwd` and returns its stripped stdout.

    Raises:
        subprocess.CalledProcessError: When git exits with a non-zero status.
    """
    result = subprocess.run(
        ["git", *args], cwd=cwd, input=stdin, text=True, check=True, stdout=subprocess.PIPE
    )
    return result.stdout.strip()


def build_snapshot(
    name: str, branch: str, excluded_paths: tuple[str, ...], work_dir: Path, overwrite: bool
) -> Path | None:
    """Commits a snapshot of the private branch's latest commit in a clone of the public repo.

    Args:
        name: Name of the private repo.
        branch: Branch of the private repo to publish.
        excluded_paths: Paths, relative to the repo root, left out of the snapshot.
        work_dir: Empty directory for the clone.
        overwrite: Replace the last public commit instead of adding one on top.

    Returns:
        The public clone holding the new snapshot commit, or None when the snapshot
        has the same files as the last published one.
    """
    public = work_dir / f"{name}-public"
    git("clone", "--quiet", PUBLIC_URL.format(name=name), str(public), cwd=work_dir)
    git("fetch", "--quiet", "--depth=1", PRIVATE_URL.format(name=name), branch, cwd=public)
    source_commit = git("rev-parse", "FETCH_HEAD", cwd=public)
    typer.secho(f"\n{name} {branch}@{source_commit[:8]} -> {name}-public", bold=True)

    # Replace index and files with the private tree, minus the excluded paths, plus the patch.
    git("read-tree", "-u", "--reset", "FETCH_HEAD", cwd=public)
    if excluded_paths:
        git("rm", "-r", "--quiet", "--force", "--ignore-unmatch", "--", *excluded_paths, cwd=public)
    patch = PATCH_DIR / f"{name}.patch"
    if patch.is_file():
        git("apply", "--index", str(patch), cwd=public)
    if not git("status", "--porcelain", cwd=public):
        typer.echo("  No changes since the last snapshot.")
        return None
    if overwrite:
        # Drop the last commit but keep the new index, so the commit below takes its place.
        if git("rev-list", "--count", "HEAD", cwd=public) == "1":
            git("update-ref", "-d", "HEAD", cwd=public)
        else:
            git("reset", "--quiet", "--soft", "HEAD~1", cwd=public)

    source_date = git("log", "-1", "--format=%cs", "FETCH_HEAD", cwd=public)
    message = f"Snapshot ({source_date})\n\n" f"Source-commit: {source_commit}\n"
    git(
        *(
            "-c",
            f"user.name={BOT_NAME}",
            "-c",
            f"user.email={BOT_EMAIL}",
            "-c",
            "commit.gpgsign=false",
        ),
        *("commit", "--quiet", "--allow-empty", "--file=-"),
        cwd=public,
        stdin=message,
    )
    typer.echo(f"  Committed {git('log', '-1', '--format=%h %s', cwd=public)}")
    return public


def update_submodule(name: str, submodule: str) -> None:
    """Checks out the latest public snapshot in remind-mfa's submodule (left unstaged)."""
    submodule_dir = PROJECT_ROOT / submodule
    git("fetch", "--quiet", PUBLIC_URL.format(name=name), PUBLIC_BRANCH, cwd=submodule_dir)
    git("checkout", "--quiet", "--detach", "FETCH_HEAD", cwd=submodule_dir)
    typer.echo(
        f"  Submodule {submodule} now at {git('rev-parse', '--short', 'HEAD', cwd=submodule_dir)}"
    )


def main(
    dry_run: Annotated[
        bool,
        typer.Option(
            "--dry-run", help="Build the snapshots, but neither push nor update submodules."
        ),
    ] = False,
    only: Annotated[
        list[str] | None, typer.Option(help=f"Only publish these repos: {', '.join(REPOS)}.")
    ] = None,
    overwrite_last_commit: Annotated[
        bool,
        typer.Option(
            "--overwrite-last-commit",
            help="Replace the last commit of the public repos (force-push) instead of adding one.",
        ),
    ] = False,
) -> None:
    """Publish snapshots of the private ATLAS repos to their public counterparts."""
    unknown = set(only or ()) - set(REPOS)
    if unknown:
        raise typer.BadParameter(f"Unknown repos {sorted(unknown)}; known: {', '.join(REPOS)}")

    work_dir = Path(tempfile.mkdtemp(prefix="atlas-snapshots-"))
    for name, (branch, submodule, excluded_paths) in REPOS.items():
        if only and name not in only:
            continue
        public = build_snapshot(name, branch, excluded_paths, work_dir, overwrite_last_commit)
        if dry_run:
            if public:
                typer.echo(f"  Dry run, not pushed: {public}")
            continue
        if public:
            force = ["--force-with-lease"] if overwrite_last_commit else []
            git("push", "--quiet", *force, "origin", f"HEAD:{PUBLIC_BRANCH}", cwd=public)
            typer.secho("  Pushed.", fg=typer.colors.GREEN)
        update_submodule(name, submodule)
    if not dry_run:
        shutil.rmtree(work_dir)


if __name__ == "__main__":
    typer.run(main)
