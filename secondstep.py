#!/usr/bin/env python3
import os
import re

# Pattern: some text + space + integer + optional space + ".zip"
VALID_PATTERN = re.compile(r"^.+\s\d+\s*\.zip$", re.IGNORECASE)


def clean_zip_files(folder_path, apply=False):
    for filename in os.listdir(folder_path):
        if not filename.lower().endswith(".zip"):
            continue

        file_path = os.path.join(folder_path, filename)

        # Delete if it doesn't match the valid style
        if not VALID_PATTERN.match(filename):
            if apply:
                os.remove(file_path)
                print(f"Deleted: {filename}")
            else:
                print(f"[DRY RUN] Would delete: {filename}")
        else:
            print(f"Keeping: {filename}")


if __name__ == "__main__":
    folder = input("Enter the path to the folder: ").strip()
    clean_zip_files(folder, apply=True)  # set apply=True to actually delete
