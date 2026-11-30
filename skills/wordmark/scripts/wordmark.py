#!/usr/bin/env python3
"""Shape an English word as editable SVG outlines, render transparent PNGs, or compare them."""
import argparse
import json
import math
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from statistics import median

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont, ImageStat

SVG = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG)


def tag(name):
    return f"{{{SVG}}}{name}"


def number(value):
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def run(command):
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or result.stdout.strip() or f"{command[0]} failed")
    return result.stdout


def atomic_save(output, writer):
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / output.name
        writer(staged)
        staged.replace(output)


def save_svg(root, output):
    atomic_save(output, lambda f: ET.ElementTree(root).write(f, encoding="utf-8", xml_declaration=True))


def set_box(root, box):
    root.set("viewBox", " ".join(number(n) for n in box))
    root.set("width", str(math.ceil(box[2])))
    root.set("height", str(math.ceil(box[3])))


def outline(args):
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.ttLib import TTFont, TTLibError

    if not args.word.isascii() or not args.word.isprintable() or not args.word.strip():
        raise ValueError("Supply a printable, nonblank English word or brand name.")
    if not shutil.which("hb-shape"):
        raise ValueError("outline requires the HarfBuzz hb-shape executable.")
    positions = json.loads(run(["hb-shape", "--no-glyph-names", "--features=liga=0,clig=0",
                                "--font-size=upem", "-O", "json", "--", str(args.font), args.word]))
    try:
        face = TTFont(args.font, fontNumber=0)
    except TTLibError as error:
        raise ValueError(f"Could not read font {args.font}: {error}") from error
    with face as font:
        upem = font["head"].unitsPerEm
        root = ET.Element(tag("svg"), {"role": "img", "aria-label": args.word,
                          "data-font": font["name"].getDebugName(6) or args.font.name,
                          "data-upem": str(upem)})
        ET.SubElement(root, tag("title")).text = args.word
        art = ET.SubElement(root, tag("g"), {"id": "artwork", "fill": "#171717",
                                            "transform": "scale(1 -1)"})
        glyphs = font.getGlyphSet()
        bounds = []
        cursor_x = cursor_y = 0
        for i, pos in enumerate(positions):
            if not pos["g"]:
                raise ValueError(f"Font has no glyph for {args.word[pos['cl']]!r}.")
            glyph_name = font.getGlyphName(pos["g"])
            glyph = glyphs[glyph_name]
            x, y = cursor_x + pos["dx"], cursor_y + pos["dy"]
            group = ET.SubElement(art, tag("g"), {"id": f"glyph-{i}",
                "data-char": args.word[pos["cl"]], "data-cluster": str(pos["cl"]),
                "data-x": str(x), "data-advance": str(pos["ax"]),
                "transform": f"translate({x} {y})"})
            pen = SVGPathPen(glyphs, ntos=number)
            glyph.draw(pen)
            path = pen.getCommands()
            if path:
                ET.SubElement(group, tag("path"), {"d": path})
                bpen = BoundsPen(glyphs)
                glyph.draw(bpen)
                left, bottom, right, top = bpen.bounds
                bounds.append((x + left, -y - top, x + right, -y - bottom))
            cursor_x += pos["ax"]
            cursor_y += pos["ay"]
        if not bounds:
            raise ValueError("The shaped word has no visible contours.")
        x0, y0 = min(b[0] for b in bounds), min(b[1] for b in bounds)
        x1, y1 = max(b[2] for b in bounds), max(b[3] for b in bounds)
        pad = upem * 0.18
        set_box(root, (x0-pad, y0-pad, x1-x0+2*pad, y1-y0+2*pad))
        save_svg(root, args.out)


def load_svg(path):
    root = ET.parse(path).getroot()
    if root.tag != tag("svg"):
        raise ValueError("Expected a namespaced SVG document.")
    box = tuple(float(v) for v in root.get("viewBox", "").replace(",", " ").split())
    if len(box) != 4 or not all(map(math.isfinite, box)) or min(box[2:]) <= 0:
        raise ValueError("Expected a finite SVG viewBox with positive width and height.")
    return root, box


def raster(root, box, width):
    """Render at an explicit pixel size. The supplied SVG must be self-contained."""
    height = max(1, round(width * box[3] / box[2]))
    if width * height > 40_000_000:
        raise ValueError("Requested raster exceeds 40 megapixels.")
    root.set("viewBox", " ".join(number(v) for v in box))
    root.set("width", str(width))
    root.set("height", str(height))
    with tempfile.TemporaryDirectory() as folder:
        svg, png = Path(folder, "source.svg"), Path(folder, "source.png")
        ET.ElementTree(root).write(svg, encoding="utf-8", xml_declaration=True)
        if shutil.which("rsvg-convert"):
            run(["rsvg-convert", "-o", str(png), str(svg)])
        elif shutil.which("sips"):
            run(["sips", "-s", "format", "png", str(svg), "--out", str(png)])
        else:
            try:
                from cairosvg import svg2png
            except (ImportError, OSError) as error:
                raise ValueError("Rendering requires rsvg-convert, macOS sips, or CairoSVG.") from error
            svg2png(url=str(svg), write_to=str(png))
        with Image.open(png) as loaded:
            img = loaded.convert("RGBA")
    if img.size != (width, height):
        raise ValueError(f"Renderer returned {img.size}, expected {(width, height)}.")
    return img


def tight_box(root, box):
    from ink_bounds import geometry_bounds

    x, y, w, h = box
    bounds = geometry_bounds(root)
    if bounds:
        right, bottom = max(x + w, bounds[2]), max(y + h, bounds[3])
        x, y = min(x, bounds[0]), min(y, bounds[1])
        w, h = right - x, bottom - y
    # Include detached lettering first, then measure the actual painted pixels.
    probe = (x - w / 2, y - h / 2, w * 2, h * 2)
    scale = 2400 / max(probe[2:])
    im = raster(root, probe, max(1, round(probe[2] * scale)))
    ink = im.getchannel("A").getbbox()
    if not ink:
        raise ValueError("No ink found. Check paths, fill, transforms and viewBox.")
    left, top, right, bottom = ink
    if left == 0 or top == 0 or right == im.width or bottom == im.height:
        raise ValueError("Artwork reaches the probe boundary. Enlarge the source viewBox.")
    sx, sy = probe[2] / im.width, probe[3] / im.height
    iw, ih = (right-left)*sx, (bottom-top)*sy
    pad = ih * 0.15
    return (probe[0] + left*sx-pad, probe[1]+top*sy-pad, iw+2*pad, ih+2*pad)


def render(args):
    root, box = load_svg(args.svg)
    if args.fit or args.command == "refit":
        box = tight_box(root, box)
    if args.command == "refit":
        set_box(root, box)
        save_svg(root, args.out)
        return
    im = raster(root, box, args.width)
    ink = im.getchannel("A").getbbox()
    if not ink:
        raise ValueError("SVG is blank.")
    if (ink[0] == 0 or ink[1] == 0 or ink[2] == im.width or ink[3] == im.height):
        raise ValueError("Ink touches the image boundary. Use refit or add viewBox padding.")
    atomic_save(args.out, lambda f: im.save(f, format="PNG"))


def ink_crop(source):
    with Image.open(source) as loaded:
        rgba = loaded.convert("RGBA")
    alpha = rgba.getchannel("A")
    if alpha.getextrema()[0] < 8:
        mask = alpha.point(lambda a: 255 if a >= 12 else 0)
        transparent = True
    else:
        # Estimate opaque paper color at the four corners, including off-white video frames.
        rgb = rgba.convert("RGB")
        corners = [rgb.getpixel((x, y)) for x in (0, rgb.width-1) for y in (0, rgb.height-1)]
        paper = tuple(round(median(values)) for values in zip(*corners))
        delta = ImageChops.difference(rgb, Image.new("RGB", rgb.size, paper))
        r, g, b = delta.split()
        mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda d: 255 if d > 20 else 0)
        transparent = False
    bounds = mask.getbbox()
    if not bounds:
        raise ValueError(f"No visible ink in {source}.")
    luminance = ImageStat.Stat(rgba.convert("L"), mask).median[0]
    return rgba.crop(bounds), luminance if transparent else None


def compare(args):
    if args.labels and len(args.labels) != len(args.images):
        raise ValueError("Provide one label per image.")
    items = [ink_crop(source) for source in args.images]
    lights = [light for _, light in items if light is not None]
    if args.background:
        background = ImageColor.getcolor(args.background, "RGB")
    else:
        # A single board color keeps candidates comparable, even for light or mixed wordmarks.
        choices = (255, 32, 145)
        shade = max(choices, key=lambda c: min((abs(c-l) for l in lights), default=0))
        background = (shade, shade, shade)
    columns = min(3, len(items))
    w, h = 480, 230
    common_height = min(h-72, min((w-40) * img.height/img.width for img, _ in items))
    board = Image.new("RGB", (w * columns, h * math.ceil(len(items) / columns)), background)
    draw = ImageDraw.Draw(board)
    font = ImageFont.load_default(size=18)
    label_color = "white" if sum(background) < 360 else "#242424"
    for i, (img, _) in enumerate(items):
        width = max(1, round(common_height * img.width / img.height))
        resized = img.resize((width, max(1, round(common_height))), Image.Resampling.LANCZOS)
        x, y = i % columns * w, i // columns * h
        board.paste(resized, (x+(w-width)//2, y+40+(h-60-resized.height)//2), resized)
        label = args.labels[i] if args.labels else chr(65+i) if i < 26 else str(i+1)
        draw.text((x+20, y+13), label, fill=label_color, font=font)
    atomic_save(args.out, lambda f: board.save(f, format="PNG"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    shape = sub.add_parser("outline", help="Create a true-font SVG with an editable group for each glyph.")
    shape.add_argument("word")
    shape.add_argument("--font", type=Path, required=True)
    for command in ("render", "refit"):
        op = sub.add_parser(command, help="Render PNG." if command == "render" else
                            "Fit the SVG artboard around edited paths.")
        op.add_argument("svg", type=Path)
        op.add_argument("--out", type=Path, required=True)
        if command == "render":
            op.add_argument("--width", type=int, default=1200)
            op.add_argument("--fit", action="store_true", help="Fit the PNG without writing to the SVG.")
        else:
            op.set_defaults(fit=True)
    board = sub.add_parser("compare", help="Place images on a comparison sheet.")
    board.add_argument("images", nargs="+", type=Path)
    board.add_argument("--labels", nargs="+")
    board.add_argument("--background", help="Board color (default: contrast-aware).")
    for op in (shape, board):
        op.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "render" and not 1 <= args.width <= 12000:
        parser.error("--width must be in 1..12000")
    try:
        {"outline": outline, "compare": compare, "render": render, "refit": render}[args.command](args)
    except (ValueError, OSError, ImportError, ET.ParseError) as err:
        parser.exit(1, f"wordmark: {err}\n")


if __name__ == "__main__":
    main()
