"""Run in a separate process WITHOUT importing or installing the addon."""

import argparse
import json
from pathlib import Path
import sys
import time


def main():
    import sys
    import os
    import tempfile
    parser = argparse.ArgumentParser()
    parser.add_argument("document")
    parser.add_argument("--freecad-lib")
    args = parser.parse_args()
    if args.freecad_lib:
        sys.path.insert(0, args.freecad_lib)
    # FreeCAD imports installed namespace addons even in a headless process.
    # Keep this test independent of the user's normal installed workbenches.
    isolated_profile = tempfile.TemporaryDirectory(prefix="sketchedgears-no-addon-")
    os.environ["FREECAD_USER_HOME"] = isolated_profile.name
    os.environ["FREECAD_USER_DATA"] = isolated_profile.name
    os.environ["XDG_DATA_HOME"] = isolated_profile.name + "/data"
    os.environ["XDG_CONFIG_HOME"] = isolated_profile.name + "/config"
    import FreeCAD as App
    import time
    import json
    from pathlib import Path

    assert not any("sketchedgears" in key.lower() for key in sys.modules)
    doc = App.openDocument(str(Path(args.document).resolve()))
    sketch = doc.getObject("SketchedGear")
    pad = doc.getObject("Pad")
    assert not hasattr(sketch, "Proxy")
    doc.recompute()
    assert all("Invalid" not in obj.State for obj in doc.Objects)
    assert sketch.FullyConstrained and all(w.isClosed() for w in sketch.Shape.Wires)
    before = pad.Shape.Volume
    sketch.Parameters.Module = sketch.Parameters.Module.Value*1.1
    sketch.Parameters.RootFillet = sketch.Parameters.RootFillet.Value*1.1
    start = time.monotonic()
    doc.recompute()
    assert "Invalid" not in sketch.State and sketch.DoF == 0
    assert all(w.isClosed() for w in sketch.Shape.Wires) and len(sketch.Shape.Wires) == 1
    assert pad.Shape.isValid() and len(pad.Shape.Solids) == 1
    assert pad.Shape.Volume > before
    assert not any("sketchedgears" in key.lower() for key in sys.modules)
    print(json.dumps({"reopen_without_addon": True, "native_parameter_edit": True,
                      "seconds": round(time.monotonic()-start, 3), "volume": pad.Shape.Volume}), flush=True)
    App.closeDocument(doc.Name)


if __name__ == "__main__":
    main()
