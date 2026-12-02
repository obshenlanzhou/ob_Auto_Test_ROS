#!/usr/bin/env python3
"""Offline rigid extrinsic solver/verifier for two optical camera frames.

Estimates only the rigid transform between two camera coordinate frames from
caller-collected corresponding 3D landmark points:

    y = R x + t        (column convention: target = R * source + t)

- No scale: the solution always has det(R) = +1 (proper rotation).
- No camera intrinsics, factory calibration, synchronization or device access.
- numpy is imported lazily so ``--help`` works without numpy.

Subcommands:
  solve   fit R,t from fit point pairs; optional independent verification pairs.
  verify  check an existing 4x4 transform against data and tolerances.

Exit codes: 0 = success (see per-command *accepted* rules), 2 = invalid input
(JSON written to stderr), 3 = no numpy available, 4 = transform/data checks
failed (machine-readable JSON written to stdout).

Standard library only besides numpy; no camera SDK imports.
"""
import argparse
import json
import math
import sys

SCHEMA_VERSION = "orbbec-spatial-alignment/1"
CONVENTION = "y = R*x + t; x in source frame, y in target frame; column vectors"
MATRIX_UNITS = "m"
MIN_POINTS = 3
# Absolute tolerance (m) below which point-extent thresholds are treated as
# numerical noise; only degeneracy diagnostics for near-capacity datasets.
DEGENERACY_MARGIN_M = 1e-12
# Plane-fit distance / sqrt(mean squared distance to centroid) at or below this
# value is reported as "all points nearly coplanar".
COPLANAR_HINT_RATIO = 1e-3
CONDITION_HINT = 1e6


class InputError(ValueError):
    """Invalid user input; message is shown on stderr without traceback."""


# ---------------------------------------------------------------- helpers

def _require_numpy():
    try:
        import numpy as np
    except ImportError as exc:  # pragma: no cover - exercised via CLI test
        raise RuntimeError(
            "numpy is required to compute; install numpy in the active "
            "interpreter (--help works without it)") from exc
    return np


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _finite_positive(value, name):
    if not _is_number(value) or not math.isfinite(value) or value <= 0:
        raise InputError(f"{name} must be a finite number > 0")
    return float(value)


def _finite_nonnegative(value, name):
    if not _is_number(value) or not math.isfinite(value) or value < 0:
        raise InputError(f"{name} must be a finite number >= 0")
    return float(value)


def _nonempty_str(value, name):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{name} must be a non-empty string")
    return value


UNIT_SCALE_TO_M = {"m": 1.0, "mm": 0.001}


def _unit_scale(unit, name):
    if unit is None:
        raise InputError(f"{name} is required (supported: 'm', 'mm'); units are never assumed")
    if not isinstance(unit, str) or unit not in UNIT_SCALE_TO_M:
        raise InputError(f"{name} must be one of {sorted(UNIT_SCALE_TO_M)}, got {unit!r}")
    return UNIT_SCALE_TO_M[unit]


def _point_ids(values, name):
    if not isinstance(values, list) or not values:
        raise InputError(f"{name} must be a non-empty list of point IDs")
    seen = set()
    for pid in values:
        if not isinstance(pid, str) or not pid:
            raise InputError(f"{name} entries must be non-empty strings")
        if pid in seen:
            raise InputError(f"{name} contains duplicate ID {pid!r}")
        seen.add(pid)
    return values


def _points(values, ids, name, scale):
    np = _require_numpy()
    if not isinstance(values, list):
        raise InputError(f"{name} must be a list of [x, y, z] triples")
    if len(values) != len(ids):
        raise InputError(f"{name} has {len(values)} points but point_ids has {len(ids)} IDs")
    if len(values) < MIN_POINTS:
        raise InputError(f"{name} needs at least {MIN_POINTS} points, got {len(values)}")
    out = []
    for pid, point in zip(ids, values):
        if not isinstance(point, list) or len(point) != 3:
            raise InputError(f"{name}[{pid!r}] must be a list of exactly 3 numbers")
        for c in point:
            if not _is_number(c) or not math.isfinite(c):
                raise InputError(f"{name}[{pid!r}] contains a non-finite or non-numeric value")
        out.append([float(c) for c in point])
    arr = np.asarray(out, dtype=float) * scale
    seen = {}
    for pid, row in zip(ids, arr):
        key = row.tobytes()
        if key in seen:
            raise InputError(f"{name}: points {seen[key]!r} and {pid!r} are duplicate coordinates")
        seen[key] = pid
    _check_noncollinear(arr, ids, name)
    return arr


def _centroid_cov(arr):
    np = _require_numpy()
    centered = arr - arr.mean(axis=0)
    cov = centered.T @ centered / len(arr)
    return centered, cov


def _check_noncollinear(arr, ids, name):
    """Reject collinear (rank < 2 in centred coordinates). Planar rank 2 is OK."""
    np = _require_numpy()
    centered, _ = _centroid_cov(arr)
    if not np.all(np.isfinite(centered)):
        raise InputError(f"{name} has non-finite extent (values too large)")
    sv = np.linalg.svd(centered, compute_uv=False)
    if sv[0] <= 0:
        raise InputError(f"{name} has zero spatial extent")
    # Second singular direction must carry real extent relative to the first;
    # 1e-9 is far below detector precision but far above float noise for a line.
    rank = 1 if sv[1] <= sv[0] * 1e-9 else 2
    if rank < 2:
        raise InputError(f"{name} points {ids} are collinear (or coincide); need rank >= 2")


def _degeneracy(arr):
    """Diagnostics only: planarity and condition number; never a hard rank=3 gate."""
    np = _require_numpy()
    centered, cov = _centroid_cov(arr)
    eigvals, eigvecs = np.linalg.eigh(cov)
    largest = float(eigvals[-1])
    if largest <= 0:
        raise InputError("point set has zero spatial extent")
    smallest = max(float(eigvals[0]), 0.0)
    normal = eigvecs[:, 0]
    extent = math.sqrt(float(np.mean(np.sum(centered ** 2, axis=1))))
    plane_rms = math.sqrt(float(np.mean((centered @ normal) ** 2)))
    ratio = plane_rms / extent if extent > 0 else 0.0
    second = max(float(eigvals[-2]), 0.0)
    cond = math.sqrt(largest / second) if second > 0 else float("inf")
    hints = []
    planar = ratio <= COPLANAR_HINT_RATIO
    if planar:
        hints.append("fit points are (nearly) coplanar: non-collinear rank-2 correspondences are solvable; "
                     "verify error throughout the intended working volume")
    if cond > CONDITION_HINT:
        hints.append("point configuration is near-degenerate (condition number > 1e6); "
                     "extrapolation error may be large")
    return {
        "fit_point_count": int(len(arr)),
        "rank": 3 if not planar else 2,
        "planarity_rms_ratio": ratio,
        "condition_number": cond if math.isfinite(cond) else None,
        "coplanar": planar,
        "hints": hints,
    }


# ---------------------------------------------------------------- math

def kabsch(source_m, target_m):
    """Least-squares proper rotation (det=+1) and translation.

    H = sum (x - xbar)(y - ybar)^T (target in rows) ; SVD H = U S V^T ; R = V diag(1,1,det(VU^T)) U^T.
    Weights are uniform; scale is never estimated.
    """
    np = _require_numpy()
    sc = source_m.mean(axis=0)
    tc = target_m.mean(axis=0)
    h = (source_m - sc).T @ (target_m - tc)
    u, sv, vt = np.linalg.svd(h)
    if sv[0] <= 0:
        raise InputError("correspondences carry no geometric information (all H singular)")
    v = vt.T
    d = np.sign(np.linalg.det(v @ u.T))
    correction = np.array([1.0, 1.0, d if d != 0 else 1.0])
    rot = v @ np.diag(correction) @ u.T
    if np.linalg.det(rot) <= 0:
        # Final guard: a proper rotation was requested and produced.
        raise InputError("SVD produced an improper rotation; refusing to emit a reflection")
    trans = tc - rot @ sc
    return rot, trans


def residuals_m(rot, trans, source_m, target_m):
    np = _require_numpy()
    err = (source_m @ rot.T + trans) - target_m
    dist = np.linalg.norm(err, axis=1)
    return dist


def _stats(dist):
    np = _require_numpy()
    n = int(len(dist))
    rmse = float(np.sqrt(np.mean(dist ** 2)))
    mx = float(np.max(dist))
    return {"point_count": n, "mean_m": float(np.mean(dist)), "rmse_m": rmse,
            "p95_m": float(np.percentile(dist, 95)), "max_m": mx,
            "per_point_m": [float(v) for v in dist]}


def _evaluate(rotation, translation, source_m, target_m, rmse_tol, max_tol,
              key, point_ids):
    st = _stats(residuals_m(rotation, translation, source_m, target_m))
    st["point_ids"] = list(point_ids)
    if rmse_tol is not None and max_tol is not None:
        st["rmse_tolerance_m"] = rmse_tol
        st["max_tolerance_m"] = max_tol
        st["pass"] = bool(st["rmse_m"] <= rmse_tol and st["max_m"] <= max_tol)
    else:
        st["rmse_tolerance_m"] = None
        st["max_tolerance_m"] = None
        st["pass"] = None
    return {key: st}


def _transform_block(rot, trans):
    np = _require_numpy()
    m = np.eye(4)
    m[:3, :3] = rot
    m[:3, 3] = trans
    return [[float(v) for v in row] for row in m]


# ---------------------------------------------------------------- solve

def solve_core(source_m, target_m, fit_ids, verify_pairs=None, rmse_tol=None, max_tol=None):
    """Rot/t in metres, fit/verify arrays already validated and in metres.

    verify_pairs: optional (src_ids, src_arr, tgt_ids, tgt_arr).
    """
    np = _require_numpy()
    rot, trans = kabsch(source_m, target_m)
    verification = _verification_block(rot, trans, verify_pairs, fit_ids, rmse_tol, max_tol)
    return {
        "schema_version": SCHEMA_VERSION,
        "command": "solve",
        "status": "ok",
        "convention": CONVENTION,
        "matrix_units": MATRIX_UNITS,
        "scale_estimated": False,
        "fit": _evaluate(rot, trans, source_m, target_m, rmse_tol, max_tol,
                         "fit_residuals", fit_ids),
        "verification": verification,
        "degeneracy": _degeneracy(source_m),
        "_rot": rot,
        "_trans": trans,
    }


def _verification_block(rot, trans, pairs, fit_ids, rmse_tol, max_tol):
    if pairs is None:
        return {"status": "not_verified", "accepted": False,
                "reason": "no independent verification points supplied"}
    src_ids, src_arr, tgt_ids, tgt_arr = pairs
    overlap = sorted(set(src_ids) & set(fit_ids)) + sorted(set(tgt_ids) & set(fit_ids))
    if overlap:
        raise InputError(f"verification IDs overlap fit IDs: {sorted(set(overlap))}")
    block = _evaluate(rot, trans, src_arr, tgt_arr, rmse_tol, max_tol,
                      "verification_residuals", tgt_ids)
    block["train_point_ids"] = list(fit_ids)
    block["source_point_ids"] = list(src_ids)
    v = block["verification_residuals"]
    if rmse_tol is None or max_tol is None:
        block["status"] = "not_verified"
        block["accepted"] = False
        block["reason"] = "acceptance rmse_tolerance_m and max_tolerance_m were not supplied"
    elif v["pass"]:
        block["status"] = "verified"
        block["accepted"] = True
        block["reason"] = "independent residuals within caller tolerances"
    else:
        block["status"] = "failed"
        block["accepted"] = False
        block["reason"] = "independent residuals exceed caller tolerances"
    return block


def _parse_group(doc, prefix, points_key, frames=None):
    """Return (ids, arr_m, unit) for a ``<prefix>_point_ids``/``<points_key>`` group."""
    ids = _point_ids(doc.get(prefix + "_point_ids"), prefix + "_point_ids")
    unit = doc.get(prefix + "_unit")
    scale = _unit_scale(unit, prefix + "_unit")
    if frames is not None:
        for key in ("source_logical_id", "target_logical_id"):
            _check_logical_id(frames, key)
    arr = _points(doc.get(points_key), ids, points_key, scale)
    return ids, arr, unit


def _check_logical_id(container, key):
    value = container.get(key) if isinstance(container, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"frames.{key} must be a non-empty logical camera ID")
    return value


def cmd_solve(doc):
    np = _require_numpy()
    if not isinstance(doc, dict):
        raise InputError("input JSON must be an object")
    direction = doc.get("direction")
    if direction is None:
        raise InputError("direction is required, e.g. 'source_to_target'")
    if not isinstance(direction, str) or direction != "source_to_target":
        raise InputError(f"direction must be 'source_to_target' (y = R*x + t), got {direction!r}")
    _unit_scale(doc.get("source_unit"), "source_unit")
    _unit_scale(doc.get("target_unit"), "target_unit")
    if doc.get("fit_unit") != doc.get("source_unit"):
        raise InputError("fit_unit must agree with source_unit")
    frames = doc.get("frames")
    if not isinstance(frames, dict):
        raise InputError("frames object with source_logical_id/target_logical_id/optical_frame is required")
    source_id, target_id, optical = (_check_logical_id(frames, k) for k in
                                     ("source_logical_id", "target_logical_id", "optical_frame"))
    fit_ids, fit_src, _ = _parse_group(doc, "fit", "fit_source_points", frames)
    if doc.get("fit_target_point_ids") is not None:
        tgt_ids = _point_ids(doc.get("fit_target_point_ids"), "fit_target_point_ids")
    else:
        tgt_ids = list(fit_ids)
    if tgt_ids != fit_ids:
        raise InputError("fit source/target point IDs must match in order")
    fit_tgt = _points(doc.get("fit_target_points"), tgt_ids, "fit_target_points",
                      UNIT_SCALE_TO_M[doc["target_unit"]])
    _check_correspondence(fit_src, fit_tgt, "fit")

    rmse_tol = max_tol = None
    if doc.get("rmse_tolerance_m") is not None or doc.get("max_tolerance_m") is not None:
        rmse_tol = _finite_nonnegative(doc.get("rmse_tolerance_m"), "rmse_tolerance_m")
        max_tol = _finite_nonnegative(doc.get("max_tolerance_m"), "max_tolerance_m")

    verify_pairs = None
    if doc.get("verification") is not None:
        ver = doc["verification"]
        if not isinstance(ver, dict):
            raise InputError("verification must be an object")
        v_ids, v_src, _ = _parse_group(ver, "verification", "verification_source_points", ver)
        if ver.get("verification_target_point_ids") is not None:
            vt_ids = _point_ids(ver.get("verification_target_point_ids"),
                                "verification_target_point_ids")
        else:
            vt_ids = list(v_ids)
        if vt_ids != v_ids:
            raise InputError("verification source/target point IDs must match in order")
        for key, expected in (("verification_source_unit", ver["verification_unit"]),
                              ("verification_target_unit", doc["target_unit"])):
            if key in ver and ver[key] != expected:
                raise InputError(f"{key} conflicts with declared point units")
        for key in ("source_logical_id", "target_logical_id"):
            if _check_logical_id(ver, key) != _check_logical_id(frames, key):
                raise InputError(f"verification.frames {key} differs from solve frames")
        if "optical_frame" in ver and ver["optical_frame"] != optical:
            raise InputError("verification optical_frame differs from solve frames")
        v_tgt = _points(ver.get("verification_target_points"), vt_ids,
                        "verification_target_points", UNIT_SCALE_TO_M[doc["target_unit"]])
        if set(v_ids) & set(fit_ids):
            raise InputError(f"verification point IDs overlap fit IDs: {sorted(set(v_ids) & set(fit_ids))}")
        if len(set(v_ids)) != len(set(vt_ids)):
            raise InputError("verification source/target ID counts differ")
        _check_correspondence(v_src, v_tgt, "verification")
        verify_pairs = (v_ids, v_src, vt_ids, v_tgt)

    result = solve_core(fit_src, fit_tgt, fit_ids, verify_pairs, rmse_tol, max_tol)
    rot, trans = result.pop("_rot"), result.pop("_trans")
    result["direction"] = direction
    result["matrix_units"] = MATRIX_UNITS
    result["frames"] = {"source_logical_id": source_id, "target_logical_id": target_id,
                        "optical_frame": optical}
    result["transform"] = {
        "matrix": _transform_block(rot, trans),
        "matrix_units": MATRIX_UNITS,
        "direction": direction,
        "frames": result["frames"],
        "det_rotation": float(np.linalg.det(rot)),
        "scale_estimated": False,
        "fit_point_ids": list(fit_ids),
        "convention": CONVENTION,
    }
    if result["verification"] is None:
        result["verification"] = {"status": "not_verified", "accepted": False,
                                  "reason": "no independent verification points supplied"}
    result["accepted"] = bool(result["verification"]["accepted"])
    result["verification_status"] = result["verification"]["status"]
    return result, (0 if result["verification_status"] != "failed" else 4)


def _check_correspondence(src, tgt, name):
    np = _require_numpy()
    if len(src) != len(tgt):
        raise InputError(f"{name} source/target point counts differ")
    if len(src) < MIN_POINTS:
        raise InputError(f"{name} needs at least {MIN_POINTS} pairs")


# ---------------------------------------------------------------- verify

def _matrix(value):
    np = _require_numpy()
    if not isinstance(value, list) or len(value) != 4:
        raise InputError("transform.matrix must be a 4x4 list of rows")
    rows = []
    for row in value:
        if not isinstance(row, list) or len(row) != 4:
            raise InputError("transform.matrix must be 4x4")
        for c in row:
            if not _is_number(c) or not math.isfinite(c):
                raise InputError("transform.matrix must contain finite numbers only")
        rows.append([float(c) for c in row])
    m = np.asarray(rows)
    if float(np.max(np.abs(m[3] - np.array([0.0, 0.0, 0.0, 1.0])))) > 1e-9:
        raise InputError("transform.matrix bottom row must be [0, 0, 0, 1]")
    return m


def verify_core(doc):
    np = _require_numpy()
    if not isinstance(doc, dict):
        raise InputError("input JSON must be an object")
    tr = doc.get("transform")
    if not isinstance(tr, dict):
        raise InputError("transform object is required")
    m = _matrix(tr.get("matrix"))
    rot = m[:3, :3]
    trans = m[:3, 3]
    checks = {}

    # Orientation from declared metadata only; never inferred from the matrix.
    direction = tr.get("direction", doc.get("direction"))
    if "direction" in doc and doc["direction"] != direction:
        raise InputError("direction declarations disagree")
    checks["direction"] = (direction == "source_to_target",
                           f"direction={direction!r} (expected 'source_to_target': y = R*x + t)")
    units = tr.get("matrix_units")
    if units is None:
        raise InputError("transform.matrix_units is required (matrix must be in metres)")
    checks["matrix_units_m"] = (units == MATRIX_UNITS, f"matrix_units={units!r} (expected 'm')")

    frames = tr.get("frames")
    if not isinstance(frames, dict):
        raise InputError("transform.frames is required")
    for key in ("source_logical_id", "target_logical_id", "optical_frame"):
        try:
            tval = _check_logical_id(frames, key)
        except InputError as exc:
            checks[f"frames_{key}"] = (False, str(exc))
            continue
        checks[f"frames_{key}_present"] = (True, f"{key}={tval!r}")
    data_frames = doc.get("frames") or {}
    if not isinstance(data_frames, dict):
        raise InputError("frames must be an object")
    for key in ("source_logical_id", "target_logical_id", "optical_frame"):
        dval = data_frames.get(key)
        tval = frames.get(key)
        ok = isinstance(dval, str) and dval == tval
        checks[f"frames_{key}"] = (ok, f"transform={tval!r} data={dval!r}")

    ortho = float(np.max(np.abs(rot @ rot.T - np.eye(3))))
    checks["rotation_orthonormal"] = (ortho <= 1e-6, f"max|R R^T - I|={ortho:.3e} (limit 1e-6)")
    det = float(np.linalg.det(rot))
    checks["rotation_det_plus1"] = (det > 0 and abs(det - 1.0) <= 1e-6,
                                    f"det(R)={det:.9f} (must be +1, tolerance 1e-6; det=-1 is a reflection)")
    if det <= 0:
        checks["rotation_det_plus1"] = (False, f"det(R)={det:.9f}: reflection rejected")

    fit_ids = _point_ids(tr.get("fit_point_ids"), "transform.fit_point_ids")
    if len(fit_ids) < MIN_POINTS:
        raise InputError("transform.fit_point_ids needs at least three fitting landmarks")

    rmse_tol = _finite_nonnegative(doc.get("rmse_tolerance_m"), "rmse_tolerance_m")
    max_tol = _finite_nonnegative(doc.get("max_tolerance_m"), "max_tolerance_m")

    src_ids = _point_ids(doc.get("verification_source_point_ids"), "verification_source_point_ids")
    overlap = sorted(set(src_ids) & set(fit_ids))
    if overlap:
        raise InputError(f"verification IDs overlap training/fit IDs: {overlap}; "
                         "independent acceptance is impossible")
    _unit_scale(doc.get("verification_source_unit"), "verification_source_unit")
    _unit_scale(doc.get("verification_target_unit"), "verification_target_unit")
    src = _points(doc.get("verification_source_points"), src_ids, "verification_source_points",
                  UNIT_SCALE_TO_M[doc["verification_source_unit"]])
    tgt_ids = doc.get("verification_target_point_ids")
    if tgt_ids is not None:
        tgt_ids = _point_ids(tgt_ids, "verification_target_point_ids")
    else:
        tgt_ids = list(src_ids)
    if tgt_ids != src_ids:
        raise InputError("verification source/target point IDs must match in order")
    if set(tgt_ids) & set(fit_ids):
        raise InputError("verification target IDs overlap fit IDs")
    tgt = _points(doc.get("verification_target_points"), tgt_ids, "verification_target_points",
                  UNIT_SCALE_TO_M[doc["verification_target_unit"]])

    residual = _stats(residuals_m(rot, trans, src, tgt))
    residual["point_ids"] = list(tgt_ids)
    residual["rmse_tolerance_m"] = rmse_tol
    residual["max_tolerance_m"] = max_tol
    residual["pass"] = bool(residual["rmse_m"] <= rmse_tol and residual["max_m"] <= max_tol)
    checks["residual_within_tolerance"] = (
        residual["pass"],
        f"rmse_m={residual['rmse_m']:.6g}<= {rmse_tol:g} and max_m={residual['max_m']:.6g}<= {max_tol:g}")

    failed = [name for name, (ok, _) in checks.items() if not ok]
    accepted = not failed
    result = {
        "schema_version": SCHEMA_VERSION,
        "command": "verify",
        "status": "verified" if accepted else "failed",
        "accepted": accepted,
        "convention": CONVENTION,
        "matrix_units": MATRIX_UNITS,
        "direction": direction,
        "frames": data_frames,
        "train_point_ids": list(fit_ids),
        "checks": {k: {"pass": ok, "detail": detail} for k, (ok, detail) in checks.items()},
        "failed_checks": failed,
        "verification_residuals": residual,
    }
    return result, (0 if accepted else 4)


# ---------------------------------------------------------------- CLI

def _dump(obj):
    return json.dumps(obj, indent=2, sort_keys=True, allow_nan=False)


def _load(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except OSError as exc:
        raise InputError(f"cannot read input file: {exc.strerror or exc}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InputError(f"input is not valid JSON: {exc}") from exc


def build_parser():
    p = argparse.ArgumentParser(
        prog="spatial_alignment.py",
        description="Offline rigid extrinsic solve/verify between two camera optical frames "
                    "(y = R*x + t, metres, det(R)=+1, no scale, no device access).",
        epilog="Exit codes: 0 ok/accepted, 2 invalid input, 3 numpy missing, "
               "4 verification or transform checks failed.")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("solve", help="fit R,t from fit points; optional independent verification",
                       description="Fit y = R*x + t by SVD (Kabsch), det(R)=+1. "
                                   "Exit 0 when solved (even if accepted=false), "
                                   "4 when independent verification fails.")
    s.add_argument("--input", required=True, help="input JSON (see knowledge/tasks/spatial-alignment.md)")
    s.add_argument("--output", help="write result JSON to this path instead of stdout")
    v = sub.add_parser("verify", help="validate an existing 4x4 transform and independent residuals",
                       description="Check finite 4x4, bottom row [0,0,0,1], orthonormal R, det=+1, "
                                   "declared direction/IDs/frame, matrix in metres, and independent "
                                   "residuals against caller tolerances. Exit 4 if any check fails.")
    v.add_argument("--input", required=True, help="input JSON (transform + verification points)")
    v.add_argument("--output", help="write result JSON to this path instead of stdout")
    return p


def _emit(result, path):
    text = _dump(result)
    if path:
        with open(path, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        doc = _load(args.input)
        if args.command == "solve":
            result, code = cmd_solve(doc)
        else:
            result, code = verify_core(doc)
        _emit(result, args.output)
        return code
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    except InputError as exc:
        payload = {"schema_version": SCHEMA_VERSION, "command": args.command,
                   "status": "invalid_input", "error": str(exc)}
        print(_dump(payload), file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:  # e.g. unwritable output path
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
