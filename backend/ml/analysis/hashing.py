"""Perceptual (average) hash used by the leakage audit and the leakage-free
split tooling. Shared in one place so both consumers always compute
bit-identical hashes.

Hand-rolled aHash, not the `imagehash` library: grayscale -> resize to an
8x8 block (LANCZOS) -> threshold each pixel against that block's own mean ->
flatten to a 64-bit boolean vector.
"""

import numpy as np
from PIL import Image


def perceptual_hash(image: Image.Image, hash_size: int = 8) -> np.ndarray:
    small = image.convert("L").resize((hash_size, hash_size), Image.LANCZOS)
    arr = np.asarray(small, dtype=np.float64)
    return (arr > arr.mean()).flatten()


def hamming_distance(a: np.ndarray, b: np.ndarray) -> int:
    return int((a != b).sum())


def hash_to_hex(bits: np.ndarray) -> str:
    bitstring = "".join("1" if b else "0" for b in bits)
    return f"{int(bitstring, 2):016x}"
