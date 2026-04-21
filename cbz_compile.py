#!/usr/bin/env python3
import argparse
import curses
import io
import os
import re
import sys
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
NUMBER_RE = re.compile(r"(\d+)")
VALID_ZIP_NAME_RE = re.compile(r"^.+\s\d+\s*\.zip$", re.IGNORECASE)
COLOR_DEFAULT = 1
COLOR_ACCENT = 2
COLOR_SELECTED = 3
COLOR_MUTED = 4
COLOR_LABEL = 5
COLOR_SUCCESS = 6
COLOR_WARNING = 7


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in NUMBER_RE.split(s)]


def is_image(name: str) -> bool:
    lowered = name.lower()
    return any(lowered.endswith(ext) for ext in IMAGE_EXTS) and not lowered.startswith(
        "__macosx/"
    )


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    counter = 1
    while True:
        candidate = path.with_name(f"{path.stem}({counter}){path.suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def rename_before_dash(folder: Path, apply: bool):
    for item in sorted(folder.iterdir(), key=lambda p: natural_key(p.name)):
        if item.suffix.lower() != ".zip":
            continue

        new_name = f"{item.name.split('-', 1)[0]}.zip"
        target = unique_path(item.with_name(new_name))

        if item == target:
            continue

        if apply:
            item.rename(target)
            print(f"Renamed: {item.name} -> {target.name}")
        else:
            print(f"[DRY RUN] Would rename: {item.name} -> {target.name}")


def clean_zips(folder: Path, apply: bool):
    for item in sorted(folder.iterdir(), key=lambda p: natural_key(p.name)):
        if item.suffix.lower() != ".zip":
            continue

        if VALID_ZIP_NAME_RE.match(item.name):
            print(f"Keeping: {item.name}")
            continue

        if apply:
            item.unlink()
            print(f"Deleted: {item.name}")
        else:
            print(f"[DRY RUN] Would delete: {item.name}")


def rename_to_number(folder: Path, apply: bool):
    for item in sorted(folder.iterdir(), key=lambda p: natural_key(p.name)):
        if item.suffix.lower() != ".zip":
            continue

        matches = NUMBER_RE.findall(item.name)
        if not matches:
            print(f"Skipping (no number found): {item.name}")
            continue

        target = unique_path(item.with_name(f"{matches[-1]}.zip"))
        if item == target:
            continue

        if apply:
            item.rename(target)
            print(f"Renamed: {item.name} -> {target.name}")
        else:
            print(f"[DRY RUN] Would rename: {item.name} -> {target.name}")


def folder_to_cbz(folder: Path, apply: bool):
    cbz_path = folder.parent / f"{folder.name}.cbz"
    if cbz_path.exists():
        print(f"Skipping (already exists): {cbz_path.name}")
        return

    if not apply:
        print(f"[DRY RUN] Would create: {cbz_path.name}")
        return

    with zipfile.ZipFile(cbz_path, "w", zipfile.ZIP_DEFLATED) as cbz:
        for root, _, files in os.walk(folder):
            for filename in sorted(files, key=natural_key):
                file_path = Path(root) / filename
                cbz.write(file_path, file_path.relative_to(folder))

    print(f"Created: {cbz_path.name}")


def folders_to_cbz(parent_folder: Path, apply: bool):
    for item in sorted(parent_folder.iterdir(), key=lambda p: natural_key(p.name)):
        if item.is_dir():
            folder_to_cbz(item, apply)


def extract_images(cbz: Path):
    with zipfile.ZipFile(cbz) as archive:
        images = [name for name in archive.namelist() if is_image(name)]
        images.sort(key=natural_key)
        return images


def load_chapters(inputs, folder):
    if folder:
        if not folder.is_dir():
            raise RuntimeError(f"{folder} is not a directory")
        paths = sorted(folder.glob("*.cbz"), key=lambda p: natural_key(p.name))
    else:
        paths = [Path(p) for p in inputs]

    if not paths:
        raise RuntimeError("No CBZ files found")

    chapters = []
    for path in paths:
        images = extract_images(path)
        if not images:
            raise RuntimeError(f"No images found in {path.name}")
        chapters.append({"name": path.stem, "path": path, "images": images})

    return chapters


def default_output_base(input_folder: Path | None, inputs):
    if input_folder:
        return input_folder.name
    if inputs:
        first = Path(inputs[0])
        return first.parent.name or "Volume"
    return "Volume"


def resolve_output_base(input_folder: Path | None, inputs, output_base: str) -> Path:
    output_path = Path(output_base).expanduser()
    if output_path.is_absolute() or output_path.parent != Path("."):
        return output_path

    if input_folder:
        return input_folder.parent / output_path.name
    if inputs:
        first = Path(inputs[0]).expanduser()
        return first.parent / output_path.name
    return output_path


def pack_chapters(chapters, max_pages):
    volumes = []
    current = []
    current_pages = 0

    for chapter in chapters:
        chapter_pages = len(chapter["images"])

        if chapter_pages > max_pages:
            if current:
                volumes.append(current)
                current = []
                current_pages = 0
            print(
                f"WARNING: Chapter '{chapter['name']}' has {chapter_pages} pages "
                f"(exceeds max {max_pages}); keeping intact."
            )
            volumes.append([chapter])
            continue

        if current_pages + chapter_pages > max_pages:
            volumes.append(current)
            current = []
            current_pages = 0

        current.append(chapter)
        current_pages += chapter_pages

    if current:
        volumes.append(current)

    return volumes


def write_cbz(volume, out_path: Path):
    total_pages = sum(len(chapter["images"]) for chapter in volume)
    pad = max(4, len(str(total_pages)))
    page_number = 1

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as out:
        for chapter in volume:
            with zipfile.ZipFile(chapter["path"]) as source:
                for image_name in chapter["images"]:
                    raw = source.read(image_name)
                    ext = Path(image_name).suffix.lower() or ".jpg"
                    out.writestr(f"{page_number:0{pad}d}{ext}", raw)
                    page_number += 1


def merge_chapters(inputs, input_folder, output_base, max_pages):
    chapters = load_chapters(inputs, input_folder)
    volumes = pack_chapters(chapters, max_pages)
    output_base = output_base or default_output_base(input_folder, inputs)
    output_base_path = resolve_output_base(input_folder, inputs, output_base)

    print(f"Found {len(chapters)} chapter CBZ files")
    print(f"Creating {len(volumes)} volume(s) with max {max_pages} pages each")
    print(f"Output base path: {output_base_path}")

    for index, volume in enumerate(volumes, 1):
        out_path = output_base_path.parent / f"{output_base_path.name} {index}.cbz"
        write_cbz(volume, out_path)
        page_count = sum(len(chapter["images"]) for chapter in volume)
        print(f"Wrote {out_path} ({page_count} pages)")


def existing_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.exists():
        raise argparse.ArgumentTypeError(f"Path does not exist: {value}")
    return path


def build_parser():
    parser = argparse.ArgumentParser(
        description="Turn chapter CBZ files into volume CBZ files."
    )
    subparsers = parser.add_subparsers(dest="command")

    rename_dash = subparsers.add_parser(
        "rename-before-dash", help="Rename zip files to the part before the first dash."
    )
    rename_dash.add_argument("folder", type=existing_path)
    rename_dash.add_argument("--apply", action="store_true")

    clean = subparsers.add_parser(
        "clean-zips", help="Delete zip files that do not match the expected naming style."
    )
    clean.add_argument("folder", type=existing_path)
    clean.add_argument("--apply", action="store_true")

    rename_number = subparsers.add_parser(
        "rename-to-number", help="Rename zip files using the last number in the filename."
    )
    rename_number.add_argument("folder", type=existing_path)
    rename_number.add_argument("--apply", action="store_true")

    folders = subparsers.add_parser(
        "folders-to-cbz", help="Create a CBZ for each child folder in a parent directory."
    )
    folders.add_argument("folder", type=existing_path)
    folders.add_argument("--apply", action="store_true")

    merge = subparsers.add_parser(
        "merge", help="Merge chapter CBZ files into larger volume CBZ files."
    )
    merge.add_argument("--input-folder", type=existing_path)
    merge.add_argument("inputs", nargs="*")
    merge.add_argument("-o", "--output", help="Output base name. Defaults to folder name.")
    merge.add_argument("--max-pages", type=int, default=350)

    compile_parser = subparsers.add_parser(
        "compile",
        help="Friendly alias for merge.",
        description="Compile chapter CBZ files into larger volume CBZ files.",
    )
    compile_parser.add_argument(
        "folder",
        type=existing_path,
        help="Folder containing chapter CBZ files.",
    )
    compile_parser.add_argument(
        "-o", "--output", help="Output base name. Defaults to the folder name."
    )
    compile_parser.add_argument("--max-pages", type=int, default=350)

    subparsers.add_parser(
        "tui",
        help="Launch the interactive terminal UI.",
        description="Launch the interactive terminal UI.",
    )

    parser.epilog = (
        "Fastest path:\n"
        "  python3 cbz_merger.py /path/to/chapters\n\n"
        "Examples:\n"
        "  python3 cbz_merger.py /path/to/chapters --max-pages 500\n"
        "  python3 cbz_merger.py compile /path/to/chapters -o \"My Series Vol\"\n"
        "  python3 cbz_merger.py folders-to-cbz /path/to/folders --apply"
    )

    return parser


def run_and_capture(func, *args):
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        func(*args)
    return [line for line in buffer.getvalue().splitlines() if line.strip()]


def init_theme(stdscr):
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(COLOR_DEFAULT, -1, -1)
    curses.init_pair(COLOR_ACCENT, curses.COLOR_CYAN, -1)
    curses.init_pair(COLOR_SELECTED, curses.COLOR_BLACK, curses.COLOR_CYAN)
    curses.init_pair(COLOR_MUTED, curses.COLOR_WHITE, -1)
    curses.init_pair(COLOR_LABEL, curses.COLOR_YELLOW, -1)
    curses.init_pair(COLOR_SUCCESS, curses.COLOR_GREEN, -1)
    curses.init_pair(COLOR_WARNING, curses.COLOR_RED, -1)
    stdscr.bkgd(" ", curses.color_pair(COLOR_DEFAULT))


def italic_attr():
    return getattr(curses, "A_ITALIC", curses.A_DIM)


def status_attr(message: str):
    lowered = message.lower()
    if any(word in lowered for word in ["error", "cannot", "does not", "invalid"]):
        return curses.color_pair(COLOR_WARNING) | curses.A_BOLD
    if any(word in lowered for word in ["success", "created", "wrote", "found"]):
        return curses.color_pair(COLOR_SUCCESS) | curses.A_BOLD
    return curses.color_pair(COLOR_ACCENT) | curses.A_BOLD


def clamp(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(value, maximum))


def safe_addnstr(stdscr, y: int, x: int, text: str, width: int, attr=0):
    height, screen_width = stdscr.getmaxyx()
    if height <= 0 or screen_width <= 0:
        return
    if y < 0 or y >= height or x >= screen_width:
        return
    clipped_x = max(0, x)
    max_width = max(0, min(width, screen_width - clipped_x))
    if max_width <= 0:
        return
    try:
        stdscr.addnstr(y, clipped_x, text, max_width, attr)
    except curses.error:
        pass


def safe_hline(stdscr, y: int, x: int, ch, width: int):
    height, screen_width = stdscr.getmaxyx()
    if height <= 0 or screen_width <= 0:
        return
    if y < 0 or y >= height or x >= screen_width:
        return
    clipped_x = max(0, x)
    max_width = max(0, min(width, screen_width - clipped_x))
    if max_width <= 0:
        return
    try:
        stdscr.hline(y, clipped_x, ch, max_width)
    except curses.error:
        pass


def safe_move(stdscr, y: int, x: int):
    height, width = stdscr.getmaxyx()
    if height <= 0 or width <= 0:
        return
    try:
        stdscr.move(clamp(y, 0, height - 1), clamp(x, 0, width - 1))
    except curses.error:
        pass


def window_too_small(stdscr) -> bool:
    height, width = stdscr.getmaxyx()
    return height < 16 or width < 60


def draw_small_window_message(stdscr):
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    safe_addnstr(
        stdscr,
        1,
        2,
        "Window Too Small",
        width - 4,
        curses.color_pair(COLOR_WARNING) | curses.A_BOLD,
    )
    safe_hline(stdscr, 3, 2, curses.ACS_HLINE, max(1, width - 4))
    safe_addnstr(stdscr, 5, 2, "Make The Terminal At Least 60 Columns Wide And 16 Rows Tall.", width - 4)
    safe_addnstr(
        stdscr,
        7,
        2,
        "VS Code's Integrated Terminal Works, But It Needs A Bit More Room.",
        width - 4,
        curses.color_pair(COLOR_MUTED) | italic_attr(),
    )
    safe_addnstr(
        stdscr,
        max(0, height - 2),
        2,
        "Resize The Terminal, Or Press Q To Quit.",
        width - 4,
        curses.color_pair(COLOR_MUTED) | curses.A_DIM,
    )
    stdscr.refresh()


def draw_header(stdscr, title, subtitle=None):
    stdscr.erase()
    height, width = stdscr.getmaxyx()
    safe_addnstr(
        stdscr,
        1,
        2,
        title,
        width - 4,
        curses.color_pair(COLOR_ACCENT) | curses.A_BOLD,
    )
    if subtitle:
        safe_addnstr(
            stdscr,
            3,
            2,
            subtitle,
            width - 4,
            curses.color_pair(COLOR_MUTED) | italic_attr(),
        )
    safe_hline(stdscr, 4, 2, curses.ACS_HLINE, max(1, width - 4))


def draw_footer(stdscr, message):
    height, width = stdscr.getmaxyx()
    safe_hline(stdscr, height - 3, 2, curses.ACS_HLINE, max(1, width - 4))
    safe_addnstr(
        stdscr,
        height - 2,
        2,
        message,
        width - 4,
        curses.color_pair(COLOR_MUTED) | curses.A_DIM,
    )


def draw_menu(stdscr, title, items, selected, subtitle=None):
    if window_too_small(stdscr):
        draw_small_window_message(stdscr)
        return
    draw_header(stdscr, title, subtitle)
    height, width = stdscr.getmaxyx()
    row = 6
    for index, item in enumerate(items):
        current_row = row + index
        if index == selected:
            safe_addnstr(
                stdscr,
                current_row,
                4,
                f"-> {item}",
                width - 8,
                curses.color_pair(COLOR_SELECTED) | curses.A_BOLD,
            )
        else:
            safe_addnstr(
                stdscr,
                current_row,
                4,
                f"   {item}",
                width - 8,
                curses.color_pair(COLOR_DEFAULT),
            )
    draw_footer(stdscr, "Use The Arrow Keys To Move. Press Enter To Open An Item. Press Q To Quit.")
    stdscr.refresh()


def draw_buttons(stdscr, row, buttons, selected):
    col = 4
    for index, label in enumerate(buttons):
        text = f"[ {label} ]"
        attr = (
            curses.color_pair(COLOR_SELECTED) | curses.A_BOLD
            if index == selected
            else curses.color_pair(COLOR_MUTED)
        )
        safe_addnstr(stdscr, row, col, text, len(text), attr)
        col += len(text) + 2


def prompt_edit(stdscr, label, current):
    curses.curs_set(1)
    height, width = stdscr.getmaxyx()
    prompt = f"{label}: "
    input_x = len(prompt) + 2
    max_chars = max(1, width - input_x - 2)
    chars = list(str(current))
    cursor = len(chars)

    while True:
        safe_move(stdscr, height - 2, 2)
        try:
            stdscr.clrtoeol()
        except curses.error:
            pass
        safe_addnstr(
            stdscr,
            height - 2,
            2,
            prompt,
            width - 4,
            curses.color_pair(COLOR_LABEL) | curses.A_BOLD,
        )
        visible = "".join(chars[:max_chars])
        safe_addnstr(stdscr, height - 2, input_x, visible, max_chars)
        safe_move(
            stdscr,
            height - 2,
            input_x + min(cursor, max_chars - 1 if max_chars > 0 else 0),
        )
        stdscr.refresh()

        key = stdscr.getch()
        if key in (10, 13, curses.KEY_ENTER):
            break
        if key == 27:
            curses.curs_set(0)
            return str(current)
        if key == curses.KEY_LEFT:
            cursor = max(0, cursor - 1)
            continue
        if key == curses.KEY_RIGHT:
            cursor = min(len(chars), cursor + 1)
            continue
        if key == curses.KEY_HOME:
            cursor = 0
            continue
        if key == curses.KEY_END:
            cursor = len(chars)
            continue
        if key in (curses.KEY_BACKSPACE, 127, 8):
            if cursor > 0:
                cursor -= 1
                chars.pop(cursor)
            continue
        if key == curses.KEY_DC:
            if cursor < len(chars):
                chars.pop(cursor)
            continue
        if 32 <= key <= 126 and len(chars) < max_chars:
            chars.insert(cursor, chr(key))
            cursor += 1

    curses.curs_set(0)
    value = "".join(chars).strip()
    return value if value else str(current)


def draw_form(stdscr, title, fields, field_index, button_index, message=None):
    if window_too_small(stdscr):
        draw_small_window_message(stdscr)
        return
    draw_header(stdscr, title, "Press Enter To Edit The Selected Field. Use Left Or Right To Move To The Buttons.")
    height, width = stdscr.getmaxyx()
    row = 6

    for index, field in enumerate(fields):
        current_row = row + index * 2
        safe_addnstr(
            stdscr,
            current_row,
            4,
            field["label"],
            width - 8,
            curses.color_pair(COLOR_LABEL) | curses.A_BOLD,
        )
        value_attr = (
            curses.color_pair(COLOR_SELECTED) | curses.A_BOLD
            if index == field_index and button_index < 0
            else curses.color_pair(COLOR_DEFAULT)
        )
        safe_addnstr(
            stdscr,
            current_row + 1,
            6,
            field["value"],
            width - 10,
            value_attr,
        )

    button_row = row + len(fields) * 2 + 1
    safe_hline(stdscr, button_row - 1, 4, curses.ACS_HLINE, max(1, width - 8))
    draw_buttons(stdscr, button_row, ["Back", "Next"], button_index)

    if message:
        safe_addnstr(
            stdscr,
            button_row + 2,
            4,
            message,
            width - 8,
            status_attr(message),
        )

    draw_footer(stdscr, "Use Up And Down To Choose A Field. Press Enter To Edit It. Press Esc To Go Back.")
    stdscr.refresh()


def validate_compile_form(state):
    folder = Path(state["chapter_folder"]).expanduser()
    if not folder.exists():
        return "Chapter folder does not exist."
    if not folder.is_dir():
        return "Chapter folder is not a directory."
    try:
        pages = int(state["max_pages"])
    except ValueError:
        return "Max pages must be a whole number."
    if pages <= 0:
        return "Max pages must be greater than 0."
    output = state["output_base"].strip()
    if not output:
        return "Output base name cannot be empty."
    return None


def draw_summary(stdscr, state, summary_lines, button_index, error=None):
    if window_too_small(stdscr):
        draw_small_window_message(stdscr)
        return
    draw_header(stdscr, "Compile Summary", "Review Your Settings Before You Start.")
    height, width = stdscr.getmaxyx()
    row = 6
    for line in summary_lines:
        if ":" in line:
            label, value = line.split(":", 1)
            safe_addnstr(
                stdscr,
                row,
                4,
                label + ":",
                width - 8,
                curses.color_pair(COLOR_LABEL) | curses.A_BOLD,
            )
            safe_addnstr(
                stdscr,
                row,
                min(width - 4, len(label) + 7),
                value.strip(),
                width - len(label) - 11,
                curses.color_pair(COLOR_DEFAULT),
            )
        else:
            safe_addnstr(
                stdscr,
                row,
                4,
                line,
                width - 8,
                curses.color_pair(COLOR_DEFAULT) | curses.A_BOLD,
            )
        row += 2

    safe_hline(stdscr, row, 4, curses.ACS_HLINE, max(1, width - 8))
    draw_buttons(stdscr, row + 1, ["Back", "Start"], button_index)
    if error:
        safe_addnstr(
            stdscr,
            row + 3,
            4,
            error,
            width - 8,
            status_attr(error),
        )
    draw_footer(stdscr, "Use Left Or Right To Pick Back Or Start. Press Enter To Confirm.")
    stdscr.refresh()


def draw_result(stdscr, title, lines, button_label="Back To Menu"):
    if window_too_small(stdscr):
        draw_small_window_message(stdscr)
        return
    draw_header(stdscr, title)
    height, width = stdscr.getmaxyx()
    row = 6
    visible_height = max(1, height - 12)
    previous_blank = True
    for line in lines[:visible_height]:
        stripped = line.strip()
        if not stripped:
            row += 1
            previous_blank = True
            continue
        if previous_blank and stripped == stripped.title() and len(stripped) < 40:
            safe_addnstr(
                stdscr,
                row,
                4,
                stripped,
                width - 8,
                curses.color_pair(COLOR_ACCENT) | curses.A_BOLD,
            )
        elif stripped.startswith("Wrote "):
            safe_addnstr(
                stdscr,
                row,
                4,
                stripped,
                width - 8,
                curses.color_pair(COLOR_SUCCESS) | curses.A_BOLD,
            )
        elif stripped.startswith("Found ") or stripped.startswith("Creating "):
            safe_addnstr(
                stdscr,
                row,
                4,
                stripped,
                width - 8,
                curses.color_pair(COLOR_LABEL) | curses.A_BOLD,
            )
        elif stripped.startswith("WARNING:"):
            safe_addnstr(
                stdscr,
                row,
                4,
                stripped,
                width - 8,
                curses.color_pair(COLOR_WARNING) | curses.A_BOLD,
            )
        elif stripped.startswith("Example:"):
            safe_addnstr(
                stdscr,
                row,
                6,
                stripped,
                width - 10,
                curses.color_pair(COLOR_MUTED) | italic_attr(),
            )
        elif ":" in stripped and not stripped.startswith("/"):
            label, value = stripped.split(":", 1)
            safe_addnstr(
                stdscr,
                row,
                4,
                label + ":",
                width - 8,
                curses.color_pair(COLOR_LABEL) | curses.A_BOLD,
            )
            safe_addnstr(
                stdscr,
                row,
                min(width - 4, len(label) + 7),
                value.strip(),
                width - len(label) - 11,
                curses.color_pair(COLOR_DEFAULT),
            )
        else:
            safe_addnstr(
                stdscr,
                row,
                6 if previous_blank else 8,
                stripped,
                width - (10 if previous_blank else 12),
                curses.color_pair(COLOR_DEFAULT),
            )
        row += 1
        previous_blank = False
    safe_hline(stdscr, height - 6, 4, curses.ACS_HLINE, max(1, width - 8))
    draw_buttons(stdscr, height - 5, [button_label], 0)
    draw_footer(stdscr, "Press Enter To Return.")
    stdscr.refresh()
    while True:
        key = stdscr.getch()
        if key in (10, 13, curses.KEY_ENTER, 27):
            return


def run_about_screen(stdscr):
    lines = [
        "Build Volumes",
        "Merge A Folder Of Chapter CBZ Files Into Larger Volume CBZ Files.",
        "",
        "Make CBZs From Folders",
        "Turn Each Child Folder Into Its Own CBZ File.",
        "",
        "Prep Zips",
        "Clean Up Or Rename Zip Files Before Converting Or Merging Them.",
        "This Menu Contains Three Separate Tools:",
        "",
        "Trim After Dash",
        "Keeps Only The Part Before The First Dash In The Filename.",
        "Example: 'Series 012-extra.zip' Becomes 'Series 012.zip'.",
        "",
        "Delete Invalid Zips",
        "Removes Zip Files That Do Not Match The Expected Chapter Naming Pattern.",
        "",
        "Keep Last Number",
        "Keeps Only The Last Number Found In The Filename.",
        "Example: 'Series Chapter 012.zip' Becomes '12.zip'.",
    ]
    draw_result(stdscr, "About", lines, "Back")


def run_zip_prep_about_screen(stdscr):
    lines = [
        "Trim After Dash",
        "Keeps Only The Part Of The Zip Filename Before The First Dash.",
        "Example: 'Series 012-extra.zip' Becomes 'Series 012.zip'.",
        "",
        "Delete Invalid Zips",
        "Removes Zip Files That Do Not Match The Expected Chapter Naming Pattern.",
        "",
        "Keep Last Number",
        "Renames Each Zip File To The Last Number Found In Its Name.",
        "Example: 'Series Chapter 012.zip' Becomes '12.zip'.",
    ]
    draw_result(stdscr, "About Prep Zips", lines, "Back")


def compile_summary_lines(state):
    chapter_folder = Path(state["chapter_folder"]).expanduser()
    chapters = load_chapters([], chapter_folder)
    volumes = pack_chapters(chapters, int(state["max_pages"]))
    output_base_path = resolve_output_base(
        chapter_folder, [], state["output_base"]
    )
    return [
        f"Folder: {state['chapter_folder']}",
        f"Output Base: {state['output_base']}",
        f"Output Path: {output_base_path}",
        f"Max Pages: {state['max_pages']}",
        f"Chapter CBZs Found: {len(chapters)}",
        f"Volumes To Create: {len(volumes)}",
    ]


def run_compile_wizard(stdscr):
    state = {
        "chapter_folder": "",
        "output_base": "Volume",
        "max_pages": "350",
    }
    field_index = 0
    button_index = -1
    step = "form"
    message = None
    summary_error = None

    while True:
        if step == "form":
            fields = [
                {"label": "Chapter Folder", "value": state["chapter_folder"] or "<Set This>"},
                {"label": "Output Base", "value": state["output_base"]},
                {"label": "Max Pages", "value": state["max_pages"]},
            ]
            draw_form(stdscr, "Build Volumes", fields, field_index, button_index, message)
            key = stdscr.getch()

            if key in (ord("q"), 27):
                return
            if key == curses.KEY_UP:
                field_index = (field_index - 1) % len(fields)
                button_index = -1
            elif key == curses.KEY_DOWN:
                field_index = (field_index + 1) % len(fields)
                button_index = -1
            elif key == curses.KEY_LEFT:
                button_index = 1 if button_index < 0 else max(0, button_index - 1)
            elif key == curses.KEY_RIGHT:
                button_index = 0 if button_index < 0 else min(1, button_index + 1)
            elif key in (10, 13, curses.KEY_ENTER):
                if button_index < 0:
                    labels = ["Chapter Folder", "Output Base", "Max Pages"]
                    state_keys = ["chapter_folder", "output_base", "max_pages"]
                    value = prompt_edit(
                        stdscr,
                        labels[field_index],
                        state[state_keys[field_index]],
                    )
                    state[state_keys[field_index]] = value
                    message = None
                elif button_index == 0:
                    return
                elif button_index == 1:
                    error = validate_compile_form(state)
                    if error:
                        message = error
                    else:
                        if not state["chapter_folder"]:
                            message = "Chapter Folder Cannot Be Empty."
                        else:
                            folder = Path(state["chapter_folder"]).expanduser()
                            state["chapter_folder"] = str(folder)
                            if state["output_base"] == "Volume":
                                state["output_base"] = folder.name
                            step = "summary"
                            summary_error = None
                            message = None
            elif key == 9:
                button_index = 0 if button_index < 0 else (button_index + 1) % 2
        elif step == "summary":
            try:
                lines = compile_summary_lines(state)
                summary_error = None
            except Exception as exc:
                lines = [
                    f"Folder: {state['chapter_folder']}",
                    f"Output Base: {state['output_base']}",
                    f"Max Pages: {state['max_pages']}",
                ]
                summary_error = str(exc)

            draw_summary(stdscr, state, lines, button_index, summary_error)
            key = stdscr.getch()
            if key == curses.KEY_LEFT:
                button_index = max(0, button_index - 1)
            elif key == curses.KEY_RIGHT:
                button_index = min(1, button_index + 1)
            elif key in (27,):
                step = "form"
                button_index = 1
            elif key in (10, 13, curses.KEY_ENTER):
                if button_index == 0:
                    step = "form"
                    button_index = 1
                elif summary_error:
                    step = "form"
                    button_index = 1
                    message = summary_error
                else:
                    lines = run_and_capture(
                        merge_chapters,
                        [],
                        Path(state["chapter_folder"]).expanduser(),
                        state["output_base"],
                        int(state["max_pages"]),
                    )
                    draw_result(
                        stdscr,
                        "Build Complete",
                        lines or ["Success", "Volumes Were Created."],
                    )
                    return


def run_folders_to_cbz_wizard(stdscr):
    folder = ""
    field_index = 0
    button_index = -1
    message = None

    while True:
        fields = [
            {"label": "Parent Folder", "value": folder or "<Set This>"},
        ]
        draw_form(stdscr, "Make CBZs From Folders", fields, field_index, button_index, message)
        key = stdscr.getch()
        if key == curses.KEY_LEFT:
            button_index = 1 if button_index < 0 else max(0, button_index - 1)
        elif key == curses.KEY_RIGHT:
            button_index = 0 if button_index < 0 else min(1, button_index + 1)
        elif key in (curses.KEY_UP, curses.KEY_DOWN):
            button_index = -1
        elif key in (27,):
            return
        elif key in (10, 13, curses.KEY_ENTER):
            if button_index < 0:
                folder = prompt_edit(stdscr, "Parent Folder", folder)
                message = None
            elif button_index == 0:
                return
            else:
                path = Path(folder).expanduser()
                if not folder:
                    message = "Parent Folder Cannot Be Empty."
                elif not path.exists():
                    message = "Parent Folder Does Not Exist."
                elif not path.is_dir():
                    message = "Parent Folder Is Not A Directory."
                else:
                    lines = run_and_capture(folders_to_cbz, path, True)
                    draw_result(stdscr, "Folders Converted", lines or ["No Folders Found."])
                    return


def run_zip_prep_wizard(stdscr):
    options = [
        ("Trim After Dash", rename_before_dash),
        ("Delete Invalid Zips", clean_zips),
        ("Keep Last Number", rename_to_number),
        ("About Prep Zips", "about"),
        ("Back", None),
    ]
    selected = 0

    while True:
        draw_menu(stdscr, "Prep Zips", [label for label, _ in options], selected)
        key = stdscr.getch()
        if key == curses.KEY_UP:
            selected = (selected - 1) % len(options)
        elif key == curses.KEY_DOWN:
            selected = (selected + 1) % len(options)
        elif key in (27, ord("q")):
            return
        elif key in (10, 13, curses.KEY_ENTER):
            label, action = options[selected]
            if action is None:
                return
            if action == "about":
                run_zip_prep_about_screen(stdscr)
                continue
            folder = prompt_edit(stdscr, "Folder Containing Zip Files", "")
            path = Path(folder).expanduser()
            if not path.exists() or not path.is_dir():
                draw_result(stdscr, "Zip Prep Error", ["Folder Does Not Exist Or Is Not A Directory."])
                continue
            lines = run_and_capture(action, path, True)
            draw_result(stdscr, label, lines or ["No Matching Zip Files Found."])


def tui_main(stdscr):
    if hasattr(curses, "set_escdelay"):
        curses.set_escdelay(25)
    init_theme(stdscr)
    curses.curs_set(0)
    stdscr.keypad(True)

    options = [
        "Build Volumes",
        "Make CBZs From Folders",
        "Prep Zips",
        "About",
        "Exit",
    ]
    selected = 0

    while True:
        if window_too_small(stdscr):
            draw_small_window_message(stdscr)
            key = stdscr.getch()
            if key in (ord("q"), 27):
                return
            continue
        draw_menu(
            stdscr,
            "CBZ Compile",
            options,
            selected,
            "Arrow Keys Move. Enter Opens A Screen. Esc Or Q Exits.",
        )
        key = stdscr.getch()
        if key == curses.KEY_UP:
            selected = (selected - 1) % len(options)
        elif key == curses.KEY_DOWN:
            selected = (selected + 1) % len(options)
        elif key in (ord("q"), 27):
            return
        elif key in (10, 13, curses.KEY_ENTER):
            if selected == 0:
                run_compile_wizard(stdscr)
            elif selected == 1:
                run_folders_to_cbz_wizard(stdscr)
            elif selected == 2:
                run_zip_prep_wizard(stdscr)
            elif selected == 3:
                run_about_screen(stdscr)
            elif selected == 4:
                return


def run_tui():
    try:
        curses.wrapper(tui_main)
    except curses.error as exc:
        print(f"TUI error: {exc}")
        print("Try running this in a normal terminal window.")


def main():
    parser = build_parser()
    argv = sys.argv[1:]

    if not argv:
        run_tui()
        return

    if argv and not argv[0].startswith("-") and argv[0] not in {
        "rename-before-dash",
        "clean-zips",
        "rename-to-number",
        "folders-to-cbz",
        "merge",
        "compile",
        "tui",
    }:
        argv = ["compile", *argv]

    args = parser.parse_args(argv)

    if args.command == "rename-before-dash":
        rename_before_dash(args.folder, args.apply)
    elif args.command == "clean-zips":
        clean_zips(args.folder, args.apply)
    elif args.command == "rename-to-number":
        rename_to_number(args.folder, args.apply)
    elif args.command == "folders-to-cbz":
        folders_to_cbz(args.folder, args.apply)
    elif args.command == "merge":
        merge_chapters(args.inputs, args.input_folder, args.output, args.max_pages)
    elif args.command == "compile":
        merge_chapters([], args.folder, args.output, args.max_pages)
    elif args.command == "tui":
        run_tui()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
