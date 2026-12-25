"""Build only the independent Pocket distribution. No repository history or local data."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

if __package__:
    from .build_pocket import ROOT, build as offline
    from .build_pocket_ai import AI_VERSION, build as ai
else:
    from build_pocket import ROOT, build as offline
    from build_pocket_ai import AI_VERSION, build as ai

DOCS = ROOT / "tools/logpilot-pocket"
SOURCE = [
    "pocket_server.py", "scripts/build_pocket.py", "scripts/build_pocket_ai.py",
    "scripts/check_pocket_ai.py", "scripts/check_pocket_direct.py", "scripts/check_pocket_ui.py",
    "tests/__init__.py", "tests/test_pocket_api.py", "tests/pocket.test.js",
    "tests/pocket_advisor.test.js", "tests/pocket_connector.test.js",
] + ["pocket/" + name for name in (
    "AI.md", "README.md", "advisor.js", "coach.js", "connector.js", "engine.js", "gateway.css",
    "gateway.js", "index.html", "launch.js", "manifest.json", "pocket.css", "ui.js")]


def bundle(pdf: Path, out: Path):
    folder = f"LogPilot_Pocket_{AI_VERSION}"
    name = f"LogPilot_Pocket_Manual_{AI_VERSION}.pdf"
    if pdf.name != name or pdf.read_bytes()[:5] != b"%PDF-":
        raise ValueError("请提供当前版本的 PDF 手册")
    files = {"src/" + path: (ROOT / path).read_bytes() for path in SOURCE}
    files.update({
        "LICENSE": (DOCS / "share/MIT.txt").read_bytes(),
        "README.md": (DOCS / "share/START.md.in").read_bytes(),
        "docs/MANUAL.md": (DOCS / "MANUAL.md").read_bytes(),
        "docs/" + name: pdf.read_bytes(),
        "docs/Forum_Post.md": (DOCS / "share/POST.md").read_bytes(),
    })
    with TemporaryDirectory() as d:
        tmp = Path(d)
        offline(tmp)
        ai(tmp)
        files["offline/LogPilot_Pocket.html"] = (tmp / "LogPilot_Pocket.html").read_bytes()
        files["helper/LogPilot_Pocket_AI.py"] = (tmp / "LogPilot_Pocket_AI.py").read_bytes()
        with ZipFile(tmp / "LogPilot_Pocket_AI.zip") as src:
            for path in src.namelist():
                if path.startswith("Chrome/") and path.count("/") == 1 and not path.endswith("/"):
                    files[path] = src.read(path)
    files["SHA256SUMS.txt"] = "".join(f"{sha256(data).hexdigest()}  {path}\n"
                                     for path, data in sorted(files.items())).encode()
    out.mkdir(parents=True,exist_ok=True)
    archive = out / (folder + ".zip")
    with ZipFile(archive, "w") as z:
        for path, data in sorted(files.items()):
            meta = ZipInfo(folder + "/" + path, (2026, 12, 25, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            z.writestr(meta, data, compress_type=ZIP_DEFLATED)
    return archive


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    print(bundle(args.pdf, args.out))
