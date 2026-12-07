"""Read page text and render original PDF pages, never infer printed pagination."""
import hashlib,io,json,math,os,re,struct,subprocess,tempfile,unicodedata
from contextlib import contextmanager
from pathlib import Path
from .core import RetrievalError, ATTRIBUTION_NOTE
from . import manual_figures, packaged_assets

DETAIL_BYTE_BUDGET = 500000   # conservative margin below the observed 512000-byte client budget
TILE_OVERLAP = 64             # pixels shared by split neighbours, so cut labels stay readable
OVERVIEW_MIN_EDGE = 64        # fail explicitly if even this overview exceeds the budget


class ManualEvidenceError(RetrievalError):
    def __init__(self, code, message, details):
        super().__init__(code, message)
        self.details = details

    def __reduce__(self):
        return type(self), (self.code, self.message, self.details)


def _record(root, manual_id, page):
    if type(page) is not int or page<1:raise RetrievalError('invalid_page','physical page must be a positive integer')
    root=Path(root).resolve()
    try:registry=json.loads((root/'manifests/manuals.json').read_text(encoding='utf-8'))
    except (OSError,ValueError) as e:raise RetrievalError('manuals_unavailable',str(e))
    documents=registry.get('documents') if isinstance(registry,dict) else None
    if not isinstance(documents,list) or not all(isinstance(x,dict) for x in documents):
        raise RetrievalError('invalid_source','manual registry has invalid document records')
    matches=[x for x in documents if x.get('id')==manual_id]
    if not matches:raise RetrievalError('unknown_manual','manual ID not found')
    if len(matches)!=1:raise RetrievalError('invalid_source','manual ID is duplicated')
    item=matches[0]
    if page>item['physical_pages']:raise RetrievalError('invalid_page','physical page exceeds PDF page count')
    return root, item


def _public_source(item, page, *, verified=False):
    included = item['original_pdf_included']
    evidence = item.get("visual_evidence", {}).get(str(page))
    return {'manual_id': item['id'], 'physical_page': page, 'source_url': item.get('source_url'),
            'original_pdf_included': included, 'original_pdf_verified': verified,
            **({'original_pdf_path': item['pdf_path']} if included else {}),
            **({'original_pdf_download_url': item['original_pdf_download_url']}
               if 'original_pdf_download_url' in item else {}),
            **({"visual_evidence": evidence} if evidence else {}),
            'original_pdf_sha256': item['sha256']}


def _public_error(item, page, code, issue, *, verified=False):
    source = _public_source(item, page, verified=verified)
    if verified and source['original_pdf_included']:
        return ManualEvidenceError(code, f'{issue} Open physical page {page} of the bundled PDF, '
                                   'or render it without a figure filename.', source)
    if source.get("visual_evidence"):
        return ManualEvidenceError(code, f"{issue} Use the registered figure or the corresponding "
                                   "page in the other edition listed in visual_evidence.", source)
    if 'original_pdf_download_url' in source:
        url = source['original_pdf_download_url']
        guidance = f"The exact original is registered at {url}." if url else "See the extracted page text."
        return ManualEvidenceError(code, f"{issue} {guidance}", source)
    guidance = (f"Get the original from {source['source_url']}." if source['source_url']
                else 'Use a separately obtained copy of the registered original.')
    return ManualEvidenceError(code,
        f'{issue} {guidance} Open physical page {page}, or pass the local PDF with --pdf (MCP: pdf_path).', source)


def _bundled_path(root, item):
    path = item.get('pdf_path')
    if not isinstance(path, str) or not path:
        raise RetrievalError('invalid_source', 'original PDF path is missing')
    pdf = (root / path).resolve()
    if not pdf.is_relative_to(root / 'upstream/manuals'):
        raise RetrievalError('invalid_source', 'PDF outside manuals')
    return pdf


def find(root, manual_id, page):
    root, item = _record(root, manual_id, page)
    return root, item, _verify_original(root, item, page)


def _verify_original(root, item, page, pdf_path=None, snapshot=None):
    included = item.get('original_pdf_included')
    if included is False and pdf_path is None:
        raise _public_error(item, page, 'original_pdf_unavailable', 'The original PDF is not included.')
    pdf = _bundled_path(root, item) if pdf_path is None else Path(pdf_path).resolve()
    try:
        if pdf_path is not None and not pdf.is_file():
            raise OSError('expected a regular PDF file')
        raw = pdf.read_bytes()
    except OSError as exc:
        if included is not None:
            label = 'bundled' if pdf_path is None else 'supplied'
            raise _public_error(item, page, 'original_pdf_unavailable', f'The {label} original PDF is unreadable.') from exc
        raise RetrievalError('invalid_source', 'original PDF is unreadable') from exc
    if hashlib.sha256(raw).hexdigest() != item['sha256']:
        if included is not None:
            label = 'bundled' if pdf_path is None else 'supplied'
            raise _public_error(item, page, 'source_changed', f'The {label} PDF does not match the registered SHA-256.')
        raise RetrievalError('source_changed', 'original PDF hash mismatch')
    if snapshot is not None:
        try:
            snapshot.write_bytes(raw)
        except OSError as exc:
            raise RetrievalError('render_failed', 'cannot stage the verified original PDF') from exc
        return snapshot
    return pdf


def _page_asset(root, item, page, pdf_path):
    if "original_pdf_download_url" in item:
        if not item["original_pdf_download_url"]:
            raise _public_error(item, page, "original_pdf_unavailable", "No public PDF download is registered.")
        if pdf_path is not None:
            raise _public_error(item, page, "invalid_argument", "Render using the registered download without pdf_path.")
        try:
            original = packaged_assets.resolve(root, item["pdf_path"], official_only=True)
        except RetrievalError as exc:
            raise _public_error(item, page, exc.code, str(exc)) from exc
        return original, page, "downloaded_original"
    if pdf_path is not None:
        return pdf_path, page, "supplied_original"
    if item.get("original_pdf_included") is not False:
        return None, page, "bundled_original"
    reviewed = item.get("reviewed_pages")
    if reviewed and page in reviewed["physical_pages"]:
        excerpt = packaged_assets.resolve(root, reviewed["path"])
        return excerpt, reviewed["physical_pages"].index(page) + 1, "bundled_reviewed_page"
    path = item.get("pdf_path")
    if path is None:
        raise _public_error(item, page, "original_pdf_unavailable", "The original is delivered separately.")
    try:
        original = packaged_assets.resolve(root, path)
    except RetrievalError as exc:
        raise _public_error(item, page, exc.code, str(exc)) from exc
    return original, page, "verified_original"


@contextmanager
def _render_original(root, manual_id, page, pdf_path):
    root, item = _record(root, manual_id, page)
    source, render_number, transport = _page_asset(root, item, page, pdf_path)
    if pdf_path is None and item.get("original_pdf_included") is None:
        yield _verify_original(root, item, page), render_number, transport
        return
    # Use a private snapshot so Poppler's geometry, overview and detail reads agree.
    with tempfile.TemporaryDirectory(prefix="orbbec_verified_pdf_") as directory:
        snapshot = Path(directory) / "evidence.pdf"
        if transport == "bundled_reviewed_page":
            content = source.read_bytes()
            record = packaged_assets._asset_record(root, item["reviewed_pages"]["path"])
            if hashlib.sha256(content).hexdigest() != record["sha256"]:
                raise RetrievalError("source_changed", "Reviewed page PDF changed before rendering")
            snapshot.write_bytes(content)
        else:
            _verify_original(root, item, page, source, snapshot)
        yield snapshot, render_number, transport


def read_page_source(root, manual_id, page, *, allow_pdf_only=False):
    """Read a pinned derivative, also verifying the original when bundled."""
    root, item = _record(root, manual_id, page)
    included = item.get('original_pdf_included')
    if included is False:
        directory = (root / 'upstream/manuals' / manual_id).resolve()
        if not directory.is_relative_to(root / 'upstream/manuals'):
            raise RetrievalError('invalid_source', 'page outside manuals')
    else:
        pdf = _verify_original(root, item, page)
        directory = pdf.parent

    def missing_page(entry=None):
        if included is True and allow_pdf_only:
            return root, item, entry or {}, None, b''
        if included is not None:
            raise _public_error(item, page, 'evidence_unavailable', 'Derived page text is unavailable.',
                                verified=included)
        raise RetrievalError('invalid_source', 'physical page has no text record')

    pages=item.get('pages')
    if included is not None and pages is None:
        return missing_page()
    if not isinstance(pages,list) or not all(isinstance(entry,dict) for entry in pages):
        raise RetrievalError('invalid_source','manual page records are missing or invalid')
    if any('page' in entry for entry in pages):
        numbers=[entry.get('page') for entry in pages]
        if any(type(number) is not int or not 1<=number<=item['physical_pages'] for number in numbers) or len(set(numbers))!=len(numbers):
            raise RetrievalError('invalid_source','manual page numbers are missing, duplicated or out of range')
        matches=[entry for entry in pages if entry['page']==page]
        if not matches:return missing_page()
        entry=matches[0]
    else:
        # Older registries omit page numbers and define physical order by array position.
        if page>len(pages):return missing_page()
        entry=pages[page-1]
    if included is not None and 'path' not in entry and 'sha256' not in entry:
        return missing_page(entry)
    if not isinstance(entry.get('path'),str) or not isinstance(entry.get('sha256'),str):
        raise RetrievalError('invalid_source','page path or hash is missing')
    p=(root/entry['path']).resolve()
    if not p.is_relative_to(directory):raise RetrievalError('invalid_source','page belongs to a different manual directory')
    named_page=re.fullmatch(r'page-(\d+)\.md',p.name)
    if named_page and int(named_page[1])!=page:
        raise RetrievalError('invalid_source','page filename disagrees with physical page number')
    try:raw=p.read_bytes()
    except FileNotFoundError as exc:
        if included is False:
            raise _public_error(item, page, 'evidence_unavailable', 'Derived page text is unavailable.') from exc
        raise RetrievalError('invalid_source','derived page is unreadable') from exc
    except OSError as exc:raise RetrievalError('invalid_source','derived page is unreadable') from exc
    if hashlib.sha256(raw).hexdigest()!=entry['sha256']:raise RetrievalError('source_changed','derived page hash mismatch')
    return root,item,entry,p,raw


def get_page(root,manual_id,page,offset=0,max_chars=4000):
    if type(offset) is not int or offset<0 or type(max_chars) is not int or max_chars<1:raise RetrievalError('invalid_argument','invalid page bounds')
    root,item,entry,p,raw=read_page_source(root,manual_id,page,allow_pdf_only=True)
    try:body=raw.decode('utf-8')
    except UnicodeDecodeError as exc:raise RetrievalError('invalid_source','derived page is not UTF-8 text') from exc
    if offset>len(body):raise RetrievalError('invalid_argument','offset beyond page')
    part=body[offset:offset+max_chars];end=offset+len(part)
    included = item.get('original_pdf_included')
    figures = [] if included is False or p is None else manual_figures.page_links(body, p.parent, page)
    if included is True:
        figures = [figure for figure in figures if figure['local_png']]
    lookup = {}
    if figures:
        first = figures[0]['figure']
        lookup = {'figure_lookup': {
            'cli_arguments': ['render-page', manual_id, str(page), '--figure', first, '--output', first],
            'mcp_tool': 'render_manual_page', 'mcp_arguments': {'manual_id': manual_id, 'page': page, 'figure': first}}}
    if included is None:
        source = {'original_pdf_path': item['pdf_path'], 'source_url': item['source_url'],
                  'original_pdf_sha256': item['sha256']}
    else:
        source = _public_source(item, page, verified=included)
        if p is not None:
            source['derived_page_sha256'] = entry['sha256']
        if included:
            source['original_pdf_access'] = 'Open this physical page of the bundled PDF or use the page render command.'
            lookup['page_lookup'] = {
                'cli_arguments': ['render-page', manual_id, str(page), '--output', f'{manual_id}-page-{page:04d}.png'],
                'mcp_tool': 'render_manual_page', 'mcp_arguments': {'manual_id': manual_id, 'page': page}}
            source['derived_page_available'] = p is not None
        else:
            source['original_pdf_access'] = (
                'Open this physical page of the official original, or render it with a separately obtained local PDF '
                'using --pdf (MCP: pdf_path). The supplied PDF must match the registered SHA-256.')
    reviewed = item.get("reviewed_pages")
    if reviewed and page in reviewed["physical_pages"]:
        source["reviewed_pdf_path"] = reviewed["path"]
        source["reviewed_pdf_page"] = reviewed["physical_pages"].index(page) + 1
    lookup["page_lookup"] = {
        "cli_arguments": ["render-page", manual_id, str(page), "--output", f"{manual_id}-page-{page:04d}.png"],
        "mcp_tool": "render_manual_page",
        "mcp_arguments": {"manual_id": manual_id, "page": page},
    }
    if "original_pdf_download_url" in item:
        source["original_pdf_access"] = (
            "Use page_lookup to download and verify the official PDF before rendering."
            if item["original_pdf_download_url"] else
            "Extracted text is available. No public PDF download is registered for rendering."
        )
        if not item["original_pdf_download_url"]:
            lookup.pop("page_lookup", None)
    elif not included and (root / "manifests/package-assets.json").is_file():
        source["original_pdf_access"] = (
            "Use page_lookup to open the bundled reviewed page or resolve the original by SHA-256. "
            "You can also supply a matching local original with --pdf."
        )
    return {'manual_id':manual_id,'title':item['title'],'physical_page':page,'total_pages':item['physical_pages'],
            'text':part,'offset':offset,'next_offset':end if end<len(body) else None,'quality_flags':entry.get('quality_flags',[]),
            'figures':figures, **lookup,
            'visual_status':entry.get('visual_status','not_recorded'),'visual_review_note':entry.get('visual_review_note'),
            'extraction_method':entry.get('extraction_method','not_recorded') if p is not None else 'not_available',
            'structured_review_status':('reviewed' if entry.get('structured_review_status')=='reviewed' else 'pending')
            if p is not None else 'unavailable',
            'attribution_note':ATTRIBUTION_NOTE,
            'topic_tags':entry.get('topic_tags',[]),'version':item.get('version'),'version_notes':item.get('version_notes'),
            **source,
            'note':'Physical PDF page. Conversion review is not device validation; confirm unreviewed table/diagram values against the original PDF/image.'}


def _render_command(command):
    env = dict(os.environ, LC_ALL='C', LANG='C')
    try:
        result = subprocess.run(command, capture_output=True, timeout=45, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RetrievalError('render_failed', str(exc))
    if result.returncode:
        raise RetrievalError('render_failed', result.stderr.decode(errors='replace')[-1000:])
    return result


def _page_pixels(pdf, page, long_edge):
    # "Page size" reports CropBox when it differs. pdftoppm's existing default
    # uses MediaBox, so read that box and the selected physical page's rotation.
    result = _render_command(['pdfinfo', '-box', '-f', str(page), '-l', str(page), str(pdf)])
    fields = {}
    for line in result.stdout.decode(errors='replace').splitlines():
        match = re.fullmatch(r'(?:Page\s+(\d+)\s+)?(MediaBox|rot):\s*(.*)', line.strip())
        if match and (match[1] is None or int(match[1]) == page):
            fields[match[2]] = match[3]
        elif line.startswith('Page rot:'):
            fields['rot'] = line.partition(':')[2].strip()
    try:
        box = [float(v) for v in fields['MediaBox'].split()]
        rotation = int(fields['rot'])
        if len(box) != 4 or not all(math.isfinite(v) for v in box) or rotation % 90:
            raise ValueError('invalid box or rotation')
        width, height = box[2] - box[0], box[3] - box[1]
        if not all(math.isfinite(v) and v > 0 for v in (width, height)):
            raise ValueError('invalid page dimensions')
    except (KeyError, ValueError, OverflowError) as exc:
        raise RetrievalError('render_failed', 'pdfinfo missing/invalid MediaBox or rotation') from exc
    if rotation % 180:
        width, height = height, width
    # Poppler rounds raster bounds up. Clip only numerical roundoff at the long
    # edge; user rectangles themselves are validated below, never clamped.
    return tuple(max(1, min(long_edge, math.ceil(long_edge * (v / max(width, height)))))
                 for v in (width, height))


def _validate_region(region, zoom):
    if type(zoom) is not int or not 1 <= zoom <= 4:
        raise RetrievalError('invalid_argument', 'zoom must be an integer from 1 to 4')
    if region is None:
        return None
    if not isinstance(region, (list, tuple)) or len(region) != 4:
        raise RetrievalError('invalid_argument', 'region must be [x, y, width, height]')
    try:
        if any(type(v) not in (int, float) for v in region):
            raise ValueError('non-numeric coordinate')
        values = tuple(float(v) for v in region)
        if not all(math.isfinite(v) for v in values):
            raise ValueError('non-finite coordinate')
    except (ValueError, OverflowError) as exc:
        raise RetrievalError('invalid_argument', 'region coordinates must be finite numbers') from exc
    x, y, width, height = values
    if x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1:
        raise RetrievalError('invalid_argument', 'region must lie within the normalized full page with positive width/height')
    return values


def _render_pixels(pdf, page, zoom, bounds=None, long_edge=None):
    """Crop directly in the original render's integer pixel coordinates."""
    scale = 2000*zoom if long_edge is None else long_edge
    with tempfile.TemporaryDirectory(prefix='orbbec_pdf_page_') as d:
        target=Path(d)/'page'
        command = ['pdftoppm','-f',str(page),'-l',str(page),'-singlefile',
                   '-scale-to',str(scale)]
        if bounds is not None:
            left, top, right, bottom = bounds
            command += ['-x',str(left),'-y',str(top),'-W',str(right-left),'-H',str(bottom-top)]
        _render_command(command + ['-png',str(pdf),str(target)])
        try:
            output = target.with_suffix('.png')
            if output.stat().st_size > 16*1024*1024:
                raise RetrievalError('render_failed','oversized image')
            image = output.read_bytes()
        except OSError as exc:
            raise RetrievalError('render_failed','missing/unreadable rendered PNG') from exc
        if len(image) < 24 or image[:8] != b'\x89PNG\r\n\x1a\n' or image[12:16] != b'IHDR':
            raise RetrievalError('render_failed','invalid PNG')
        dimensions = struct.unpack('>II', image[16:24])
        if not all(0 < v <= scale for v in dimensions):
            raise RetrievalError('render_failed','invalid rendered dimensions')
        return image


def _region_pixels(size, region):
    width, height = size
    if region is None:
        return (0, 0, width, height)
    x, y, rw, rh = region
    bounds = (math.floor(x*width), math.floor(y*height),
              math.ceil((x+rw)*width), math.ceil((y+rh)*height))
    if bounds[2] <= bounds[0] or bounds[3] <= bounds[1]:
        raise RetrievalError('invalid_argument','region is too small to represent on this raster')
    return bounds


def render_page(root,manual_id,page,region=None,zoom=1, *, pdf_path=None):
    """Raw PNG compatibility API; render directly from the PDF at the requested scale."""
    region = _validate_region(region, zoom)
    with _render_original(root, manual_id, page, pdf_path) as (pdf, number, _):
        bounds = _region_pixels(_page_pixels(pdf, number, 2000*zoom), region) if region is not None else None
        return _render_pixels(pdf, number, zoom, bounds)


def _split_tiles(box, render, image=None):
    image = render(box) if image is None else image
    if len(image) <= DETAIL_BYTE_BUDGET:
        return [(box, image)]
    x0, y0, x1, y1 = box
    if x1-x0 == 1 and y1-y0 == 1:
        raise RetrievalError('render_failed', 'single pixel PNG exceeds the detail byte budget')
    if x1-x0 >= y1-y0:
        middle = (x0+x1+1)//2
        overlap = min(TILE_OVERLAP, x1-middle-1)
        parts = [(x0, y0, middle+overlap, y1), (middle, y0, x1, y1)]
    else:
        middle = (y0+y1+1)//2
        overlap = min(TILE_OVERLAP, y1-middle-1)
        parts = [(x0, y0, x1, middle+overlap), (x0, middle, x1, y1)]
    return [tile for part in parts for tile in _split_tiles(part, render)]


def _validate_tile_bounds(tile_offset, tile_limit):
    if type(tile_offset) is not int or tile_offset < 0 or type(tile_limit) is not int or tile_limit < 1:
        raise RetrievalError('invalid_argument', 'tile_offset must be >= 0 and tile_limit must be a positive integer')


def render_view(root, manual_id, page, region=None, zoom=1, tile_offset=0, tile_limit=4, *, pdf_path=None):
    """Return bounded original-scale images, never downsampled or over-budget PNGs.

    Small views stay single images. Larger views are split in source order with
    a 64-pixel overlap, starting from <=1600-pixel boxes and recursively halving
    (along the longer side) any box whose PNG exceeds DETAIL_BYTE_BUDGET. Children
    are re-rendered from the PDF at the same scale, so pixels are never rescaled.
    Each request plans all final tiles before returning the selected page of results.
    """
    region = _validate_region(region, zoom)
    _validate_tile_bounds(tile_offset, tile_limit)
    with _render_original(root, manual_id, page, pdf_path) as (pdf, number, transport):
        images, metadata = _render_view(pdf, manual_id, page, region, zoom, tile_offset, tile_limit, pdf_path, number)
    return images, {**metadata, "evidence_transport": transport}


def _render_view(pdf, manual_id, page, region, zoom, tile_offset, tile_limit, pdf_path, render_number):
    size = _page_pixels(pdf, render_number, 2000*zoom)
    selected = _region_pixels(size, region)
    left, top, right, bottom = selected
    tiled = max(right-left, bottom-top) > 2000
    def starts(first, end):
        result = [first]
        while result[-1] + 1600 < end:
            result.append(result[-1] + 1536)
        return result
    initial = [(x, y, min(x+1600, right), min(y+1600, bottom))
               for y in starts(top, bottom) for x in starts(left, right)] if tiled else [selected]
    # Decide the complete, deterministic split before pagination: parents in source
    # order, then each parent's children in top-left reading order, recursively.
    def render(box):
        return _render_pixels(pdf, render_number, zoom, box)

    plans = [tile for box in initial for tile in _split_tiles(box, render)]
    images, metadata = _tile_view(plans, manual_id, page, region, zoom, size, selected, tile_offset, tile_limit)
    if pdf_path is not None:
        for key in ('next_request', 'overview_request'):
            if metadata[key] is not None:
                metadata[key]['pdf_path'] = str(Path(pdf_path).absolute())
    return images, metadata


def _tile_view(plans, manual_id, page, region, zoom, size, selected, tile_offset, tile_limit,
               figure=None):
    boxes = [box for box, _ in plans]
    tiled = len(boxes) > 1
    if tile_offset >= len(boxes):
        raise RetrievalError('invalid_argument', 'tile_offset is outside this view; restart at 0 after changing view parameters')
    images, tiles = [], []
    for index in range(tile_offset, min(tile_offset+tile_limit, len(boxes))):
        box, image = plans[index]
        dimensions = struct.unpack('>II', image[16:24])
        if dimensions != (box[2]-box[0], box[3]-box[1]):
            raise RetrievalError('render_failed', 'rendered tile dimensions differ from its pixel bounds')
        images.append(image)
        tiles.append({'index': index, 'pixel_bounds': list(box), 'dimensions': list(dimensions), 'bytes': len(image)})
    end = tile_offset + len(tiles)
    next_request = ({'manual_id': manual_id, 'page': page, 'region': region,
                     'zoom': zoom, 'tile_offset': end, 'tile_limit': tile_limit}
                    if end < len(boxes) else None)
    if figure and next_request:
        next_request['figure'] = figure
    complete_view = tile_offset == 0 and end == len(boxes)
    metadata = {**render_metadata(manual_id, page, b'', region, zoom),
                'bytes': sum(len(image) for image in images), 'full_page_pixels': list(size),
                'selected_pixel_bounds': list(selected), 'tiled': tiled,
                'pixel_coordinates': ('registered figure; [left,top,right,bottom), integer pixels at original figure scale'
                                      if figure else 'displayed full page; [left,top,right,bottom), integer pixels at this zoom'),
                'tile_overlap': TILE_OVERLAP if tiled else 0, 'total_tiles': len(boxes),
                'detail_byte_budget': DETAIL_BYTE_BUDGET,
                'max_detail_tile_bytes': max((len(image) for _, image in plans), default=0),
                'tile_offset': tile_offset, 'next_tile_offset': end if end < len(boxes) else None,
                'complete_view_returned': complete_view,
                'next_request': next_request,
                'overview_request': ({'manual_id': manual_id, 'page': page, 'zoom': 1}
                                     if tiled else None),
                'tiles': tiles,
                'reading_note': ('Complete requested view in this response. ' if complete_view else
                                 f'PARTIAL view: this response contains tiles {tile_offset}..{end-1} '
                                 f'of {len(boxes)} (zero-based), not the whole requested view. ') +
                                'Images follow tiles in order at original render scale. '
                                f'Each detail PNG is capped at {DETAIL_BYTE_BUDGET} bytes by recursive '
                                'splitting with overlap, never by rescaling. Use overview_request '
                                'for whole-page layout and next_request for remaining detail tiles. '
                                'Previously returned tiles are not repeated; do not infer missing labels or diagram geometry.'}
    return images, metadata


def render_metadata(manual_id, page, content, region=None, zoom=1):
    """Transport-independent identity and geometry for an already rendered PNG."""
    return {"bytes": len(content), "physical_page": page, "manual_id": manual_id,
            "region": region, "zoom": zoom,
            "region_coordinates": "normalized displayed MediaBox; top-left x,y,width,height"}


def _overview(pdf, page):
    """Whole-page layout image within the byte budget, recording any reduced scale.

    The overview is context only; it may be rendered below original scale, which
    is stated in its metadata instead of being presented as original pixels.
    """
    full_edge = max(_page_pixels(pdf, page, 2000))
    edge, image = full_edge, None
    while True:
        image = _render_pixels(pdf, page, 1, None, edge)
        if len(image) <= DETAIL_BYTE_BUDGET:
            break
        if edge <= OVERVIEW_MIN_EDGE:
            raise RetrievalError('render_failed', 'minimum overview exceeds the byte budget')
        edge = max(OVERVIEW_MIN_EDGE, edge * 3 // 4)
    dimensions = list(struct.unpack('>II', image[16:24]))
    return image, {'dimensions': dimensions, 'bytes': len(image),
                   'original_long_edge': full_edge, 'rendered_long_edge': max(dimensions),
                   'scale': 'original' if max(dimensions) == full_edge
                            else f'reduced to {max(dimensions)}/{full_edge} of original render scale'}


def render_figure_view(root, manual_id, page, figure, region=None, zoom=1,
                       tile_offset=0, tile_limit=4, full_figure=False):
    _validate_tile_bounds(tile_offset, tile_limit)
    if (region is not None or type(zoom) is not int or zoom != 1
            or (full_figure and (tile_offset != 0 or tile_limit != 4))):
        raise RetrievalError('invalid_argument', 'figure uses its registered crop and scale. '
                             'Use page region and zoom separately, and tile arguments only for a tiled view.')
    root, item = _record(root, manual_id, page)
    if item.get('original_pdf_included') is False:
        raise _public_error(item, page, 'evidence_unavailable', 'The registered figure is unavailable.')
    pdf = _verify_original(root, item, page)
    try:
        png, source = manual_figures.read_figure(root, item, pdf, page, figure, _render_command)
    except RetrievalError as exc:
        if item.get('original_pdf_included') is True and exc.code == 'figure_unavailable':
            raise _public_error(item, page, 'figure_unavailable', 'The registered figure is unavailable.',
                                verified=True) from exc
        raise
    size = manual_figures.png_size(png)
    selected = (0, 0, *size)
    if full_figure:
        return [png], {**source, 'manual_id': manual_id, 'physical_page': page,
                       'figure_pixels': list(size), 'bytes': len(png), 'overview': None,
                       'complete_view_returned': True, 'tiles': [{'index': 0, 'image_index': 0,
                       'pixel_bounds': list(selected), 'dimensions': list(size), 'bytes': len(png)}]}, None
    if len(png) <= DETAIL_BYTE_BUDGET:
        plans = [(selected, png)]
    else:
        Image = manual_figures.pillow_image()
        with Image.open(io.BytesIO(png)) as image:
            def render(box):
                with image.crop(box) as crop:
                    return manual_figures.encode_png(crop)

            plans = _split_tiles(selected, render, png)
    images, metadata = _tile_view(plans, manual_id, page, None, 1, size, selected,
                                  tile_offset, tile_limit, figure=figure)
    metadata['figure_pixels'] = metadata.pop('full_page_pixels')
    metadata.pop('region_coordinates')
    metadata.pop('region')
    metadata.pop('zoom')
    for index, tile in enumerate(metadata['tiles']):
        tile['image_index'] = index
    return images, {**metadata, **source, 'overview': None}, None


def render_evidence_view(root, manual_id, page, region=None, zoom=1, tile_offset=0, tile_limit=4,
                         figure=None, full_figure=False, *, pdf_path=None):
    """Keep a page overview beside the first batch of original-scale details.

    Detail pagination and output paths retain their existing meaning. The
    overview supplies spatial context only; it is not a replacement for detail
    tiles and may be rendered below original scale to stay within the budget.
    """
    if figure is not None:
        if pdf_path is not None:
            _, item = _record(root, manual_id, page)
            if item.get('original_pdf_included') is False:
                raise _public_error(item, page, 'evidence_unavailable', 'The registered figure is unavailable.')
            raise RetrievalError('invalid_argument', 'Use --pdf without --figure to render the original physical page.')
        return render_figure_view(root, manual_id, page, figure, region, zoom, tile_offset, tile_limit, full_figure)
    if full_figure:
        raise RetrievalError('invalid_argument', '--full-figure requires --figure')
    overview = None
    region = _validate_region(region, zoom)
    _validate_tile_bounds(tile_offset, tile_limit)
    with _render_original(root, manual_id, page, pdf_path) as (pdf, number, transport):
        images, metadata = _render_view(pdf, manual_id, page, region, zoom, tile_offset, tile_limit, pdf_path, number)
        metadata["evidence_transport"] = transport
        if metadata['tiled'] and tile_offset == 0:
            overview, record = _overview(pdf, number)
    if overview is not None:
        metadata['overview'] = {
            'image_index': 0, **record, 'base_zoom': 1, 'region': None,
            'byte_budget': DETAIL_BYTE_BUDGET,
            'purpose': 'Whole-page layout only. Use the original-scale detail tiles for small labels.'}
        metadata['bytes'] += len(overview)
    else:
        metadata['overview'] = None
    for position, tile in enumerate(metadata['tiles'], start=int(overview is not None)):
        tile['image_index'] = position
    metadata['reading_note'] = (
        ('Image 0 is the whole-page overview; subsequent images are detail tiles. ' if overview is not None else '')
        + metadata['reading_note'])
    return images, metadata, overview


def _model_key(value):
    # Whitespace and case are not model distinctions; punctuation and suffixes are.
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', value)).casefold()


# The product resource centre labels this model Deeyea; its downloaded
# manufacturer datasheet is registered as Astra Embedded S（迪亚）.
_MODEL_ALIASES = {_model_key('Deeyea'): _model_key('Astra Embedded S（迪亚）')}


_KIND_NAMES = {
    '规格书': 'datasheet', '参数表': 'datasheet', 'data sheet': 'datasheet',
    '用户手册': 'user_guide', 'user guide': 'user_guide',
    '硬件设计指南': 'hardware_design_guide', 'hardware design guide': 'hardware_design_guide',
    '固件更新日志': 'firmware_changelog', 'firmware changelog': 'firmware_changelog',
    '多机同步': 'sync', '同步配件': 'sync-accessory', '产品目录': 'product_catalog',
    '合规': 'regulatory', '认证': 'certificate',
}


def list_manuals(root,model=None,offset=0,limit=20,language=None,kind=None):
    if type(offset) is not int or offset<0 or type(limit) is not int or limit<1:raise RetrievalError('invalid_argument','invalid pagination')
    if model is not None and not isinstance(model, str):raise RetrievalError('invalid_argument','invalid model')
    languages = {'zh':'zh', '中文':'zh', 'chinese':'zh', 'en':'en', '英文':'en', 'english':'en', 'bilingual':'bilingual', '中英双语':'bilingual', 'unknown':'unknown', '未知':'unknown'}
    if language is not None:
        if not isinstance(language, str) or language.strip().casefold() not in languages:
            raise RetrievalError('invalid_argument','language must be zh/中文, en/英文, bilingual/中英双语, or unknown/未知')
        language = languages[language.strip().casefold()]
    if kind is not None and (not isinstance(kind, str) or not kind.strip()):
        raise RetrievalError('invalid_argument','kind must be an exact document kind')
    try:data=json.loads((Path(root)/'manifests/manuals.json').read_text(encoding='utf-8'))
    except (OSError,ValueError) as e:raise RetrievalError('manuals_unavailable',str(e))
    if kind is not None:
        kind = _KIND_NAMES.get(kind.strip().casefold(), kind.strip().casefold())
    query = _model_key(model) if model is not None else None
    query = _MODEL_ALIASES.get(query, query)
    items=[x for x in data['documents'] if (query is None or any(_MODEL_ALIASES.get(_model_key(m), _model_key(m)) == query for m in x['models']))
           and (language is None or (x.get('language') or 'unknown') == language or (language in ('zh','en') and x.get('language') == 'bilingual'))
           and (kind is None or x.get('kind') == kind.strip())]
    keys=('id','title','models','version','version_notes','kind','physical_pages','source_url','visual_content_validation','topic_pages','language_source')
    page=items[offset:offset+limit]
    return {'total':len(items),'offset':offset,'next_offset':offset+len(page) if offset+len(page)<len(items) else None,
            'documents':[{**{k:x.get(k) for k in keys}, 'language':x.get('language') or 'unknown',
                          **({'original_pdf_included': x['original_pdf_included']}
                             if 'original_pdf_included' in x else {}),
                          **({'original_pdf_path': x['pdf_path']} if x.get('original_pdf_included') is True else {}),
                          **({'original_pdf_download_url': x['original_pdf_download_url']}
                             if 'original_pdf_download_url' in x else {})}
                         for x in page],
            'note':'Model labels identify document scope, not verified camera functionality. Use model for the model name only; filter language and kind separately (CLI: --language/--kind).'}
