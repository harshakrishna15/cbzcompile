#!/usr/bin/env python3
import argparse
import zipfile
import re
import io
from pathlib import Path
from PIL import Image, ImageOps

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
NUMBER_RE = re.compile(r"(\d+)")


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in NUMBER_RE.split(s)]


def is_image(name: str) -> bool:
    n = name.lower()
    return any(n.endswith(ext) for ext in IMAGE_EXTS) and not n.startswith("__macosx/")


def extract_images(cbz: Path):
    with zipfile.ZipFile(cbz) as z:
        imgs = [n for n in z.namelist() if is_image(n)]
        imgs.sort(key=natural_key)
        return imgs


def normalize_image(data: bytes, max_dim=1600, quality=88):
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im)

        if im.mode in ("RGBA", "LA"):
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")

        w, h = im.size
        if max(w, h) > max_dim:
            scale = max_dim / max(w, h)
            im = im.resize(
                (int(w * scale), int(h * scale)),
                Image.Resampling.LANCZOS,
            )

        im = im.convert("L")  # Kindle Paperwhite grayscale

        out = io.BytesIO()
        im.save(out, "JPEG", quality=quality, optimize=True)
        return out.getvalue()


def pack_chapters(chapters, max_pages):
    volumes = []
    current = []
    count = 0

    for ch in chapters:
        ch_pages = len(ch["images"])

        # Chapter larger than max → force into its own volume
        if ch_pages > max_pages:
            if current:
                volumes.append(current)
                current = []
                count = 0
            print(
                f"WARNING: Chapter '{ch['name']}' has {ch_pages} pages "
                f"(exceeds max {max_pages}); keeping intact."
            )
            volumes.append([ch])
            continue

        # Would overflow → roll back and start new volume
        if count + ch_pages > max_pages:
            volumes.append(current)
            current = []
            count = 0

        current.append(ch)
        count += ch_pages

    if current:
        volumes.append(current)

    return volumes


def write_cbz(volume, out_path, normalize, max_dim, quality):
    total_pages = sum(len(c["images"]) for c in volume)
    pad = max(4, len(str(total_pages)))
    page = 1

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as out:
        for ch in volume:
            with zipfile.ZipFile(ch["path"]) as zin:
                for img in ch["images"]:
                    raw = zin.read(img)
                    if normalize:
                        raw = normalize_image(raw, max_dim, quality)
                    name = f"{str(page).zfill(pad)}.jpg"
                    out.writestr(name, raw)
                    page += 1


def load_chapters(inputs, folder):
    if folder:
        folder = Path(folder)
        if not folder.is_dir():
            raise RuntimeError(f"{folder} is not a directory")
        paths = sorted(folder.glob("*.cbz"), key=lambda p: natural_key(p.name))
    else:
        paths = [Path(p) for p in inputs]

    if not paths:
        raise RuntimeError("No CBZ files found")

    chapters = []
    for p in paths:
        imgs = extract_images(p)
        if not imgs:
            raise RuntimeError(f"No images found in {p.name}")
        chapters.append(
            {
                "name": p.stem,
                "path": p,
                "images": imgs,
            }
        )

    return chapters


def main():
    ap = argparse.ArgumentParser(
        description="Kindle Paperwhite–friendly CBZ volume builder"
    )
    ap.add_argument("--input-folder", help="Folder containing chapter CBZ files")
    ap.add_argument("inputs", nargs="*", help="CBZ files (optional if folder is used)")
    ap.add_argument("-o", "--output", required=True, help="Output base name")
    ap.add_argument("--max-pages", type=int, default=350)
    ap.add_argument("--no-normalize", action="store_true")
    ap.add_argument("--max-dim", type=int, default=1600)
    ap.add_argument("--jpeg-quality", type=int, default=88)
    args = ap.parse_args()

    chapters = load_chapters(args.inputs, args.input_folder)
    volumes = pack_chapters(chapters, args.max_pages)

    for i, vol in enumerate(volumes, 1):
        out_path = Path(f"{args.output} {i}.cbz")
        write_cbz(
            vol,
            out_path,
            normalize=not args.no_normalize,
            max_dim=args.max_dim,
            quality=args.jpeg_quality,
        )
        pages = sum(len(c["images"]) for c in vol)
        print(f"Wrote {out_path} ({pages} pages)")


if __name__ == "__main__":
    main()
