#!/usr/bin/env python3
import os
import zipfile
from pathlib import Path


def make_cbz_from_folder(folder: Path, apply=False):
    # Construct cbz filename by just appending .cbz to the folder name
    cbz_path = folder.parent / f"{folder.name}.cbz"

    if cbz_path.exists():
        print(f"Skipping (already exists): {cbz_path.name}")
        return

    if not apply:
        print(f"[DRY RUN] Would create {cbz_path}")
        return

    with zipfile.ZipFile(cbz_path, "w", zipfile.ZIP_DEFLATED) as cbz:
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                file_path = Path(root) / f
                # Keep paths relative to the folder itself
                arcname = file_path.relative_to(folder)
                cbz.write(file_path, arcname)
    print(f"Created: {cbz_path.name}")


def compress_all_to_cbz(parent_folder: Path, apply=False):
    for item in sorted(parent_folder.iterdir()):
        if item.is_dir():
            make_cbz_from_folder(item, apply=apply)


if __name__ == "__main__":
    folder = Path(input("Enter the path to the parent folder: ").strip())
    compress_all_to_cbz(folder, apply=True)  # change to True to actually create CBZs
