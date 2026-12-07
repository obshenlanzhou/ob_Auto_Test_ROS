#!/usr/bin/env python3
"""Offline multi-camera stream evidence checker (stdlib only).

Reads a pre-capture JSON contract and a CSV frame-event file, writes a NEW
JSON report. Never accesses hardware, network or collection tools, and never
overwrites an existing report. Counts are event evidence only: they do not
prove payload validity, camera operation, physical exposure sync or spatial
alignment. See knowledge/tasks/stream-evidence.md for the schema.
"""
import argparse
import bisect
import csv
import hashlib
import io
import json
import math
import sys

SCHEMA_VERSION = 'stream-evidence/1'
CSV_HEADER = ['device_id', 'serial', 'host', 'stream', 'width', 'height', 'format', 'fps',
              'monotonic_ns', 'counter', 'device_ts_ns', 'device_clock']
TOP_KEYS = {'schema_version', 'caption', 'capture', 'timing', 'devices', 'pairing'}
REQUIRED_TOP = {'schema_version', 'capture', 'timing', 'devices', 'pairing'}
CAPTURE_KEYS = {'windows', 'min_rate_ratio', 'max_interval_ns', 'max_gap_ns',
                'max_loss_ratio', 'counter_increment', 'counter_reset', 'comparability'}
TIMING_KEYS = {'max_duplicate_ratio', 'max_backward_ratio', 'max_boundary_gap_ns'}
DEVICE_KEYS = {'device_id', 'host', 'serial', 'streams'}
STREAM_KEYS = {'stream', 'width', 'height', 'format', 'fps'}
PAIRING_KEYS = {'enabled', 'domain', 'max_abs_error_ns', 'max_unmatched_ratio', 'a', 'b', 'stride'}
PAIR_SIDE_KEYS = {'device_id', 'stream', 'clock'}
INT_FIELDS = ('width', 'height', 'fps')
COUNTER_RESETS = ('reject',)
COMPARABILITY = ('none', 'same_host_monotonic')
PAIR_CLOCKS = ('host_monotonic', 'device')
CSV_INT = ('width', 'height', 'fps', 'monotonic_ns', 'counter', 'device_ts_ns')
EXIT_CODES = {'pass': 0, 'fail': 1, 'invalid': 2, 'unverified': 3}
EXIT_EXISTS = 4


class ContractError(Exception):
    """Contract/CSV schema violation: type, range, null, nonfinite, duplicate, unknown key/stream."""


def _no_dup(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ContractError(f'duplicate JSON key {k!r}')
        out[k] = v
    return out


def _bad_const(v):
    raise ContractError(f'invalid JSON constant {v} (NaN/Infinity are not allowed)')


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _num(obj, key, where, *, positive=False, nonneg=False):
    if key not in obj:
        raise ContractError(f'{where}: missing {key}')
    v = obj[key]
    if not (_is_int(v) or isinstance(v, float)):
        raise ContractError(f'{where}.{key}: must be a JSON number (no null/bool/string)')
    if isinstance(v, float) and not math.isfinite(v):
        raise ContractError(f'{where}.{key}: must be finite')
    if positive and v <= 0:
        raise ContractError(f'{where}.{key}: must be > 0')
    if nonneg and v < 0:
        raise ContractError(f'{where}.{key}: must be >= 0')
    return v


def _int(obj, key, where, *, positive=False):
    if key not in obj:
        raise ContractError(f'{where}: missing {key}')
    v = obj[key]
    if not _is_int(v):
        raise ContractError(f'{where}.{key}: must be an integer (no null/bool/float/string)')
    if positive and v <= 0:
        raise ContractError(f'{where}.{key}: must be > 0')
    return v


def _str(obj, key, where):
    if key not in obj:
        raise ContractError(f'{where}: missing {key}')
    v = obj[key]
    if not isinstance(v, str) or not v or v != v.strip():
        raise ContractError(f'{where}.{key}: must be a non-empty trimmed string')
    return v


def _keys(obj, required, optional, where):
    if not isinstance(obj, dict):
        raise ContractError(f'{where}: must be an object')
    unknown = set(obj) - required - optional
    if unknown:
        raise ContractError(f'{where}: unknown keys {sorted(unknown)}')
    missing = required - set(obj)
    if missing:
        raise ContractError(f'{where}: missing keys {sorted(missing)}')


def validate_contract(c):
    """Validate contract strictly; return normalized copy. Raises ContractError."""
    _keys(c, REQUIRED_TOP, TOP_KEYS - REQUIRED_TOP, 'contract')
    if c['schema_version'] != SCHEMA_VERSION:
        raise ContractError(f'contract.schema_version must be {SCHEMA_VERSION!r}')
    cap = c['capture']
    _keys(cap, CAPTURE_KEYS, set(), 'contract.capture')
    wins = cap['windows']
    if not isinstance(wins, list) or not wins:
        raise ContractError('contract.capture.windows: must be a non-empty list')
    norm_wins, prev_end = [], None
    for i, w in enumerate(wins):
        where = f'contract.capture.windows[{i}]'
        _keys(w, {'start_ns', 'end_ns'}, set(), where)
        s, e = _int(w, 'start_ns', where), _int(w, 'end_ns', where)
        if s < 0:
            raise ContractError(f'{where}.start_ns: must be >= 0')
        if e <= s:
            raise ContractError(f'{where}: end_ns must be > start_ns')
        if prev_end is not None and s <= prev_end:
            raise ContractError(f'{where}: windows must not overlap and must be ascending')
        prev_end = e
        norm_wins.append({'start_ns': s, 'end_ns': e})
    min_rate = _num(cap, 'min_rate_ratio', 'contract.capture', positive=True)
    if min_rate > 1:
        raise ContractError('contract.capture.min_rate_ratio: must be in (0, 1]')
    max_interval = _num(cap, 'max_interval_ns', 'contract.capture', positive=True)
    max_gap = _num(cap, 'max_gap_ns', 'contract.capture', positive=True)
    max_loss = _num(cap, 'max_loss_ratio', 'contract.capture', nonneg=True)
    if max_loss > 1:
        raise ContractError('contract.capture.max_loss_ratio: must be in [0, 1]')
    reset = _str(cap, 'counter_reset', 'contract.capture')
    if reset not in COUNTER_RESETS:
        raise ContractError(f'contract.capture.counter_reset: unsupported policy {reset!r}; allowed {list(COUNTER_RESETS)}')
    comparability = _str(cap, 'comparability', 'contract.capture')
    if comparability not in COMPARABILITY:
        raise ContractError(f'contract.capture.comparability: unsupported {comparability!r}; allowed {list(COMPARABILITY)}')
    timing = c['timing']
    _keys(timing, TIMING_KEYS, set(), 'contract.timing')
    norm_timing = {k: _num(timing, k, 'contract.timing', nonneg=True) for k in TIMING_KEYS}
    for k in ('max_duplicate_ratio', 'max_backward_ratio'):
        if norm_timing[k] > 1:
            raise ContractError(f'contract.timing.{k}: must be in [0, 1]')
    devs = c['devices']
    if not isinstance(devs, list) or not devs:
        raise ContractError('contract.devices: must be a non-empty list')
    seen_ids, seen_targets, norm_devs = set(), set(), []
    for i, d in enumerate(devs):
        where = f'contract.devices[{i}]'
        _keys(d, DEVICE_KEYS, set(), where)
        did, host = _identifier(d, 'device_id', where), _identifier(d, 'host', where)
        if did in seen_ids:
            raise ContractError(f'{where}: duplicate device_id {did!r}')
        seen_ids.add(did)
        serial = d['serial']
        if serial is not None:
            _identifier(d, 'serial', where)
        streams = d['streams']
        if not isinstance(streams, list) or not streams:
            raise ContractError(f'{where}.streams: must be a non-empty list')
        norm_streams = []
        for j, s in enumerate(streams):
            w2 = f'{where}.streams[{j}]'
            _keys(s, STREAM_KEYS, set(), w2)
            st = {'stream': _identifier(s, 'stream', w2), 'format': _identifier(s, 'format', w2)}
            for k in INT_FIELDS:
                st[k] = _int(s, k, w2, positive=True)
            key = (did, st['stream'])
            if key in seen_targets:
                raise ContractError(f'{w2}: duplicate target stream {key}')
            seen_targets.add(key)
            norm_streams.append(st)
        norm_devs.append({'device_id': did, 'host': host, 'serial': serial, 'streams': norm_streams})
    pairing = c.get('pairing')
    norm_pair = None
    if pairing is not None:
        _keys(pairing, PAIRING_KEYS, set(), 'contract.pairing')
        if not isinstance(pairing['enabled'], bool):
            raise ContractError('contract.pairing.enabled: must be boolean')
        if pairing['enabled']:
            norm_pair = {
                'domain': _str(pairing, 'domain', 'contract.pairing'),
                'max_abs_error_ns': _num(pairing, 'max_abs_error_ns', 'contract.pairing', positive=True),
                'max_unmatched_ratio': _num(pairing, 'max_unmatched_ratio', 'contract.pairing', nonneg=True),
                'stride': _int(pairing, 'stride', 'contract.pairing', positive=True),
            }
            if norm_pair['max_unmatched_ratio'] > 1:
                raise ContractError('contract.pairing.max_unmatched_ratio: must be in [0, 1]')
            sides = []
            for side in ('a', 'b'):
                w2 = f'contract.pairing.{side}'
                _keys(pairing[side], PAIR_SIDE_KEYS, set(), w2)
                sd = {'device_id': _str(pairing[side], 'device_id', w2),
                      'stream': _str(pairing[side], 'stream', w2),
                      'clock': _str(pairing[side], 'clock', w2)}
                if sd['clock'] not in PAIR_CLOCKS:
                    raise ContractError(f'{w2}.clock: unsupported {sd["clock"]!r}; allowed {list(PAIR_CLOCKS)}')
                if (sd['device_id'], sd['stream']) not in seen_targets:
                    raise ContractError(f'{w2}: {sd["device_id"]}/{sd["stream"]} is not a target stream')
                sides.append(sd)
            if (sides[0]['device_id'], sides[0]['stream']) == (sides[1]['device_id'], sides[1]['stream']):
                raise ContractError('contract.pairing: a and b must be different streams')
            norm_pair['a'], norm_pair['b'] = sides
            if sides[0]['clock'] == sides[1]['clock'] == 'host_monotonic' and comparability == 'same_host_monotonic':
                ha = next(d['host'] for d in norm_devs if d['device_id'] == sides[0]['device_id'])
                hb = next(d['host'] for d in norm_devs if d['device_id'] == sides[1]['device_id'])
                if ha != hb:
                    raise ContractError(f'contract.capture.comparability=same_host_monotonic but pairing sides are on different hosts ({ha!r} vs {hb!r})')
        else:
            for k in PAIRING_KEYS - {'enabled'}:
                if pairing[k] is not None:
                    raise ContractError(f'contract.pairing.{k}: must be null when pairing is disabled')
    caption = c.get('caption')
    if caption is not None and not isinstance(caption, str):
        raise ContractError('contract.caption: must be null or string')
    return {
        'capture': {'windows': norm_wins, 'min_rate_ratio': min_rate, 'max_interval_ns': max_interval,
                    'max_gap_ns': max_gap, 'max_loss_ratio': max_loss,
                    'counter_increment': _int(cap, 'counter_increment', 'contract.capture', positive=True),
                    'counter_reset': reset, 'comparability': comparability},
        'timing': norm_timing, 'devices': norm_devs, 'pairing': norm_pair, 'caption': caption,
    }


_ID_FIELDS = ('device_id', 'host', 'serial', 'stream', 'format', 'device_clock')


def _identifier(obj, key, where):
    v = _str(obj, key, where)
    if any(ch in v for ch in ' \t,|/'):
        raise ContractError(f'{where}.{key}: identity must not contain whitespace, comma, pipe or slash')
    return v


def profile_str(p):
    return f"{p['width']}x{p['height']}@{p['fps']}:{p['format']}"


def parse_events(text):
    """Parse CSV strictly; return list of dicts in file order. Raises ContractError."""
    reader = csv.reader(io.StringIO(text, newline=''))
    try:
        header = next(reader)
    except StopIteration:
        raise ContractError('CSV: empty file (missing header)')
    if header != CSV_HEADER:
        raise ContractError(f'CSV: header must be exactly {CSV_HEADER}')
    events = []
    for lineno, row in enumerate(reader, start=2):
        if not any(cell.strip() for cell in row):
            continue
        if len(row) != len(CSV_HEADER):
            raise ContractError(f'CSV line {lineno}: expected {len(CSV_HEADER)} fields, got {len(row)}')
        ev = {}
        for name, cell in zip(CSV_HEADER, row):
            if cell != cell.strip() or not cell:
                raise ContractError(f'CSV line {lineno}: field {name} must be non-empty without surrounding whitespace')
            if name in _ID_FIELDS and any(ch in cell for ch in ' \t,|/'):
                raise ContractError(f'CSV line {lineno}: {name} must not contain whitespace, comma, pipe or slash')
            if name in CSV_INT:
                try:
                    ev[name] = int(cell)
                except ValueError:
                    raise ContractError(f'CSV line {lineno}: {name} must be an integer, got {cell!r}')
            else:
                ev[name] = cell
        if ev['width'] <= 0 or ev['height'] <= 0 or ev['fps'] <= 0:
            raise ContractError(f'CSV line {lineno}: width/height/fps must be > 0')
        if ev['counter'] < 0 or ev['monotonic_ns'] < 0 or ev['device_ts_ns'] < 0:
            raise ContractError(f'CSV line {lineno}: counter/timestamps must be >= 0')
        ev['line'] = lineno
        events.append(ev)
    return events


def span_fps(count, first, last):
    """(N-1)/span in seconds; None if fewer than 2 events or span <= 0."""
    span = last - first
    if count < 2 or span <= 0:
        return None
    return (count - 1) / (span / 1e9)


def stats(values):
    if not values:
        return {'count': 0, 'min': None, 'max': None, 'mean': None}
    return {'count': len(values), 'min': min(values), 'max': max(values), 'mean': sum(values) / len(values)}


def _order_metrics(evs, window_of):
    """Order-sensitive metrics on the file order (never sorted). window_of(ev) -> index or -1."""
    seen_t, seen_c = set(), set()
    dup_t = dup_c = 0
    for e in evs:
        if e['monotonic_ns'] in seen_t:
            dup_t += 1
        seen_t.add(e['monotonic_ns'])
        if e['counter'] in seen_c:
            dup_c += 1
        seen_c.add(e['counter'])
    t_seq = [e['monotonic_ns'] for e in evs]
    c_seq = [e['counter'] for e in evs]
    host_dec = sum(1 for a, b in zip(t_seq, t_seq[1:]) if b < a)
    host_dec_explained = sum(1 for x, y in zip(evs, evs[1:]) if y['monotonic_ns'] < x['monotonic_ns'] and y['counter'] < x['counter'])
    ctr_dec = sum(1 for a, b in zip(c_seq, c_seq[1:]) if b < a)
    ctr_consec_reverse = sum(1 for a, b in zip(c_seq, c_seq[1:]) if b == a - 1)
    ctr_dupe_step = sum(1 for a, b in zip(c_seq, c_seq[1:]) if b == a)
    # counter decreases relative to host-time order, per window (sorted by time; ties by file line)
    ctr_vs_time = 0
    for w in set(window_of(e) for e in evs):
        sub = [e for e in evs if window_of(e) == w]
        sub.sort(key=lambda e: (e['monotonic_ns'], e['line']))
        ctr_vs_time += sum(1 for a, b in zip(sub, sub[1:]) if b['counter'] < a['counter'])
    return {'duplicate_host_time': dup_t, 'duplicate_counter': dup_c,
            'host_time_decreases': host_dec, 'host_time_decreases_with_counter_decrease': host_dec_explained,
            'counter_decreases_in_file_order': ctr_dec,
            'counter_consecutive_reverse': ctr_consec_reverse, 'counter_equal_step': ctr_dupe_step,
            'counter_decreases_vs_time_order': ctr_vs_time}


def _window_summary(evs, win, index, increment, fps):
    s, e = win['start_ns'], win['end_ns']
    dur_s = (e - s) / 1e9
    inw = [x for x in evs if s <= x['monotonic_ns'] <= e]
    inw.sort(key=lambda x: (x['monotonic_ns'], x['line']))
    n = len(inw)
    first = inw[0]['monotonic_ns'] if n else None
    last = inw[-1]['monotonic_ns'] if n else None
    expected = dur_s * fps
    start_gap = None if first is None else first - s
    end_gap = None if last is None else e - last
    missing, step_errors = 0, []
    for a, b in zip(inw, inw[1:]):
        delta = b['counter'] - a['counter']
        if delta > 0 and delta % increment == 0:
            missing += delta // increment - 1
        elif delta > 0:
            step_errors.append({'line': b['line'], 'delta': delta, 'increment': increment})
    return {'index': index, 'start_ns': s, 'end_ns': e, 'count': n, 'expected_count': expected,
            'count_over_window_fps': n / dur_s,
            'span_fps': span_fps(n, first, last),
            'span_ns': None if first is None else last - first,
            'coverage_ratio': None if first is None else (last - first) / (e - s),
            'start_boundary_gap_ns': start_gap, 'end_boundary_gap_ns': end_gap,
            'first_counter': inw[0]['counter'] if n else None, 'last_counter': inw[-1]['counter'] if n else None,
            'estimated_missing_by_counter': missing, 'counter_step_errors': step_errors}, inw


def analyse_stream(dev, prof, evs, contract, all_streams):
    """Per-stream evidence. evs are file-order events for this (device_id, stream)."""
    cap, tim = contract['capture'], contract['timing']
    inc, fps = cap['counter_increment'], prof['fps']
    windows = cap['windows']
    problems = []

    def window_of(ev):
        for i, w in enumerate(windows):
            if w['start_ns'] <= ev['monotonic_ns'] <= w['end_ns']:
                return i
        return -1

    if not evs:
        return {'device_id': dev['device_id'], 'host': dev['host'], 'serial': dev['serial'],
                'stream': prof['stream'], 'contract_profile': profile_str(prof), 'event_profiles': [],
                'events_total': 0, 'events_in_window': 0, 'events_excluded_untrusted': 0,
                'events_outside_window': 0, 'out_of_window_lines': [], 'host_identity_ok': False,
                'serial_ok': dev['serial'] is None, 'device_clocks': [], 'windows': [],
                'count_over_window_fps': 0.0, 'span_fps': None, 'expected_count_window': None,
                'host_span_ns': None, 'host_interval_ns': stats([]), 'device_span_ns': None,
                'device_interval_ns': None, 'order': None, 'duplicate_host_time_ratio': 0.0,
                'backward_ratio': 0.0, 'counter_reset_policy': cap['counter_reset'],
                'counter_reset_lines': [], 'estimated_missing_by_counter': 0,
                'estimated_loss_ratio': None, 'problems': ['no events for required target stream']}

    hosts = {e['host'] for e in evs}
    clocks = {e['device_clock'] for e in evs}
    profiles = {profile_str(e) for e in evs}
    host_ok = hosts == {dev['host']}
    serial_ok = dev['serial'] is None or {e['serial'] for e in evs} == {dev['serial']}
    if not host_ok:
        problems.append(f"event host(s) {sorted(hosts)} do not match contract host {dev['host']!r}")
    if not serial_ok:
        problems.append(f"event serial(s) {sorted({e['serial'] for e in evs})} do not match contract serial {dev['serial']!r}")
    if len(hosts) > 1:
        problems.append(f'multiple host identities within one stream: {sorted(hosts)}')
    unexpected = profiles - {profile_str(prof)}
    if unexpected:
        problems.append(f'profile mismatch: event profile(s) {sorted(unexpected)} vs contract {profile_str(prof)}')

    # Counter policy: 'reject' -> first decrease relative to file-order predecessor (repeat or backward
    # reset) marks the record untrusted from that line onward. Reported explicitly; never sorted away.
    reset_lines = []
    prev = None
    for e in evs:
        if prev is not None and e['counter'] < prev:
            reset_lines.append({'line': e['line'], 'previous_counter': prev, 'counter': e['counter']})
            break
        prev = e['counter']
    if cap['counter_reset'] == 'reject' and reset_lines:
        cut = reset_lines[0]['line']
        problems.append(f"counter_reset policy 'reject': counter decrease at CSV line {cut}; events from that line onward are not evaluated")
        untrusted = [e for e in evs if e['line'] >= cut]
        trusted = [e for e in evs if e['line'] < cut]
        excluded = [e for e in untrusted if window_of(e) >= 0]
        outside = untrusted
    else:
        trusted, excluded, outside = evs, [], [e for e in evs if window_of(e) < 0]
    if outside:
        problems.append(f'{len(outside)} untrusted/out-of-window events reported outside capture windows (not clipped)')

    order = _order_metrics(evs, window_of)
    n = len(evs)
    dup_ratio = order['duplicate_host_time'] / n
    backward_ratio = max(order['host_time_decreases'], order['counter_decreases_vs_time_order']) / n
    unexplained_host = order['host_time_decreases'] - order['host_time_decreases_with_counter_decrease']
    if order['duplicate_host_time']:
        problems.append(f"{order['duplicate_host_time']} duplicate host monotonic_ns values")
    if order['duplicate_counter']:
        problems.append(f"{order['duplicate_counter']} repeated counter values")
    if order['counter_decreases_vs_time_order']:
        problems.append(f"{order['counter_decreases_vs_time_order']} counter decreases relative to host-time order")
    if unexplained_host:
        problems.append(f'{unexplained_host} host monotonic_ns decreases not accompanied by a counter decrease')
    if order['host_time_decreases'] and not reset_lines:
        problems.append('host monotonic_ns decreases without a counter decrease; clock domain inconsistent within the stream')
    if dup_ratio > tim['max_duplicate_ratio']:
        problems.append(f'duplicate host-time ratio {dup_ratio:.6g} > {tim["max_duplicate_ratio"]}')
    if backward_ratio > tim['max_backward_ratio']:
        problems.append(f'backward ratio {backward_ratio:.6g} > {tim["max_backward_ratio"]}')

    win_reports, evaluated = [], []
    for i, w in enumerate(windows):
        rep, inw = _window_summary(trusted, w, i, inc, fps)
        win_reports.append(rep)
        if rep['count'] == 0:
            problems.append(f'window {i}: no evaluable events')
        if rep['count_over_window_fps'] < cap['min_rate_ratio'] * fps:
            problems.append(f'window {i}: rate below required minimum')
        if rep['counter_step_errors']:
            problems.append(f'window {i}: counter delta is not a multiple of declared increment {inc}')
        if rep['start_boundary_gap_ns'] is not None:
            sg, eg = rep['start_boundary_gap_ns'], rep['end_boundary_gap_ns']
            if sg > tim['max_boundary_gap_ns'] or eg > tim['max_boundary_gap_ns']:
                problems.append(f'window {i}: boundary gap start={sg}ns end={eg}ns > {tim["max_boundary_gap_ns"]}ns')
        evaluated.extend(inw)

    total_dur_s = sum(w['end_ns'] - w['start_ns'] for w in windows) / 1e9
    total_count = sum(r['count'] for r in win_reports)
    count_fps = total_count / total_dur_s
    target = cap['min_rate_ratio'] * fps
    if count_fps < target:
        problems.append(f'count/window rate {count_fps:.6g} fps < required {target:.6g} fps')
    estimated_missing = sum(r['estimated_missing_by_counter'] for r in win_reports)
    loss_ratio = estimated_missing / (total_count + estimated_missing) if (total_count + estimated_missing) else None
    if loss_ratio is not None and loss_ratio > cap['max_loss_ratio']:
        problems.append(f'counter-implied loss ratio {loss_ratio:.6g} > {cap["max_loss_ratio"]}')
    times = sorted(e['monotonic_ns'] for e in evaluated)
    host_intervals = []
    for w in windows:
        wt = [t for t in times if w['start_ns'] <= t <= w['end_ns']]
        host_intervals.extend(b - a for a, b in zip(wt, wt[1:]))
    max_interval = max(host_intervals) if host_intervals else None
    if max_interval is not None and max_interval > cap['max_interval_ns']:
        problems.append(f'max host interval {max_interval}ns > {cap["max_interval_ns"]}ns')
    if evaluated and max_interval is None:
        problems.append('fewer than two evaluable distinct-time events: intervals/span FPS undetermined')
    # max_gap_ns applies to the union of windows: the largest gap inside any window (same as max interval
    # within a window) and the gap between consecutive windows is not required to be small.
    gap_candidates = []
    for w in windows:
        wt = [t for t in times if w['start_ns'] <= t <= w['end_ns']]
        gap_candidates.extend(b - a for a, b in zip(wt, wt[1:]))
    max_gap = max(gap_candidates) if gap_candidates else None
    max_boundary_gap = max((g for r in win_reports for g in (r['start_boundary_gap_ns'], r['end_boundary_gap_ns']) if g is not None), default=None)
    if max_gap is not None and max_gap > cap['max_gap_ns']:
        problems.append(f'max intra-window gap {max_gap}ns > {cap["max_gap_ns"]}ns')

    device_stats = None
    if len(clocks) == 1:
        dts = [e['device_ts_ns'] for e in evs]
        dt = [b - a for a, b in zip(dts, dts[1:])]
        if any(x < 0 for x in dt):
            problems.append('device timestamp decreases within one clock identity')
        if any(x == 0 for x in dt):
            problems.append('device timestamp repeats within one clock identity')
        device_stats = {'clock': next(iter(clocks)), 'span_ns': dts[-1] - dts[0], 'span_fps': span_fps(len(dts), dts[0], dts[-1]),
                        'interval_ns': stats(dt), 'note': 'device clock never compared across devices without validated mapping'}
    elif len(evs):
        problems.append(f'multiple device clock identities within stream: {sorted(clocks)}')
    host_span = times[-1] - times[0] if times else None

    return {
        'device_id': dev['device_id'], 'host': dev['host'], 'serial': dev['serial'],
        'stream': prof['stream'], 'contract_profile': profile_str(prof), 'event_profiles': sorted(profiles),
        'events_total': n, 'events_in_window': len(evaluated), 'events_excluded_untrusted': len(excluded),
        'events_outside_window': len(outside), 'out_of_window_lines': [e['line'] for e in outside],
        'host_identity_ok': host_ok, 'serial_ok': serial_ok, 'device_clocks': sorted(clocks),
        'windows': win_reports,
        'count_over_window_fps': count_fps, 'span_fps': span_fps(len(times), times[0], times[-1]) if times else None,
        'span_fps_note': '(N-1)/span over distinct host times inside windows; differs from count/window by definition',
        'expected_count_window': total_dur_s * fps,
        'host_span_ns': host_span, 'host_interval_ns': stats(host_intervals),
        'limits': {'max_interval_ns': cap['max_interval_ns'], 'max_gap_ns': cap['max_gap_ns'],
                   'max_boundary_gap_ns': tim['max_boundary_gap_ns'],
                   'max_duplicate_ratio': tim['max_duplicate_ratio'], 'max_backward_ratio': tim['max_backward_ratio'],
                   'min_rate_ratio': cap['min_rate_ratio'], 'max_loss_ratio': cap['max_loss_ratio']},
        'max_intra_window_gap_ns': max_gap, 'max_boundary_gap_ns': max_boundary_gap,
        'device': device_stats,
        'order': order, 'duplicate_host_time_ratio': dup_ratio, 'backward_ratio': backward_ratio,
        'counter_reset_policy': cap['counter_reset'], 'counter_reset_lines': reset_lines,
        'estimated_missing_by_counter': estimated_missing,
        'missing_estimate_note': f'from positive counter deltas / increment {inc}; undercounts a loss at the last evaluated event; only valid under counter_reset=reject',
        'estimated_loss_ratio': loss_ratio,
        'problems': problems,
    }


def _binding_ok(side, contract):
    """Clock identity binding check before any pairing. Returns list of problems."""
    key = (side['device_id'], side['stream'])
    dev = next(d for d in contract['devices'] if d['device_id'] == side['device_id'])
    clocks = {e['device_clock'] for e in side['evs']}
    hosts = {e['host'] for e in side['evs']}
    probs = []
    if hosts != {dev['host']}:
        probs.append(f'{key[0]}/{key[1]}: event host(s) {sorted(hosts)} != contract host {dev["host"]!r}')
    if not side['evs']:
        probs.append(f'{key[0]}/{key[1]}: no events, cannot bind clock')
    if side['clock'] == 'device' and len(clocks) != 1:
        probs.append(f'{key[0]}/{key[1]}: device clock(s) {sorted(clocks)} not a single bound identity')
    return probs


def pair_streams(contract, evs_by_key):
    cap = contract['capture']
    pairing = contract['pairing']
    if pairing is None:
        return {'requested': False, 'status': 'unverified', 'reason': 'contract did not request pairing (enabled=false)'}
    sides = []
    for name in ('a', 'b'):
        s = pairing[name]
        sides.append(dict(s, evs=evs_by_key.get((s['device_id'], s['stream']), [])))
    a, b = sides
    bound = _binding_ok(a, contract) + _binding_ok(b, contract)
    problems, time_key = [], None
    if bound:
        problems.extend(bound)
    elif a['clock'] != b['clock']:
        problems.append(f'pairing clocks in different domains ({a["clock"]} vs {b["clock"]})')
    elif a['clock'] == 'host_monotonic':
        hosts_a = {e['host'] for e in a['evs']}
        hosts_b = {e['host'] for e in b['evs']}
        if hosts_a != hosts_b or len(hosts_a) != 1:
            problems.append('host monotonic timestamps belong to different hosts')
        elif cap['comparability'] != 'same_host_monotonic':
            problems.append("comparability is not 'same_host_monotonic'; host monotonic pairing not authorized")
        else:
            time_key = 'monotonic_ns'
    else:  # device
        ca = {e['device_clock'] for e in evs_by_key.get((a['device_id'], a['stream']), [])}
        cb = {e['device_clock'] for e in evs_by_key.get((b['device_id'], b['stream']), [])}
        if a['device_id'] == b['device_id']:
            problems.append('device timestamps of the same device are not a cross-device comparability check')
        elif ca != cb:
            problems.append(f'device clock identities differ ({sorted(ca)} vs {sorted(cb)}); device timestamps are not comparable merely because labels or numeric values coincide')
        else:
            problems.append('V1 does not support device-timestamp pairing across devices (no validated clock mapping)')
    base = {'requested': True, 'timing_domain': pairing['domain'], 'tolerance_ns': pairing['max_abs_error_ns'],
            'unmatched_ratio_limit': pairing['max_unmatched_ratio'], 'stride': pairing['stride'],
            'sides': {'a': {'device_id': a['device_id'], 'stream': a['stream'], 'clock': a['clock']},
                      'b': {'device_id': b['device_id'], 'stream': b['stream'], 'clock': b['clock']}},
            'physical_exposure_sync': 'not inferred from timestamp matching'}
    if problems:
        return {**base, 'status': 'unverified', 'comparable': False, 'problems': problems}
    A = sorted(e[time_key] for e in a['evs'])
    B = sorted(e[time_key] for e in b['evs'])
    used, errors, pairs = set(), [], []
    for ta in A:
        pos = bisect.bisect_left(B, ta)
        best = None  # (abs_err, b_index, signed_err)
        lo = max(0, pos - pairing['stride'])
        hi = min(len(B), pos + pairing['stride'] + 1)
        for idx in range(lo, hi):
            if idx in used:
                continue
            signed = B[idx] - ta
            if abs(signed) > pairing['max_abs_error_ns']:
                continue
            cand = (abs(signed), idx, signed)
            if best is None or cand < best:
                best = cand
        if best is not None:
            used.add(best[1])
            errors.append(best[2])
            pairs.append({'a': ta, 'b': B[best[1]], 'b_event_index': best[1], 'error_ns': best[2]})
    matched = len(errors)
    un_a, un_b = len(A) - matched, len(B) - matched
    ratio = (un_a + un_b) / max(len(A), len(B)) if max(len(A), len(B)) else 1.0
    abs_err = [abs(e) for e in errors]
    problems = []
    if not matched:
        problems.append('no pairs formed')
    if ratio > pairing['max_unmatched_ratio']:
        problems.append(f'unmatched ratio {ratio:.6g} > {pairing["max_unmatched_ratio"]}')
    status = 'pass' if matched and not problems else 'fail'
    return {**base, 'status': status, 'comparable': True, 'one_to_one': True, 'frame_reuse': 0,
            'a_count': len(A), 'b_count': len(B), 'matched': matched, 'unmatched_a': un_a, 'unmatched_b': un_b,
            'unmatched_ratio': ratio,
            'signed_error_ns': stats(errors),
            'absolute_error_ns': {'count': len(abs_err), 'min': min(abs_err) if abs_err else None,
                                  'max': max(abs_err) if abs_err else None,
                                  'mean': sum(abs_err) / len(abs_err) if abs_err else None},
            'pairs': pairs, 'problems': problems}


def build_report(contract, events):
    targets = {(d['device_id'], s['stream']): (d, s) for d in contract['devices'] for s in d['streams']}
    by_key, global_problems, serial_map = {}, [], {}
    for e in events:
        key = (e['device_id'], e['stream'])
        if key not in targets:
            global_problems.append(f"CSV line {e['line']}: unexpected stream {key} not listed in contract")
            continue
        by_key.setdefault(key, []).append(e)
        serial_map.setdefault(e['serial'], set()).add(e['device_id'])
    for serial, ids in serial_map.items():
        if len(ids) > 1:
            global_problems.append(f'serial {serial!r} appears under multiple device_ids {sorted(ids)}')
    streams = []
    for key, (d, s) in targets.items():
        evs = by_key.get(key, [])
        if not evs:
            global_problems.append(f'required target stream {key} has no events')
        rep = analyse_stream(d, s, evs, contract, targets)
        streams.append({'status': 'pass' if not rep['problems'] else 'fail', **rep})
    pairing = pair_streams(contract, by_key)
    # Only checks requested by the contract contribute; a check the contract did not request is 'not evaluated'.
    statuses = [s['status'] for s in streams] + ([pairing['status']] if pairing['requested'] else [])
    if global_problems:
        statuses.append('fail')
    overall = 'fail' if 'fail' in statuses else ('unverified' if 'unverified' in statuses else 'pass')
    return {
        'report_schema_version': SCHEMA_VERSION,
        'caption': contract['caption'],
        'contract_digest_sha256': contract.get('_digest'),
        'status': overall,
        'evidence_scope': {
            'verified_here': ['per-stream CSV event counts inside the contract capture windows',
                              'host arrival and device timestamp span/interval metrics where clock identity is consistent',
                              'counter continuity and counter-implied missing-frame estimates under the declared increment and reset policy',
                              'optional host-monotonic one-to-one pairing statistics when the contract authorizes them'],
            'not_verified_here': ['frame payload validity or image content', 'that cameras actually ran (CSV rows are recorded claims)',
                                  'physical exposure or trigger synchronization', 'spatial alignment or calibration',
                                  'device clock correctness, PTP lock or cross-device clock mapping',
                                  'thermal behaviour, bandwidth limits or recovery after faults',
                                  'that the contract was in fact fixed before capture (trusted as supplied)'],
        },
        'events_received': len(events),
        'global_problems': global_problems,
        'streams': streams,
        'pairing': pairing,
    }


def checked_report(contract, events):
    """Convert numeric overflow from otherwise valid inputs into a clear invalid result."""
    try:
        return build_report(contract, events)
    except OverflowError as exc:
        raise ContractError(f'input numeric range exceeds supported report calculations: {exc}') from exc


def check(contract_text, events_text):
    """Pure API: contract JSON text/bytes + CSV text/bytes -> report dict. Raises ContractError."""
    raw = contract_text.encode('utf-8') if isinstance(contract_text, str) else contract_text
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as exc:
        raise ContractError(f'contract is not UTF-8: {exc}')
    try:
        data = json.loads(text, object_pairs_hook=_no_dup, parse_constant=_bad_const)
    except json.JSONDecodeError as exc:
        raise ContractError(f'contract is not valid JSON: {exc}')
    contract = validate_contract(data)
    contract['_digest'] = hashlib.sha256(raw).hexdigest()
    ev_text = events_text.decode('utf-8') if isinstance(events_text, bytes) else events_text
    return checked_report(contract, parse_events(ev_text))


def write_new_report(report, path):
    """Exclusive create ('x'); never overwrites existing files. Raises FileExistsError."""
    payload = json.dumps(report, indent=1, allow_nan=False) + '\n'
    with open(path, 'x', encoding='utf-8') as fh:
        fh.write(payload)
    return path


def invalid_report(message, digest=None):
    return {'report_schema_version': SCHEMA_VERSION, 'caption': None, 'contract_digest_sha256': digest,
            'status': 'invalid',
            'evidence_scope': {'verified_here': [], 'not_verified_here': ['nothing evaluated: input rejected']},
            'errors': [message], 'global_problems': [], 'streams': [],
            'pairing': {'requested': None, 'status': 'invalid', 'reason': 'input rejected'}}


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog='verify_streams.py',
        description='Offline multi-camera stream evidence checker. Reads a fixed-before-capture JSON contract and a '
                    'CSV frame-event file, then writes a NEW JSON report (never overwrites). No hardware, network or '
                    'collection access. Counts are event evidence: they do not prove payload validity, that cameras '
                    'ran, physical exposure sync or spatial alignment.')
    ap.add_argument('--contract', required=True, help='stream-evidence/1 JSON contract')
    ap.add_argument('--events', required=True, help='CSV frame events with the documented 12-column header')
    ap.add_argument('--report', required=True, help='path for a NEW JSON report; refuses to overwrite')
    args = ap.parse_args(argv)
    digest = None
    try:
        with open(args.contract, 'rb') as fh:
            raw = fh.read()
        digest = hashlib.sha256(raw).hexdigest()
        try:
            data = json.loads(raw.decode('utf-8'), object_pairs_hook=_no_dup, parse_constant=_bad_const)
        except UnicodeDecodeError as exc:
            raise ContractError(f'contract is not UTF-8: {exc}')
        except json.JSONDecodeError as exc:
            raise ContractError(f'contract is not valid JSON: {exc}')
        contract = validate_contract(data)
        contract['_digest'] = digest
        with open(args.events, 'rb') as fh:
            ev_raw = fh.read()
        try:
            ev_text = ev_raw.decode('utf-8')
        except UnicodeDecodeError as exc:
            raise ContractError(f'events CSV is not UTF-8: {exc}')
        report = checked_report(contract, parse_events(ev_text))
    except OSError as exc:
        report = invalid_report(f'cannot read input: {exc}', digest)
    except ContractError as exc:
        report = invalid_report(str(exc), digest)
    try:
        write_new_report(report, args.report)
    except FileExistsError:
        print(f'error: report path already exists, refusing to overwrite: {args.report}', file=sys.stderr)
        return EXIT_EXISTS
    except OSError as exc:
        print(f'error: cannot write new report: {exc}', file=sys.stderr)
        return EXIT_EXISTS
    if report['status'] == 'invalid':
        for msg in report['errors']:
            print(f'error: {msg}', file=sys.stderr)
    print(f"status: {report['status']}")
    return EXIT_CODES[report['status']]


if __name__ == '__main__':
    sys.exit(main())
