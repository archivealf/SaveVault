"""Check local catalogue lookup, coverage and failure handling."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from zipfile import ZipFile
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'engine'))
from catalog_art import picture

def test_gallery():
    with ZipFile(ROOT/'ui/art/catalog.zip') as z:
        names = z.namelist()
        assert len(names)==len(set(names))==496
        with ThreadPoolExecutor(8) as workers:
            data=list(workers.map(lambda name: picture(ROOT/'ui', 'art/'+name),names))
        assert all(buf and buf==z.read(name) for name,buf in zip(names,data))
        assert len(set(data))==496

def test_missing_and_invalid(tmp_path):
    for name in ['../README.md','art/vehicles/../icon.svg','art/weapons/x.webp','art/vehicles/.env','art/standouts/missing.webp']:
        assert picture(tmp_path,name) is None
    (tmp_path/'art').mkdir()
    (tmp_path/'art/catalog.zip').write_bytes(b'invalid')
    assert picture(tmp_path,'art/plates/example.webp') is None
