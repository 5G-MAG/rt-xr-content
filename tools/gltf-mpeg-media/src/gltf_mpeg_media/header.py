"""Timed accessor information header (ISO/IEC 23090-14, 5.2.2, Table 8)."""

BYTE = 5120
UNSIGNED_BYTE = 5121
SHORT = 5122
UNSIGNED_SHORT = 5123
UNSIGNED_INT = 5125
FLOAT = 5126

COMPONENT_SIZE = {
    BYTE: 1,
    UNSIGNED_BYTE: 1,
    SHORT: 2,
    UNSIGNED_SHORT: 2,
    UNSIGNED_INT: 4,
    FLOAT: 4,
}

TYPE_COMPONENTS = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def element_size(component_type, accessor_type):
    return COMPONENT_SIZE[component_type] * TYPE_COMPONENTS[accessor_type]


def header_size(component_type, accessor_type, immutable=True):
    """Size in bytes of the timed accessor information header.

    timestamp_delta f(32)
    [!immutable: componentType u(32), type u(8), normalized u(1) + reserved u(7)]
    byteOffset u(32), count u(32)
    max, min: size(componentType) * components each
    bufferViewByteOffset u(32), bufferViewByteLength u(32), bufferViewByteStride u(32)
    """
    size = 4
    if not immutable:
        size += 4 + 1 + 1
    size += 4 + 4
    size += 2 * element_size(component_type, accessor_type)
    size += 3 * 4
    return size
