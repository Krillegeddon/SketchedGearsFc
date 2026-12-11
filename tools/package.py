"""Build a portable workbench ZIP using only the Python standard library."""

from pathlib import Path
import hashlib
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def main():
    version = ET.parse(ROOT / "package.xml").findtext("version")
    target = ROOT / "dist" / f"SketchedGearsFc-{version}.zip"
    target.parent.mkdir(exist_ok=True)
    files = [ROOT / "package.xml", ROOT / "README.md"]
    files += sorted((ROOT / "freecad").rglob("*.py"))
    files += sorted((ROOT / "Resources").rglob("*.svg"))
    files += sorted(p for p in (ROOT / "docs").rglob("*") if p.suffix in (".md", ".png"))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, "SketchedGearsFc/" + path.relative_to(ROOT).as_posix())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    target.with_suffix(".zip.sha256").write_text(f"{digest}  {target.name}\n")
    print(target)


if __name__ == "__main__":
    main()
