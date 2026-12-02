"""Sanitize SVG written by an AI model before it is inlined into a page. Allowlist only; anything else is rejected."""
import re
import xml.etree.ElementTree as ET

TAGS = {"svg", "g", "path", "circle", "rect", "line", "polyline", "polygon", "ellipse", "defs",
        "linearGradient", "radialGradient", "stop"}
ATTRS = {"d", "cx", "cy", "r", "rx", "ry", "x", "y", "x1", "y1", "x2", "y2", "width", "height", "points", "fill", "stroke",
         "stroke-width", "stroke-linecap", "stroke-linejoin", "opacity", "fill-opacity", "stroke-opacity", "transform",
         "viewBox", "id", "offset", "stop-color", "stop-opacity", "gradientUnits", "gradientTransform", "fx", "fy", "pathLength"}
BAD_VALUE = re.compile(r"javascript|data:|expression|@import|<|>|&|\\", re.I)
URL_OK = re.compile(r"^url\(#[A-Za-z0-9_-]+\)$")
MAX_LEN, MAX_NODES = 6000, 80


def _local(tag):
    return tag.split("}", 1)[-1]


def sanitize(svg, default_viewbox="0 0 24 24"):
    if not isinstance(svg, str) or len(svg) > MAX_LEN:
        raise ValueError("svg missing or too long")
    if "<!" in svg or "<?" in svg:
        raise ValueError("doctype/entities/processing instructions not allowed")
    try:
        root = ET.fromstring(svg.strip())
    except ET.ParseError as e:
        raise ValueError(f"svg parse error: {e}")
    if _local(root.tag) != "svg":
        raise ValueError("root must be <svg>")
    count = [0]

    def clean(node):
        count[0] += 1
        if count[0] > MAX_NODES:
            raise ValueError("too many svg nodes")
        tag = _local(node.tag)
        if tag not in TAGS:
            raise ValueError(f"tag not allowed: {tag}")
        attrs = {}
        for k, v in node.attrib.items():
            k = _local(k)
            if k not in ATTRS:
                raise ValueError(f"attribute not allowed: {k}")
            if BAD_VALUE.search(v) or ("url(" in v and not URL_OK.match(v.strip())):
                raise ValueError(f"unsafe value for {k}")
            attrs[k] = v
        out = f"<{tag}" + "".join(f' {k}="{v}"' for k, v in attrs.items())
        inner = "".join(clean(c) for c in node)
        return out + (f">{inner}</{tag}>" if inner else "/>")

    body = clean(root)
    vb = root.attrib.get("viewBox", default_viewbox)
    body = re.sub(r'^<svg[^>]*', '<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"' % vb, body, 1)
    return body
