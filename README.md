# CBZ Compile

Small terminal app to turn manga/comic chapters into larger `.cbz` volumes.

## What It Does

- Builds volume `.cbz` files from a folder of chapter `.cbz` files
- Makes `.cbz` files from image folders
- Includes a few zip cleanup tools for messy chapter downloads
- Runs as an interactive terminal UI by default

## Run It

Primary command:

```bash
python3 cbz_merger.py
```

You can also run the main file directly:

```bash
python3 cbz_compile.py
```

## Main Menu

- `Build Volumes`: merge a folder of chapter `.cbz` files into volume `.cbz` files
- `Make CBZs From Folders`: create one `.cbz` file for each child folder
- `Prep Zips`: rename or delete messy `.zip` files before converting or merging
- `About`: quick in-app explanation of the tools

## Prep Zips

- `Trim After Dash`: keeps only the part of the filename before the first dash
- `Delete Invalid Zips`: removes zip files that do not match the expected chapter naming pattern
- `Keep Last Number`: renames a zip file to the last number found in its filename
- `About Prep Zips`: explains the zip prep tools inside the app

## Controls

- Arrow keys move through menus
- `Enter` opens a screen or edits a field
- `Esc` goes back
- `Q` quits from the main menu
