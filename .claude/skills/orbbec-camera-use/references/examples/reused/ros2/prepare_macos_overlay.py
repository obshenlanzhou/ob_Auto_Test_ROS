"""Apply the verified macOS ROS 2 port to its pinned wrapper checkout."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(checkout, references):
    manifest = json.loads((references / "manifests/ros2-macos-portability.json").read_text(encoding="utf-8"))
    checkout = checkout.resolve()
    patch = references / manifest["patch"]
    git = ["git", "-C", str(checkout)]
    top_level = subprocess.check_output([*git, "rev-parse", "--show-toplevel"], text=True).strip()
    if Path(top_level).resolve() != checkout:
        raise ValueError("Pass the root of the complete OrbbecSDK_ROS2 checkout.")
    head = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if head != manifest["base_commit"]:
        raise ValueError(f"The packaged patch requires wrapper commit {manifest['base_commit']}; found {head}.")
    if sha256(patch) != manifest["patch_sha256"]:
        raise ValueError("Packaged macOS patch hash differs from the portability manifest.")

    entries = manifest["files"]
    actual = [sha256(checkout / entry["path"]) for entry in entries]
    patched = [entry["patched_sha256"] for entry in entries]
    if actual == patched:
        return "macOS wrapper patch already applied and verified."
    if actual != [entry["base_sha256"] for entry in entries]:
        raise ValueError("Wrapper files differ from the pinned originals or the verified patched files.")

    subprocess.run([*git, "apply", "--check", str(patch)], check=True)
    subprocess.run([*git, "apply", str(patch)], check=True)
    if [sha256(checkout / entry["path"]) for entry in entries] != patched:
        raise ValueError("Applied wrapper files do not match the verified macOS port.")
    return "macOS wrapper patch applied and verified."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Root of the complete wrapper checkout at the pinned commit")
    args = parser.parse_args()
    references = Path(__file__).resolve().parents[3]
    try:
        print(prepare(args.checkout, references))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
