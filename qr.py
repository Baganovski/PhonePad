"""Small QR Code encoder for PhonePad URLs.

Byte mode, error correction M, versions 1-6. Enough for a local
http:// address. Standard library only.
"""

from __future__ import annotations

# ECC M: (data codewords, ec codewords per block, block count)
_ECC_M = {
    1: (16, 10, 1),
    2: (28, 16, 1),
    3: (44, 26, 1),
    4: (64, 18, 2),
    5: (86, 24, 2),
    6: (108, 16, 4),
}

_ALIGN = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
}

_REMAINDER = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7}


def _gf_tables() -> tuple[list[int], list[int]]:
    exp = [0] * 512
    log = [0] * 256
    value = 1
    for i in range(255):
        exp[i] = value
        log[value] = i
        value <<= 1
        if value & 0x100:
            value ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    return exp, log


_EXP, _LOG = _gf_tables()


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        next_poly = [0] * (len(poly) + 1)
        for j, coeff in enumerate(poly):
            next_poly[j] ^= coeff
            next_poly[j + 1] ^= _gf_mul(coeff, _EXP[i])
        poly = next_poly
    return poly


def _rs_remainder(data: list[int], degree: int) -> list[int]:
    gen = _rs_generator(degree)
    ecc = [0] * degree
    for byte in data:
        factor = byte ^ ecc[0]
        ecc = ecc[1:] + [0]
        if factor:
            for i in range(degree):
                ecc[i] ^= _gf_mul(gen[i + 1], factor)
    return ecc


def _choose_version(nbytes: int) -> int:
    for version, (data_cw, _ec, _blocks) in _ECC_M.items():
        # Mode (4) + count (8) + data + terminator, rounded up to bytes.
        needed = (4 + 8 + nbytes * 8 + 7) // 8
        if needed <= data_cw:
            return version
    raise ValueError("URL is too long for the PhonePad QR encoder")


def _encode_data(text: str, version: int) -> list[int]:
    payload = text.encode("utf-8")
    data_cw, _ec, _blocks = _ECC_M[version]
    bits: list[int] = []

    def put(value: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((value >> shift) & 1)

    put(0b0100, 4)
    put(len(payload), 8)
    for byte in payload:
        put(byte, 8)

    capacity = data_cw * 8
    put(0, min(4, capacity - len(bits)))
    while len(bits) % 8:
        bits.append(0)

    pad = (0xEC, 0x11)
    pad_index = 0
    codewords = [
        int("".join(str(bit) for bit in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)
    ]
    while len(codewords) < data_cw:
        codewords.append(pad[pad_index % 2])
        pad_index += 1
    return codewords


def _interleave(data: list[int], version: int) -> list[int]:
    data_cw, ec_len, blocks = _ECC_M[version]
    base = data_cw // blocks
    extra = data_cw % blocks
    data_blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    offset = 0
    for index in range(blocks):
        size = base + (1 if index >= blocks - extra else 0)
        block = data[offset : offset + size]
        offset += size
        data_blocks.append(block)
        ec_blocks.append(_rs_remainder(block, ec_len))

    out: list[int] = []
    max_data = max(len(block) for block in data_blocks)
    for i in range(max_data):
        for block in data_blocks:
            if i < len(block):
                out.append(block[i])
    for i in range(ec_len):
        for block in ec_blocks:
            out.append(block[i])
    return out


def _size(version: int) -> int:
    return 21 + 4 * (version - 1)


def _blank(size: int) -> tuple[list[list[int | None]], list[list[bool]]]:
    modules = [[None] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]
    return modules, reserved


def _set(modules, reserved, row: int, col: int, dark: bool, reserve: bool = True) -> None:
    modules[row][col] = 1 if dark else 0
    if reserve:
        reserved[row][col] = True


def _finder(modules, reserved, row: int, col: int) -> None:
    size = len(modules)
    for dy in range(-1, 8):
        for dx in range(-1, 8):
            rr, cc = row + dy, col + dx
            if 0 <= rr < size and 0 <= cc < size:
                dark = 0 <= dx <= 6 and 0 <= dy <= 6 and (
                    dx in {0, 6} or dy in {0, 6} or (2 <= dx <= 4 and 2 <= dy <= 4)
                )
                _set(modules, reserved, rr, cc, dark)


def _overlaps_finder(size: int, row: int, col: int) -> bool:
    top, bottom = row - 2, row + 2
    left, right = col - 2, col + 2
    regions = (
        (0, 7, 0, 7),
        (0, 7, size - 8, size - 1),
        (size - 8, size - 1, 0, 7),
    )
    for r0, r1, c0, c1 in regions:
        if not (bottom < r0 or top > r1 or right < c0 or left > c1):
            return True
    return False


def _alignment(modules, reserved, row: int, col: int) -> None:
    if _overlaps_finder(len(modules), row, col):
        return
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            dark = max(abs(dx), abs(dy)) != 1
            _set(modules, reserved, row + dy, col + dx, dark)


def _place_function_patterns(modules, reserved, version: int) -> None:
    size = len(modules)
    _finder(modules, reserved, 0, 0)
    _finder(modules, reserved, 0, size - 7)
    _finder(modules, reserved, size - 7, 0)

    for i in range(size):
        if not reserved[6][i]:
            _set(modules, reserved, 6, i, i % 2 == 0)
        if not reserved[i][6]:
            _set(modules, reserved, i, 6, i % 2 == 0)

    for row in _ALIGN[version]:
        for col in _ALIGN[version]:
            _alignment(modules, reserved, row, col)

    _set(modules, reserved, size - 8, 8, True)

    for i in range(9):
        reserved[8][i] = True
        reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
        reserved[size - 1 - i][8] = True


def _mask_bit(mask: int, row: int, col: int) -> bool:
    if mask == 0:
        return (row + col) % 2 == 0
    if mask == 1:
        return row % 2 == 0
    if mask == 2:
        return col % 3 == 0
    if mask == 3:
        return (row + col) % 3 == 0
    if mask == 4:
        return (row // 2 + col // 3) % 2 == 0
    if mask == 5:
        return (row * col) % 2 + (row * col) % 3 == 0
    if mask == 6:
        return ((row * col) % 2 + (row * col) % 3) % 2 == 0
    return ((row + col) % 2 + (row * col) % 3) % 2 == 0


def _place_data(modules, reserved, data: list[int], remainder: int) -> None:
    size = len(modules)
    bits: list[int] = []
    for byte in data:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)
    bits.extend([0] * remainder)

    index = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for dx in (0, -1):
                cc = col + dx
                if reserved[row][cc]:
                    continue
                bit = bits[index] if index < len(bits) else 0
                modules[row][cc] = bit
                index += 1
        upward = not upward
        col -= 2


def _format_bits(mask: int) -> int:
    data = (0b00 << 3) | mask  # ECC M
    value = data << 10
    generator = 0b10100110111
    for shift in range(14, 9, -1):
        if (value >> shift) & 1:
            value ^= generator << (shift - 10)
    return ((data << 10) | value) ^ 0b101010000010010


def _place_format(modules, mask: int) -> None:
    size = len(modules)
    bits = _format_bits(mask)
    positions_a = [
        (8, 0),
        (8, 1),
        (8, 2),
        (8, 3),
        (8, 4),
        (8, 5),
        (8, 7),
        (8, 8),
        (7, 8),
        (5, 8),
        (4, 8),
        (3, 8),
        (2, 8),
        (1, 8),
        (0, 8),
    ]
    positions_b = [(size - 1 - i, 8) for i in range(8)] + [
        (8, size - 15 + i) for i in range(8, 15)
    ]
    for i in range(15):
        dark = ((bits >> (14 - i)) & 1) == 1
        r1, c1 = positions_a[i]
        r2, c2 = positions_b[i]
        modules[r1][c1] = 1 if dark else 0
        modules[r2][c2] = 1 if dark else 0


def _penalty(modules) -> int:
    size = len(modules)
    score = 0

    def lines() -> list[list[int]]:
        rows = [list(row) for row in modules]
        cols = [[modules[r][c] for r in range(size)] for c in range(size)]
        return rows + cols

    for line in lines():
        run = 1
        for i in range(1, size):
            if line[i] == line[i - 1]:
                run += 1
            else:
                if run >= 5:
                    score += 3 + (run - 5)
                run = 1
        if run >= 5:
            score += 3 + (run - 5)

        pattern = [1, 0, 1, 1, 1, 0, 1]
        for i in range(size - 6):
            window = line[i : i + 7]
            if window == pattern:
                left = i >= 4 and all(v == 0 for v in line[i - 4 : i])
                right = i + 11 <= size and all(v == 0 for v in line[i + 7 : i + 11])
                if left or right:
                    score += 40

    for row in range(size - 1):
        for col in range(size - 1):
            if (
                modules[row][col]
                == modules[row][col + 1]
                == modules[row + 1][col]
                == modules[row + 1][col + 1]
            ):
                score += 3

    dark = sum(cell for row in modules for cell in row)
    percent = (dark * 100) / (size * size)
    score += int(abs(percent - 50) // 5) * 10
    return score


def make_matrix(text: str) -> list[list[int]]:
    version = _choose_version(len(text.encode("utf-8")))
    data = _interleave(_encode_data(text, version), version)
    size = _size(version)
    best = None
    best_score = None

    for mask in range(8):
        modules, reserved = _blank(size)
        _place_function_patterns(modules, reserved, version)
        _place_data(modules, reserved, data, _REMAINDER[version])
        for row in range(size):
            for col in range(size):
                if not reserved[row][col] and _mask_bit(mask, row, col):
                    modules[row][col] ^= 1
        _place_format(modules, mask)
        grid = [[int(cell or 0) for cell in row] for row in modules]
        score = _penalty(grid)
        if best_score is None or score < best_score:
            best = grid
            best_score = score

    assert best is not None
    return best


def to_svg(text: str, scale: int = 12, border: int = 4) -> str:
    matrix = make_matrix(text)
    size = len(matrix)
    dim = (size + border * 2) * scale
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'shape-rendering="crispEdges">',
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>',
    ]
    for row, values in enumerate(matrix):
        for col, dark in enumerate(values):
            if dark:
                x = (col + border) * scale
                y = (row + border) * scale
                parts.append(
                    f'<rect x="{x}" y="{y}" width="{scale}" height="{scale}" fill="#000000"/>'
                )
    parts.append("</svg>")
    return "".join(parts)
