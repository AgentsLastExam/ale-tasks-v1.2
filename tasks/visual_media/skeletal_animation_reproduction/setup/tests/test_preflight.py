"""Static setup checks; optional V11_WINDOWS_INVENTORY compares a recorded guest listing.

These tests do not execute PowerShell or prove a final image contains the files.
"""
import json
import os
from pathlib import Path
import re
import unittest

SETUP = Path(__file__).resolve().parents[1] / 'run.ps1'
EXPECTED = {
    r'input\Singing.obj', r'input\Singing.mtl', r'input\Singing.fbm\s.png',
    r'input\Singing.fbm\s-n.png', r'input\reference.mp4', r'input\task_brief.md',
    r'software\launch_blender.bat',
}


class Preflight(unittest.TestCase):
    def setUp(self):
        self.script = SETUP.read_text(encoding='utf-8')
        declaration = re.search(r'foreach \(\$path in @\((.*?)\)\)', self.script, re.DOTALL)
        self.assertIsNotNone(declaration)
        self.paths = set(re.findall(r"'([^']+)'", declaration.group(1)))

    def test_required_paths_and_leaf_checks(self):
        self.assertEqual(self.paths, EXPECTED)
        self.assertRegex(self.script, r'Test-Path -LiteralPath "\$source\\\$path" -PathType Leaf')
        self.assertRegex(self.script, r"Test-Path -LiteralPath 'C:\\Program Files\\Blender Foundation\\Blender 5\.0\\blender\.exe' -PathType Leaf")

    def test_against_recorded_guest_inventory(self):
        inventory_path = os.environ.get('V11_WINDOWS_INVENTORY')
        if not inventory_path:
            self.skipTest('set V11_WINDOWS_INVENTORY to the historical JSON guest listing')
        data = json.loads(Path(inventory_path).read_text(encoding='utf-8'))
        prefix = 'E:\\agenthle\\visual_media\\skeletal_animation_reproduction\\skeletal_animation_reproduction_singing_anime_character\\'
        recorded = {entry['path'][len(prefix):]: entry['Length']
                    for entry in data['skeletal_animation_reproduction']
                    if entry['path'].lower().startswith(prefix.lower())}
        self.assertEqual(set(recorded), self.paths)
        self.assertTrue(all(recorded[path] > 0 for path in self.paths))


if __name__ == '__main__':
    unittest.main()
