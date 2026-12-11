"""Lightweight FreeCAD workbench entry point."""

from pathlib import Path
import FreeCADGui as Gui

ICON = str(Path(__file__).resolve().parents[2] / "Resources" / "Icons" / "SketchedGears.svg")


class SketchedGearsWorkbench(Gui.Workbench):
    MenuText = "SketchedGears"
    ToolTip = "Parametric involute gears in native FreeCAD sketches"
    Icon = ICON

    def Initialize(self):
        from .commands import register
        register()
        commands = ["SketchedGears_Create", "SketchedGears_Edit"]
        self.appendToolbar("SketchedGears", commands)
        self.appendMenu("SketchedGears", commands)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(SketchedGearsWorkbench())
