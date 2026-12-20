"""Outfit previews: local user-supplied outfit screenshots (/api/outfit-art) and UI preview wiring."""
import email.message
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import synth  # noqa: F401  (puts engine/ on the path)
import app

ROOT = Path(__file__).resolve().parents[1]


def get_raw(path):
    """Issue a local GET against app.H without starting a socket."""
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = ('127.0.0.1', 50000), path, 'GET', 'HTTP/1.1'
    h.requestline = f'GET {path} HTTP/1.1'
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.rfile, h.wfile = io.BytesIO(b''), io.BytesIO()
    h.do_GET()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    status = int(head.split()[1])
    get_raw.head = head.decode('latin-1')
    ctype = ''
    for line in head.decode('latin-1').splitlines()[1:]:
        if line.lower().startswith('content-type:'):
            ctype = line.split(':', 1)[1].strip()
    return status, ctype, body


def post_raw(path, data, ctype='application/octet-stream', client='127.0.0.1'):
    h = app.H.__new__(app.H)
    h.client_address, h.path, h.command, h.request_version = (client, 50000), path, 'POST', 'HTTP/1.1'
    h.requestline = f'POST {path} HTTP/1.1'
    h.headers = email.message.Message()
    h.headers['Host'] = 'localhost'
    h.headers['Content-Type'] = ctype
    h.headers['Content-Length'] = str(len(data))
    h.rfile, h.wfile = io.BytesIO(data), io.BytesIO()
    h.do_POST()
    head, _, body = h.wfile.getvalue().partition(b'\r\n\r\n')
    return int(head.split()[1]), json.loads(body)


class OutfitArtEndpoint(unittest.TestCase):
    def test_empty_when_folders_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp) / 'ui'
            data_dir = Path(tmp) / 'data'
            with patch.object(app, 'UI', ui_dir), patch.object(app, 'DATA', data_dir):
                status, _, body = get_raw('/api/outfit-art')
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(body), {'items': {}})

    def test_scans_ui_and_data_with_priority_and_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp) / 'ui'
            data_dir = Path(tmp) / 'data'
            ui_out = ui_dir / 'art' / 'outfits'
            user_out = data_dir / 'outfit-art'
            ui_out.mkdir(parents=True)
            user_out.mkdir(parents=True)

            # ui/art/outfits: .webp beats .png for same stem; non-images and empty files ignored
            (ui_out / 'l-9c0b9d3b.png').write_bytes(b'\x89PNG\r\n\x1a\n123')
            (ui_out / 'l-9c0b9d3b.webp').write_bytes(b'RIFF\x00\x00\x00\x00WEBP')
            (ui_out / 'jason-police.jpg').write_bytes(b'\xff\xd8\xff\xe0jpg')
            (ui_out / 'empty.png').write_bytes(b'')
            (ui_out / 'readme.txt').write_text('ignore me', encoding='utf-8')
            (ui_out / 'vector.svg').write_text('<svg/>', encoding='utf-8')

            # <DATA>/outfit-art overrides ui/art/outfits for same stem and adds custom slot art
            (user_out / 'jason-police.png').write_bytes(b'\x89PNG\r\n\x1a\nuser')
            (user_out / 'lucia-slot-1.webp').write_bytes(b'RIFF\x00\x00\x00\x00WEBPuser')

            with patch.object(app, 'UI', ui_dir), patch.object(app, 'DATA', data_dir):
                status, _, body = get_raw('/api/outfit-art')
                self.assertEqual(status, 200)
                items = json.loads(body)['items']
                self.assertEqual(set(items), {'l-9c0b9d3b', 'jason-police', 'lucia-slot-1'})
                self.assertTrue(items['l-9c0b9d3b'].startswith('art/outfits/l-9c0b9d3b.webp?m='))
                self.assertTrue(items['jason-police'].startswith('/api/outfit-art/jason-police.png?m='))
                self.assertTrue(items['lucia-slot-1'].startswith('/api/outfit-art/lucia-slot-1.webp?m='))

                # Serve valid user image with correct MIME type
                st2, ct2, raw2 = get_raw('/api/outfit-art/lucia-slot-1.webp')
                self.assertEqual(st2, 200)
                self.assertEqual(ct2, 'image/webp')
                self.assertEqual(raw2, b'RIFF\x00\x00\x00\x00WEBPuser')

                st3, ct3, raw3 = get_raw('/api/outfit-art/jason-police.png')
                self.assertEqual(st3, 200)
                self.assertEqual(ct3, 'image/png')
                self.assertEqual(raw3, b'\x89PNG\r\n\x1a\nuser')

    def test_traversal_and_invalid_names_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / 'data'
            user_out = data_dir / 'outfit-art'
            user_out.mkdir(parents=True)
            (data_dir / 'secret.png').write_bytes(b'\x89PNG\r\n\x1a\nsecret')
            (user_out / 'notes.txt').write_text('no', encoding='utf-8')
            with patch.object(app, 'DATA', data_dir):
                for bad in ('../secret.png', '..%2Fsecret.png', 'notes.txt', '.hidden.png', 'missing.webp'):
                    status, _, _ = get_raw('/api/outfit-art/' + bad)
                    self.assertEqual(status, 404, bad)

    def test_upload_replace_and_remove_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp) / 'ui'
            data_dir = Path(tmp) / 'data'
            png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
            webp = b'RIFF\x20\x00\x00\x00WEBP' + b'\x00' * 24
            with patch.object(app, 'UI', ui_dir), patch.object(app, 'DATA', data_dir):
                st, out = post_raw('/api/outfit-art?key=l-9c0b9d3b', png)
                self.assertEqual(st, 200)
                self.assertTrue(out['items']['l-9c0b9d3b'].startswith('/api/outfit-art/l-9c0b9d3b.png?m='))
                # Replace with WebP: old .png is removed
                st2, out2 = post_raw('/api/outfit-art?key=l-9c0b9d3b', webp)
                self.assertEqual(st2, 200)
                self.assertTrue(out2['items']['l-9c0b9d3b'].startswith('/api/outfit-art/l-9c0b9d3b.webp?m='))
                self.assertFalse((data_dir / 'outfit-art' / 'l-9c0b9d3b.png').exists())
                # Non-image payload and bad key refused
                st_bad, err_bad = post_raw('/api/outfit-art?key=l-9c0b9d3b', b'<html>not an image</html>')
                self.assertEqual((st_bad, err_bad['error']), (409, 'bad_image'))
                st_key, err_key = post_raw('/api/outfit-art?key=../evil', png)
                self.assertEqual((st_key, err_key['error']), (409, 'bad_request'))
                # Remove user photo cleanly
                st_rm, out_rm = post_raw('/api/outfit-art/remove', json.dumps({'key': 'l-9c0b9d3b'}).encode(), 'application/json')
                self.assertEqual(st_rm, 200)
                self.assertEqual(out_rm['items'], {})


    def test_upload_only_from_this_computer_and_as_octets(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / 'data'
            png = b'\x89PNG\r\n\x1a\n' + b'\x00' * 32
            nets = [app.ipaddress.ip_network('127.0.0.0/8'), app.ipaddress.ip_network('192.168.1.0/24')]
            with patch.object(app, 'DATA', data_dir), patch.object(app, 'ALLOW_NETS', nets):
                # another computer SAVEGARAGE_ALLOW lets use the page still can't write to this computer's data folder
                st, out = post_raw('/api/outfit-art?key=l-9c0b9d3b', png, client='192.168.1.20')
                self.assertEqual((st, out['error']), (403, 'forbidden'))
                st, out = post_raw('/api/outfit-art/remove', b'{"key": "l-9c0b9d3b"}', 'application/json', client='192.168.1.20')
                self.assertEqual((st, out['error']), (403, 'forbidden'))
                self.assertFalse((data_dir / 'outfit-art').exists())
                # a form post (not application/octet-stream) and a body that isn't an object are refused
                st, out = post_raw('/api/outfit-art?key=l-9c0b9d3b', png, ctype='multipart/form-data; boundary=x')
                self.assertEqual((st, out['error']), (409, 'bad_request'))
                st, out = post_raw('/api/outfit-art/remove', b'["l-9c0b9d3b"]', 'application/json')
                self.assertEqual((st, out['error']), (409, 'bad_request'))

    def test_served_only_when_the_bytes_match_and_never_sniffed(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / 'data'
            user_out = data_dir / 'outfit-art'
            user_out.mkdir(parents=True)
            (user_out / 'lucia-diver.png').write_bytes(b'<html><script>alert(1)</script></html>')
            (user_out / 'lucia-police.jpg').write_bytes(b'\x89PNG\r\n\x1a\n' + b'\x00' * 8)
            (user_out / 'lucia-slot-2.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'\x00' * 8)
            with patch.object(app, 'DATA', data_dir):
                self.assertEqual(get_raw('/api/outfit-art/lucia-diver.png')[0], 404)
                self.assertEqual(get_raw('/api/outfit-art/lucia-police.jpg')[0], 404)
                st, ct, _ = get_raw('/api/outfit-art/lucia-slot-2.png')
                self.assertEqual((st, ct), (200, 'image/png'))
                self.assertIn('X-Content-Type-Options: nosniff', get_raw.head)


class PreviewUiHooks(unittest.TestCase):
    def test_ui_symbols_and_wiring(self):
        html = (ROOT / 'ui' / 'index.html').read_text('utf-8')
        js = (ROOT / 'ui' / 'app.js').read_text('utf-8')
        css = (ROOT / 'ui' / 'styles.css').read_text('utf-8')
        self.assertIn('id="i-eye"', html)
        self.assertIn('id="i-image"', html)
        for token in ('/api/garments', '/api/outfit-art', 'outfitPreviewHtml', 'wdDollSvg', 'data-act="of-preview"', 'data-act="of-art-refresh"', 'data-of-photo=', 'data-act="of-art-remove"'):
            self.assertIn(token, js)
        for cls in ('.opv-studio', '.wd-3d-link', '.of-art-tip', '.lightbox--outfit', '.of-card-stage', '.of-photo-pick'):
            self.assertIn(cls, css)

    def test_all_weapon_pictures_exist_on_disk(self):
        pics_line = [l for l in (ROOT / 'ui' / 'art' / 'pictures.js').read_text('utf-8').splitlines() if l.startswith('window.SG_ART')][0]
        art = json.loads(pics_line.split('=', 1)[1].strip().rstrip(';'))
        self.assertGreaterEqual(len(art['weapons']), 82)
        for spec, entry in art['weapons'].items():
            f = ROOT / 'ui' / 'art' / 'weapons' / entry[1]
            self.assertTrue(f.is_file(), f'Missing weapon image for {spec}: {entry[1]}')


if __name__ == '__main__':
    unittest.main()
