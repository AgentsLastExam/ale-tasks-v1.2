"""Focused checks with FreeCAD's Part module; no project proxies or postprocessor required."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as Record
import unittest
from unittest.mock import Mock

import FreeCAD
import Part

sys.path.insert(0, str(Path(__file__).resolve().parent / "cam"))
from native_pipeline import CuttingParameters, _exported_rows
from native_project import InvalidDelivery, bind_operations, check_controller, check_setup
from native_safety import SafetyReplay


PARAMETERS = {"Diameter": "2 mm", "ShankDiameter": "2 mm", "Length": "6 mm", "Flutes": 1}
ENTRY = {"id": "original", "number": 1, "parameters": PARAMETERS, "original_overhang_mm": 6}


def controller(name="first", overhang=6, shank=True):
    def component(radius, height, start):
        return Record(Shape=Part.makeCylinder(radius, height, FreeCAD.Vector(0, 0, start)), Document=1)

    assembly = Record(OriginalToolId="original", Mount=Record(Overhang=Record(Value=overhang)),
                      Cutter=component(1, 5, 0), Shank=component(1, 20, 5) if shank else None,
                      Holder=component(3, 10, overhang))
    tool = Record(ToolBitID="original", Flutes=1, Diameter=Record(Value=2), Length=Record(Value=6),
                  ShankDiameter=Record(Value=2), SpindleDirection="Forward")
    return Record(Name=name, ToolNumber=1, Document=1, OriginalToolId="original", Tool=tool,
                  SpindleSpeed=1000, OriginalParameters=json.dumps(PARAMETERS), SourceSHA256="test",
                  OriginalAssembly=assembly, OriginalCutter=assembly.Cutter, OriginalShank=assembly.Shank,
                  OriginalHolder=assembly.Holder, Proxy=Record(execute=Mock()))


def setup(stock):
    source = Record(Name="Model", Document=1, Shape=Part.makePlane(3, 4))
    clone = Record(Objects=[source], Shape=source.Shape.copy())
    return Record(Document=1, Placement=FreeCAD.Placement(), Model=Record(Group=[clone]),
                  Stock=Record(Shape=stock))


class NativeChecks(unittest.TestCase):
    def test_operation_grouping(self):
        originals = {1: controller()}
        shared = controller()
        commands = ["G1 X1", "G1 X2"]

        def bind(groups):
            operations = [Record(State=[], Name=name, Path=Record(Commands=path))
                          for name, path in groups]
            return bind_operations(operations, lambda op: shared, {"original": ENTRY}, originals)

        with tempfile.TemporaryDirectory() as folder:
            program = Path(folder) / "test.ngc"
            program.write_text("\n".join(commands))
            digest = hashlib.sha256(program.read_bytes()).hexdigest()
            for groups in [[("Custom", commands)], [("Rough", commands[:1]), ("Finish", commands[1:])]]:
                rows, numbers = bind(groups)
                self.assertEqual(numbers, [1])
                self.assertEqual(sum(row["commands"] for row in rows), len(commands))
                report = {"nc_sha256": digest, "operations": rows}
                self.assertEqual(_exported_rows(report, program, originals), {1: 6})
        with self.assertRaisesRegex(InvalidDelivery, "no valid toolpath"):
            bind([("Rough", commands), ("Finish", [])])

    def test_setup(self):
        original = setup(Part.makeBox(3, 4, 5))
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "simple.FCStd")
            document = FreeCAD.newDocument()
            document.addObject("Part::Feature", "Stock").Shape = original.Stock.Shape
            document.recompute()
            document.saveAs(path)
            FreeCAD.closeDocument(document.Name)
            document = FreeCAD.openDocument(path)
            restored = setup(document.Stock.Shape.copy())
            FreeCAD.closeDocument(document.Name)
        check_setup(restored, original)
        restored.Stock.Shape.translate(FreeCAD.Vector(0, 0, 0.01))
        with self.assertRaisesRegex(InvalidDelivery, "stock"):
            check_setup(restored, original)
        restored = setup(original.Stock.Shape)
        restored.Model.Group[0].Objects[0].Shape = Part.makePlane(4, 3)
        with self.assertRaisesRegex(InvalidDelivery, "face"):
            check_setup(restored, original)
        restored.Model.Group[0].Objects = []
        with self.assertRaisesRegex(InvalidDelivery, "source"):
            check_setup(restored, original)

    def test_controllers(self):
        def bind(first, second):
            operations = [Record(State=[], Name=str(index), Path=Record(Commands=[1]), controller=item)
                          for index, item in enumerate((first, second))]
            return bind_operations(operations, lambda op: op.controller, {"original": ENTRY}, {1: controller()})

        first, second = controller(overhang=14), controller("second", 14)
        second.HorizFeed = 2
        single = bind(first, first)
        first.Proxy.execute.assert_called_once()
        self.assertEqual(single, bind(first, second))
        self.assertEqual(first.Proxy.execute.call_count, 2)
        second.Proxy.execute.assert_called_once()
        with self.assertRaisesRegex(InvalidDelivery, "inconsistent mounting"):
            bind(first, controller("second", 13))
        second.Tool.Diameter.Value = 1
        second.OriginalParameters = json.dumps(dict(PARAMETERS, Diameter="1 mm"))
        with self.assertRaisesRegex(InvalidDelivery, "Diameter"):
            bind(first, second)
        with self.assertRaisesRegex(InvalidDelivery, "reach"):
            check_controller(controller(overhang=14, shank=False), ENTRY, controller(shank=False))
        with self.assertRaisesRegex(InvalidDelivery, "reach"):
            check_controller(controller(overhang=26), ENTRY, controller())

    def sweep(self, stock, *, retract=None, **changes):
        tools = {1: controller(shank=False)}
        cutting = CuttingParameters(tools)
        start, end = (-4, 0, 0), (4, 0, 0) if retract is None else (0, 0, 0)
        motion = dict(tool=1, rapid=False, start_mm=start, end_mm=end, gauge_start_mm=start,
                      gauge_end_mm=end, tool_gauge_offset_mm=(0, 0, 0), spindle_rpm=1000,
                      spindle_direction=1, feed_mm_min=400, feed_mm_rev=None)
        motion.update(changes)
        with tempfile.TemporaryDirectory() as folder:
            replay = SafetyReplay(Part.makePlane(1, 1, FreeCAD.Vector(0, 0, -10)), stock, tools,
                                  work_dir=folder, initial_machine_mm=start, initial_tool=1,
                                  tool_gauge_offsets_mm={1: (0, 0, 0)}, linear_tolerance_mm=0.001,
                                  time_limit_s=30, check_feed=cutting.check)

            def stream():
                yield motion
                if retract is not None:
                    yield dict(motion, rapid=retract, start_mm=end, gauge_start_mm=end,
                               end_mm=(0, 0, 2), gauge_end_mm=(0, 0, 2), spindle_direction=0)
                replay.on_event({"ordinal": 1, "name": "PROGRAM_END"})

            result = replay.consume(stream())
            return result, cutting.report

    def test_parameters(self):
        stock = Part.makeBox(1, 1, 1, FreeCAD.Vector(-0.5, -0.5, 0))
        air = Part.makeBox(1, 1, 1, FreeCAD.Vector(-0.5, -0.5, -1.02))
        self.assertEqual(self.sweep(stock)[0]["status"], "clear")
        for changes, reason in [({"spindle_rpm": 0}, "stopped"), ({"spindle_direction": 0}, "stopped"),
                                ({"spindle_direction": -1}, "direction"), ({"feed_mm_rev": 0.401}, "exceeds"),
                                ({"feed_mm_min": 48000, "spindle_rpm": 15000}, "3.2 mm/tooth")]:
            with self.subTest(changes=changes):
                safety, report = self.sweep(air, **changes)
                self.assertEqual(safety["status"], "clear")
                self.assertEqual(report["clear_exemptions"], 1)
                safety, report = self.sweep(stock, **changes)
                self.assertIn(reason, report["violation"])
                self.assertEqual(safety["feed_count"], 0)
        self.assertEqual(self.sweep(stock, rapid=True)[0]["status"], "collision")
        for rapid in (False, True):
            safety, report = self.sweep(stock, retract=rapid)
            self.assertEqual(safety["status"], "clear")
            self.assertEqual(safety["retract_column_proofs"], 1)
            self.assertEqual(report["clear_exemptions"], int(not rapid))

    def test_obstruction_in_original_gap(self):
        stock = Part.makeBox(1, 1, 0.5, FreeCAD.Vector(-0.5, -0.5, 5.25))
        safety, _ = self.sweep(stock)
        self.assertEqual(safety["status"], "collision")
        self.assertEqual(safety["first_issues"][0]["component"], "ShankEnvelope")


if __name__ == "__main__":
    unittest.main()
