#!/usr/bin/env python3
"""Portable entry point. Works in checkout and each extracted Skill package."""
import sys
# Keep installed source files immutable when the caller selects an external
# index directory. This also applies with python -I, which ignores env flags.
sys.dont_write_bytecode = True
from pathlib import Path

def main():
    root = Path(__file__).resolve().parent.parent
    # -I excludes the script directory from sys.path; resolve our own modules
    # explicitly, without requiring a caller cwd or PYTHONPATH setting.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    args = sys.argv[1:]
    if args and args[0] == "--mcp":
        from orbbec_retrieval.server import main as run
        return run(["--root", str(root), *args[1:]])
    from orbbec_retrieval.cli import main as run
    return run(["--root", str(root), *args])

if __name__ == "__main__":
    sys.exit(main())
