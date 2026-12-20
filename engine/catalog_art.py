"""Serve the bundled WebP catalogue without extracting anything to the user's disk."""
from functools import lru_cache
from pathlib import Path
import re
from zipfile import BadZipFile, ZipFile, ZIP_STORED

_NAME = re.compile(r"art/((?:vehicles|weapons|plates|standouts)/[a-zA-Z0-9_.-]+\.webp)")

@lru_cache(maxsize=2)
def _archive(path):
    return ZipFile(path, 'r')

def picture(ui, relative):
    match = _NAME.fullmatch(relative)
    if not match:
        return None
    try:
        archive = _archive(Path(ui) / 'art' / 'catalog.zip')
        entry = archive.getinfo(match[1])
        if entry.compress_type != ZIP_STORED or not 12 <= entry.file_size <= 1024 * 1024:
            return None
        data = archive.read(entry)
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return data
    except (OSError, KeyError, BadZipFile, RuntimeError, EOFError):
        pass
    return None
