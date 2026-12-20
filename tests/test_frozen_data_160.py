"""1.60.0 (Discord, 1.59.5 Linux): the Linux build left out engine/bodysliders.json, so the Body sliders card never
showed. Every data file the engine reads next to its own modules must be bundled by the PyInstaller builds."""
import os
import unittest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SKIP = {'__pycache__', 'workers', 'xbox_cloud'}      # workers: bundled as a folder; xbox_cloud: Windows-only package


class FrozenData(unittest.TestCase):
    def test_every_engine_data_file_is_bundled(self):
        data = [n for n in os.listdir(os.path.join(ROOT, 'engine'))
                if not n.endswith('.py') and n not in SKIP and not n.startswith('.')]
        self.assertIn('bodysliders.json', data)
        for script in ('build_linux.sh', 'build_macos.sh'):
            with open(os.path.join(ROOT, 'scripts', script), encoding='utf-8') as f:
                src = f.read()
            for name in data:
                self.assertIn('engine/%s:.' % name, src, '%s does not bundle engine/%s' % (script, name))


if __name__ == '__main__':
    unittest.main()
