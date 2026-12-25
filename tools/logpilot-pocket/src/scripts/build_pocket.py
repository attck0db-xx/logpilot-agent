"""Build the standalone HTML and unpacked Manifest V3 package. Python 3.11+, stdlib."""
import argparse
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import struct
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import zlib


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "pocket"


def icon(n):
    """Render the three paper plane facets at the extension icon sizes."""
    def area(a, b, x, y):
        return (b[0]-a[0])*(y-a[1]) - (b[1]-a[1])*(x-a[0])

    def pixel(x, y):
        dx, dy = max(0, abs(21-x)-10), max(0, abs(21-y)-10)
        if dx*dx + dy*dy > 121:
            return (0, 0, 0, 0)
        for a, b, c, color in (
            ((5, 18), (36, 7), (16, 24), (56, 214, 178, 255)),
            ((16, 24), (36, 7), (19, 36), (12, 156, 144, 255)),
            ((19, 27), (36, 7), (30, 33), (171, 255, 232, 255)),
        ):
            if min(area(a, b, x, y), area(b, c, x, y), area(c, a, x, y)) >= 0:
                return color
        return (9, 62, 64, 255)

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag+data))

    raw = bytearray()
    for row in range(n):
        raw.append(0)
        for col in range(n):
            colors = [pixel((col+i)*42/n, (row+j)*42/n) for i in (.25, .75) for j in (.25, .75)]
            raw.extend(sum(channel)//4 for channel in zip(*colors))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def build(out):
    out.mkdir(exist_ok=True, parents=True)
    files = {name: (UI / name).read_bytes() for name in
             ("manifest.json", "index.html", "pocket.css", "engine.js", "ui.js", "launch.js")}
    with ZipFile(out / "LogPilot_Pocket_Chrome.zip", "w") as archive:
        for name, data in {**files, **{f"icon{n}.png": icon(n) for n in (16, 48, 128)}}.items():
            zi = ZipInfo(name, (2026, 12, 24, 0, 0, 0))
            zi.external_attr = 0o100644 << 16
            archive.writestr(zi, data, compress_type=ZIP_DEFLATED)

    def digest(name):
        return "'sha256-" + b64encode(sha256(files[name]).digest()).decode() + "'"

    page = files["index.html"].decode()
    page = page.replace("script-src 'self'", "script-src " + digest("engine.js") + " " + digest("ui.js"))
    page = page.replace("style-src 'self'", "style-src " + digest("pocket.css"))
    page = page.replace('<link rel="stylesheet" href="pocket.css">', "<style>"+files["pocket.css"].decode()+"</style>")
    for name in ("engine.js", "ui.js"):
        script = files[name].decode()
        if "</script" in script.lower():
            raise ValueError("Cannot inline script")
        page = page.replace(f'<script src="{name}"></script>', "<script>"+script+"</script>")
    (out / "LogPilot_Pocket.html").write_bytes(page.encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    build(parser.parse_args().out)
