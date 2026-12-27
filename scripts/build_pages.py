"""Build the static, in-browser demo site deployed to GitHub Pages."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "site"
STATIC_DIR = ROOT / "static"
APP_DIR = ROOT / "app"
DEMO_DIR = ROOT / "demo"

DEMO_FILES = (
    "index.html",
    "captions.vtt",
    "orateloop-demo.mp4",
    "orateloop-demo-vertical.mp4",
    "poster.jpg",
)

STATIC_FILES = (
    "app.js",
    "speech.js",
    "styles.css",
    "icon-192.png",
    "icon-512.png",
)
APP_FILES = (
    "__init__.py",
    "metrics.py",
    "drills.py",
    "db.py",
    "llm.py",
    "agent.py",
)
INDEX_REPLACEMENTS = (
    ('href="/manifest.webmanifest"', 'href="./manifest.webmanifest"'),
    ('href="/icon-192.png"', 'href="./icon-192.png"'),
    ('href="/styles.css"', 'href="./styles.css"'),
    (
        '<script type="module" src="/app.js"></script>',
        '<script src="./demo-bridge.js"></script>\n'
        '  <script type="module" src="./app.js"></script>',
    ),
)
MANIFEST_REPLACEMENTS = (
    ('"/icon-192.png"', '"icon-192.png"'),
    ('"/icon-512.png"', '"icon-512.png"'),
)


def build_site(out_dir: Path = DEFAULT_OUT) -> Path:
    """Assemble the static demo: frontend + Python engine + browser bridge."""
    out_dir = Path(out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    for name in STATIC_FILES:
        shutil.copy2(STATIC_DIR / name, out_dir / name)

    app_out = out_dir / "app"
    app_out.mkdir()
    for name in APP_FILES:
        shutil.copy2(APP_DIR / name, app_out / name)
    # The Pyodide bridge imports the package as ``app``; keep the marker file.
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copy2(ROOT / "scripts" / "demo-bridge.js", out_dir / "demo-bridge.js")

    html = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    for old, new in INDEX_REPLACEMENTS:
        if old not in html:
            raise RuntimeError(f"index.html is missing expected path: {old!r}")
        html = html.replace(old, new)
    (out_dir / "index.html").write_text(html, encoding="utf-8")

    manifest = (STATIC_DIR / "manifest.webmanifest").read_text(encoding="utf-8")
    for old, new in MANIFEST_REPLACEMENTS:
        manifest = manifest.replace(old, new)
    (out_dir / "manifest.webmanifest").write_text(manifest, encoding="utf-8")

    demo_out = out_dir / "demo"
    demo_out.mkdir()
    for name in DEMO_FILES:
        shutil.copy2(DEMO_DIR / name, demo_out / name)
    return out_dir


def main() -> None:
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT_OUT
    built = build_site(out)
    print(f"static demo site built at {built}")


if __name__ == "__main__":
    main()
