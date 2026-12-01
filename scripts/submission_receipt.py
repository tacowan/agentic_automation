"""Metadata-only intake and acknowledgment for the Charles submission demo."""

import argparse
import html
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys


OUTPUT = Path("/tmp/gh-aw/agent/charles-receipt")
EXTENSIONS = {".chlz", ".chls"}


def git(root, *args):
    return subprocess.run(
        ["git", *args], cwd=root, check=True, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout


def commit_sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Expected a complete GitHub commit SHA.")
    return value


def file_metadata(root, names):
    files = []
    for name in sorted(set(names)):
        relative = PurePosixPath(name)
        if (
            not name.startswith("submissions/")
            or relative.is_absolute()
            or ".." in relative.parts
            or str(relative) != name
            or relative.suffix.lower() not in EXTENSIONS
        ):
            raise ValueError(f"Invalid submission path: {name!r}")
        current = root
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError(f"Symlinks cannot be submissions: {name!r}")
        if not current.resolve(strict=True).is_relative_to(root.resolve()):
            raise ValueError(f"Submission escapes the repository: {name!r}")
        metadata = current.lstat()
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError(f"Submission is not a regular file: {name!r}")
        files.append({"path": name, "size_bytes": metadata.st_size})
    return files


def inventory(root, event, context):
    before = commit_sha(event.get("before"))
    after = commit_sha(event.get("after"))
    if after == "0" * 40:
        raise ValueError("Branch deletion is not a submission.")
    if git(root, "rev-parse", "HEAD").decode().strip() != after:
        raise ValueError("Checkout does not match the push's after SHA.")
    if before == "0" * 40:
        changed = git(
            root, "ls-tree", "-r", "--name-only", "-z", after, "--", "submissions/"
        )
    else:
        # Disable rename detection so a rename into intake is an addition.
        changed = git(
            root, "diff", "--name-only", "-z", "--no-renames",
            "--diff-filter=AMT", before, after, "--", "submissions/",
        )
    names = [
        name for raw in changed.split(b"\0") if raw
        for name in [raw.decode("utf-8")]
        if PurePosixPath(name).suffix.lower() in EXTENSIONS
    ]
    return {
        "repository": context["repository"],
        "sha": after,
        "before": before,
        "run_id": context["run_id"],
        "run_attempt": context["run_attempt"],
        "files": file_metadata(root, names),
    }


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def inspect_files(root, manifest):
    observed = file_metadata(root, [item["path"] for item in manifest["files"]])
    if not observed:
        raise ValueError("No files were submitted; the agent must not run.")
    if observed != manifest["files"]:
        raise ValueError("Observed files do not match the intake inventory.")
    if git(root, "rev-parse", "HEAD").decode().strip() != manifest["sha"]:
        raise ValueError("Agent checkout does not match the submitted commit.")
    return observed


def acknowledge(root, output):
    manifest = read_json(output / "inventory.json")
    observed = inspect_files(root, manifest)
    receipt = {**manifest, "status": "invoked", "files": observed}
    write_json(output / "acknowledgment.json", receipt)
    return receipt


def verify(root, output):
    manifest = read_json(output / "inventory.json")
    inspect_files(root, manifest)
    receipt = read_json(output / "acknowledgment.json")
    if receipt != {**manifest, "status": "invoked"}:
        raise ValueError("Agent acknowledgment does not match this submission.")
    return receipt


def summary(receipt):
    files = html.escape(json.dumps(receipt["files"], indent=2, ensure_ascii=True))
    return (
        "## Charles submission acknowledged\n\n"
        "The Copilot agent invoked its metadata-only acknowledgment tool.\n\n"
        f"Commit: `{receipt['sha']}`\n\n"
        f"Files observed: **{len(receipt['files'])}**\n\n"
        f"<pre>{files}</pre>\n\n"
        "Presence and size only; no capture content was read or validated.\n"
    )


def append_summary(text):
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
        stream.write(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "acknowledge", "verify"])
    args = parser.parse_args()
    root = Path.cwd()
    if args.command == "prepare":
        if os.environ["GITHUB_EVENT_NAME"] != "push":
            raise ValueError("Intake requires a push event.")
        event = read_json(Path(os.environ["GITHUB_EVENT_PATH"]))
        context = {
            "repository": os.environ["GITHUB_REPOSITORY"],
            "run_id": os.environ["GITHUB_RUN_ID"],
            "run_attempt": os.environ["GITHUB_RUN_ATTEMPT"],
        }
        manifest = inventory(root, event, context)
        write_json(OUTPUT / "inventory.json", manifest)
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
            stream.write(f"has_submissions={str(bool(manifest['files'])).lower()}\n")
        if not manifest["files"]:
            append_summary("## No Charles submissions\n\nNo agent inference was requested.\n")
        print(json.dumps(manifest, ensure_ascii=True))
    elif args.command == "acknowledge":
        print(json.dumps(acknowledge(root, OUTPUT), ensure_ascii=True))
    else:
        receipt = verify(root, OUTPUT)
        text = summary(receipt)
        (OUTPUT / "summary.md").write_text(text, encoding="utf-8")
        append_summary(text)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"Submission receipt failed: {error}", file=sys.stderr)
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            print(error.stderr.decode("utf-8", errors="replace"), file=sys.stderr)
        sys.exit(1)
