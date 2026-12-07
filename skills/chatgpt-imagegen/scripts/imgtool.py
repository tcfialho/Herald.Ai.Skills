#!/usr/bin/env python3
"""Post-processing tool for generated images (cut, matte, contact, fit)."""

from __future__ import annotations

import argparse
import colorsys
import json
import math
import sys
from collections import deque
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_TOL = 48.0
DEFAULT_HOLE_TOL = 36.0
DEFAULT_SOFT = 24.0
DEFAULT_PAD = 0.04
DEFAULT_SIZE = 512
DEFAULT_MIN_AREA = 0.004
DEFAULT_MIN_ISLAND = 0.0015
DEFAULT_ISLAND_DIST_FRAC = 0.03
DEFAULT_MERGE = 0.004
DEFAULT_MIN_HOLE_AREA = 30
DEFAULT_CHROMA_SAT_THRESHOLD = 0.8
DEFAULT_BORDER_RING = 4
DEFAULT_EDGE_BAND = 3
DEFAULT_DESPILL_BAND = 2
DEFAULT_ALPHA_BORDER_THRESHOLD = 250
DEFAULT_LABEL_SCALE_MAX = 400
DEFAULT_CONTACT_COLS = 4
DEFAULT_CONTACT_CELL = 160
DEFAULT_CHECKER_TILE = 12
DEFAULT_LABEL_HEIGHT = 20
DEFAULT_LABEL_FONT_SIZE = 12
FRINGE_DIST_THRESHOLD = 60.0
DOMINANT_CHANNEL_THRESHOLD = 40.0
FRINGE_ISSUE_THRESHOLD = 0.02
BG_LEFT_ISSUE_THRESHOLD = 0.001
GUTTER_LEFT_ISSUE_THRESHOLD = 0.02
DEFAULT_GUTTER_TOL = 12.0
GUTTER_VAR_MAX = 16.0
IMAGE_EXTENSIONS = {".png", ".webp", ".jpg", ".jpeg"}


def parse_hex_color(value: str) -> tuple[int, int, int]:
    text = value.strip()
    if not text.startswith("#") or len(text) != 7:
        raise ValueError(f"Invalid hex color: {value}")
    return int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16)


def format_hex_color(rgb: np.ndarray) -> str:
    r, g, b = (int(np.clip(round(float(c)), 0, 255)) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def parse_grid(value: str) -> tuple[int, int]:
    parts = value.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid grid format (expected RxC): {value}")
    rows, cols = int(parts[0]), int(parts[1])
    if rows < 1 or cols < 1:
        raise ValueError(f"Grid dimensions must be >= 1: {value}")
    return rows, cols


def parse_wh(value: str) -> tuple[int, int]:
    parts = value.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid size format (expected WxH): {value}")
    w, h = int(parts[0]), int(parts[1])
    if w < 1 or h < 1:
        raise ValueError(f"Size dimensions must be >= 1: {value}")
    return w, h


def has_real_border_alpha(im: Image.Image) -> bool:
    if "A" not in im.getbands():
        return False
    alpha = np.asarray(im.getchannel("A"), dtype=np.uint8)
    top = alpha[0, :] < DEFAULT_ALPHA_BORDER_THRESHOLD
    bottom = alpha[-1, :] < DEFAULT_ALPHA_BORDER_THRESHOLD
    left = alpha[:, 0] < DEFAULT_ALPHA_BORDER_THRESHOLD
    right = alpha[:, -1] < DEFAULT_ALPHA_BORDER_THRESHOLD
    return bool(np.any(top) or np.any(bottom) or np.any(left) or np.any(right))


def estimate_border_bg(rgb: np.ndarray, ring: int = DEFAULT_BORDER_RING) -> np.ndarray:
    h, w, _ = rgb.shape
    r = min(ring, max(1, h // 4), max(1, w // 4))
    mask = np.zeros((h, w), dtype=bool)
    mask[:r, :] = True
    mask[-r:, :] = True
    mask[:, :r] = True
    mask[:, -r:] = True
    return np.median(rgb[mask], axis=0).astype(np.float32)


def flood_fill_from_border(candidates: np.ndarray) -> np.ndarray:
    h, w = candidates.shape
    mask = np.zeros((h, w), dtype=bool)
    mask[0, :] = candidates[0, :]
    mask[-1, :] = candidates[-1, :]
    mask[:, 0] = candidates[:, 0]
    mask[:, -1] = candidates[:, -1]
    while True:
        nxt = mask.copy()
        nxt[1:, :] |= mask[:-1, :]
        nxt[:-1, :] |= mask[1:, :]
        nxt[:, 1:] |= mask[:, :-1]
        nxt[:, :-1] |= mask[:, 1:]
        nxt &= candidates
        if np.array_equal(nxt, mask):
            return mask
        mask = nxt


def dilate_8(mask: np.ndarray, steps: int) -> np.ndarray:
    cur = mask.copy()
    for _ in range(steps):
        nxt = cur.copy()
        nxt[1:, :] |= cur[:-1, :]
        nxt[:-1, :] |= cur[1:, :]
        nxt[:, 1:] |= cur[:, :-1]
        nxt[:, :-1] |= cur[:, 1:]
        nxt[1:, 1:] |= cur[:-1, :-1]
        nxt[1:, :-1] |= cur[:-1, 1:]
        nxt[:-1, 1:] |= cur[1:, :-1]
        nxt[:-1, :-1] |= cur[1:, 1:]
        cur = nxt
    return cur


def find_farthest_opaque(
    rgb: np.ndarray,
    dist: np.ndarray,
    opaque_mask: np.ndarray,
    radius: int = DEFAULT_EDGE_BAND,
) -> tuple[np.ndarray, np.ndarray]:
    h, w, _ = rgb.shape
    pad_rgb = np.pad(rgb, ((radius, radius), (radius, radius), (0, 0)), mode="edge")
    pad_dist = np.pad(dist, ((radius, radius), (radius, radius)), mode="constant", constant_values=-1.0)
    pad_opaque = np.pad(opaque_mask, ((radius, radius), (radius, radius)), mode="constant", constant_values=False)
    cand_dist = np.where(pad_opaque, pad_dist, -1.0)

    best_dist = np.full((h, w), -1.0, dtype=np.float32)
    best_rgb = rgb.copy()
    for dy in range(-radius, radius + 1):
        y0, y1 = radius + dy, radius + dy + h
        for dx in range(-radius, radius + 1):
            x0, x1 = radius + dx, radius + dx + w
            d_win = cand_dist[y0:y1, x0:x1]
            better = d_win > best_dist
            best_dist = np.where(better, d_win, best_dist)
            best_rgb = np.where(better[..., None], pad_rgb[y0:y1, x0:x1], best_rgb)
    return best_rgb, best_dist > 0.0


def dominant_channel_info(bg_rgb: np.ndarray) -> tuple[int, int, int] | None:
    dom = int(np.argmax(bg_rgb))
    o1, o2 = (c for c in range(3) if c != dom)
    if bg_rgb[dom] - max(float(bg_rgb[o1]), float(bg_rgb[o2])) > DOMINANT_CHANNEL_THRESHOLD:
        return dom, o1, o2
    return None


def apply_despill(
    out_rgb: np.ndarray,
    alpha: np.ndarray,
    bg_mask: np.ndarray,
    bg_rgb: np.ndarray,
    fg_ref: np.ndarray,
) -> np.ndarray:
    d_raw = bg_rgb.astype(np.float32) - float(np.mean(bg_rgb))
    norm_d = float(np.linalg.norm(d_raw))
    if norm_d <= DOMINANT_CHANNEL_THRESHOLD:
        return out_rgb
    u = d_raw / norm_d

    trans = bg_mask | (alpha <= 0.0)
    edge_2px = dilate_8(trans, DEFAULT_DESPILL_BAND) & (alpha > 0.0)
    zone = ((alpha > 0.0) & (alpha < 1.0)) | edge_2px
    if not np.any(zone):
        return out_rgb

    proj_p = np.sum(out_rgb * u, axis=-1)
    proj_ref = np.sum(fg_ref * u, axis=-1)
    excess = np.maximum(0.0, proj_p - proj_ref)
    zone_excess = zone & (excess > 0.0)
    if np.any(zone_excess):
        out_rgb[zone_excess] = np.clip(
            out_rgb[zone_excess] - excess[zone_excess, None] * u, 0.0, 255.0
        )
    return out_rgb


def is_saturated_chroma(bg_rgb: np.ndarray) -> bool:
    r, g, b = (float(c) / 255.0 for c in bg_rgb)
    mx = max(r, g, b)
    mn = min(r, g, b)
    sat = (mx - mn) / mx if mx > 0.0 else 0.0
    return sat > DEFAULT_CHROMA_SAT_THRESHOLD


def find_closed_holes(candidates: np.ndarray, min_area: int = DEFAULT_MIN_HOLE_AREA) -> np.ndarray:
    h, w = candidates.shape
    visited = np.zeros((h, w), dtype=bool)
    holes = np.zeros((h, w), dtype=bool)
    ys, xs = np.where(candidates)
    for sy0, sx0 in zip(ys.tolist(), xs.tolist()):
        if visited[sy0, sx0]:
            continue
        visited[sy0, sx0] = True
        q: deque[tuple[int, int]] = deque([(sy0, sx0)])
        comp: list[tuple[int, int]] = [(sy0, sx0)]
        while q:
            cy, cx = q.popleft()
            for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                if 0 <= ny < h and 0 <= nx < w and candidates[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
                    comp.append((ny, nx))
        if len(comp) >= min_area:
            for py, px in comp:
                holes[py, px] = True
    return holes


def fill_transparent_holes(rgba: np.ndarray, color_hex: str) -> np.ndarray:
    if not color_hex:
        return rgba
    fill_rgb = np.array(parse_hex_color(color_hex), dtype=np.float32)
    alpha = rgba[..., 3].astype(np.float32) / 255.0
    trans = alpha < 0.5
    outside = flood_fill_from_border(trans)
    holes = trans & (~outside)
    if not np.any(holes):
        return rgba
    fill_mask = holes | (dilate_8(holes, 2) & (~outside) & (~dilate_8(outside, 1)))
    out = rgba.copy()
    fg_rgb = out[fill_mask, :3].astype(np.float32)
    fg_a = alpha[fill_mask, None]
    out[fill_mask, :3] = np.clip(
        np.round(fg_rgb * fg_a + fill_rgb * (1.0 - fg_a)), 0, 255
    ).astype(np.uint8)
    out[fill_mask, 3] = 255
    return out


SPECK_MAX_ALPHA = 0.9
SPECK_EDGE_BAND = 2
SPECK_LEGIT_GUARD = 3
SPECK_HUE_EXCESS = 40.0


def drop_chroma_specks(out_rgb: np.ndarray, alpha: np.ndarray, bg_rgb: np.ndarray) -> np.ndarray:
    """Pontos semitransparentes que ainda puxam para a cor do fundo (resíduo do chroma fora do contorno) viram transparentes."""
    d_raw = bg_rgb.astype(np.float32) - float(np.mean(bg_rgb))
    norm_d = float(np.linalg.norm(d_raw))
    if norm_d <= DOMINANT_CHANNEL_THRESHOLD:
        return alpha
    u = d_raw / norm_d
    chroma = out_rgb - out_rgb.mean(axis=-1, keepdims=True)
    hue_excess = np.sum(chroma * u, axis=-1)
    near_transparent = dilate_8(alpha <= 0.0, SPECK_EDGE_BAND)
    specks = near_transparent & (alpha > 0.0) & (alpha < SPECK_MAX_ALPHA) & (hue_excess > SPECK_HUE_EXCESS)
    if np.any(specks):
        alpha = alpha.copy()
        alpha[specks] = 0.0
    return alpha


def remove_background(
    im: Image.Image,
    bg_arg: str,
    tol: float,
    soft: float,
    holes_mode: str = "auto",
    hole_tol: float = DEFAULT_HOLE_TOL,
) -> tuple[np.ndarray, str, np.ndarray | None]:
    if bg_arg == "auto" and has_real_border_alpha(im):
        rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)
        return rgba, "alpha", None

    rgb = np.asarray(im.convert("RGB"), dtype=np.float32)
    if bg_arg == "auto":
        bg_rgb = estimate_border_bg(rgb)
    else:
        bg_rgb = np.array(parse_hex_color(bg_arg), dtype=np.float32)

    dist = np.linalg.norm(rgb - bg_rgb, axis=2)
    bg_mask = flood_fill_from_border(dist < tol)

    remove_holes = holes_mode == "remove" or (holes_mode == "auto" and is_saturated_chroma(bg_rgb))
    if remove_holes:
        hole_cand = (~bg_mask) & (dist < hole_tol)
        if np.any(hole_cand):
            bg_mask |= find_closed_holes(hole_cand, DEFAULT_MIN_HOLE_AREA)

    near_bg = dilate_8(bg_mask, DEFAULT_EDGE_BAND) & (~bg_mask)
    opaque_interior = (~bg_mask) & (~near_bg)
    fg_ref, has_ref = find_farthest_opaque(rgb, dist, opaque_interior)

    alpha = np.ones(dist.shape, dtype=np.float32)
    alpha[bg_mask] = 0.0

    band_with_ref = near_bg & has_ref
    if np.any(band_with_ref):
        fb = fg_ref[band_with_ref] - bg_rgb
        pb = rgb[band_with_ref] - bg_rgb
        denom = np.sum(fb * fb, axis=1)
        dot = np.sum(pb * fb, axis=1)
        alpha[band_with_ref] = np.where(denom > 1e-6, np.clip(dot / denom, 0.0, 1.0), 1.0)

    band_no_ref = near_bg & (~has_ref)
    if np.any(band_no_ref):
        if soft > 0:
            alpha[band_no_ref] = np.clip((dist[band_no_ref] - tol) / soft, 0.0, 1.0)
        else:
            alpha[band_no_ref] = np.where(dist[band_no_ref] >= tol, 1.0, 0.0)

    out_rgb = rgb.copy()
    semi = (alpha > 0.0) & (alpha < 1.0)
    if np.any(semi):
        a_semi = alpha[semi, None]
        out_rgb[semi] = np.clip((rgb[semi] - (1.0 - a_semi) * bg_rgb) / a_semi, 0.0, 255.0)
    out_rgb = apply_despill(out_rgb, alpha, bg_mask, bg_rgb, fg_ref)
    alpha = drop_chroma_specks(out_rgb, alpha, bg_rgb)
    alpha = drop_isolated_chroma_dots(out_rgb, alpha, bg_rgb)
    out_rgb = despill_silhouette_edge(out_rgb, alpha, bg_rgb)
    out_rgb[alpha <= 0.0] = 0.0

    rgba = np.empty((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    rgba[..., :3] = np.clip(np.round(out_rgb), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return rgba, format_hex_color(bg_rgb), bg_rgb


SPECK_MAX_PIXELS = 16
SPECK_MIN_TRANSPARENT_RING = 0.6


def drop_isolated_chroma_dots(rgb: np.ndarray, alpha: np.ndarray, bg_rgb: np.ndarray) -> np.ndarray:
    """Grupinhos opacos (até SPECK_MAX_PIXELS) com tom de fundo e cercados de transparência: farelo do chroma fora do contorno."""
    d_raw = bg_rgb.astype(np.float32) - float(np.mean(bg_rgb))
    norm_d = float(np.linalg.norm(d_raw))
    if norm_d <= DOMINANT_CHANNEL_THRESHOLD:
        return alpha
    hue_excess = np.sum((rgb - rgb.mean(axis=-1, keepdims=True)) * (d_raw / norm_d), axis=-1)
    candidates = (alpha > 0.0) & (hue_excess > SPECK_HUE_EXCESS)
    if not np.any(candidates):
        return alpha
    h, w = alpha.shape
    seen = np.zeros_like(candidates)
    alpha = alpha.copy()
    for y0, x0 in zip(*np.nonzero(candidates)):
        if seen[y0, x0]:
            continue
        stack, pts = [(y0, x0)], []
        seen[y0, x0] = True
        while stack:
            y, x = stack.pop()
            pts.append((y, x))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    ny, nx = y + dy, x + dx
                    if 0 <= ny < h and 0 <= nx < w and candidates[ny, nx] and not seen[ny, nx]:
                        seen[ny, nx] = True
                        stack.append((ny, nx))
        if len(pts) > SPECK_MAX_PIXELS:
            continue
        own = set(pts)
        ring = {(y + dy, x + dx) for y, x in pts for dy in (-1, 0, 1) for dx in (-1, 0, 1)
                if 0 <= y + dy < h and 0 <= x + dx < w and (y + dy, x + dx) not in own}
        transparent = sum(1 for y, x in ring if alpha[y, x] <= 0.0)
        if ring and transparent / len(ring) >= SPECK_MIN_TRANSPARENT_RING:
            for y, x in pts:
                alpha[y, x] = 0.0
    return alpha




def despill_silhouette_edge(rgb: np.ndarray, alpha: np.ndarray, bg_rgb: np.ndarray) -> np.ndarray:
    """Franja do chroma colada ao contorno (opaca): tira a componente da cor de fundo dos pixels a até SPECK_EDGE_BAND px da transparência."""
    d_raw = bg_rgb.astype(np.float32) - float(np.mean(bg_rgb))
    norm_d = float(np.linalg.norm(d_raw))
    if norm_d <= DOMINANT_CHANNEL_THRESHOLD:
        return rgb
    u = d_raw / norm_d
    edge = dilate_8(alpha <= 0.0, SPECK_EDGE_BAND) & (alpha > 0.0)
    hue_excess = np.sum((rgb - rgb.mean(axis=-1, keepdims=True)) * u, axis=-1)
    # Cor da arte com o mesmo tom do fundo (ex.: pimentão verde, rosa em fundo magenta) protege a borda vizinha.
    legit = (alpha >= 1.0) & (~edge) & (hue_excess > SPECK_HUE_EXCESS)
    fix = edge & (hue_excess > SPECK_HUE_EXCESS) & (~dilate_8(legit, SPECK_LEGIT_GUARD))
    if not np.any(fix):
        return rgb
    rgb = rgb.copy()
    rgb[fix] = np.clip(rgb[fix] - hue_excess[fix, None] * u, 0.0, 255.0)
    return rgb


def cmd_clean(args: argparse.Namespace) -> dict[str, Any]:
    """Limpa resíduo do chroma em PNGs JÁ recortados (não re-amostra: só pixels com tom de fundo mudam)."""
    bg_rgb = np.array(parse_hex_color(args.bg), dtype=np.float32)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    files, changed = [], {}
    for path in collect_images(args.inputs):
        rgba = np.asarray(Image.open(path).convert("RGBA"), dtype=np.uint8).copy()
        alpha = rgba[..., 3].astype(np.float32) / 255.0
        new_alpha = drop_chroma_specks(rgba[..., :3].astype(np.float32), alpha, bg_rgb)
        new_alpha = drop_isolated_chroma_dots(rgba[..., :3].astype(np.float32), new_alpha, bg_rgb)
        removed = (alpha > 0.0) & (new_alpha <= 0.0)
        rgba[removed] = 0
        fixed_rgb = despill_silhouette_edge(rgba[..., :3].astype(np.float32), new_alpha, bg_rgb)
        recolored = np.any(np.round(fixed_rgb).astype(np.uint8) != rgba[..., :3], axis=-1)
        rgba[..., :3] = np.round(fixed_rgb).astype(np.uint8)
        target = out_dir / (path.stem + ".png")
        Image.fromarray(rgba, "RGBA").save(target)
        files.append(target.name)
        if np.any(removed) or np.any(recolored):
            changed[target.name] = {"apagados": int(np.count_nonzero(removed)), "neutralizados": int(np.count_nonzero(recolored))}
    return {"dir": str(out_dir), "count": len(files), "files": files, "alterados": changed}


def compute_fringe(rgba: np.ndarray, bg_rgb: np.ndarray | None) -> float:
    if bg_rgb is None:
        return 0.0
    a = rgba[..., 3].astype(np.float32) / 255.0
    semi = (a >= 0.05) & (a <= 0.95)
    opaque = a > 0.95
    trans = a < 0.05
    border = semi | (dilate_8(trans, 1) & opaque)
    total = int(np.count_nonzero(border))
    if total == 0:
        return 0.0

    rgb_b = rgba[border, :3].astype(np.float32)
    bad = np.linalg.norm(rgb_b - bg_rgb, axis=1) < FRINGE_DIST_THRESHOLD
    dom_info = dominant_channel_info(bg_rgb)
    if dom_info is not None:
        dom, o1, o2 = dom_info
        excess = rgb_b[:, dom] - np.maximum(rgb_b[:, o1], rgb_b[:, o2])
        bad |= excess > DOMINANT_CHANNEL_THRESHOLD
    return round(int(np.count_nonzero(bad)) / total, 4)


def compute_bg_left(rgba: np.ndarray, bg_rgb: np.ndarray | None, hole_tol: float) -> float:
    if bg_rgb is None:
        return 0.0
    opaque = rgba[..., 3] > 242
    total = int(np.count_nonzero(opaque))
    if total == 0:
        return 0.0
    dist = np.linalg.norm(rgba[opaque, :3].astype(np.float32) - bg_rgb, axis=1)
    left = int(np.count_nonzero(dist < hole_tol))
    return round(left / total, 4)


def resize_premultiplied(rgba: np.ndarray, new_w: int, new_h: int) -> np.ndarray:
    h, w, _ = rgba.shape
    if w == new_w and h == new_h:
        return rgba
    alpha_f = rgba[..., 3].astype(np.float32) / 255.0
    channels = [rgba[..., c].astype(np.float32) * alpha_f for c in range(3)]
    channels.append(alpha_f)

    resized = [
        np.asarray(
            Image.fromarray(ch, mode="F").resize((new_w, new_h), Image.Resampling.LANCZOS),
            dtype=np.float32,
        )
        for ch in channels
    ]
    a_out = np.clip(resized[3], 0.0, 1.0)
    out = np.zeros((new_h, new_w, 4), dtype=np.uint8)
    nonzero = a_out > (0.5 / 255.0)
    for c in range(3):
        ch_out = np.zeros((new_h, new_w), dtype=np.float32)
        ch_out[nonzero] = np.clip(resized[c][nonzero] / a_out[nonzero], 0.0, 255.0)
        out[..., c] = np.clip(np.round(ch_out), 0, 255).astype(np.uint8)
    out[..., 3] = np.clip(np.round(a_out * 255.0), 0, 255).astype(np.uint8)
    return out


def remove_small_islands(
    rgba: np.ndarray,
    min_island: float,
    dist_frac: float = DEFAULT_ISLAND_DIST_FRAC,
) -> tuple[np.ndarray, int]:
    """Remove tiny disconnected alpha>0.5 components far from the largest component."""
    if min_island <= 0.0:
        return rgba, 0
    fg = rgba[..., 3] > 127
    ys_all, xs_all = np.where(fg)
    if len(ys_all) == 0:
        return rgba, 0

    bx0, bx1 = int(xs_all.min()), int(xs_all.max()) + 1
    by0, by1 = int(ys_all.min()), int(ys_all.max()) + 1
    bw, bh = bx1 - bx0, by1 - by0
    bbox_area = bw * bh
    min_px = min_island * bbox_area
    dist_thresh = dist_frac * max(bw, bh)

    h, w = fg.shape
    visited = np.zeros((h, w), dtype=bool)
    neighbors = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
    comps: list[tuple[list[int], list[int], tuple[int, int, int, int]]] = []

    for sy0, sx0 in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy0, sx0]:
            continue
        visited[sy0, sx0] = True
        q: deque[tuple[int, int]] = deque([(sy0, sx0)])
        cys: list[int] = [sy0]
        cxs: list[int] = [sx0]
        min_x = max_x = sx0
        min_y = max_y = sy0
        while q:
            cy, cx = q.popleft()
            for dy, dx in neighbors:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
                    cys.append(ny)
                    cxs.append(nx)
                    if nx < min_x:
                        min_x = nx
                    elif nx > max_x:
                        max_x = nx
                    if ny < min_y:
                        min_y = ny
                    elif ny > max_y:
                        max_y = ny
        comps.append((cys, cxs, (min_x, min_y, max_x + 1, max_y + 1)))

    if len(comps) <= 1:
        return rgba, 0

    largest_idx = max(range(len(comps)), key=lambda i: len(comps[i][0]))
    l_ys, l_xs, l_box = comps[largest_idx]
    largest_mask = np.zeros((h, w), dtype=bool)
    largest_mask[l_ys, l_xs] = True
    r_pad = int(math.ceil(dist_thresh))

    removed_mask = np.zeros((h, w), dtype=bool)
    removed_count = 0
    for idx, (cys, cxs, cbox) in enumerate(comps):
        if idx == largest_idx or len(cys) >= min_px:
            continue
        if bbox_gap_distance(cbox, l_box) > dist_thresh:
            far = True
        else:
            wx0 = max(0, cbox[0] - r_pad)
            wy0 = max(0, cbox[1] - r_pad)
            wx1 = min(w, cbox[2] + r_pad)
            wy1 = min(h, cbox[3] + r_pad)
            near_ly, near_lx = np.where(largest_mask[wy0:wy1, wx0:wx1])
            if len(near_ly) == 0:
                far = True
            else:
                ly_arr = (near_ly + wy0).astype(np.float32)
                lx_arr = (near_lx + wx0).astype(np.float32)
                cy_arr = np.array(cys, dtype=np.float32)
                cx_arr = np.array(cxs, dtype=np.float32)
                d2 = (cy_arr[:, None] - ly_arr[None, :]) ** 2 + (cx_arr[:, None] - lx_arr[None, :]) ** 2
                far = float(math.sqrt(float(d2.min()))) > dist_thresh
        if far:
            removed_mask[cys, cxs] = True
            removed_count += 1

    if removed_count == 0:
        return rgba, 0

    out = rgba.copy()
    kept_fg = fg & (~removed_mask)
    halo = dilate_8(removed_mask, 2) & (~fg) & (~dilate_8(kept_fg, 2))
    out[removed_mask | halo] = 0
    return out, removed_count


def strip_foreign_components(
    rgba: np.ndarray,
    bbox: tuple[int, int, int, int],
    other_bboxes: list[tuple[int, int, int, int]],
    dist_frac: float = DEFAULT_ISLAND_DIST_FRAC,
) -> np.ndarray:
    """Zero out disconnected components in crop that belong to overlapping neighbor bboxes."""
    overlapping = [ob for ob in other_bboxes if bboxes_overlap(bbox, ob)]
    if not overlapping:
        return rgba
    fg = rgba[..., 3] > 127
    ys_all, xs_all = np.where(fg)
    if len(ys_all) == 0:
        return rgba
    h, w = fg.shape
    visited = np.zeros((h, w), dtype=bool)
    neighbors = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
    comps: list[tuple[list[int], list[int], tuple[int, int, int, int]]] = []
    for sy0, sx0 in zip(ys_all.tolist(), xs_all.tolist()):
        if visited[sy0, sx0]:
            continue
        visited[sy0, sx0] = True
        q: deque[tuple[int, int]] = deque([(sy0, sx0)])
        cys: list[int] = [sy0]
        cxs: list[int] = [sx0]
        min_x = max_x = sx0
        min_y = max_y = sy0
        while q:
            cy, cx = q.popleft()
            for dy, dx in neighbors:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < h and 0 <= nx < w and fg[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))
                    cys.append(ny)
                    cxs.append(nx)
                    if nx < min_x:
                        min_x = nx
                    elif nx > max_x:
                        max_x = nx
                    if ny < min_y:
                        min_y = ny
                    elif ny > max_y:
                        max_y = ny
        comps.append((cys, cxs, (min_x, min_y, max_x + 1, max_y + 1)))

    if len(comps) <= 1:
        return rgba

    largest_idx = max(range(len(comps)), key=lambda i: len(comps[i][0]))
    l_ys, l_xs, l_box = comps[largest_idx]
    largest_mask = np.zeros((h, w), dtype=bool)
    largest_mask[l_ys, l_xs] = True
    dist_thresh = dist_frac * max(w, h)
    r_pad = int(math.ceil(dist_thresh))
    x0, y0 = bbox[0], bbox[1]
    removed_mask = np.zeros((h, w), dtype=bool)
    changed = False
    for idx, (cys, cxs, cbox) in enumerate(comps):
        if idx == largest_idx:
            continue
        full_cbox = (x0 + cbox[0], y0 + cbox[1], x0 + cbox[2], y0 + cbox[3])
        if not any(bboxes_overlap(full_cbox, ob) for ob in overlapping):
            continue
        if bbox_gap_distance(cbox, l_box) > dist_thresh:
            far = True
        else:
            wx0 = max(0, cbox[0] - r_pad)
            wy0 = max(0, cbox[1] - r_pad)
            wx1 = min(w, cbox[2] + r_pad)
            wy1 = min(h, cbox[3] + r_pad)
            near_ly, near_lx = np.where(largest_mask[wy0:wy1, wx0:wx1])
            if len(near_ly) == 0:
                far = True
            else:
                ly_arr = (near_ly + wy0).astype(np.float32)
                lx_arr = (near_lx + wx0).astype(np.float32)
                cy_arr = np.array(cys, dtype=np.float32)
                cx_arr = np.array(cxs, dtype=np.float32)
                d2 = (cy_arr[:, None] - ly_arr[None, :]) ** 2 + (cx_arr[:, None] - lx_arr[None, :]) ** 2
                far = float(math.sqrt(float(d2.min()))) > dist_thresh
        if far:
            removed_mask[cys, cxs] = True
            changed = True

    if not changed:
        return rgba
    out = rgba.copy()
    kept_fg = fg & (~removed_mask)
    halo = dilate_8(removed_mask, 2) & (~fg) & (~dilate_8(kept_fg, 2))
    out[removed_mask | halo] = 0
    return out


def trim_alpha_bbox(rgba: np.ndarray) -> np.ndarray:
    """Trim transparent margins around opaque pixels (alpha > 127)."""
    ys, xs = np.where(rgba[..., 3] > 127)
    if len(ys) > 0:
        return rgba[int(ys.min()) : int(ys.max()) + 1, int(xs.min()) : int(xs.max()) + 1]
    return rgba


def compute_area_scales(
    crops: list[np.ndarray], pad: float, square: bool, size: int
) -> list[float]:
    """Compute per-item scale_rel <= 1.0 so opaque area matches the set median."""
    scale_rels = [1.0] * len(crops)
    if not crops:
        return scale_rels
    fracs: list[float] = []
    for crop_rgba in crops:
        oh, ow, _ = crop_rgba.shape
        opaque_px = int(np.count_nonzero(crop_rgba[..., 3] > 127))
        pad_px = int(round(pad * max(ow, oh)))
        cw = ow + 2 * pad_px
        ch = oh + 2 * pad_px
        canvas_w_nat = max(cw, ch) if square else cw
        canvas_h_nat = max(cw, ch) if square else ch
        s_bbox = (size / max(canvas_w_nat, canvas_h_nat)) if size > 0 else 1.0
        final_cw = max(1, int(round(canvas_w_nat * s_bbox)))
        final_ch = max(1, int(round(canvas_h_nat * s_bbox)))
        fracs.append((opaque_px * (s_bbox ** 2)) / (final_cw * final_ch))
    nonzero_fracs = [f for f in fracs if f > 0.0]
    if nonzero_fracs:
        target_frac = float(np.median(nonzero_fracs))
        for i, f in enumerate(fracs):
            if f > 0.0:
                scale_rels[i] = min(1.0, math.sqrt(target_frac / f))
    return scale_rels


def crop_pad_square_resize(
    rgba: np.ndarray,
    bbox: tuple[int, int, int, int],
    pad_frac: float,
    square: bool,
    target_size: int,
    anchor: str = "center",
    scale_rel: float = 1.0,
    pad_rgb: tuple[int, int, int] | None = None,
) -> np.ndarray:
    x0, y0, x1, y1 = bbox
    crop = rgba[y0:y1, x0:x1]
    oh, ow, _ = crop.shape
    pad_px = int(round(pad_frac * max(ow, oh)))
    cw = ow + 2 * pad_px
    ch = oh + 2 * pad_px
    fill_px = np.array([pad_rgb[0], pad_rgb[1], pad_rgb[2], 255], dtype=np.uint8) if pad_rgb is not None else None

    def make_canvas(height: int, width: int) -> np.ndarray:
        if fill_px is None:
            return np.zeros((height, width, 4), dtype=np.uint8)
        canvas = np.empty((height, width, 4), dtype=np.uint8)
        canvas[:, :] = fill_px
        return canvas

    if scale_rel < 1.0 - 1e-6:
        canvas_w_nat = max(cw, ch) if square else cw
        canvas_h_nat = max(cw, ch) if square else ch
        s_bbox = (target_size / max(canvas_w_nat, canvas_h_nat)) if target_size > 0 else 1.0
        final_cw = max(1, int(round(canvas_w_nat * s_bbox)))
        final_ch = max(1, int(round(canvas_h_nat * s_bbox)))
        s_area = s_bbox * scale_rel
        nw = max(1, int(round(ow * s_area)))
        nh = max(1, int(round(oh * s_area)))
        resized = resize_premultiplied(crop, nw, nh)
        canvas = make_canvas(final_ch, final_cw)
        ox = max(0, (final_cw - nw) // 2)
        if anchor == "bottom":
            pad_bottom = int(round(pad_px * s_bbox))
            oy = max(0, final_ch - nh - pad_bottom)
        else:
            oy = max(0, (final_ch - nh) // 2)
        rw = min(nw, final_cw - ox)
        rh = min(nh, final_ch - oy)
        canvas[oy : oy + rh, ox : ox + rw] = resized[:rh, :rw]
        return canvas

    if pad_px > 0:
        padded = make_canvas(oh + 2 * pad_px, ow + 2 * pad_px)
        padded[pad_px : pad_px + oh, pad_px : pad_px + ow] = crop
        crop = padded

    ch, cw, _ = crop.shape
    if square and cw != ch:
        side = max(cw, ch)
        canvas = make_canvas(side, side)
        ox = (side - cw) // 2
        oy = (side - ch) if anchor == "bottom" else (side - ch) // 2
        canvas[oy : oy + ch, ox : ox + cw] = crop
        crop = canvas
        ch, cw = side, side

    if target_size > 0:
        scale = target_size / max(cw, ch)
        nw = max(1, int(round(cw * scale)))
        nh = max(1, int(round(ch * scale)))
        crop = resize_premultiplied(crop, nw, nh)
    return crop


def connected_components_bboxes(fg: np.ndarray) -> list[tuple[int, int, int, int]]:
    h, w = fg.shape
    max_dim = max(h, w)
    if max_dim > DEFAULT_LABEL_SCALE_MAX:
        scale = DEFAULT_LABEL_SCALE_MAX / max_dim
        sw = max(1, int(round(w * scale)))
        sh = max(1, int(round(h * scale)))
        small = (
            np.asarray(
                Image.fromarray(fg.astype(np.uint8) * 255, mode="L").resize(
                    (sw, sh), Image.Resampling.BOX
                ),
                dtype=np.uint8,
            )
            > 0
        )
    else:
        sw, sh = w, h
        small = fg

    visited = np.zeros((sh, sw), dtype=bool)
    bboxes: list[tuple[int, int, int, int]] = []
    neighbors = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))

    ys, xs = np.where(small)
    for sy0, sx0 in zip(ys.tolist(), xs.tolist()):
        if visited[sy0, sx0]:
            continue
        visited[sy0, sx0] = True
        q: deque[tuple[int, int]] = deque([(sy0, sx0)])
        min_x = max_x = sx0
        min_y = max_y = sy0
        while q:
            cy, cx = q.popleft()
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            for dy, dx in neighbors:
                ny, nx = cy + dy, cx + dx
                if 0 <= ny < sh and 0 <= nx < sw and small[ny, nx] and not visited[ny, nx]:
                    visited[ny, nx] = True
                    q.append((ny, nx))

        x0 = max(0, int(math.floor(min_x * w / sw)))
        y0 = max(0, int(math.floor(min_y * h / sh)))
        x1 = min(w, int(math.ceil((max_x + 1) * w / sw)))
        y1 = min(h, int(math.ceil((max_y + 1) * h / sh)))
        sub_ys, sub_xs = np.where(fg[y0:y1, x0:x1])
        if len(sub_ys) > 0:
            bboxes.append(
                (
                    x0 + int(sub_xs.min()),
                    y0 + int(sub_ys.min()),
                    x0 + int(sub_xs.max()) + 1,
                    y0 + int(sub_ys.max()) + 1,
                )
            )
    return bboxes


def bboxes_overlap(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def bbox_gap_distance(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    dx = max(0, max(a[0], b[0]) - min(a[2], b[2]))
    dy = max(0, max(a[1], b[1]) - min(a[3], b[3]))
    return math.hypot(dx, dy)


def merge_nearby_bboxes(
    bboxes: list[tuple[int, int, int, int]],
    max_dist: float,
) -> list[tuple[int, int, int, int]]:
    if max_dist <= 0.0:
        return list(bboxes)
    boxes = list(bboxes)
    changed = True
    while changed:
        changed = False
        merged: list[tuple[int, int, int, int]] = []
        used = [False] * len(boxes)
        for i in range(len(boxes)):
            if used[i]:
                continue
            cur = boxes[i]
            used[i] = True
            for j in range(i + 1, len(boxes)):
                if not used[j] and (
                    bboxes_overlap(cur, boxes[j]) or bbox_gap_distance(cur, boxes[j]) < max_dist
                ):
                    b = boxes[j]
                    cur = (min(cur[0], b[0]), min(cur[1], b[1]), max(cur[2], b[2]), max(cur[3], b[3]))
                    used[j] = True
                    changed = True
            merged.append(cur)
        boxes = merged
    return boxes


def sort_reading_order(
    items: list[tuple[tuple[int, int, int, int], bool]],
) -> list[tuple[tuple[int, int, int, int], bool]]:
    if not items:
        return items
    heights = [b[3] - b[1] for b, _ in items]
    row_tol = float(np.median(heights)) * 0.5
    sorted_y = sorted(items, key=lambda it: (it[0][1] + it[0][3]) * 0.5)

    rows: list[list[tuple[tuple[int, int, int, int], bool]]] = []
    row_cy = (sorted_y[0][0][1] + sorted_y[0][0][3]) * 0.5
    current_row: list[tuple[tuple[int, int, int, int], bool]] = []
    for item in sorted_y:
        cy = (item[0][1] + item[0][3]) * 0.5
        if not current_row or abs(cy - row_cy) <= row_tol:
            current_row.append(item)
            row_cy = sum((x[0][1] + x[0][3]) * 0.5 for x in current_row) / len(current_row)
        else:
            rows.append(current_row)
            current_row = [item]
            row_cy = cy
    if current_row:
        rows.append(current_row)

    ordered: list[tuple[tuple[int, int, int, int], bool]] = []
    for row in rows:
        row.sort(key=lambda it: (it[0][0] + it[0][2]) * 0.5)
        ordered.extend(row)
    return ordered


def select_auto_items(
    raw_boxes: list[tuple[int, int, int, int]],
    w: int,
    h: int,
    merge_frac: float,
    min_area: float,
    stats: dict[str, int] | None = None,
) -> list[tuple[tuple[int, int, int, int], bool]]:
    merged = merge_nearby_bboxes(raw_boxes, merge_frac * max(w, h))
    min_px_area = min_area * (w * h)
    anchors: list[tuple[int, int, int, int]] = []
    small: list[tuple[int, int, int, int]] = []
    for bbox in merged:
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        if area >= min_px_area:
            anchors.append(bbox)
        else:
            small.append(bbox)

    max_gap = DEFAULT_ISLAND_DIST_FRAC * max(w, h)
    islands_removed = 0
    for b in small:
        if not anchors:
            islands_removed += 1
            continue
        best_i = min(range(len(anchors)), key=lambda i: bbox_gap_distance(b, anchors[i]))
        if bbox_gap_distance(b, anchors[best_i]) > max_gap:
            islands_removed += 1
        else:
            a = anchors[best_i]
            anchors[best_i] = (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))

    if stats is not None:
        stats["islands_removed"] = stats.get("islands_removed", 0) + islands_removed

    items: list[tuple[tuple[int, int, int, int], bool]] = []
    for bbox in anchors:
        touches = bbox[0] <= 0 or bbox[1] <= 0 or bbox[2] >= w or bbox[3] >= h
        items.append((bbox, touches))
    return items


def select_grid_items(
    raw_boxes: list[tuple[int, int, int, int]],
    w: int,
    h: int,
    grid_spec: str,
    min_area: float,
    warnings: list[str],
    stats: dict[str, int] | None = None,
    names: list[str] | None = None,
    grid_info: dict[str, bool] | None = None,
) -> list[tuple[int, tuple[int, int, int, int], bool]]:
    rows, cols = parse_grid(grid_spec)
    cells: dict[tuple[int, int], list[tuple[int, int, int, int]]] = {}
    for bbox in raw_boxes:
        cx = (bbox[0] + bbox[2]) * 0.5
        cy = (bbox[1] + bbox[3]) * 0.5
        c = min(cols - 1, max(0, int(cx * cols / w)))
        r = min(rows - 1, max(0, int(cy * rows / h)))
        cells.setdefault((r, c), []).append(bbox)

    anchors: dict[tuple[int, int], tuple[int, int, int, int]] = {}
    groups: dict[tuple[int, int], list[tuple[int, int, int, int]]] = {}
    remaining: list[tuple[int, int, int, int]] = []
    for rc, group in cells.items():
        anchor = max(group, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        anchors[rc] = anchor
        groups[rc] = [anchor]
        for b in group:
            if b is not anchor:
                remaining.append(b)

    max_gap = DEFAULT_ISLAND_DIST_FRAC * max(w, h)
    islands_removed = 0
    for b in remaining:
        if not anchors:
            islands_removed += 1
            continue
        best_rc = min(anchors.keys(), key=lambda rc: bbox_gap_distance(b, anchors[rc]))
        if bbox_gap_distance(b, anchors[best_rc]) > max_gap:
            islands_removed += 1
        else:
            groups[best_rc].append(b)

    if stats is not None:
        stats["islands_removed"] = stats.get("islands_removed", 0) + islands_removed

    min_px_area = min_area * (w * h)
    items: list[tuple[int, tuple[int, int, int, int], bool]] = []
    empty_cells: set[tuple[int, int]] = set()
    for r in range(rows):
        for c in range(cols):
            cell_idx = r * cols + c
            name_hint = f" (nome {names[cell_idx]})" if names and cell_idx < len(names) else ""
            group = groups.get((r, c), [])
            if not group:
                empty_cells.add((r, c))
                warnings.append(f"celula {r + 1},{c + 1} vazia{name_hint}")
                continue
            bbox = (
                min(b[0] for b in group),
                min(b[1] for b in group),
                max(b[2] for b in group),
                max(b[3] for b in group),
            )
            if (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) < min_px_area:
                empty_cells.add((r, c))
                warnings.append(f"celula {r + 1},{c + 1} vazia{name_hint}")
                continue
            touches = bbox[0] <= 0 or bbox[1] <= 0 or bbox[2] >= w or bbox[3] >= h
            items.append((cell_idx, bbox, touches))

    if grid_info is not None:
        has_empty_row = any(all((r, c) in empty_cells for c in range(cols)) for r in range(rows))
        has_empty_col = any(all((r, c) in empty_cells for r in range(rows)) for c in range(cols))
        grid_info["has_empty_line"] = has_empty_row or has_empty_col
    return items


def resolve_grid_spec(args: argparse.Namespace) -> str:
    if args.grid:
        return args.grid
    if args.rows > 0 or args.cols > 0:
        if args.rows <= 0 or args.cols <= 0:
            raise ValueError("Use --rows e --cols juntos (valores >= 1)")
        return f"{args.rows}x{args.cols}"
    return ""


def _gutter_line_mask(lines: np.ndarray, gutter_rgb: np.ndarray | None, tol: float) -> np.ndarray:
    """Return boolean mask of rows/cols (shape (N, L, 3)) with near-zero color variance and optional gutter color match."""
    f = lines.astype(np.float32)
    is_uniform = np.var(f, axis=1).max(axis=1) <= GUTTER_VAR_MAX
    if gutter_rgb is None:
        return is_uniform
    dist = np.linalg.norm(f.mean(axis=1) - gutter_rgb, axis=1)
    return is_uniform & (dist <= tol)


def _edge_run_lengths(mask: np.ndarray) -> tuple[int, int]:
    """Count consecutive True entries from start and end of a 1D boolean mask."""
    non_gutter = np.flatnonzero(~mask)
    if len(non_gutter) == 0:
        return len(mask), 0
    start = int(non_gutter[0])
    end = len(mask) - 1 - int(non_gutter[-1])
    return start, end


def trim_uniform_gutters(
    cell_rgb: np.ndarray, gutter_rgb: np.ndarray, tol: float = DEFAULT_GUTTER_TOL
) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """Trim uniform gutter-colored margins from all 4 sides of an RGB cell."""
    ch, cw, _ = cell_rgb.shape
    row_mask = _gutter_line_mask(cell_rgb, gutter_rgb, tol)
    top, bottom = _edge_run_lengths(row_mask)
    y0, y1 = top, ch - bottom
    if y0 >= y1:
        return cell_rgb[0:0, 0:0], (0, 0, 0, 0)
    cropped_y = cell_rgb[y0:y1, :]
    col_mask = _gutter_line_mask(np.swapaxes(cropped_y, 0, 1), gutter_rgb, tol)
    left, right = _edge_run_lengths(col_mask)
    x0, x1 = left, cw - right
    if x0 >= x1:
        return cell_rgb[0:0, 0:0], (0, 0, 0, 0)
    return cell_rgb[y0:y1, x0:x1], (x0, y0, x1, y1)


def compute_gutter_left(rgb: np.ndarray) -> float:
    """Return max fraction of uniform edge band remaining on any of the 4 sides."""
    h, w, _ = rgb.shape
    if h == 0 or w == 0:
        return 0.0
    top, bottom = _edge_run_lengths(_gutter_line_mask(rgb, None, 0.0))
    left, right = _edge_run_lengths(_gutter_line_mask(np.swapaxes(rgb, 0, 1), None, 0.0))
    return round(max(top / h, bottom / h, left / w, right / w), 4)


def cmd_cut_keep_bg(args: argparse.Namespace, im: Image.Image, grid_spec: str) -> dict[str, Any]:
    """Slice an opaque sheet into equal grid cells, trim uniform gutters, and pad/resize in RGB."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w, _ = rgb.shape
    rows, cols = parse_grid(grid_spec)
    if args.bg == "auto":
        gutter_rgb = estimate_border_bg(rgb)
    else:
        gutter_rgb = np.array(parse_hex_color(args.bg), dtype=np.float32)
    pad_rgb = tuple(int(np.clip(round(float(c)), 0, 255)) for c in gutter_rgb)

    names = [n.strip() for n in args.names.split(",") if n.strip()] if args.names else []
    warnings: list[str] = []
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    file_names: list[str] = []
    sizes: set[str] = set()
    issues: list[dict[str, Any]] = []

    for r in range(rows):
        cy0 = r * h // rows
        cy1 = (r + 1) * h // rows
        for c in range(cols):
            cell_idx = r * cols + c
            cx0 = c * w // cols
            cx1 = (c + 1) * w // cols
            cell = rgb[cy0:cy1, cx0:cx1]
            trimmed, (x0, y0, x1, y1) = trim_uniform_gutters(cell, gutter_rgb, DEFAULT_GUTTER_TOL)
            if trimmed.size == 0:
                name_hint = f" (nome {names[cell_idx]})" if names and cell_idx < len(names) else ""
                warnings.append(f"celula {r + 1},{c + 1} vazia{name_hint}")
                continue

            ch, cw, _ = cell.shape
            touches = (c == 0 and x0 == 0) or (r == 0 and y0 == 0) or (c == cols - 1 and x1 == cw) or (r == rows - 1 and y1 == ch)
            gutter_left = compute_gutter_left(trimmed)

            th, tw, _ = trimmed.shape
            opaque_rgba = np.empty((th, tw, 4), dtype=np.uint8)
            opaque_rgba[..., :3] = trimmed
            opaque_rgba[..., 3] = 255
            obj_rgba = crop_pad_square_resize(
                opaque_rgba, (0, 0, tw, th), args.pad, args.square, args.size, args.anchor, 1.0, pad_rgb=pad_rgb
            )

            name = names[cell_idx] if cell_idx < len(names) else f"{cell_idx + 1:02d}"
            fname = f"{args.prefix}{name}.png"
            Image.fromarray(obj_rgba[..., :3], mode="RGB").save(out_dir / fname)
            file_names.append(fname)
            sizes.add(f"{obj_rgba.shape[1]}x{obj_rgba.shape[0]}")

            if touches or gutter_left > GUTTER_LEFT_ISSUE_THRESHOLD:
                issue: dict[str, Any] = {"file": fname}
                if touches:
                    issue["touches_edge"] = True
                if gutter_left > GUTTER_LEFT_ISSUE_THRESHOLD:
                    issue["gutter_left"] = gutter_left
                issues.append(issue)

    if names and len(file_names) != len(names):
        warnings.append(f"esperado {len(names)}, achado {len(file_names)}")

    return {
        "dir": str(out_dir),
        "count": len(file_names),
        "bg": format_hex_color(gutter_rgb),
        "size": next(iter(sizes)) if len(sizes) == 1 else "varied",
        "files": file_names,
        "issues": issues,
        "warnings": warnings,
    }


def cmd_cut(args: argparse.Namespace) -> dict[str, Any]:
    grid_spec = resolve_grid_spec(args)
    if args.keep_bg and not grid_spec:
        raise ValueError("--keep-bg exige --grid")
    im = Image.open(args.input)
    if args.keep_bg:
        return cmd_cut_keep_bg(args, im, grid_spec)
    rgba, bg_label, bg_rgb = remove_background(
        im, args.bg, args.tol, args.soft, args.holes, args.hole_tol
    )
    h, w, _ = rgba.shape
    fg = rgba[..., 3] > 127
    warnings: list[str] = []
    names = [n.strip() for n in args.names.split(",") if n.strip()] if args.names else []

    raw_boxes = connected_components_bboxes(fg)
    select_stats = {"islands_removed": 0}
    if grid_spec:
        grid_warnings: list[str] = []
        grid_info: dict[str, bool] = {}
        items = select_grid_items(
            raw_boxes, w, h, grid_spec, args.min_area, grid_warnings, select_stats, names, grid_info
        )
        if grid_warnings and names and grid_info.get("has_empty_line", False):
            auto_stats = {"islands_removed": 0}
            auto_items = select_auto_items(
                raw_boxes, w, h, args.merge, args.min_area, auto_stats
            )
            if len(auto_items) != len(names) and args.merge > 0.0:
                auto_zero_stats = {"islands_removed": 0}
                auto_zero = select_auto_items(
                    raw_boxes, w, h, 0.0, args.min_area, auto_zero_stats
                )
                if len(auto_zero) == len(names):
                    auto_items = auto_zero
                    auto_stats = auto_zero_stats
            if len(auto_items) == len(names):
                items = [
                    (i, bbox, touches)
                    for i, (bbox, touches) in enumerate(sort_reading_order(auto_items))
                ]
                select_stats = auto_stats
                warnings.append("grid parece invertido (use LINHASxCOLUNAS)")
            else:
                warnings.extend(grid_warnings)
        else:
            warnings.extend(grid_warnings)
    else:
        auto_items = select_auto_items(raw_boxes, w, h, args.merge, args.min_area, select_stats)
        if names and len(auto_items) != len(names) and args.merge > 0.0:
            zero_stats = {"islands_removed": 0}
            items_zero = select_auto_items(raw_boxes, w, h, 0.0, args.min_area, zero_stats)
            if len(items_zero) == len(names):
                auto_items = items_zero
                select_stats = zero_stats
        items = [
            (i, bbox, touches)
            for i, (bbox, touches) in enumerate(sort_reading_order(auto_items))
        ]

    if names and len(items) != len(names):
        warnings.append(f"esperado {len(names)}, achado {len(items)}")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    file_names: list[str] = []
    sizes: set[str] = set()
    issues: list[dict[str, Any]] = []
    total_islands_removed = select_stats["islands_removed"]
    prepared: list[tuple[int, np.ndarray, bool, float, float]] = []

    all_bboxes = [b for _, b, _ in items]
    for pos, (cell_idx, bbox, touches) in enumerate(items):
        x0, y0, x1, y1 = bbox
        crop_rgba = rgba[y0:y1, x0:x1]
        other_bboxes = [all_bboxes[j] for j in range(len(all_bboxes)) if j != pos]
        crop_rgba = strip_foreign_components(crop_rgba, bbox, other_bboxes)
        crop_rgba = trim_alpha_bbox(crop_rgba)
        crop_rgba, removed = remove_small_islands(crop_rgba, args.min_island)
        total_islands_removed += removed
        if removed > 0:
            crop_rgba = trim_alpha_bbox(crop_rgba)
        fringe = compute_fringe(crop_rgba, bg_rgb)
        bg_left = compute_bg_left(crop_rgba, bg_rgb, args.hole_tol)
        prepared.append((cell_idx, crop_rgba, touches, fringe, bg_left))

    if args.norm == "area" and prepared:
        scale_rels = compute_area_scales(
            [c for _, c, _, _, _ in prepared], args.pad, args.square, args.size
        )
    else:
        scale_rels = [1.0] * len(prepared)

    scale_notes: dict[str, float] = {}
    for i, (idx, crop_rgba, touches, fringe, bg_left) in enumerate(prepared):
        ch, cw, _ = crop_rgba.shape
        scale_rel = scale_rels[i]
        obj_rgba = crop_pad_square_resize(
            crop_rgba, (0, 0, cw, ch), args.pad, args.square, args.size, args.anchor, scale_rel
        )
        obj_rgba = fill_transparent_holes(obj_rgba, args.fill_holes)
        name = names[idx] if idx < len(names) else f"{idx + 1:02d}"
        fname = f"{args.prefix}{name}.png"
        out_path = out_dir / fname
        Image.fromarray(obj_rgba, mode="RGBA").save(out_path)
        file_names.append(fname)
        sizes.add(f"{obj_rgba.shape[1]}x{obj_rgba.shape[0]}")
        if abs(scale_rel - 1.0) > 0.10:
            scale_notes[fname] = round(scale_rel, 3)

        if touches or fringe >= FRINGE_ISSUE_THRESHOLD or bg_left > BG_LEFT_ISSUE_THRESHOLD:
            issue: dict[str, Any] = {"file": fname}
            if touches:
                issue["touches_edge"] = True
            if fringe >= FRINGE_ISSUE_THRESHOLD:
                issue["fringe"] = fringe
            if bg_left > BG_LEFT_ISSUE_THRESHOLD:
                issue["bg_left"] = bg_left
            issues.append(issue)

    size_str = next(iter(sizes)) if len(sizes) == 1 else "varied"
    res: dict[str, Any] = {
        "dir": str(out_dir),
        "count": len(file_names),
        "bg": bg_label,
        "size": size_str,
        "files": file_names,
        "issues": issues,
        "warnings": warnings,
    }
    notes: dict[str, Any] = {}
    if total_islands_removed > 0:
        notes["islands_removed"] = total_islands_removed
    if scale_notes:
        notes["scale"] = scale_notes
    if notes:
        res["notes"] = notes
    return res


def cmd_norm(args: argparse.Namespace) -> dict[str, Any]:
    paths = collect_images(args.inputs)
    warnings: list[str] = []
    by_name: dict[str, Path] = {}
    for p in paths:
        out_name = f"{p.stem}.png"
        if out_name in by_name:
            raise ValueError(f"Colisao de nome de saida: {out_name} ({by_name[out_name]} vs {p})")
        by_name[out_name] = p

    selected = list(by_name.items())
    crops: list[np.ndarray] = []
    all_square = True
    for _, path in selected:
        im = Image.open(path).convert("RGBA")
        if im.width != im.height:
            all_square = False
        crops.append(trim_alpha_bbox(np.array(im, dtype=np.uint8)))

    square = args.square or all_square
    if args.mode == "area":
        scale_rels = compute_area_scales(crops, args.pad, square, args.size)
    else:
        scale_rels = [1.0] * len(crops)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    file_names: list[str] = []
    sizes: set[str] = set()
    scale_notes: dict[str, float] = {}

    for (fname, _), crop_rgba, scale_rel in zip(selected, crops, scale_rels):
        ch, cw, _ = crop_rgba.shape
        obj_rgba = crop_pad_square_resize(
            crop_rgba, (0, 0, cw, ch), args.pad, square, args.size, args.anchor, scale_rel
        )
        obj_rgba = fill_transparent_holes(obj_rgba, args.fill_holes)
        Image.fromarray(obj_rgba, mode="RGBA").save(out_dir / fname)
        file_names.append(fname)
        sizes.add(f"{obj_rgba.shape[1]}x{obj_rgba.shape[0]}")
        if abs(scale_rel - 1.0) > 0.10:
            scale_notes[fname] = round(scale_rel, 3)

    size_str = next(iter(sizes)) if len(sizes) == 1 else "varied"
    res: dict[str, Any] = {
        "dir": str(out_dir),
        "count": len(file_names),
        "size": size_str,
        "files": file_names,
        "warnings": warnings,
    }
    if scale_notes:
        res["notes"] = {"scale": scale_notes}
    return res


def cmd_matte(args: argparse.Namespace) -> dict[str, Any]:
    im = Image.open(args.input)
    rgba, bg_label, bg_rgb = remove_background(
        im, args.bg, args.tol, args.soft, args.holes, args.hole_tol
    )
    rgba, islands_removed = remove_small_islands(rgba, args.min_island)
    fringe = compute_fringe(rgba, bg_rgb)
    bg_left = compute_bg_left(rgba, bg_rgb, args.hole_tol)

    if args.trim:
        ys, xs = np.where(rgba[..., 3] > 127)
        if len(ys) > 0:
            bbox = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
            rgba = crop_pad_square_resize(rgba, bbox, args.pad, False, args.size or 0)
    elif args.size and args.size > 0:
        h, w, _ = rgba.shape
        scale = args.size / max(w, h)
        rgba = resize_premultiplied(rgba, max(1, int(round(w * scale))), max(1, int(round(h * scale))))

    rgba = fill_transparent_holes(rgba, args.fill_holes)
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgba, mode="RGBA").save(out_path)
    res: dict[str, Any] = {
        "file": str(out_path),
        "size": f"{rgba.shape[1]}x{rgba.shape[0]}",
        "bg": bg_label,
        "fringe": fringe,
        "bg_left": bg_left,
    }
    if islands_removed > 0:
        res["notes"] = {"islands_removed": islands_removed}
    return res


def make_checkerboard(w: int, h: int, tile: int = DEFAULT_CHECKER_TILE) -> Image.Image:
    yy, xx = np.indices((h, w))
    grid = ((xx // tile) + (yy // tile)) % 2
    arr = np.empty((h, w, 4), dtype=np.uint8)
    arr[grid == 0] = (204, 204, 204, 255)
    arr[grid == 1] = (153, 153, 153, 255)
    return Image.fromarray(arr, mode="RGBA")


def collect_images(inputs: list[str]) -> list[Path]:
    paths: list[Path] = []
    for raw in inputs:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in IMAGE_EXTENSIONS:
                    paths.append(child)
        elif p.is_file():
            paths.append(p)
        else:
            raise FileNotFoundError(f"Input not found: {raw}")
    if not paths:
        raise ValueError("No images found in inputs")
    return paths


def cmd_contact(args: argparse.Namespace) -> dict[str, Any]:
    paths = collect_images(args.inputs)
    cols = max(1, args.cols)
    rows = math.ceil(len(paths) / cols)
    cell = args.cell
    label_h = DEFAULT_LABEL_HEIGHT if args.labels else 0
    canvas_w = cols * cell
    canvas_h = rows * (cell + label_h)

    if args.bg == "checker":
        canvas = make_checkerboard(canvas_w, canvas_h)
        text_color = (20, 20, 20, 255)
    else:
        r, g, b = parse_hex_color(args.bg)
        canvas = Image.new("RGBA", (canvas_w, canvas_h), (r, g, b, 255))
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        text_color = (20, 20, 20, 255) if lum > 128 else (240, 240, 240, 255)

    draw = ImageDraw.Draw(canvas) if args.labels else None
    font = ImageFont.load_default(size=DEFAULT_LABEL_FONT_SIZE) if args.labels else None

    for idx, p in enumerate(paths):
        r_idx, c_idx = divmod(idx, cols)
        ox = c_idx * cell
        oy = r_idx * (cell + label_h)

        src = np.asarray(Image.open(p).convert("RGBA"), dtype=np.uint8)
        sh, sw, _ = src.shape
        scale = min(cell / sw, cell / sh)
        nw = max(1, int(round(sw * scale)))
        nh = max(1, int(round(sh * scale)))
        resized = Image.fromarray(resize_premultiplied(src, nw, nh), mode="RGBA")
        px = ox + (cell - nw) // 2
        py = oy + (cell - nh) // 2
        canvas.alpha_composite(resized, (px, py))

        if draw is not None and font is not None:
            if args.bg == "checker":
                draw.rectangle([ox, oy + cell, ox + cell, oy + cell + label_h], fill=(240, 240, 240, 230))
            draw.text(
                (ox + cell // 2, oy + cell + label_h // 2),
                p.stem,
                fill=text_color,
                font=font,
                anchor="mm",
            )

    out_path = Path(args.out)
    if out_path.suffix.lower() != ".png":
        out_path = out_path.with_suffix(".png")
    resolved_inputs = {p.resolve() for p in paths}
    if out_path.resolve() in resolved_inputs:
        raise ValueError(f"Colisao de saida com entrada: {out_path}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return {"file": str(out_path), "size": f"{canvas_w}x{canvas_h}", "count": len(paths)}


def cmd_fit(args: argparse.Namespace) -> dict[str, Any]:
    target_w, target_h = parse_wh(args.size)
    src = np.asarray(Image.open(args.input).convert("RGBA"), dtype=np.uint8)
    sh, sw, _ = src.shape

    if args.mode == "cover":
        scale = max(target_w / sw, target_h / sh)
        nw = max(1, int(round(sw * scale)))
        nh = max(1, int(round(sh * scale)))
        resized = resize_premultiplied(src, nw, nh)
        x0 = (nw - target_w) // 2
        y0 = (nh - target_h) // 2
        cropped = Image.fromarray(resized[y0 : y0 + target_h, x0 : x0 + target_w], mode="RGBA")
        if args.bg == "transparent":
            out_im = cropped
        else:
            r, g, b = parse_hex_color(args.bg)
            out_im = Image.new("RGBA", (target_w, target_h), (r, g, b, 255))
            out_im.alpha_composite(cropped, (0, 0))
    else:
        scale = min(target_w / sw, target_h / sh)
        nw = max(1, int(round(sw * scale)))
        nh = max(1, int(round(sh * scale)))
        resized = Image.fromarray(resize_premultiplied(src, nw, nh), mode="RGBA")
        if args.bg == "transparent":
            bg_rgba = (0, 0, 0, 0)
        else:
            r, g, b = parse_hex_color(args.bg)
            bg_rgba = (r, g, b, 255)
        out_im = Image.new("RGBA", (target_w, target_h), bg_rgba)
        out_im.alpha_composite(resized, ((target_w - nw) // 2, (target_h - nh) // 2))

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(out_path)
    return {"file": str(out_path), "size": f"{target_w}x{target_h}"}


def kmeans_numpy(pixels: np.ndarray, k: int, max_iter: int = 20) -> list[tuple[np.ndarray, float]]:
    n = len(pixels)
    if n == 0:
        return []
    k = max(1, min(k, n))
    if n > 20000:
        step = n // 20000
        sample = pixels[::step]
    else:
        sample = pixels
    rng = np.random.default_rng(42)
    idx = rng.choice(len(sample), size=k, replace=False)
    centers = sample[idx].astype(np.float32)
    for _ in range(max_iter):
        dists = np.sum((sample[:, None, :] - centers[None, :, :]) ** 2, axis=2)
        labels = np.argmin(dists, axis=1)
        new_centers = centers.copy()
        for c in range(k):
            mask = labels == c
            if np.any(mask):
                new_centers[c] = sample[mask].mean(axis=0)
        if np.allclose(new_centers, centers, atol=0.5):
            centers = new_centers
            break
        centers = new_centers
    dists_all = np.sum((sample[:, None, :] - centers[None, :, :]) ** 2, axis=2)
    labels_all = np.argmin(dists_all, axis=1)
    total = float(len(sample))
    clusters = []
    for c in range(k):
        cnt = int(np.count_nonzero(labels_all == c))
        if cnt > 0:
            clusters.append((centers[c], cnt / total))
    clusters.sort(key=lambda item: item[1], reverse=True)
    return clusters


def load_snap_tokens(snap_arg: str, snap_file: str) -> tuple[list[str], dict[str, str]]:
    tokens: list[str] = []
    edge_map: dict[str, str] = {}
    if snap_file:
        data = json.loads(Path(snap_file).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            for k, v in data.items():
                key = format_hex_color(np.array(parse_hex_color(str(k)), dtype=np.float32))
                val = format_hex_color(np.array(parse_hex_color(str(v)), dtype=np.float32))
                tokens.append(key)
                edge_map[key] = val
        elif isinstance(data, list):
            for item in data:
                tokens.append(format_hex_color(np.array(parse_hex_color(str(item)), dtype=np.float32)))
        else:
            raise ValueError("Invalid --snap-file JSON: expected list or object")
    if snap_arg:
        for part in snap_arg.split(","):
            s = part.strip()
            if s:
                tokens.append(format_hex_color(np.array(parse_hex_color(s), dtype=np.float32)))
    return tokens, edge_map


def snap_palette_token(
    clusters: list[tuple[np.ndarray, float]],
    tokens: list[str],
    edge_map: dict[str, str],
) -> tuple[str, str | None]:
    sat_candidates: list[tuple[float, float]] = []
    for rgb, frac in clusters:
        r, g, b = float(rgb[0]) / 255.0, float(rgb[1]) / 255.0, float(rgb[2]) / 255.0
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        if frac > 0.08 and s > 0.45 and v > 0.55:
            sat_candidates.append((frac * s, h))

    tok_hsv: list[tuple[str, float, float, float, float]] = []
    for tok in tokens:
        tr, tg, tb = parse_hex_color(tok)
        th, ts, tv = colorsys.rgb_to_hsv(tr / 255.0, tg / 255.0, tb / 255.0)
        lum = 0.299 * tr + 0.587 * tg + 0.114 * tb
        tok_hsv.append((tok, th, ts, tv, lum))

    if sat_candidates:
        _, target_h = max(sat_candidates, key=lambda x: x[0])
        chromatic = [t for t in tok_hsv if t[2] > 0.15]
        pool = chromatic if chromatic else tok_hsv
        best_tok = min(
            pool,
            key=lambda t: min(abs(target_h - t[1]), 1.0 - abs(target_h - t[1])),
        )[0]
    else:
        best_tok = max(tok_hsv, key=lambda t: (t[4], -t[2]))[0]

    return best_tok, edge_map.get(best_tok)


def analyze_palette(
    path: Path,
    k: int,
    snap_tokens: list[str] | None = None,
    edge_map: dict[str, str] | None = None,
) -> dict[str, Any]:
    rgba = np.asarray(Image.open(path).convert("RGBA"), dtype=np.uint8)
    opaque = rgba[..., 3] > 229
    rgb = rgba[..., :3].astype(np.float32)
    lum = (0.299 * rgb[..., 0] + 0.587 * rgb[..., 1] + 0.114 * rgb[..., 2]) / 255.0

    valid = opaque & (lum >= 0.15) & (lum <= 0.92)
    pts = rgb[valid]
    if len(pts) == 0:
        pts = rgb[opaque]
    clusters = kmeans_numpy(pts, k)
    colors = [[format_hex_color(c), round(frac, 3)] for c, frac in clusters]
    dominant = colors[0][0] if colors else "#000000"

    pad_opaque = np.pad(opaque, 1, mode="constant", constant_values=False)
    ring_6 = dilate_8(~pad_opaque, 6)[1:-1, 1:-1] & opaque
    dark_ring = ring_6 & (lum < 0.35)
    if np.any(dark_ring):
        outline = format_hex_color(rgb[dark_ring].mean(axis=0))
    elif np.any(ring_6):
        ring_rgb = rgb[ring_6]
        ring_lum = lum[ring_6]
        cutoff = float(np.quantile(ring_lum, 0.25))
        outline = format_hex_color(ring_rgb[ring_lum <= cutoff].mean(axis=0))
    else:
        outline = "#000000"

    out: dict[str, Any] = {
        "file": path.name,
        "colors": colors,
        "dominant": dominant,
        "outline": outline,
    }
    if snap_tokens:
        snap_tok, snap_edge = snap_palette_token(clusters, snap_tokens, edge_map or {})
        out["snap"] = snap_tok
        if snap_edge is not None:
            out["snap_edge"] = snap_edge
    return out


def cmd_palette(args: argparse.Namespace) -> dict[str, Any]:
    snap_tokens, edge_map = load_snap_tokens(args.snap, args.snap_file)
    if len(args.inputs) == 1 and Path(args.inputs[0]).is_file():
        return analyze_palette(Path(args.inputs[0]), args.k, snap_tokens, edge_map)
    paths = collect_images(args.inputs)
    first = Path(args.inputs[0])
    dir_label = str(first) if first.is_dir() else str(paths[0].parent)
    items = {}
    for p in paths:
        info = analyze_palette(p, args.k, snap_tokens, edge_map)
        item: dict[str, Any] = {"dominant": info["dominant"], "outline": info["outline"]}
        if "snap" in info:
            item["snap"] = info["snap"]
        if "snap_edge" in info:
            item["snap_edge"] = info["snap_edge"]
        items[p.stem] = item
    return {"dir": dir_label, "items": items}


class _JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        raise ValueError(message)


def build_parser() -> argparse.ArgumentParser:
    parser = _JsonArgumentParser(prog="imgtool.py")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=_JsonArgumentParser)

    p_cut = sub.add_parser("cut")
    p_cut.add_argument("input")
    p_cut.add_argument("--out", required=True)
    p_cut.add_argument("--names", default="")
    p_cut.add_argument("--grid", default="")
    p_cut.add_argument("--rows", type=int, default=0)
    p_cut.add_argument("--cols", type=int, default=0)
    p_cut.add_argument("--bg", default="auto")
    p_cut.add_argument("--tol", type=float, default=DEFAULT_TOL)
    p_cut.add_argument("--hole-tol", type=float, default=DEFAULT_HOLE_TOL)
    p_cut.add_argument("--holes", choices=("auto", "keep", "remove"), default="auto")
    p_cut.add_argument("--soft", type=float, default=DEFAULT_SOFT)
    p_cut.add_argument("--pad", type=float, default=DEFAULT_PAD)
    p_cut.add_argument("--size", type=int, default=DEFAULT_SIZE)
    p_cut.add_argument("--square", action="store_true")
    p_cut.add_argument("--min-area", type=float, default=DEFAULT_MIN_AREA)
    p_cut.add_argument("--min-island", type=float, default=DEFAULT_MIN_ISLAND)
    p_cut.add_argument("--merge", type=float, default=DEFAULT_MERGE)
    p_cut.add_argument("--anchor", choices=("center", "bottom"), default="center")
    p_cut.add_argument("--norm", choices=("bbox", "area"), default="bbox")
    p_cut.add_argument("--prefix", default="")
    p_cut.add_argument("--fill-holes", default="")
    p_cut.add_argument("--keep-bg", action="store_true")

    p_norm = sub.add_parser("norm")
    p_norm.add_argument("inputs", nargs="+")
    p_norm.add_argument("--out", required=True)
    p_norm.add_argument("--mode", choices=("area", "bbox"), default="area")
    p_norm.add_argument("--size", type=int, default=DEFAULT_SIZE)
    p_norm.add_argument("--anchor", choices=("center", "bottom"), default="center")
    p_norm.add_argument("--pad", type=float, default=0.02)
    p_norm.add_argument("--square", action="store_true")
    p_norm.add_argument("--fill-holes", default="")

    p_matte = sub.add_parser("matte")
    p_matte.add_argument("input")
    p_matte.add_argument("output")
    p_matte.add_argument("--bg", default="auto")
    p_matte.add_argument("--tol", type=float, default=DEFAULT_TOL)
    p_matte.add_argument("--hole-tol", type=float, default=DEFAULT_HOLE_TOL)
    p_matte.add_argument("--holes", choices=("auto", "keep", "remove"), default="auto")
    p_matte.add_argument("--soft", type=float, default=DEFAULT_SOFT)
    p_matte.add_argument("--trim", action="store_true")
    p_matte.add_argument("--pad", type=float, default=DEFAULT_PAD)
    p_matte.add_argument("--size", type=int, default=0)
    p_matte.add_argument("--min-island", type=float, default=DEFAULT_MIN_ISLAND)
    p_matte.add_argument("--fill-holes", default="")

    p_contact = sub.add_parser("contact")
    p_contact.add_argument("inputs", nargs="+")
    p_contact.add_argument("--out", required=True)
    p_contact.add_argument("--cols", type=int, default=DEFAULT_CONTACT_COLS)
    p_contact.add_argument("--cell", type=int, default=DEFAULT_CONTACT_CELL)
    p_contact.add_argument("--bg", default="checker")
    p_contact.add_argument("--labels", action="store_true")

    p_fit = sub.add_parser("fit")
    p_fit.add_argument("input")
    p_fit.add_argument("output")
    p_fit.add_argument("--size", required=True)
    p_fit.add_argument("--mode", choices=("cover", "contain"), default="contain")
    p_fit.add_argument("--bg", default="transparent")

    p_clean = sub.add_parser("clean")
    p_clean.add_argument("inputs", nargs="+")
    p_clean.add_argument("--out", required=True)
    p_clean.add_argument("--bg", required=True)

    p_palette = sub.add_parser("palette")
    p_palette.add_argument("inputs", nargs="+")
    p_palette.add_argument("--k", type=int, default=4)
    p_palette.add_argument("--snap", default="")
    p_palette.add_argument("--snap-file", default="")

    return parser


def main() -> int:
    try:
        parser = build_parser()
        args = parser.parse_args()
        handlers = {
            "cut": cmd_cut,
            "norm": cmd_norm,
            "matte": cmd_matte,
            "contact": cmd_contact,
            "fit": cmd_fit,
            "palette": cmd_palette,
            "clean": cmd_clean,
        }
        result = handlers[args.command](args)
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 1
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
