"""Create, edit and length commands. Geometry work is delayed until the user accepts."""

import math
import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

from . import backend, length
from .model import KINDS, build, kind_of
from .init_gui import ICON
from .placement import reference_from_selection


def selected_object():
    selected = Gui.Selection.getSelection()
    return backend.find(selected[0]) if len(selected) == 1 else None


def _info(profile):
    k, v, value = profile.kind.key, profile.values, profile.value
    if k == "gear":
        return (f"Pitch diameter: {v['Module']*v['Teeth']:g} mm\n"
                f"Outside diameter: {20*value('ra'):.6g} mm\n"
                f"Largest root fillet: {10*profile.graph.values[profile.node('fillet_limit')]:.4g} mm")
    if k == "internal":
        return (f"Pitch diameter: {v['Module']*v['Teeth']:g} mm\n"
                f"Tip diameter: {20*value('ra'):.6g} mm · outer diameter: {20*value('outer_radius'):.6g} mm\n"
                f"Largest root fillet: {10*profile.graph.values[profile.node('fillet_limit')]:.4g} mm")
    if k in ("pulley", "belt"):
        return f"Pitch diameter: {20*value('rp'):.6g} mm (pitch × teeth / π)"
    return f"Tooth pitch: {10*value('linear_pitch'):.6g} mm · rack length: {10*value('linear_pitch')*v['Teeth']:.6g} mm"


NOTES = {
    "gear": "Exact root fillet arcs and one cubic spline per flank (involute within about 2 µm per mm "
            "of module). No undercut or profile shift. Backlash is the gear pair's total.",
    "internal": "Ring gear with inward teeth. Pad the ring between the teeth and the outer circle. "
                "Interference with a mating gear is not checked.",
    "pulley": "Matches a Timing belt with the same pitch, belt thickness, tooth height and flank angle.",
    "belt": "Circular print layout of a toothed belt. Pad the ring between teeth and outer circle.",
    "rack": "The centre point is where the first rising flank crosses the pitch line; the rack runs "
            "along the sketch's +X with teeth towards +Y.",
}


class ObjectPanel:
    def __init__(self, kind, sketch=None):
        self.kind = kind_of(kind)
        self.sketch = sketch
        self.document = sketch.Document if sketch else App.ActiveDocument
        self.center = None
        self.center_error = None
        self.observing = False
        self.error = None
        title = self.kind.title
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle(f"Edit {title.lower()}" if sketch else f"Create {title.lower()}")
        layout = QtWidgets.QVBoxLayout(self.form)
        intro = QtWidgets.QLabel(
            "Change the dimensions. The sketch is redrawn in place, so an existing Pad stays linked."
            if sketch else
            "Choose a point in a visible, finished sketch, or Origin. The object gets a new sketch in the "
            "active Body on that sketch's plane.\nUse Part Design → Pad to give it width.")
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
        else:
            master = sketch.ToothSketch
            if "CenterReference" in master.PropertiesList:
                source, names = master.CenterReference
                self.center_field.setText(f"{source.Label} · {', '.join(names)}")
            else:
                self.center_field.setText("Sketch origin")
            self.center_field.setToolTip("Changing the placement reference is not supported yet.")
        form.addRow("Start point" if self.kind.key == "rack" else "Center point", center_row)
        values = backend.read_values(sketch) if sketch else self.kind.defaults()
        bound = backend.bound_inputs(sketch) if sketch else set()
        self.fields = {}
        for f in self.kind.fields:
            if f.unit == "":
                field = QtWidgets.QSpinBox()
                field.setRange(int(f.low), int(f.high))
                field.setValue(int(values[f.prop]))
            else:
                field = QtWidgets.QDoubleSpinBox()
                field.setDecimals(5)
                field.setRange(f.low, f.high)
                field.setValue(values[f.prop])
                field.setSuffix(" mm" if f.unit == "mm" else "°")
                field.setSingleStep(1 if f.unit == "deg" else .05)
            field.setKeyboardTracking(False)
            field.setToolTip(f.tooltip)
            field.setObjectName("SketchedGears" + f.prop)
            if f.prop in bound:
                field.setEnabled(False)
                field.setToolTip("Controlled by an expression. Edit it in the Data property editor.")
            self.fields[f.prop] = field
            form.addRow(f.label, field)
            field.valueChanged.connect(self.validate)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        note = QtWidgets.QLabel(NOTES[self.kind.key])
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
                raise ValueError("Select exactly one sketch point or circular sketch edge. "
                                 "Use Origin to create at the XY origin.")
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

    def values(self):
        return {name: field.value() for name, field in self.fields.items()}

    def validate(self, *args):
        try:
            if self.center_error:
                raise ValueError(self.center_error)
            if self.center is not None:
                self.center.coordinates()
            profile = build(self.kind, self.values())
            self.info.setText(_info(profile))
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
        values = {k: v for k, v in self.values().items() if self.fields[k].isEnabled()}
        if self.sketch and all(
                math.isclose(old, values[k], rel_tol=1e-12, abs_tol=1e-9)
                for k, old in backend.read_values(self.sketch).items() if k in values):
            # A no-op must not consume an undo step or recompute the profile.
            self.dispose()
            Gui.Control.closeDialog()
            return True
        title = self.kind.title
        doc.openTransaction(f"Edit SketchedGears {title}" if self.sketch else f"Create SketchedGears {title}")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            if self.sketch:
                result = backend.update(self.sketch, values)
            else:
                # Preserve the active solid workflow: a subsequent Pad can join it.
                body = Gui.activeDocument().activeView().getActiveObject("pdbody")
                if body is None:
                    body = doc.addObject("PartDesign::Body", "Body")
                result = backend.create(doc, self.kind.key, values, body=body, center=self.center)
                Gui.activeDocument().activeView().setActiveObject("pdbody", body)
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            doc.recompute()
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


class LengthPanel:
    """Write the open-belt centre distance into a selected sketch line's length."""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Length constraint")
        layout = QtWidgets.QVBoxLayout(self.form)
        intro = QtWidgets.QLabel(
            "Select a straight line in a finished sketch. Its length becomes the approximate centre "
            "distance of an open belt around two pulleys. Inputs are FreeCAD expressions and may "
            "reference VarSet properties, e.g. <<Timing belt parameters>>.Pitch.")
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QtWidgets.QFormLayout()
        layout.addLayout(form)
        self.line_field = QtWidgets.QLineEdit()
        self.line_field.setReadOnly(True)
        form.addRow("Line", self.line_field)
        self.fields = {}
        for key, label, default in length.FIELDS:
            field = QtWidgets.QLineEdit(default)
            field.setObjectName("SketchedGearsLength_" + key)
            field.textChanged.connect(self.validate)
            self.fields[key] = field
            form.addRow(label, field)
        self.info = QtWidgets.QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        layout.addStretch()
        self.sketch = self.line = None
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

    def addSelection(self, document, object_name, subelement, point):
        if subelement:
            self.use_selection()

    def use_selection(self, *args):
        selected = Gui.Selection.getSelectionEx()
        self.sketch = self.line = None
        self.line_error = "Select a straight line in a finished sketch."
        if len(selected) == 1 and len(selected[0].SubElementNames) == 1:
            try:
                self.line = length.line_from_selection(selected[0].Object, selected[0].SubElementNames[0])
                self.sketch = selected[0].Object
                self.line_error = None
                self.line_field.setText(f"{self.sketch.Label} · line {self.line + 1}")
            except Exception as exc:
                self.line_error = str(exc)
        if self.line_error:
            self.line_field.setText("")
        self.validate()

    def expressions(self):
        return {key: field.text().strip() for key, field in self.fields.items()}

    def validate(self, *args):
        try:
            if self.line_error:
                raise ValueError(self.line_error)
            values = length.evaluate(self.sketch, self.expressions())
            distance = length.centre_distance(values)
            self.info.setText(f"Centre distance: {distance:.6g} mm")
            self.error = None
        except Exception as exc:
            self.error = str(exc)
            self.info.setText(self.error)

    def accept(self):
        self.validate()
        if self.error:
            return False
        doc = self.sketch.Document
        doc.openTransaction("SketchedGears length constraint")
        try:
            length.apply(self.sketch, self.line, self.expressions())
            doc.recompute()
            if "Invalid" in self.sketch.State:
                raise ValueError("The sketch cannot take this length: free the line first.")
            doc.commitTransaction()
        except Exception as exc:
            doc.abortTransaction()
            doc.recompute()
            self.info.setText(str(exc))
            return False
        self.dispose()
        Gui.Control.closeDialog()
        return True

    def reject(self):
        self.dispose()
        Gui.Control.closeDialog()
        return True


def _idle():
    return bool(App.ActiveDocument and not Gui.Control.activeDialog()
                and not Gui.activeDocument().getInEdit())


class CreateCommand:
    def __init__(self, kind):
        self.kind = kind

    def GetResources(self):
        title = KINDS[self.kind].title
        return {"Pixmap": ICON, "MenuText": title, "ToolTip": f"Create a parametric {title.lower()} sketch"}

    def IsActive(self):
        return _idle()

    def Activated(self):
        Gui.Control.showDialog(ObjectPanel(self.kind))


class EditCommand:
    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": "Edit object",
                "ToolTip": "Select a SketchedGears sketch to change its dimensions or tooth count"}

    def IsActive(self):
        return _idle() and selected_object() is not None

    def Activated(self):
        sketch = selected_object()
        if sketch:
            Gui.Control.showDialog(ObjectPanel(getattr(sketch, backend.KIND_PROPERTY), sketch))


class LengthCommand:
    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": "Length constraint",
                "ToolTip": "Set a sketch line's length to an open belt's centre distance"}

    def IsActive(self):
        return _idle()

    def Activated(self):
        Gui.Control.showDialog(LengthPanel())


COMMANDS = {"SketchedGears_Cogwheel": "gear", "SketchedGears_InternalGear": "internal",
            "SketchedGears_Rack": "rack", "SketchedGears_TimingBelt": "belt",
            "SketchedGears_TimingPulley": "pulley"}


def register():
    for name, kind in COMMANDS.items():
        Gui.addCommand(name, CreateCommand(kind))
    Gui.addCommand("SketchedGears_LengthConstraint", LengthCommand())
    Gui.addCommand("SketchedGears_Edit", EditCommand())
