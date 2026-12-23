"""
Upload an mrindustry export to the HPC cluster, where `readMFA` of mrindustry reads it.

The export is the `<prefix>_batch` folder written by a run with the `mrindustry` config:

    uv run remind-mfa --config default --config mrindustry --model all
    uv run scripts/upload_to_hpc.py <hpc> [data_out/mrindustry_<version>_<hash>_batch]

It is copied to `sources/MFA/<name>/` in the madrat input data repository. `<name>` is

- `<version>` if the export was made with the unmodified code of the release,
- `<version>-<hash>` for any other commit,
- `<version>-<hash>-<running id>` if there were uncommitted changes,
- `<version>-<suffix>` if a custom suffix is given.
"""

import json
import re
import shlex
import subprocess
from collections.abc import Collection, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Self

import questionary
import typer
from fetch_from_hpc import DEFAULT_REMOTE_REPOSITORY, RemoteDir, RemoteHost

from remind_mfa.common.code_version import (
    PROJECT_ROOT,
    SHORT_SHA_LENGTH,
    UNKNOWN,
    GitCheckout,
)
from remind_mfa.common.common_export import CommonDataExporter

app = typer.Typer(add_completion=False)


@dataclass(frozen=True)
class MrindustryExport:
    """Local folder of a bundled mrindustry export."""

    folder: Path
    version: str
    """Version of the remind-mfa package that wrote the export."""
    git_sha: str
    """Commit that wrote the export."""
    git_dirty: bool
    """Whether there were uncommitted changes to that commit."""

    @classmethod
    def read(cls, folder: Path) -> Self:
        """Describe the export in a folder by its metadata file."""
        metadata = json.loads(
            (folder / CommonDataExporter.METADATA_FILENAME).read_text(encoding="utf-8")
        )
        return cls(
            folder=folder,
            version=metadata["remind_mfa_version"],
            git_sha=metadata["git_sha"],
            git_dirty=metadata["git_dirty"],
        )

    @property
    def is_release(self) -> bool:
        """Whether the export was made with the unmodified code of the tag `v<version>`."""
        release_sha = GitCheckout(PROJECT_ROOT).tag_sha(f"v{self.version}")
        return self.git_sha == release_sha and not self.git_dirty

    def compute_remote_name(self, suffix: str | None, existing_names: Collection[str]) -> str:
        """Name of the folder on the HPC.

        Args:
            suffix: Suffix to use instead of the commit.
            existing_names: Names of the folders that are already on the HPC, to find the next free
                running id.
        """
        if suffix is not None:
            return f"{self.version}-{suffix}"
        if self.is_release:
            return self.version
        name = f"{self.version}-{self.git_sha[:SHORT_SHA_LENGTH]}"
        if self.git_sha != UNKNOWN and not self.git_dirty:
            return name
        matches = [re.fullmatch(rf"{re.escape(name)}-(\d+)", other) for other in existing_names]
        last_id = max((int(match[1]) for match in matches if match), default=0)
        return f"{name}-{last_id + 1}"

    @contextmanager
    def linked_under_remote_names(self) -> Generator[Path]:
        """Temporary folder with the subfolders renamed.

        `readMFA` needs the run folders without the export prefix, so we create the correct subfolders
        here as symlinks.
        """
        prefix = self.folder.name.removesuffix("_batch") + "_"
        with TemporaryDirectory() as link_folder:
            for path in self.folder.iterdir():
                (Path(link_folder) / path.name.removeprefix(prefix)).symlink_to(path)
            yield Path(link_folder)


@dataclass(frozen=True)
class RemoteEndpoint:
    """Place on the HPC that exports are uploaded to."""

    host: str
    path: Path
    """Folder on the host that holds one folder per export."""

    def _ssh(self, command: str) -> str:
        """Run a shell command on the HPC and return its output."""
        result = subprocess.run(
            ["ssh", self.host, command], stdout=subprocess.PIPE, text=True, check=False
        )
        if result.returncode != 0:
            raise RuntimeError(f"Command failed on {self.host}: {command}")
        return result.stdout

    def get_existing_export_names(self) -> list[str]:
        """Names of the exports that are on the HPC."""
        return self._ssh(f"ls -1 {shlex.quote(str(self.path))}").splitlines()

    def upload(self, export: MrindustryExport, name: str, dry_run: bool = False) -> None:
        """Copy an export to its folder, and delete everything else in there.

        The folder is created if it does not exist. rsync verifies the checksum of every file it
        copies, and fails if the folder is incomplete afterwards.
        """
        with export.linked_under_remote_names() as link_folder:
            subprocess.run(
                [
                    "rsync",
                    "--recursive",
                    "--copy-links",
                    "--checksum",
                    "--compress",
                    "--human-readable",
                    "--verbose",
                    "--progress",
                    "--delete",
                    "--exclude",
                    "model.pickle",
                    "--delete-excluded",
                    *(("--dry-run",) if dry_run else ()),
                    f"{link_folder}/",
                    f"{self.host}:{self.path / name}/",
                ],
                check=True,
            )

    def make_writable_for_everyone(self, name: str) -> None:
        """Let everyone change an export, and add, replace and delete exports."""
        # Only the owner can change permissions. When overwriting the export of someone else, what
        # is still theirs is already writable from their own upload.
        self._ssh(
            f"find {shlex.quote(str(self.path / name))} -user $(id -u) -exec chmod a+rwX {{}} +"
        )
        try:
            self._ssh(
                f"find {shlex.quote(str(self.path))} -maxdepth 0 -not -perm -a=rwx "
                "-exec chmod a+rwx {} +"
            )
        except RuntimeError:
            typer.echo(
                f"Warning: Could not make {self.path} writable for everyone. "
                "Its owner has to do this.",
                err=True,
            )


def check_suffix(suffix: str | None) -> str | None:
    if suffix is not None and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", suffix):
        raise typer.BadParameter(
            "Use only letters, digits, '.', '_' and '-', starting with a letter or digit."
        )
    return suffix


def prompt_for_export_folder() -> Path:
    """Let the user choose one of the mrindustry exports in `data_out/`, newest first."""
    modified = {
        path.parent: path.stat().st_mtime
        for path in (PROJECT_ROOT / "data_out").glob(
            f"mrindustry_*_batch/{CommonDataExporter.METADATA_FILENAME}"
        )
    }
    if not modified:
        raise typer.BadParameter(
            f"There is no mrindustry export in {PROJECT_ROOT / 'data_out'}. "
            "Provide the folder of the export."
        )
    return questionary.select(
        "Which export do you want to upload?",
        choices=[
            questionary.Choice(
                f"{folder.name} ({datetime.fromtimestamp(modified[folder]):%Y-%m-%d %H:%M})",
                value=folder,
            )
            for folder in sorted(modified, key=modified.__getitem__, reverse=True)
        ],
    ).unsafe_ask()


@app.command()
def upload_mrindustry_export(
    remote_host: RemoteHost,
    export_folder: Annotated[
        Path | None,
        typer.Argument(
            exists=True,
            file_okay=False,
            resolve_path=True,
            help="Folder of the export, for example data_out/mrindustry_<version>_<hash>_batch. "
            "If not provided, you can choose one of the exports in data_out.",
        ),
    ] = None,
    suffix: Annotated[
        str | None,
        typer.Option(
            callback=check_suffix,
            help="Name the folder on the HPC <version>-<suffix>, instead of using the commit.",
        ),
    ] = None,
    overwrite: Annotated[
        bool,
        typer.Option("--overwrite", help="Replace the folder on the HPC if it already exists."),
    ] = False,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show what would be uploaded, without changing anything."),
    ] = False,
    remote_dir: RemoteDir = DEFAULT_REMOTE_REPOSITORY,
) -> None:
    """Upload an mrindustry export to the HPC, for use by `readMFA` of mrindustry."""
    export = MrindustryExport.read(export_folder or prompt_for_export_folder())
    endpoint = RemoteEndpoint(remote_host, remote_dir / "sources" / "MFA")
    existing_names = endpoint.get_existing_export_names()
    name = export.compute_remote_name(suffix, existing_names)
    destination = f"{remote_host}:{endpoint.path / name}"

    if name in existing_names and not overwrite:
        typer.echo(
            f"Error: {destination} already exists. "
            "Use --overwrite to replace it, or --suffix to upload under another name.",
            err=True,
        )
        raise typer.Exit(1)

    typer.echo(f"Uploading {export.folder} to {destination}")
    if dry_run:
        endpoint.upload(export, name, dry_run=True)
        return
    try:
        endpoint.upload(export, name)
    except subprocess.CalledProcessError, KeyboardInterrupt:
        typer.echo(f"Error: The upload failed, {destination} is incomplete.", err=True)
        raise typer.Exit(1) from None
    endpoint.make_writable_for_everyone(name)

    typer.echo(
        f"Upload complete. To use it in mrindustry, set inst/extdata/MFA_version.txt to {name}"
    )


if __name__ == "__main__":
    app()
