#!/usr/bin/env python3
"""Independent saved-payload reader. No SDK/ROS imports or device access.

Checks saved data structure, and optional same-source aligned-cloud consistency.
Never establishes calibration or synchronization accuracy.
"""
import argparse,hashlib,io,json,math,struct,zlib
from array import array
import sys
from pathlib import Path
TYPES={'char':'b','int8':'b','uchar':'B','uint8':'B','short':'h','int16':'h','ushort':'H','uint16':'H','int':'i','int32':'i','uint':'I','uint32':'I','float':'f','float32':'f','double':'d','float64':'d'}

def png_chunk_integrity(raw):
 """Check saved PNG chunk framing and every CRC, including IEND.

 PNG section5.3: CRC covers type+data, excluding length. This is container
 integrity only; a separate decoder must still verify the actual pixels.
 """
 if not raw.startswith(b'\x89PNG\r\n\x1a\n'):raise ValueError('invalid PNG signature')
 offset=8;chunks=0
 while offset<len(raw):
  if len(raw)-offset<12:raise ValueError('truncated PNG chunk')
  length=struct.unpack_from('>I',raw,offset)[0]
  kind=raw[offset+4:offset+8];end=offset+12+length
  if length>0x7fffffff or end>len(raw):raise ValueError('invalid or truncated PNG chunk length')
  if chunks==0 and kind!=b'IHDR':raise ValueError('PNG first chunk must be IHDR')
  expected=struct.unpack_from('>I',raw,offset+8+length)[0]
  actual=zlib.crc32(memoryview(raw)[offset+4:offset+8+length]) & 0xffffffff
  if actual!=expected:raise ValueError('PNG chunk CRC mismatch: '+kind.decode('ascii',errors='backslashreplace'))
  chunks+=1;offset=end
  if kind==b'IEND':
   if length!=0:raise ValueError('PNG IEND must be empty')
   if offset!=len(raw):raise ValueError('unexpected bytes after PNG IEND')
   return chunks
 raise ValueError('PNG IEND is missing')

def depth(raw,width,height,stride,byteorder,scale_mm):
 if min(width,height,stride)<=0 or stride<2*width:raise ValueError('invalid Y16 dimensions/row stride')
 if len(raw)!=height*stride:raise ValueError('payload length != height * row stride')
 if not math.isfinite(scale_mm) or scale_mm<=0:raise ValueError('depth scale must be finite and positive')
 fmt='>H' if byteorder=='big' else '<H';lo=65535;hi=0;valid=0
 for row in range(height):
  for col in range(width):
   value=struct.unpack_from(fmt,raw,row*stride+col*2)[0]
   if value:lo=min(lo,value);hi=max(hi,value);valid+=1
 if not valid:raise ValueError('all depth samples zero; no valid depth demonstrated')
 return {'pixels':width*height,'nonzero_pixels':valid,'minimum_raw':lo,'maximum_raw':hi,'minimum_mm':lo*scale_mm,'maximum_mm':hi*scale_mm,'scale_source':'caller supplied from saved SDK frame metadata; not independently calibrated'}

def ply(path,require_color=False):
 with Path(path).open('rb') as f:
  if f.readline().strip()!=b'ply':raise ValueError('not PLY')
  fmt=None;current=None;count=None;properties=[];earlier_nonempty=False
  for _ in range(1000):
   line=f.readline()
   if not line:raise ValueError('unterminated PLY header')
   words=line.decode('ascii').strip().split()
   if not words:continue
   if words[0]=='end_header':break
   if words[0]=='format':
    if len(words)!=3 or words[2]!='1.0':raise ValueError('unsupported PLY version')
    fmt=words[1]
   if words[0]=='element':
    current=words[1]
    if current=='vertex':count=int(words[2])
    elif count is None and int(words[2])>0:earlier_nonempty=True
   if words[0]=='property' and current=='vertex':
    if len(words)!=3 or words[1] not in TYPES:raise ValueError('unsupported vertex property')
    properties.append((words[2],TYPES[words[1]]))
  else:raise ValueError('excessive PLY header')
  names=[x[0] for x in properties]
  if earlier_nonempty or count is None or not 0<count<=10000000:raise ValueError('invalid vertex count/order')
  if len(names)!=len(set(names)) or not all(k in names for k in ('x','y','z')):raise ValueError('missing/duplicate XYZ properties')
  color=all(k in names for k in ('red','green','blue'))
  if require_color and not color:raise ValueError('missing explicit red/green/blue properties')
  if fmt not in ('ascii','binary_little_endian','binary_big_endian'):raise ValueError('unsupported PLY format')
  packed=struct.Struct(('>' if fmt=='binary_big_endian' else '<')+''.join(x[1] for x in properties))
  finite=0;lo=[math.inf]*3;hi=[-math.inf]*3
  for _ in range(count):
   if fmt=='ascii':
    words=f.readline().split()
    if len(words)!=len(properties):raise ValueError('ASCII vertex must contain all properties on one line')
    values=[float(x) for x in words]
   else:
    raw=f.read(packed.size)
    if len(raw)!=packed.size:raise ValueError('truncated binary vertex payload')
    values=packed.unpack(raw)
   xyz=[values[names.index(k)] for k in ('x','y','z')]
   if all(math.isfinite(v) for v in xyz):
    finite+=1;lo=[min(a,b) for a,b in zip(lo,xyz)];hi=[max(a,b) for a,b in zip(hi,xyz)]
   if color:
    rgb=[values[names.index(k)] for k in ('red','green','blue')]
    if any(not math.isfinite(v) or not 0<=v<=255 for v in rgb):raise ValueError('RGB outside 0..255')
  if not finite:raise ValueError('no finite XYZ vertices')
  return {'format':fmt,'vertices':count,'finite_vertices':finite,'xyz_min':lo,'xyz_max':hi,'has_explicit_color':color,'units':'not inferred from PLY; use saved SDK/ROS metadata','scope':'vertex payload; mesh faces are not evaluated'}

CLOUD_ABS_MM = 0.001
CLOUD_REL = 5e-7
CLOUD_MAX_PIXELS = 10_000_000
COLOR_CHANNELS = {'RGB': (3, (0, 1, 2)), 'BGR': (3, (2, 1, 0)),
                  'RGBA': (4, (0, 1, 2)), 'BGRA': (4, (2, 1, 0))}


def _number(value, name, positive=False):
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(name + ' must be finite' + (' and positive' if positive else ''))
    return value


def _integer(value, name, maximum=CLOUD_MAX_PIXELS):
    if type(value) is not int or not 0 < value <= maximum:
        raise ValueError(name + ' must be a positive integer within the supported limit')
    return value


def _fields(obj, names, name):
    if not isinstance(obj, dict) or any(k not in obj for k in names):
        raise ValueError(name + ' requires fields: ' + ', '.join(names))


def _sha(raw):
    return hashlib.sha256(raw).hexdigest()


def _source_path(base, value):
    if not isinstance(value, str) or not value or '\\' in value:
        raise ValueError('source file must use a forward-slash relative path')
    parts = value.split('/')
    if any(p in ('', '.', '..') for p in parts) or ':' in value:
        raise ValueError('source file must not be absolute or escape the reference directory')
    path = base.joinpath(*parts).resolve()
    if base not in path.parents:
        raise ValueError('source file resolves outside the reference directory')
    return path


def _hash_matches(raw, expected, label):
    if not isinstance(expected, str) or len(expected) != 64 or any(c not in '0123456789abcdefABCDEF' for c in expected):
        raise ValueError(label + ' requires a SHA256 value with 64 hexadecimal characters')
    actual = _sha(raw)
    if actual != expected.lower():
        raise ValueError(label + ' SHA256 mismatch')
    return actual


def _ply_header(handle):
    """Read scalar vertex layout; later mesh elements remain outside our scope."""
    if handle.readline().strip() != b'ply':
        raise ValueError('not PLY')
    fmt = current = count = None
    props = []
    for _ in range(1000):
        line = handle.readline()
        if not line:
            raise ValueError('unterminated PLY header')
        words = line.decode('ascii').split()
        if not words:
            continue
        if words[0] == 'end_header':
            break
        if words[0] == 'format':
            if fmt is not None or len(words) != 3 or words[2] != '1.0':
                raise ValueError('duplicate/invalid PLY format')
            fmt = words[1]
        elif words[0] == 'element':
            if len(words) != 3:
                raise ValueError('invalid PLY element')
            current, n = words[1], int(words[2])
            if n < 0:
                raise ValueError('negative PLY element count')
            if current == 'vertex':
                if count is not None:
                    raise ValueError('duplicate vertex element')
                count = n
            elif count is None and n:
                raise ValueError('nonempty element precedes vertices')
        elif words[0] == 'property' and current == 'vertex':
            if len(words) != 3 or words[1] not in TYPES:
                raise ValueError('unsupported vertex property')
            props.append((words[2], TYPES[words[1]]))
    else:
        raise ValueError('excessive PLY header')
    if fmt not in ('ascii', 'binary_little_endian', 'binary_big_endian'):
        raise ValueError('unsupported PLY format')
    _integer(count, 'vertex count')
    names = [p[0] for p in props]
    if len(names) != len(set(names)) or any(k not in names for k in ('x', 'y', 'z', 'red', 'green', 'blue')):
        raise ValueError('missing/duplicate explicit XYZ/RGB properties')
    layout = struct.Struct(('>' if fmt == 'binary_big_endian' else '<') + ''.join(p[1] for p in props))
    return fmt, count, names, layout


def _vertex(handle, fmt, names, layout):
    if fmt == 'ascii':
        words = handle.readline().split()
        if len(words) != len(names):
            raise ValueError('ASCII vertex must contain all properties on one line')
        return [float(w) for w in words]
    raw = handle.read(layout.size)
    if len(raw) != layout.size:
        raise ValueError('truncated binary vertex payload')
    return layout.unpack(raw)


def compare_aligned_cloud(cloud_path, reference_path, expected_sha=None, reference_bytes=None):
    """Compare ordered XYZRGB against saved aligned pinhole inputs, without SDK/device access."""
    result = {'passed': False, 'hardware_tested': False,
              'scope': 'saved aligned-pinhole XYZ/RGB consistency; vertices only, not mesh faces',
              'tolerance': {'absolute_mm': CLOUD_ABS_MM, 'relative_of_expected': CLOUD_REL,
                            'rule': 'max(absolute_mm, abs(expected)*relative_of_expected)'},
              'limitations': ['No distortion, extrinsic transformation or alignment accuracy check.',
                              'Metadata, units, pixel domain and source-frame pairing require independent provenance.',
                              'Does not establish camera calibration, capture, synchronization or customer-task success.']}
    try:
        ref_path = Path(reference_path).resolve()
        ref_bytes = reference_bytes if reference_bytes is not None else ref_path.read_bytes()
        doc = json.loads(ref_bytes)
        _fields(doc, ('schema_version', 'geometry_model', 'width', 'height', 'intrinsics', 'depth', 'color', 'cloud'), 'reference')
        if type(doc['schema_version']) is not int or doc['schema_version'] != 1 or doc['geometry_model'] != 'aligned_pinhole':
            raise ValueError('unsupported schema_version or geometry_model')
        w, h = _integer(doc['width'], 'width'), _integer(doc['height'], 'height')
        if w * h > CLOUD_MAX_PIXELS:
            raise ValueError('image exceeds supported pixel count')
        intr = doc['intrinsics']
        _fields(intr, ('width', 'height', 'fx', 'fy', 'cx', 'cy'), 'intrinsics')
        if (_integer(intr['width'], 'intrinsics.width'), _integer(intr['height'], 'intrinsics.height')) != (w, h):
            raise ValueError('intrinsic and image dimensions differ')
        fx, fy = (_number(intr[k], k, True) for k in ('fx', 'fy'))
        cx, cy = (_number(intr[k], k) for k in ('cx', 'cy'))
        dep, col, cloud = doc['depth'], doc['color'], doc['cloud']
        _fields(dep, ('file', 'sha256', 'row_stride_bytes', 'byteorder', 'scale_mm'), 'depth')
        _fields(col, ('file', 'sha256', 'row_stride_bytes', 'format'), 'color')
        _fields(cloud, ('scale_mm', 'layout'), 'cloud')
        ds, cs = _integer(dep['row_stride_bytes'], 'depth stride', 4*CLOUD_MAX_PIXELS), _integer(col['row_stride_bytes'], 'color stride', 4*CLOUD_MAX_PIXELS)
        if dep['byteorder'] not in ('little', 'big') or col['format'] not in COLOR_CHANNELS:
            raise ValueError('unsupported depth byteorder or color format')
        channels, rgb_order = COLOR_CHANNELS[col['format']]
        if ds < 2*w or cs < channels*w:
            raise ValueError('row stride shorter than pixel data')
        dscale, pscale = _number(dep['scale_mm'], 'depth scale', True), _number(cloud['scale_mm'], 'cloud scale', True)
        policy = cloud['layout']
        if policy not in ('all_pixels', 'valid_depth_only'):
            raise ValueError('unsupported cloud layout')
        dr = _source_path(ref_path.parent, dep['file']).read_bytes()
        cr = _source_path(ref_path.parent, col['file']).read_bytes()
        result['hashes'] = {'reference': _sha(ref_bytes), 'depth': _hash_matches(dr, dep['sha256'], 'depth'), 'color': _hash_matches(cr, col['sha256'], 'color')}
        if len(dr) != h*ds or len(cr) != h*cs:
            raise ValueError('source byte length differs from height * row stride')
        u16 = struct.Struct('>H' if dep['byteorder'] == 'big' else '<H')
        def pixels():
            for y in range(h):
                for x in range(w):
                    yield x, y, u16.unpack_from(dr, y*ds + 2*x)[0]
        valid = sum(d != 0 for _, _, d in pixels())
        if not valid:
            raise ValueError('all depth samples zero; no valid depth demonstrated')
        expected_count = w*h if policy == 'all_pixels' else valid
        result.update(expected_vertices=expected_count, source_invalid_depth_pixels=w*h-valid,
                      invalid_depth_excluded_vertices=0, compared_vertices=0,
                      xyz_mismatched_vertices=0, rgb_mismatched_vertices=0,
                      max_abs_error_mm={'x': 0.0, 'y': 0.0, 'z': 0.0}, first_mismatch=None,
                      invalid_depth_policy='zero XYZ required for retained invalid pixels; their RGB is excluded',
                      reference={'geometry_model': doc['geometry_model'], 'intrinsics': intr,
                                 'depth_scale_mm': dscale, 'cloud_scale_mm': pscale,
                                 'layout': policy, 'color_format': col['format']})
        cloud_hash = hashlib.sha256()
        with Path(cloud_path).open('rb') as f:
            for block in iter(lambda: f.read(1024*1024), b''):
                cloud_hash.update(block)
            result['hashes']['cloud'] = cloud_hash.hexdigest()
            if expected_sha is not None and (not isinstance(expected_sha, str) or result['hashes']['cloud'] != expected_sha.lower()):
                raise ValueError('saved data SHA mismatch')
            f.seek(0)
            fmt, count, names, layout = _ply_header(f)
            result.update(actual_vertices=count, ply_format=fmt)
            if count != expected_count:
                raise ValueError('PLY vertex count differs from expected source layout')
            ix = [names.index(k) for k in ('x', 'y', 'z', 'red', 'green', 'blue')]
            for x, y, d in pixels():
                if not d and policy == 'valid_depth_only':
                    continue
                values = _vertex(f, fmt, names, layout)
                actual = [values[k]*pscale for k in ix[:3]]
                rgb = [values[k] for k in ix[3:]]
                z = d*dscale
                expected = [(x-cx)*z/fx, (y-cy)*z/fy, z]
                if not all(math.isfinite(v) for v in actual + expected):
                    raise ValueError('nonfinite XYZ or projected coordinate at pixel (%d,%d)' % (x, y))
                if any(not math.isfinite(v) or v != int(v) or not 0 <= v <= 255 for v in rgb):
                    raise ValueError('RGB must contain finite integers in [0,255]')
                delta = [abs(a-b) for a, b in zip(actual, expected)]
                for axis, error in zip(('x', 'y', 'z'), delta):
                    result['max_abs_error_mm'][axis] = max(result['max_abs_error_mm'][axis], error)
                wrong_xyz = any(a != 0 for a in actual) if not d else any(error > max(CLOUD_ABS_MM, abs(e)*CLOUD_REL) for error, e in zip(delta, expected))
                base = y*cs + x*channels
                expected_rgb = [cr[base + k] for k in rgb_order]
                wrong_rgb = bool(d) and rgb != expected_rgb
                if not d:
                    result['invalid_depth_excluded_vertices'] += 1
                else:
                    result['compared_vertices'] += 1
                result['xyz_mismatched_vertices'] += int(wrong_xyz)
                result['rgb_mismatched_vertices'] += int(wrong_rgb)
                if (wrong_xyz or wrong_rgb) and result['first_mismatch'] is None:
                    result['first_mismatch'] = {'pixel': {'u': x, 'v': y}, 'expected_xyz_mm': expected,
                                               'actual_xyz_mm': actual, 'expected_rgb': expected_rgb if d else None,
                                               'actual_rgb': rgb, 'xyz_mismatch': wrong_xyz, 'rgb_mismatch': wrong_rgb}
        result['passed'] = not result['xyz_mismatched_vertices'] and not result['rgb_mismatched_vertices']
        if not result['passed']:
            result['error'] = 'XYZ/RGB differ from saved source; inspect all axes and declared formats'
    except Exception as exc:
        result['error'] = str(exc)
    return result


def _same_file(a, b):
    a, b = Path(a), Path(b)
    return a.resolve() == b.resolve() or (a.exists() and b.exists() and a.samefile(b))


def _cloud_cli(args):
    """Reject report aliases before any output write, even when metadata is malformed."""
    output = args.output
    safe = True
    reference_bytes = None
    inputs = [args.file]
    if args.reference is not None:
        inputs.append(args.reference)
    try:
        if any(_same_file(output, p) for p in inputs):
            raise ValueError('--output aliases a cloud/reference input')
        if args.reference is None:
            raise ValueError('aligned-cloud requires --reference')
        reference_bytes = args.reference.read_bytes()
        try:
            doc = json.loads(reference_bytes)
            if not isinstance(doc, dict):
                raise ValueError('reference must be an object')
            for key in ('depth', 'color'):
                item = doc.get(key)
                if isinstance(item, dict) and isinstance(item.get('file'), str):
                    # Protect declared paths before validating the rest of the schema.
                    declared = Path(item['file'])
                    inputs.append(declared if declared.is_absolute() else args.reference.resolve().parent/declared)
        except (ValueError, UnicodeError):
            if output.exists():
                raise ValueError('unreadable reference: refusing to overwrite an existing output')
        if any(_same_file(output, p) for p in inputs):
            raise ValueError('--output aliases a saved source input')
    except Exception as exc:
        safe = False
        result = {'passed': False, 'hardware_tested': False, 'error': str(exc)}
    else:
        result = compare_aligned_cloud(args.file, args.reference, args.sha256, reference_bytes)
    try:
        text = json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
        if safe:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding='utf-8')
    except Exception as exc:
        result = {'passed': False, 'error': 'cannot write result: ' + str(exc)}
        text = json.dumps(result) + '\n'
    print(text, end='')
    return 0 if result['passed'] else 1

def compare_image_raw(image, source, fmt, width, height, stride, byteorder):
    """Compare unchanged RGB8, Y8 or unsigned Y16 values, ignoring raw row padding."""
    if fmt == 'MJPG':
        from PIL import Image
        if stride is not None:
            raise ValueError('a compressed MJPG source has no fixed raw row stride')
        with Image.open(io.BytesIO(source)) as encoded:
            if encoded.format != 'JPEG' or encoded.size != (width, height):
                raise ValueError('MJPG source is not a JPEG frame of the declared dimensions')
            if image.mode != 'RGB' or image.size != encoded.size:
                raise ValueError('MJPG export requires RGB at the source dimensions')
            if encoded.convert('RGB').tobytes() != image.tobytes():
                raise ValueError('export differs from this Pillow JPEG decoder output')
        return {'pixels': width * height, 'source_format': fmt, 'stride': None,
                'source_byteorder': None, 'source_sha256': hashlib.sha256(source).hexdigest()}
    pixel_size = {'RGB': 3, 'Y8': 1, 'Y16': 2}[fmt]
    if None in (width, height, stride) or min(width, height) <= 0:
        raise ValueError('source comparison needs positive width/height and a row stride')
    row_bytes = width * pixel_size
    if image.size != (width, height) or stride < row_bytes or len(source) != height * stride:
        raise ValueError('raw layout or decoded dimensions differ from supplied metadata')
    if fmt == 'Y16' and byteorder is None:
        raise ValueError('Y16 source comparison needs explicit byte order')
    if fmt != 'Y16' and image.mode != {'RGB': 'RGB', 'Y8': 'L'}[fmt]:
        raise ValueError('decoded image mode differs from the source format')
    if fmt == 'Y16' and image.mode not in ('I', 'I;16', 'I;16L', 'I;16B'):
        raise ValueError('decoded image does not preserve unsigned 16-bit depth')
    if fmt == 'Y16' and image.mode == 'I':
        # Pillow versions differ in their decoded 16-bit mode. Range-check
        # signed integers during conversion, without clipping or normalization.
        decoded = array('H', image.getdata())
        if byteorder != sys.byteorder:
            decoded.byteswap()
        pixels = decoded.tobytes()
    else:
        pixels = image.tobytes()
        if fmt == 'Y16' and (image.mode == 'I;16B') != (byteorder == 'big'):
            decoded = array('H')
            decoded.frombytes(pixels)
            decoded.byteswap()
            pixels = decoded.tobytes()
    saved = memoryview(source)
    decoded_view = memoryview(pixels)
    for row in range(height):
        if saved[row*stride:row*stride+row_bytes] != decoded_view[row*row_bytes:(row+1)*row_bytes]:
            raise ValueError(f'decoded pixels differ from raw source at row {row}')
    return {'pixels': width * height, 'source_format': fmt, 'stride': stride,
            'source_byteorder': byteorder if fmt == 'Y16' else None,
            'source_sha256': hashlib.sha256(source).hexdigest()}


def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('file',type=Path);p.add_argument('--kind',choices=('y16','ply','image','aligned-cloud'),required=True)
 p.add_argument('--source-raw',type=Path);p.add_argument('--source-format',choices=('RGB','Y8','Y16','MJPG'))
 p.add_argument('--reference',type=Path);p.add_argument('--width',type=int);p.add_argument('--height',type=int);p.add_argument('--stride',type=int);p.add_argument('--byteorder',choices=('little','big'));p.add_argument('--scale-mm',type=float);p.add_argument('--require-color',action='store_true');p.add_argument('--sha256');p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if a.source_raw is not None or a.source_format is not None:
  if a.kind!='image' or a.source_raw is None or a.source_format is None:
   p.error('--source-raw and --source-format must be used together with --kind image')
 if a.kind=='aligned-cloud':return _cloud_cli(a)
 if any(_same_file(a.output,path) for path in (a.file,a.source_raw) if path is not None):
  p.error('--output aliases a saved source input')
 result={'passed':False,'scope':'saved data structure/content only','hardware_tested':False}
 try:
  raw=a.file.read_bytes();result['bytes']=len(raw);result['sha256']=hashlib.sha256(raw).hexdigest()
  if a.sha256 and result['sha256']!=a.sha256:raise ValueError('saved data SHA mismatch')
  if a.kind=='y16':
   if None in (a.width,a.height,a.stride,a.byteorder,a.scale_mm):raise ValueError('Y16 needs width/height/stride/byteorder/scale-mm from frame metadata')
   result['data']=depth(raw,a.width,a.height,a.stride,a.byteorder,a.scale_mm)
  elif a.kind=='ply':result['data']=ply(a.file,a.require_color)
  else:
   png_chunks=png_chunk_integrity(raw) if raw.startswith(b'\x89PNG\r\n\x1a\n') else None
   from PIL import Image
   with Image.open(io.BytesIO(raw)) as im:im.verify()
   with Image.open(io.BytesIO(raw)) as im:
    im.load()
    if a.width and im.width!=a.width or a.height and im.height!=a.height:raise ValueError('decoded image dimensions mismatch')
    result['data']={'width':im.width,'height':im.height,'mode':im.mode,'extrema':im.getextrema()}
    if a.source_raw is not None:
     result['source_comparison']=compare_image_raw(im,a.source_raw.read_bytes(),a.source_format,
                                                  a.width,a.height,a.stride,a.byteorder)
    if png_chunks is not None:result['data']['png_crc_chunks_checked']=png_chunks
  result['passed']=True
 except Exception as exc:result['error']=str(exc)
 a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps(result,ensure_ascii=False));return 0 if result['passed'] else 1
if __name__=='__main__':raise SystemExit(main())
