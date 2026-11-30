"""Geometric probe bounds for SVG wordmarks made from paths and primitives."""
import math
import re
import xml.etree.ElementTree as ET

from fontTools.misc.transform import Identity
from fontTools.pens.boundsPen import BoundsPen
from fontTools.pens.transformPen import TransformPen
from fontTools.svgLib import SVGPath


def _transform(parent, spec):
    """Compose the transform attribute in SVG order, preserving nested groups."""
    while spec.strip(" ,\t\r\n"):
        match = re.match(r"[\s,]*(\w+)\s*\(([^)]*)\)", spec)
        if not match:
            raise ValueError(f"Unknown SVG transform {spec!r}")
        name, raw = match.groups()
        numbers = [float(s) for s in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?\d*)(?:[eE][-+]?\d+)?", raw)]
        if name == "translate" and len(numbers) in (1, 2):
            parent = parent.translate(*numbers)
        elif name == "scale" and len(numbers) in (1, 2):
            parent = parent.scale(*numbers)
        elif name == "rotate" and len(numbers) in (1, 3):
            x, y = numbers[1:] if len(numbers) == 3 else (0, 0)
            parent = parent.translate(x, y).rotate(math.radians(numbers[0])).translate(-x, -y)
        elif name == "matrix" and len(numbers) == 6:
            parent = parent.transform(numbers)
        elif name in ("skewX", "skewY") and len(numbers) == 1:
            angle = math.radians(numbers[0])
            parent = parent.skew(angle, 0) if name == "skewX" else parent.skew(0, angle)
        else:
            raise ValueError(f"Unsupported SVG transform {match.group(0)!r}")
        spec = spec[match.end():]
    return parent


def geometry_bounds(root):
    """Locate filled outlines before probing strokes, masks and other paint via raster."""
    pen = BoundsPen(None)
    ids = {n.get("id"): n for n in root.iter() if n.get("id")}
    primitives = {"path", "rect", "ellipse", "circle", "line", "polyline", "polygon"}

    def visit(node, parent, refs):
        kind = node.tag.split("}")[-1]
        if node.get("display") == "none":
            return
        transform = _transform(parent, node.get("transform", ""))
        if kind in ("svg", "g", "a"):
            for child in node:
                visit(child, transform, refs)
        elif kind == "use":
            href = node.get("href") or node.get("{http://www.w3.org/1999/xlink}href", "")
            key = href.removeprefix("#")
            if href.startswith("#") and key in ids and key not in refs:
                offset = transform.translate(float(node.get("x", 0)), float(node.get("y", 0)))
                visit(ids[key], offset, refs | {key})
        elif kind in primitives:
            attributes = dict(node.attrib)
            attributes.pop("transform", None)
            shape = ET.Element(node.tag, attributes)
            SVGPath.fromstring(ET.tostring(shape)).draw(TransformPen(pen, transform))

    visit(root, Identity, set())
    return pen.bounds
