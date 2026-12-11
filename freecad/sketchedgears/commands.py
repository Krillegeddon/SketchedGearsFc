"""Create and edit commands. Geometry work is delayed until the user accepts."""

import math
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from .backend import create_gear, read_spec
from .model import GearSpec
from .init_gui import ICON
from .placement import reference_from_selection


def selected_gear():
    selected = Gui.Selection.getSelection()
    if len(selected) == 1 and "SketchedGearsVersion" in selected[0].PropertiesList:
        return selected[0]
    return None


class GearPanel:
    def __init__(self, sketch=None):
        self.sketch = sketch
        self.document = sketch.Document if sketch else App.ActiveDocument
        self.center = None
        self.center_error = None
        self.observing = False
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Edit gear" if sketch else "Create gear")
        layout = QtWidgets.QVBoxLayout(self.form)
        intro = QtWidgets.QLabel(
            "Edit the profile dimensions. Existing Pad features stay linked." if sketch else
            "Choose a point in a visible, finished sketch. The gear gets a new sketch in the active Body, "
            "following the point and the source sketch's plane.\nUse Part Design → Pad to give it width.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        center_row = QtWidgets.QWidget()
        center_layout = QtWidgets.QHBoxLayout(center_row)
        center_layout.setContentsMargins(0, 0, 0, 0)
        self.center_field = QtWidgets.QLineEdit()
        self.center_field.setObjectName("SketchedGearsCenterPoint")
        self.center_field.setReadOnly(True)
        center_layout.addWidget(self.center_field, 1)
        if sketch is None:
            use_selection = QtWidgets.QPushButton("Use selection")
            use_selection.clicked.connect(self.use_selection)
            center_layout.addWidget(use_selection)
            origin = QtWidgets.QPushButton("Origin")
            origin.clicked.connect(self.clear_center)
            center_layout.addWidget(origin)
            self.center_field.setText("Sketch origin (XY)")
            self.center_field.setToolTip("Select one sketch point, line endpoint or circle edge in the 3D view.")
        elif "CenterReference" in sketch.PropertiesList:
            source, names = sketch.CenterReference
            self.center_field.setText(f"{source.Label} · {', '.join(names)}")
            self.center_field.setToolTip("This gear follows its creation reference. Changing references is not supported yet.")
        else:
            self.center_field.setText("Sketch origin")
        form.addRow("Center point", center_row)
        spec = read_spec(sketch) if sketch else GearSpec()
        self.teeth = QtWidgets.QSpinBox()
        self.teeth.setRange(8, 32)
        self.teeth.setValue(spec.teeth)
        self.teeth.setEnabled(sketch is None)
        self.teeth.setToolTip("Tooth count is fixed at creation in this version.")
        form.addRow("Number of teeth", self.teeth)
        self.fields = {}
        for name, title, value, low, high, suffix in (
            ("Module", "Module", spec.module, 0.001, 1000, " mm"),
            ("RootFillet", "Root fillet radius", spec.fillet, 0.00001, 1000, " mm"),
            ("PressureAngle", "Pressure angle", spec.pressure_angle, 0.01, 44.99, "°"),
            ("Backlash", "Backlash", spec.backlash, 0, 1000, " mm"),
        ):
            field = QtWidgets.QDoubleSpinBox()
            field.setDecimals(5)
            field.setRange(low, high)
            field.setValue(value)
            field.setSuffix(suffix)
            field.setKeyboardTracking(False)
            field.setSingleStep(1 if name == "PressureAngle" else .05)
            if sketch and any(path == name for path, _ in sketch.GearParameters.ExpressionEngine):
                field.setEnabled(False)
                field.setToolTip("Controlled by an expression. Edit it in the Data property editor.")
            self.fields[name] = field
            form.addRow(title, field)
            field.valueChanged.connect(self.validate)
        self.teeth.valueChanged.connect(self.validate)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        note = QtWidgets.QLabel(
            "Sampled involute flanks and circular root fillets. No undercut or profile shift. "
            "Backlash applies to one gear. Tooth count is fixed after creation.")
        note.setWordWrap(True)
        layout.addWidget(note)
        layout.addStretch()
        self.validate()
        if sketch is None:
            # Preselection and picking while the task panel is open both work.
            if any(item.SubElementNames for item in Gui.Selection.getSelectionEx()):
                self.use_selection()
            Gui.Selection.addObserver(self)
            self.observing = True
            self.form.destroyed.connect(self.dispose)

    def dispose(self, *args):
        if self.observing:
            Gui.Selection.removeObserver(self)
            self.observing = False

    def isAllowedAlterSelection(self):
        return True

    def isAllowedAlterView(self):
        return True

    def addSelection(self, document, object_name, subelement, point):
        if subelement:
            self.use_selection()

    def use_selection(self, *args):
        try:
            selected = Gui.Selection.getSelectionEx()
            if len(selected) != 1 or len(selected[0].SubElementNames) != 1:
                raise ValueError("Select exactly one sketch point or circular sketch edge. Use Origin to create at XY origin.")
            source = selected[0].Object
            if source.Document is not self.document:
                raise ValueError("Choose a point in the target document.")
            self.center = reference_from_selection(source, selected[0].SubElementNames[0])
            self.center_field.setText(self.center.label)
            self.center_error = None
        except Exception as exc:
            self.center = None
            self.center_error = str(exc)
            self.center_field.setText("Choose a sketch point")
        self.validate()

    def clear_center(self, *args):
        self.center = None
        self.center_error = None
        self.center_field.setText("Sketch origin (XY)")
        self.validate()

    def spec(self):
        return GearSpec(self.teeth.value(), *(self.fields[n].value() for n in
                        ("Module", "RootFillet", "PressureAngle", "Backlash")))

    def validate(self, *args):
        try:
            if self.center_error:
                raise ValueError(self.center_error)
            if self.center is not None:
                self.center.coordinates()
            spec = self.spec()
            spec.tooth()
            self.info.setText(f"Pitch diameter: {spec.module * spec.teeth:g} mm\n"
                              f"Outside diameter: {spec.module * (spec.teeth + 2):g} mm")
            self.error = None
        except Exception as exc:
            self.error = str(exc)
            self.info.setText("Check dimensions: " + self.error)

    def accept(self):
        self.validate()
        if self.error:
            return False
        doc = self.document
        if doc is not None and doc.Name not in App.listDocuments():
            self.info.setText("The target document has been closed. Cancel and reopen this command.")
            return False
        created_document = doc is None
        if created_document:
            doc = App.newDocument("SketchedGears")
        if App.ActiveDocument != doc or Gui.activeDocument().getInEdit():
            self.info.setText("Finish the active edit and return to the target document first.")
            return False
        if self.sketch and all(
            not field.isEnabled() or math.isclose(
                getattr(self.sketch.GearParameters, name).Value, field.value(),
                rel_tol=1e-12, abs_tol=1e-9)
            for name, field in self.fields.items()
        ):
            # A no-op must not consume an undo step or recompute the profile.
            Gui.Control.closeDialog()
            return True
        doc.openTransaction("Edit SketchedGears gear" if self.sketch else "Create SketchedGears gear")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if self.sketch:
                for name, field in self.fields.items():
                    if field.isEnabled():
                        setattr(self.sketch.GearParameters, name, field.value())
                doc.recompute()
                if ("Invalid" in self.sketch.State or "Invalid" in self.sketch.GearParameters.State
                        or self.sketch.solve() != 0
                        or not self.sketch.Shape.isClosed() or not self.sketch.Shape.isValid()):
                    raise ValueError("The edited profile could not be solved.")
                result = self.sketch
            else:
                # Preserve the active solid workflow: a subsequent Pad can join it.
                body = Gui.activeDocument().activeView().getActiveObject("pdbody")
                if body is None:
                    body = doc.addObject("PartDesign::Body", "GearBody" if self.center else "Body")
                result = create_gear(doc, self.spec(), body=body, center=self.center)
                Gui.activeDocument().activeView().setActiveObject("pdbody", body)
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            self.info.setText(str(exc))
            App.Console.PrintError("SketchedGears: " + str(exc) + "\n")
            if created_document:
                App.closeDocument(doc.Name)
            return False
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.dispose()
        Gui.Control.closeDialog()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(result)
        if not self.sketch:
            if self.center is None:
                Gui.activeDocument().activeView().viewTop()
            Gui.activeDocument().activeView().fitAll()
        return True

    def reject(self):
        self.dispose()
        Gui.Control.closeDialog()
        return True


class CreateCommand:
    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": "Create gear", "ToolTip": "Create a parametric involute gear sketch"}

    def IsActive(self):
        return bool(App.ActiveDocument and not Gui.Control.activeDialog()
                    and not Gui.activeDocument().getInEdit())

    def Activated(self):
        Gui.Control.showDialog(GearPanel())


class EditCommand:
    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": "Edit gear", "ToolTip": "Select a SketchedGears sketch to edit its dimensions"}

    def IsActive(self):
        return bool(App.ActiveDocument and selected_gear() and not Gui.Control.activeDialog()
                    and not Gui.activeDocument().getInEdit())

    def Activated(self):
        sketch = selected_gear()
        if sketch:
            Gui.Control.showDialog(GearPanel(sketch))


def register():
    Gui.addCommand("SketchedGears_Create", CreateCommand())
    Gui.addCommand("SketchedGears_Edit", EditCommand())
