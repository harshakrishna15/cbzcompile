#!/usr/bin/env python3
import os
import re

# Pattern to find numbers in the filename
NUMBER_PATTERN = re.compile(r"(\d+)")


def rename_to_number(folder_path, apply=False):
    for filename in os.listdir(folder_path):
        if not filename.lower().endswith(".zip"):
            continue

        file_path = os.path.join(folder_path, filename)

        # Find all numbers in filename
        numbers = NUMBER_PATTERN.findall(filename)
        if not numbers:
            print(f"Skipping (no number found): {filename}")
            continue

        # Use the last number in the filename
        new_name = f"{numbers[-1]}.zip"
        new_path = os.path.join(folder_path, new_name)

        if file_path != new_path:
            if apply:
                # Avoid overwriting: add suffix if needed
                counter = 1
                final_path = new_path
                while os.path.exists(final_path):
                    final_path = os.path.join(
                        folder_path, f"{numbers[-1]}({counter}).zip"
                    )
                    counter += 1
                os.rename(file_path, final_path)
                print(f"Renamed: {filename} → {os.path.basename(final_path)}")
            else:
                print(f"[DRY RUN] Would rename: {filename} → {new_name}")


if __name__ == "__main__":
    folder = input("Enter the path to the folder: ").strip()
    rename_to_number(folder, apply=True)  # set apply=True to actually rename
