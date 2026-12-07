"""Read registered manual images or reproduce their verified original-PDF pixels."""
from html.parser import HTMLParser
import hashlib
import io
import json
import math
import re
import struct
import tempfile
from pathlib import Path

from .core import RetrievalError

FIGURE_NAME = r'page-(\d{4})-(?:region-\d+|original)\.png'
POLICY = 'manual-image-policy.json'
RECIPES = 'manual-image-reproduction.json'


class _ImageLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []

    def handle_starttag(self, tag, attrs):
        if tag != 'img':
            return
        src = dict(attrs).get('src') or ''
        figure = re.fullmatch(rf'images/({FIGURE_NAME})', src)
        if figure:
            self.targets.append(figure.groups())


def page_links(body, directory, page):
    """Expose figure filenames without changing the verified Markdown body."""
    markdown_links = re.findall(rf'\[[^\]]*\]\(images/({FIGURE_NAME})\)', body)
    html_links = _ImageLinks()
    html_links.feed(body)
    names = dict.fromkeys(name for name, physical_page in [*markdown_links, *html_links.targets]
                          if int(physical_page) == page)
    return [{'figure': name, 'markdown_path': f'images/{name}',
             'local_png': (directory / 'images' / name).is_file()} for name in names]


def _json_object(data):
    value = json.loads(data)
    if not isinstance(value, dict):
        raise ValueError('expected a JSON object')
    return value


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def png_size(data):
    if len(data) < 24 or data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR':
        raise RetrievalError('invalid_source', 'registered figure is not a valid PNG')
    size = struct.unpack('>II', data[16:24])
    if not all(size):
        raise RetrievalError('invalid_source', 'registered figure has empty dimensions')
    return size


def pillow_image():
    try:
        from PIL import Image
    except ImportError as exc:
        raise RetrievalError('figure_dependency_missing', 'Pillow is required to restore or tile this manual figure. '
                             'See retrieval/README.md for offline image dependencies.') from exc
    return Image


def encode_png(image):
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return stream.getvalue()


def _recipe(root, source, pdf_path):
    try:
        policy = _json_object((root / 'manifests' / POLICY).read_bytes())
    except FileNotFoundError as exc:
        raise RetrievalError('figure_unavailable', 'Registered figure file is missing. '
                             'Check the installation or open the original PDF physical page.') from exc
    except (OSError, ValueError) as exc:
        raise RetrievalError('invalid_source', 'manual image storage policy is unreadable') from exc
    try:
        raw = (root / 'manifests' / RECIPES).read_bytes()
        if (type(policy.get('schema_version')) is not int or policy['schema_version'] != 1
                or policy.get('mode') != 'render-from-pdf'
                or _sha(raw) != policy.get('reproduction_sha256')):
            raise ValueError('manual image recipe identity does not match package policy')
        recipes = _json_object(raw)
        renderer = recipes['renderer']
        if (type(recipes.get('schema_version')) is not int or recipes['schema_version'] != 1
                or not isinstance(renderer, dict)):
            raise ValueError('unsupported manual image recipe version')
        matches = [asset for doc in recipes['documents'] if doc['pdf_path'] == pdf_path
                   and doc['pdf_sha256'] == source['original_pdf_sha256'] for asset in doc['assets']
                   if asset['path'] == source['path']]
        if len(matches) != 1:
            raise ValueError('expected one reproduction recipe for missing figure')
        asset = matches[0]
        if (type(asset['page']) is not int or asset['page'] != source['physical_page']
                or asset['png_sha256'] != source['sha256']
                or not re.fullmatch(r'[a-f0-9]{64}', asset['pixel_sha256'])
                or any(type(asset[key]) is not int or asset[key] <= 0 for key in ('width', 'height'))):
            raise ValueError('figure reproduction recipe does not match registered source')
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise RetrievalError('invalid_source', f'invalid manual image reproduction data: {exc}') from exc
    return asset, renderer


def _pdfium_pixels(pdf, asset):
    try:
        import pypdfium2 as pdfium
    except (ImportError, OSError) as exc:
        raise RetrievalError('figure_dependency_missing', 'pypdfium2 is required to restore this manual figure. '
                             'See retrieval/README.md for offline image dependencies.') from exc
    try:
        left, top, right, bottom = asset['bbox']
        scale = asset['scale']
        if (not 0 <= left < right <= 1 or not 0 <= top < bottom <= 1
                or type(scale) not in (int, float) or not math.isfinite(scale) or scale <= 0):
            raise ValueError('invalid figure crop or scale')
        with pdfium.PdfDocument(pdf.read_bytes()) as document:
            page = document[asset['page'] - 1]
            try:
                width, height = page.get_size()
                crop = (left * width, (1 - bottom) * height, (1 - right) * width, top * height)
                bitmap = page.render(scale=scale, crop=crop)
                try:
                    return bitmap.to_pil().convert('RGB')
                finally:
                    bitmap.close()
            finally:
                page.close()
    except (ValueError, TypeError, KeyError, RuntimeError, OSError) as exc:
        raise RetrievalError('render_failed', f'original PDF figure render failed: {exc}') from exc


def _check_pixels(image, asset, renderer, pdf_path):
    if image.size == (asset['width'], asset['height']) and _sha(image.tobytes()) == asset['pixel_sha256']:
        return
    if asset.get('backend') == 'pdftoppm':
        audited = 'Poppler pdftoppm at the recorded resolution'
    else:
        audited = f"pypdfium2 {renderer.get('pypdfium2')} / PDFium {renderer.get('pdfium')}"
    raise RetrievalError('source_changed', 'Figure pixels differ from the verified source. '
                         f'The audited renderer was {audited}. '
                         f"Open physical page {asset['page']} of {pdf_path} to read the original.")


def _check_png(data, asset, renderer, pdf_path):
    Image = pillow_image()
    try:
        with Image.open(io.BytesIO(data)) as png, png.convert('RGB') as image:
            _check_pixels(image, asset, renderer, pdf_path)
    except OSError as exc:
        raise RetrievalError('invalid_source', 'cannot decode figure PNG') from exc


def _restore(pdf, pdf_path, asset, renderer, run_poppler):
    backend = asset.get('backend', 'pypdfium2')
    if backend == 'pdftoppm':
        if type(asset.get('dpi')) is not int or asset['dpi'] <= 0:
            raise RetrievalError('invalid_source', 'invalid figure recipe resolution')
        with tempfile.TemporaryDirectory(prefix='orbbec_pdf_figure_') as directory:
            output = Path(directory) / 'figure'
            page = str(asset['page'])
            run_poppler(['pdftoppm', '-f', page, '-l', page, '-r', str(asset['dpi']),
                         '-png', '-singlefile', str(pdf), str(output)])
            try:
                data = output.with_suffix('.png').read_bytes()
            except OSError as exc:
                raise RetrievalError('render_failed', 'cannot read rendered figure image') from exc
            _check_png(data, asset, renderer, pdf_path)
    elif backend in ('pypdfium2', 'pdfium'):
        pillow_image()
        with _pdfium_pixels(pdf, asset) as image:
            _check_pixels(image, asset, renderer, pdf_path)
            data = encode_png(image)
    else:
        raise RetrievalError('invalid_source', 'unsupported manual image reproduction backend')
    return data


def read_figure(root, item, pdf, page, name, run_poppler):
    match = re.fullmatch(FIGURE_NAME, name) if isinstance(name, str) else None
    if not match or int(match[1]) != page:
        raise RetrievalError('invalid_argument', 'figure must be a registered PNG filename for this physical page')
    relative = (Path(item['pdf_path']).parent / 'images' / name).as_posix()
    path = (root / relative).resolve()
    if not path.is_relative_to(pdf.parent):
        raise RetrievalError('invalid_source', 'figure is outside its manual directory')
    try:
        registry = _json_object((root / 'manifests' / 'sources.json').read_bytes())
        matches = [row for row in registry['sources'] if row.get('path') == relative]
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise RetrievalError('invalid_source', 'manual image source registry is unreadable') from exc
    if not matches:
        raise RetrievalError('figure_unavailable', 'figure filename is not registered for this manual')
    source = matches[0]
    if (len(matches) != 1 or source.get('manual_id') != item['id']
            or type(source.get('physical_page')) is not int or source['physical_page'] != page
            or source.get('original_pdf_sha256') != item['sha256']
            or not isinstance(source.get('sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', source['sha256'])):
        raise RetrievalError('invalid_source', 'figure registry identity disagrees with the original PDF page')
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        asset, renderer = _recipe(root, source, item['pdf_path'])
        data = _restore(pdf, item['pdf_path'], asset, renderer, run_poppler)
        storage = 'rendered_from_pdf'
    except OSError as exc:
        raise RetrievalError('invalid_source', 'registered figure is unreadable') from exc
    else:
        storage = 'local_png'
        if _sha(data) != source['sha256']:
            if not (root / 'manifests' / POLICY).is_file():
                raise RetrievalError('source_changed', 'registered figure file hash mismatch')
            asset, renderer = _recipe(root, source, item['pdf_path'])
            _check_png(data, asset, renderer, item['pdf_path'])
            storage = 'restored_local_png'
    return data, {'figure': name, 'figure_storage': storage, 'figure_path': relative,
                  'original_pdf_path': item['pdf_path'], 'original_pdf_sha256': item['sha256'],
                  'original_png_sha256': source['sha256'], 'recovered_png_sha256': _sha(data)}
