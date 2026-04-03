import os


def rename_zip_files(folder_path):
    for filename in os.listdir(folder_path):
        if filename.lower().endswith(".zip"):
            # Keep only part before first dash
            new_name = filename.split("-", 1)[0] + ".zip"
            old_path = os.path.join(folder_path, filename)
            new_path = os.path.join(folder_path, new_name)

            # Avoid overwriting existing files
            counter = 1
            while os.path.exists(new_path):
                name_without_ext = new_name[:-4]  # remove ".zip"
                new_name = f"{name_without_ext}({counter}).zip"
                new_path = os.path.join(folder_path, new_name)
                counter += 1

            if old_path != new_path:
                print(f"Renaming: {filename} -> {new_name}")
                os.rename(old_path, new_path)


if __name__ == "__main__":
    folder = input("Enter the path to the folder with zip files: ").strip()
    rename_zip_files(folder)
