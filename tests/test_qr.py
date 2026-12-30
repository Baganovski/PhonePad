import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import qr

ALIGNMENT = [
    [1, 1, 1, 1, 1],
    [1, 0, 0, 0, 1],
    [1, 0, 1, 0, 1],
    [1, 0, 0, 0, 1],
    [1, 1, 1, 1, 1],
]
FINDER = [
    [1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 1, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1],
]


def _block(matrix: list[list[int]], row: int, col: int, radius: int) -> list[list[int]]:
    return [
        matrix[r][col - radius : col + radius + 1]
        for r in range(row - radius, row + radius + 1)
    ]


class QrAlignmentTests(unittest.TestCase):
    def test_typical_phone_url_is_version_2(self) -> None:
        url = "http://192.168.4.78:8780/"
        self.assertEqual(qr._choose_version(len(url.encode("utf-8"))), 2)
        self.assertEqual(len(qr.make_matrix(url)), 25)

    def test_version_2_places_the_iso_alignment_mark(self) -> None:
        matrix = qr.make_matrix("http://192.168.4.78:8780/")
        size = len(matrix)
        self.assertEqual(_block(matrix, 18, 18, 2), ALIGNMENT)
        self.assertEqual(_block(matrix, 3, 3, 3), FINDER)
        self.assertEqual(_block(matrix, 3, size - 4, 3), FINDER)
        self.assertEqual(_block(matrix, size - 4, 3, 3), FINDER)
        self.assertTrue(qr._overlaps_finder(size, 6, 6))
        self.assertTrue(qr._overlaps_finder(size, 6, 18))
        self.assertTrue(qr._overlaps_finder(size, 18, 6))
        self.assertFalse(qr._overlaps_finder(size, 18, 18))

    def test_alignment_overwrites_reserved_timing_modules(self) -> None:
        size = 25
        modules, reserved = qr._blank(size)
        qr._set(modules, reserved, 6, 12, True)
        qr._set(modules, reserved, 12, 6, True)
        qr._alignment(modules, reserved, 12, 12)
        self.assertEqual(
            [modules[r][10:15] for r in range(10, 15)],
            ALIGNMENT,
        )

        modules, reserved = qr._blank(size)
        for i in range(size):
            qr._set(modules, reserved, 6, i, i % 2 == 0)
            qr._set(modules, reserved, i, 6, i % 2 == 0)
        qr._alignment(modules, reserved, 6, 18)
        self.assertIsNone(modules[4][16])
        self.assertEqual(modules[6][18], 1)
        qr._alignment(modules, reserved, 18, 18)
        self.assertEqual(
            [modules[r][16:21] for r in range(16, 21)],
            ALIGNMENT,
        )


if __name__ == "__main__":
    unittest.main()
