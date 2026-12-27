import os
from pathlib import Path
import tempfile
import unittest

from src.uav_staging import Staging


class StagingTests(unittest.TestCase):
    def test_nested_contexts_preserve_each_other_and_old_data(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            old = root/'artifacts'/f'build-upload-{os.getpid()}'
            old.mkdir(parents=True)
            (old/'keep').write_bytes(b'previous unfinished operation')
            with Staging('build-upload', root) as first:
                (Path(first)/'source').write_bytes(b'outer archive')
                with Staging('build-upload', root) as second:
                    self.assertNotEqual(first, second)
                    (Path(second)/'source').write_bytes(b'inner archive')
                    self.assertEqual((Path(first)/'source').read_bytes(), b'outer archive')
                self.assertFalse(Path(second).exists())
                self.assertEqual((Path(first)/'source').read_bytes(), b'outer archive')
            self.assertFalse(Path(first).exists())
            self.assertEqual((old/'keep').read_bytes(), b'previous unfinished operation')

    def test_exception_cleanup_and_reuse(self):
        with tempfile.TemporaryDirectory() as root:
            context = Staging('deploy', root)
            with self.assertRaisesRegex(ValueError, 'operation failed'):
                with context as first:
                    raise ValueError('operation failed')
            self.assertFalse(Path(first).exists())
            with context as second:
                self.assertNotEqual(first, second)
                with self.assertRaises(RuntimeError):
                    context.__enter__()
                self.assertTrue(Path(second).is_dir())
            self.assertFalse(Path(second).exists())

    def test_invalid_labels_rejected(self):
        for name in ('', '..', '../outside', '/tmp/path', 'a/b', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                Staging(name)


if __name__ == '__main__':
    unittest.main()
