"""Nhập mẫu thiết kế đã xuất PNG (ẩn chữ) thành template dùng với render.py ("template": "<tên>").

Mỗi khung mẫu: tự tìm các màn hình điện thoại (vùng phẳng hình chữ nhật bo góc: tối trơn hoặc trắng kẻ lưới),
khớp hình chữ nhật xoay (tâm, rộng, cao, góc) kể cả máy bị cắt mép, lưu mặt nạ màn hình (giữ lại vật trang
trí nằm đè lên màn hình, tai thỏ / dynamic island), và vùng trống để đặt chữ.

Cách dùng:
  python import_templates.py <tên> <ảnh_nhóm_hoặc_khung.png>... [--frame-w 1290 --gap 180] [--skip 6]
  python import_templates.py --check <tên>      # ảnh kiểm tra: tô viền màn hình tìm được

Ảnh nhóm (6 khung xếp ngang, cách nhau --gap px) được tự cắt. Kết quả: assets/templates/<tên>/<cỡ>/NN.jpg,
NN-mask.png, template.json.
Cần thêm opencv-python-headless (chỉ cho script này; render.py không cần).
"""
import argparse
import json
import os
import sys

try:
    import cv2
    import numpy as np
    from scipy.optimize import minimize  # noqa: F401
except ImportError:
    _here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.exit('Cần thêm thư viện cho bước nhập mẫu (render.py không cần):\n'
             f'  {_here}/.venv/bin/pip install -r {_here}/requirements-import.txt')
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL = os.path.join(ROOT, 'assets', 'templates')
DEFAULT_W = {'6.7': 972, 'ipad': 1639}  # bề rộng màn hình phổ biến trong khung 1290 / 2048 px
ASPECT = 1179 / 2532  # rộng/cao màn hình trong mẫu (iPhone); iPad: --aspect 0.7496


def flood_regions(rgb, scale=0.5):
    """Tìm các vùng phẳng ứng viên màn hình. Trả về list (mask_full_res, màu)."""
    H, W = rgb.shape[:2]
    small = cv2.resize(rgb, (round(W * scale), round(H * scale)), interpolation=cv2.INTER_AREA)
    sm = cv2.medianBlur(small, 7)  # xoá lưới mảnh và nhiễu hạt
    h, w = sm.shape[:2]
    taken = np.zeros((h + 2, w + 2), np.uint8)
    out = []
    step = max(8, w // 24)
    for y in range(step // 2, h, step):
        for x in range(step // 2, w, step):
            if taken[y + 1, x + 1]:
                continue
            m = np.zeros((h + 2, w + 2), np.uint8)
            cv2.floodFill(sm.copy(), m, (x, y), 0, (3, 3, 3), (3, 3, 3),
                          4 | cv2.FLOODFILL_MASK_ONLY | (255 << 8))
            taken |= m
            reg = m[1:-1, 1:-1] > 0
            area = reg.sum()
            if area < 0.06 * h * w:
                continue
            out.append(reg)
    return out, sm


def fill_holes(reg):
    inv = (~reg).astype(np.uint8)
    n, lab = cv2.connectedComponents(inv, connectivity=4)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    holes = np.isin(lab, [i for i in range(1, n) if i not in border])
    return holes


def edge_angle(solid):
    """Góc cạnh trội (0..90°) của biên vùng, chỉ tính đoạn biên thật (không nằm trên mép ảnh)."""
    h, w = solid.shape
    cs, _ = cv2.findContours(solid.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    pts = max(cs, key=cv2.contourArea)[:, 0, :].astype(np.float64)
    keep = (pts[:, 0] > 2) & (pts[:, 0] < w - 3) & (pts[:, 1] > 2) & (pts[:, 1] < h - 3)
    k = 40
    d = np.roll(pts, -k, axis=0) - pts
    ok = keep & np.roll(keep, -k)
    if ok.sum() < 20:
        return 0.0
    angs = np.degrees(np.arctan2(d[ok, 1], d[ok, 0])) % 90
    hist, _ = np.histogram(angs, bins=180, range=(0, 90))
    hist = np.convolve(np.r_[hist[-3:], hist, hist[:3]], np.ones(7), 'valid')
    ang = (np.argmax(hist) + 0.5) * 0.5
    sel = np.abs(((angs - ang + 45) % 90) - 45) < 2
    if sel.sum() > 20:
        ang = ang + np.median(((angs[sel] - ang + 45) % 90) - 45)
    t = ang if ang <= 45 else ang - 90  # quy về độ nghiêng so với phương đứng
    return float(t)


def fit_prior(target, w_prior, occl, aspect_h=None):
    """Máy chỉ lộ một phần (góc máy lớn tràn khung, máy sau bị máy trước che): cố định bề rộng theo các khung
    khác của mẫu, chỉ tìm tâm + góc cho khớp nhất với phần nhìn thấy."""
    from scipy.optimize import minimize
    h, w = target.shape
    hh = w_prior / ASPECT
    ys, xs = np.nonzero(target)
    if len(ys) < 500:
        return None
    cx0, cy0 = xs.mean(), ys.mean()
    a0 = edge_angle(target)
    free = ~occl

    def mk(x):
        return {'cx': x[0], 'cy': x[1], 'w': w_prior, 'h': hh, 'angle': x[2]}

    def score(x):
        rr = rounded_mask(mk(x), target.shape) & free
        inter = (rr & target).sum()
        return inter / max((rr | (target & free)).sum(), 1), inter / max(target.sum(), 1)

    best = None
    for ang in {round(a0, 2), round(-a0, 2)}:
        th = np.deg2rad(ang)
        up = np.array([np.sin(th), -np.cos(th)])
        rt = np.array([np.cos(th), np.sin(th)])
        for du in (-0.35, 0, 0.35):
            for dv in (-0.35, 0, 0.35):
                c = np.array([cx0, cy0]) + rt * du * w_prior + up * dv * hh
                x0 = np.array([c[0], c[1], ang])
                res = minimize(lambda x: -score(x)[0], x0, method='Nelder-Mead',
                               options={'initial_simplex': [x0, x0 + [w_prior * 0.05, 0, 0], x0 + [0, hh * 0.05, 0],
                                                            x0 + [0, 0, 2]], 'xatol': 0.3, 'fatol': 1e-5, 'maxiter': 300})
                if best is None or res.fun < best.fun:
                    best = res
    iou, cover = score(best.x)
    if iou < 0.84 or cover < 0.88 or abs(best.x[2]) > 36:  # mẫu chỉ nghiêng tối đa ~35°
        return None
    r = {k: float(v) for k, v in mk(best.x).items()}
    r['fit'] = round(float(iou), 3)
    r['prior'] = True
    return r


def fit_screen(reg, like=None):
    """Khớp hình chữ nhật xoay cho vùng màn hình (có thể bị cắt mép). None nếu không giống màn hình."""
    h, w = reg.shape
    holes = fill_holes(reg)
    solid = reg | holes
    cs, _ = cv2.findContours(solid.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(cs, key=cv2.contourArea)
    pts = c[:, 0, :].astype(np.float64)
    inner = pts[(pts[:, 0] > 2) & (pts[:, 0] < w - 3) & (pts[:, 1] > 2) & (pts[:, 1] < h - 3)]
    if len(inner) < 50:
        return None
    area = cv2.contourArea(c)
    # hướng cạnh: histogram góc của các đoạn biên thật (mod 90), lấy đỉnh
    keep = (pts[:, 0] > 2) & (pts[:, 0] < w - 3) & (pts[:, 1] > 2) & (pts[:, 1] < h - 3)
    k = 40
    d = np.roll(pts, -k, axis=0) - pts
    ok = keep & np.roll(keep, -k)
    angs = np.degrees(np.arctan2(d[ok, 1], d[ok, 0])) % 90
    hist, _ = np.histogram(angs, bins=180, range=(0, 90))
    hist = np.convolve(np.r_[hist[-3:], hist, hist[:3]], np.ones(7), 'valid')
    ang = (np.argmax(hist) + 0.5) * 0.5
    sel = np.abs(((angs - ang + 45) % 90) - 45) < 2
    if sel.sum() > 20:
        ang = ang + np.median(((angs[sel] - ang + 45) % 90) - 45)
    th = np.deg2rad(ang)
    ax1 = np.array([np.cos(th), np.sin(th)])
    ax2 = np.array([-np.sin(th), np.cos(th)])
    long_ax = ax1 if abs(ax1[1]) > abs(ax2[1]) else ax2
    if long_ax[1] > 0:
        long_ax = -long_ax  # trỏ lên trên
    short_ax = np.array([-long_ax[1], long_ax[0]])
    if short_ax[0] < 0:
        short_ax = -short_ax
    tilt = np.degrees(np.arctan2(long_ax[0], -long_ax[1]))  # 0 = thẳng đứng, dương = nghiêng phải
    if abs(tilt) > 50:
        return None
    # chiếu điểm biên thật (không nằm trên mép ảnh) lên hai trục
    u = inner[:, 0] * short_ax[0] + inner[:, 1] * short_ax[1]
    v = inner[:, 0] * long_ax[0] + inner[:, 1] * long_ax[1]
    allv = pts[:, 0] * long_ax[0] + pts[:, 1] * long_ax[1]
    # bề rộng: dùng điểm biên thật ở hai phía
    def side(vals, lo):
        q = np.percentile(vals, 0.5 if lo else 99.5)
        return q
    u0, u1 = side(u, True), side(u, False)
    v0, v1 = side(v, True), side(v, False)
    # mỗi cạnh có thật không (đủ điểm biên thật gần cạnh)?
    tol = 4
    has = {k: (np.abs(arr - val) < tol).sum() > 25 for k, arr, val in
           (('l', u, u0), ('r', u, u1), ('b', v, v0), ('t', v, v1))}
    has_u = has['l'] and has['r']
    if not has_u and not (has['t'] and has['b']):
        return None
    if has_u:
        wid = u1 - u0
        hei = wid / ASPECT
        if has['t']:
            vt = v1
        elif has['b']:
            vt = v0 + hei
        else:
            vt = (allv.max() + allv.min()) / 2 + hei / 2
        uc = (u0 + u1) / 2
    else:
        hei = v1 - v0
        wid = hei * ASPECT
        vt = v1
        uc = u0 + wid / 2 if has['l'] else u1 - wid / 2
    vc = vt - hei / 2
    if wid < 0.25 * w:
        return None
    center = uc * short_ax + vc * long_ax
    r = {'cx': float(center[0]), 'cy': float(center[1]), 'w': float(wid), 'h': float(hei), 'angle': float(tilt)}
    # độ khớp: vùng so với hình chữ nhật bo góc (cắt theo khung ảnh)
    if like is not None:  # ô giữ chỗ/lưới xám chạm mép màn hình cũng là màn hình
        rr0 = rounded_mask(r, solid.shape)
        iou0 = (rr0 & solid).sum() / max((rr0 | solid).sum(), 1)
        add = like & (cv2.dilate(rr0.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0) & ~solid
        if iou0 > 0.7 and add.sum() < 0.04 * solid.sum():  # chỉ lấp khuyết nhỏ, không nuốt viền máy
            solid = solid | add
    r, iou = refine(r, solid)
    if iou < 0.84:
        return None
    r['fit'] = round(float(iou), 3)
    return r


def rounded_mask(r, shape, radius=0.135):
    """Hình chữ nhật bo góc xoay, raster ở độ phân giải của shape."""
    h, w = shape
    m = np.zeros((h, w), np.uint8)
    rw, rh = r['w'], r['h']
    rad = radius * rw
    box = ((r['cx'], r['cy']), (rw - 2 * rad, rh), r['angle'])
    cv2.fillPoly(m, [cv2.boxPoints(box).astype(np.int32)], 1)
    box = ((r['cx'], r['cy']), (rw, rh - 2 * rad), r['angle'])
    cv2.fillPoly(m, [cv2.boxPoints(box).astype(np.int32)], 1)
    th = np.deg2rad(r['angle'])
    up = np.array([np.sin(th), -np.cos(th)])
    right = np.array([np.cos(th), np.sin(th)])
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = np.array([r['cx'], r['cy']]) + right * sx * (rw / 2 - rad) + up * sy * (rh / 2 - rad)
            cv2.circle(m, (int(round(c[0])), int(round(c[1]))), int(round(rad)), 1, -1)
    return m > 0


def refine(r, solid):
    """Tinh chỉnh (cx, cy, w, góc) cho IoU lớn nhất với vùng màn hình."""
    from scipy.optimize import minimize

    def mk(x):
        return {'cx': x[0], 'cy': x[1], 'w': x[2], 'h': x[2] / ASPECT, 'angle': x[3]}

    def loss(x):
        rr = rounded_mask(mk(x), solid.shape)
        return -(rr & solid).sum() / max((rr | solid).sum(), 1)

    x0 = np.array([r['cx'], r['cy'], r['w'], r['angle']])
    best = minimize(loss, x0, method='Nelder-Mead',
                    options={'initial_simplex': [x0, x0 + [6, 0, 0, 0], x0 + [0, 6, 0, 0], x0 + [0, 0, 6, 0],
                                                 x0 + [0, 0, 0, 1.5]], 'xatol': 0.2, 'fatol': 1e-5, 'maxiter': 400})
    out = mk(best.x)
    out = {k: float(v) for k, v in out.items()}
    return out, -best.fun


def local_pt(r, u, v):
    """Điểm (u, v) theo tỉ lệ màn hình (0..1, gốc trên-trái) -> toạ độ ảnh."""
    tl, tr, br, bl = [np.array(p) for p in rect_poly(r)]
    return tl + (tr - tl) * u + (bl - tl) * v


def extend_to_ears(r, mask):
    """Máy tai thỏ: khớp ban đầu hay lấy đáy notch làm mép trên. Nếu phía trên còn hai 'tai' màn hình
    (hai bên notch) thì kéo mép trên lên tới đỉnh tai, giữ nguyên mép dưới."""
    w, h = int(round(r['w'])), int(round(r['h']))
    m = int(h * 0.06)
    th = np.deg2rad(r['angle'])
    up = np.array([np.sin(th), -np.cos(th)])
    tl, tr, br, bl = [np.array(p) for p in rect_poly(r)]
    src = np.float32([tl + up * m, tr + up * m, bl])
    M = cv2.getAffineTransform(src, np.float32([[0, 0], [w, 0], [0, h + m]]))
    loc = cv2.warpAffine(mask.astype(np.uint8), M, (w, h + m), flags=cv2.INTER_NEAREST) > 0
    inside = cv2.warpAffine(np.ones_like(mask, np.uint8), M, (w, h + m), flags=cv2.INTER_NEAREST) > 0
    ears = [loc[:m, int(w * a):int(w * b)] for a, b in ((0.06, 0.18), (0.82, 0.94))]
    if not inside[:m, int(w * 0.06):int(w * 0.94)].any(axis=0).all():
        return r
    if not all(e.any(axis=1).sum() > m * 0.25 for e in ears):
        return r
    center = loc[:m, int(w * 0.35):int(w * 0.65)].mean()
    if center > 0.3:  # phía trên giữa cũng là màn hình -> không phải notch, khớp sai chỗ khác
        return r
    top = min(int(np.argmax(e.any(axis=1))) for e in ears)
    d = m - top
    if d < 3:
        return r
    c = np.array([r['cx'], r['cy']]) + up * d / 2
    return dict(r, cx=float(c[0]), cy=float(c[1]), h=float(r['h'] + d))


def cutout(r, mask):
    """Phần khuyết trên đỉnh màn hình của mẫu: tai thỏ (notch, dính mép trên) hay dynamic island (lỗ).
    Trả về {'type': 'notch'|'island', 'x0','x1','y0','y1'} theo tỉ lệ màn hình, hoặc None."""
    w, h = int(round(r['w'])), int(round(r['h']))
    tl, tr, br, bl = rect_poly(r)
    M = cv2.getAffineTransform(np.float32([tl, tr, bl]), np.float32([[0, 0], [w, 0], [0, h]]))
    loc = cv2.warpAffine(mask.astype(np.uint8), M, (w, h), flags=cv2.INTER_NEAREST) > 0
    # chỉ xét được khi đỉnh màn hình nằm trong khung ảnh
    inside = cv2.warpAffine(np.ones_like(mask, np.uint8), M, (w, h), flags=cv2.INTER_NEAREST) > 0
    band = slice(int(w * 0.2), int(w * 0.8))
    yt = max(1, int(h * 0.006))
    if not inside[yt, band].all():
        return None
    miss = ~loc
    if miss[yt, band].mean() > 0.3:  # khuyết dính mép trên -> notch
        row = miss[yt]
        c = w // 2
        x0, x1 = c, c
        while x0 > 0 and row[x0 - 1]:
            x0 -= 1
        while x1 < w - 1 and row[x1 + 1]:
            x1 += 1
        col = miss[:, c]
        y1 = int(np.argmin(col)) if not col.all() else int(h * 0.04)
        return {'type': 'notch', 'x0': round(x0 / w, 4), 'x1': round(x1 / w, 4), 'y0': 0.0, 'y1': round(y1 / h, 4)}
    top = miss[int(h * 0.008):int(h * 0.07), int(w * 0.25):int(w * 0.75)]
    if top.mean() > 0.02:
        ys, xs = np.nonzero(top)
        y0, x0 = ys.min() + int(h * 0.008), xs.min() + int(w * 0.25)
        y1, x1 = ys.max() + int(h * 0.008), xs.max() + int(w * 0.25)
        if not (0.44 < (x0 + x1) / 2 / w < 0.56 and 0.15 < (x1 - x0) / w < 0.5):
            return None  # không cân giữa -> vật trang trí, không phải island
        x0, x1, y0, y1 = int(x0), int(x1), int(y0), int(y1)
        return {'type': 'island', 'x0': round(x0 / w, 4), 'x1': round(x1 / w, 4), 'y0': round(y0 / h, 4), 'y1': round(y1 / h, 4)}
    return None


def rect_poly(r, s=1.0):
    th = np.deg2rad(r['angle'])
    up = np.array([np.sin(th), -np.cos(th)])
    right = np.array([np.cos(th), np.sin(th)])
    c = np.array([r['cx'], r['cy']])
    hw, hh = r['w'] / 2, r['h'] / 2
    return [(c - right * hw + up * hh) * s, (c + right * hw + up * hh) * s,
            (c + right * hw - up * hh) * s, (c - right * hw - up * hh) * s]  # TL TR BR BL


def like_mask(sm, reg):
    med = np.median(sm[reg], axis=0).astype(float)
    smf = sm.astype(float)
    lum = smf.mean(axis=2)
    sat = smf.max(axis=2) - smf.min(axis=2)
    return (((sat < 22) & (np.abs(lum - med.mean()) < 60)) | (np.abs(smf - med).max(axis=2) < 35)) & (lum > 14)


def _overlap(r1, r2, shape):
    m1, m2 = rounded_mask(r1, shape), rounded_mask(r2, shape)
    return (m1 & m2).sum() / max(min(m1.sum(), m2.sum()), 1)


def detect(sm, regs, w_prior=None):
    """Trả về [(r, reg)] các màn hình tìm được (toạ độ nửa độ phân giải)."""
    h, w = sm.shape[:2]
    found, rest = [], []
    for reg in regs:
        r = fit_screen(reg)
        (found if r else rest).append((r, reg))
    if w_prior:
        smf = sm.astype(float)
        dark = (smf.max(axis=2) < 40) & (smf.max(axis=2) - smf.min(axis=2) < 30)
        cand = list(rest)
        for _, reg in sorted(cand, key=lambda t: -t[1].sum()):
            occl = np.zeros((h, w), bool)
            for r, rg in found:
                if rg is not reg:
                    occl |= rounded_mask(dict(r, w=r['w'] * 1.06, h=r['h'] * 1.03), (h, w))
            base = reg | fill_holes(reg)
            target = (base | (like_mask(sm, reg) & cv2.dilate(base.astype(np.uint8), np.ones((15, 15), np.uint8)).astype(bool))) & ~occl
            n, lab = cv2.connectedComponents(((dark | base) & ~occl).astype(np.uint8))
            ids = np.unique(lab[base & ~occl])
            ext = np.isin(lab, ids[ids > 0])
            widths = sorted({round(w_prior, 1)} | {round(r['w'], 1) for r, rg in found if rg is not reg and r['w'] < w_prior})
            best = None
            for tg in (target, ext if ext.sum() < target.sum() * 6 else None):
                if tg is None:
                    continue
                for wp in widths:
                    r = fit_prior(tg, wp, occl)
                    if r and (best is None or r['fit'] > best[0]['fit']):
                        best = (r, tg)
            if best:
                r, tg = best
                found.append((r, reg | (tg & rounded_mask(r, (h, w)))))
    # bỏ trùng (viền máy + màn hình, ô giữ chỗ bên trong màn hình): giữ cái có bề rộng gần cỡ chuẩn nhất
    found.sort(key=lambda t: abs(t[0]['w'] - (w_prior or t[0]['w'])) - t[0].get('fit', 0))
    keep = []
    for r, reg in found:
        if all(_overlap(r, k[0], (h, w)) < 0.5 for k in keep):
            keep.append((r, reg))
    return keep[:3]


def grow_to_bezel(r, smf, others):
    """Màn gần thẳng mà vùng loang dừng sớm (mép màn tối hơn/lưới đậm): nới từng cạnh trái/phải/dưới tới viền máy
    (dải tối, ít màu). Chỉ nhận khi gặp viền thật trong phạm vi 12% bề rộng; trả (r mới, phần nới thêm) hoặc (r, None)."""
    if abs(r['angle']) > 2:
        return r, None
    H, W = smf.shape[:2]
    sat = smf.max(axis=2) - smf.min(axis=2)
    bez = (smf.max(axis=2) < 60) & (sat < 28)
    x0, x1 = r['cx'] - r['w'] / 2, r['cx'] + r['w'] / 2
    y0, y1 = r['cy'] - r['h'] / 2, r['cy'] + r['h'] / 2
    ya, yb = int(max(0, y0 + 0.1 * r['h'])), int(min(H, y1 - 0.1 * r['h']))
    xa, xb = int(max(0, x0 + 0.1 * r['w'])), int(min(W, x1 - 0.1 * r['w']))
    lim = int(0.12 * r['w'])
    if yb - ya < 20 or xb - xa < 20:
        return r, None

    def walk(get, start, step, n):
        for d in range(1, n):
            line = get(start + step * d)
            if line is None:
                return None
            if line.mean() > 0.6:
                return d - 1
        return None
    col = lambda x: bez[ya:yb, x] if 0 <= x < W else None  # noqa: E731
    row = lambda y: bez[y, xa:xb] if 0 <= y < H else None  # noqa: E731
    dl = walk(col, int(x0), -1, lim) or 0
    dr = walk(col, int(x1) - 1, 1, lim) or 0
    db = walk(row, int(y1) - 1, 1, lim) or 0
    dt = walk(row, int(y0), -1, lim) or 0
    if max(dl, dr, db, dt) < 1:
        return r, None
    nx0, nx1, ny0, ny1 = x0 - dl, x1 + dr, y0 - dt, y1 + db
    if ny0 <= 1 or ny1 >= H - 1:  # máy lộ một phần: giữ tỉ lệ màn, neo theo cạnh nhìn thấy
        nh = (nx1 - nx0) * r['h'] / r['w']
        if ny0 <= 1:
            ny0 = ny1 - nh
        else:
            ny1 = ny0 + nh
    o = 3  # vượt qua dải chuyển màu sát viền (viền tối không bị phủ vì mask chừa 'bez')
    nx0, nx1, ny0, ny1 = nx0 - o, nx1 + o, ny0 - o, ny1 + o
    r = dict(r, cx=(nx0 + nx1) / 2, w=nx1 - nx0, cy=(ny0 + ny1) / 2, h=ny1 - ny0)
    g = np.zeros((H, W), bool)
    g[int(max(0, ny0)):int(min(H, ny1)), int(max(0, nx0)):int(min(W, nx1))] = True
    g[int(max(0, y0)):int(min(H, y1)), int(max(0, x0)):int(min(W, x1))] = False  # chỉ phần nới thêm
    return r, g & ~others & ~bez


def analyze(img, w_prior=None):
    rgb = np.asarray(img.convert('RGB'))
    H, W = rgb.shape[:2]
    regs, sm = flood_regions(rgb)
    screens = []
    found = detect(sm, regs, w_prior / 2 if w_prior else None)
    for r, reg in found:
        others = np.zeros(reg.shape, bool)
        for r2, _ in found:
            if r2 is not r:
                others |= rounded_mask(dict(r2, w=r2['w'] * 1.07, h=r2['h'] + r2['w'] * 0.07), reg.shape)
        holes = fill_holes(reg)
        med = np.median(sm[reg], axis=0).astype(float)
        smf = sm.astype(float)
        lum = smf.mean(axis=2)
        sat = smf.max(axis=2) - smf.min(axis=2)
        # điểm "giống màn hình": xám ít bão hoà gần độ sáng màn (lưới, nhãn cỡ, ô giữ chỗ)
        like = (((sat < 22) & (np.abs(lum - med.mean()) < 60)) | (np.abs(smf - med).max(axis=2) < 70)) & (lum > 14)
        # lỗ khác màu (vật trang trí, dynamic island) -> giữ nguyên mẫu
        n, lab = cv2.connectedComponents(holes.astype(np.uint8))
        keep = np.zeros_like(reg)
        for i in range(1, n):
            hm = lab == i
            col = np.median(sm[hm], axis=0).astype(float)
            if np.abs(col - med).max() < 60 and col.mean() > 25:
                continue
            sat_h = float(np.median(col.max() - col.min()))
            keep |= hm if sat_h > 25 else (hm & ~like)  # vật trang trí có màu: giữ nguyên cả khối
        rr = rounded_mask(r, reg.shape)
        mask = rr & (reg | holes | like) & ~keep
        if r.get('prior'):  # màn khớp từ phần nhìn thấy: lấy cả phần tối/xám ít màu (lưới, nhãn) trong khung
            dk = (smf.max(axis=2) < 70) & (sat < 30)
            mask = mask | (rr & (dk | (sat < 22)) & ~keep & ~others)
        mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        r = extend_to_ears(r, (reg | holes | like) & ~others)
        r, grown = grow_to_bezel(r, smf, others) if med.mean() > 45 else (r, None)  # màn tối: viền và màn cùng tông, không nới
        if grown is not None:
            mask = mask | (grown & ~keep)
        rr = rounded_mask(r, reg.shape)
        sq = np.zeros(reg.shape, np.uint8)
        cv2.fillPoly(sq, [np.array(rect_poly(r), np.int32)], 1)
        sq = cv2.dilate(sq, np.ones((3, 3), np.uint8)) > 0
        # góc bo/tai: theo đúng vùng loang (hình thật của màn), không theo bán kính ước lượng
        mask = mask | (rr & (reg | holes | like) & ~keep) | (sq & (reg | holes) & ~keep & ~others)
        if grown is not None:  # màn đã nới tới viền: phủ cả khung chữ nhật, chỉ chừa viền máy (tối, ít màu)
            bez = (smf.max(axis=2) < 60) & (sat < 28)
            mask = mask | (sq & ~bez & ~others & ~keep)
        # notch/island: xét trên vùng loang (không gồm 'like', vì notch sáng màu dễ bị coi là màn hình)
        r['cutout'] = cutout(r, (reg | holes) & rr & ~keep) or cutout(r, mask)
        c = r['cutout']
        if c and c['type'] == 'notch':  # giữ tai thỏ của máy mẫu
            nm = np.zeros(reg.shape, np.uint8)
            cv2.fillPoly(nm, [np.array([local_pt(r, u, v) for u, v in
                                        ((c['x0'], -0.02), (c['x1'], -0.02), (c['x1'], c['y1']), (c['x0'], c['y1']))], np.int32)], 1)
            mask = mask & ~((nm > 0) & ~(reg | holes))
        mask = cv2.resize(mask * 255, (W, H), interpolation=cv2.INTER_LINEAR)
        mask = cv2.dilate(mask, np.ones((5, 5), np.uint8))
        rr_full = cv2.resize(cv2.dilate(sq.astype(np.uint8), np.ones((3, 3), np.uint8)) * 255, (W, H))
        mask = np.minimum(mask, rr_full)
        for k in ('cx', 'cy', 'w', 'h'):
            r[k] = round(r[k] * 2, 1)
        r['angle'] = round(r['angle'], 2)
        r['color'] = [int(x) for x in med]
        r['_mask'] = mask
        screens.append(r)
    screens.sort(key=lambda r: -r['w'] * r['h'])
    screens = screens[:3]
    # vùng chữ: dải trên hoặc dưới không có máy
    occ = np.zeros((H, W), np.uint8)
    for r in screens:
        p = np.array(rect_poly(r), np.float32)
        c = p.mean(axis=0)
        p = c + (p - c) * 1.08  # gồm cả viền máy
        cv2.fillPoly(occ, [p.astype(np.int32)], 1)
    rows = occ.mean(axis=1) > 0.04
    top = int(np.argmax(rows)) if rows.any() else H
    bot = H - int(np.argmax(rows[::-1])) if rows.any() else 0
    text = None
    if top >= H - bot and top > 0.16 * H:
        text = {'side': 'top', 'y0': 0, 'y1': top}
    elif H - bot > 0.16 * H:
        text = {'side': 'bottom', 'y0': bot, 'y1': H}
    return screens, text


def luminance(rgb):
    a = np.asarray(rgb, float)
    return float((0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('images', nargs='*')
    ap.add_argument('--size', default='6.7', help='nhãn cỡ: 6.7 (iPhone 1290x2796) hoặc ipad (2048x2732)')
    ap.add_argument('--frame-w', type=int, default=1290)
    ap.add_argument('--gap', type=int, default=180)
    ap.add_argument('--skip', default='', help='bỏ khung số mấy (1-based, phẩy), vd khung còn sót chữ')
    ap.add_argument('--aspect', type=float, help='rộng/cao màn hình (mặc định iPhone 1179/2532; iPad 2048/2732)')
    ap.add_argument('--screen-w', type=float, help='ép bề rộng màn hình (px, theo khung --frame-w) khi tự đo bị hụt, vd màn có lưới tối ở mép')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    global ASPECT
    if args.aspect:
        ASPECT = args.aspect
    elif args.size == 'ipad':
        ASPECT = 2048 / 2732
    out = os.path.join(TPL, args.name, args.size)
    os.makedirs(out, exist_ok=True)
    if args.images:  # nhập lại: xoá khung cũ của đúng template/cỡ này để không sót khung thừa
        import re
        for f in os.listdir(out):
            if re.fullmatch(r'\d\d(-mask)?\.(jpg|png)', f):
                os.remove(os.path.join(out, f))
    frames = []
    for p in args.images:
        im = Image.open(p).convert('RGB')
        n = max(1, round((im.width + args.gap) / (args.frame_w + args.gap)))
        for i in range(n):
            x = i * (args.frame_w + args.gap)
            frames.append(im.crop((x, 0, x + args.frame_w, im.height)) if n > 1 else im)
    skip = {int(s) for s in args.skip.split(',') if s}
    meta = {'name': args.name, 'size': args.size, 'frames': []}
    jpath = os.path.join(TPL, args.name, 'template.json')
    if os.path.exists(jpath):
        allmeta = json.load(open(jpath))
    else:
        allmeta = {'name': args.name, 'sizes': {}}
    # lượt 1: đo bề rộng màn hình ở các khung dễ -> cỡ máy chuẩn của mẫu (để khớp máy chỉ lộ một phần)
    first = {i: analyze(fr) for i, fr in enumerate(frames, 1) if i not in skip}
    dw = DEFAULT_W.get(args.size, 0.75 * frames[0].width) * frames[0].width / (2048 if args.size == 'ipad' else 1290)
    ws = [s['w'] for sc, _ in first.values() for s in sc if abs(s['angle']) < 40 and s['w'] > 0.75 * dw]
    w_prior = float(np.median(ws)) if ws else dw
    if args.screen_w:
        w_prior = args.screen_w * frames[0].width / args.frame_w
    print(f'  bề rộng màn hình chuẩn: {w_prior:.0f}px' + ('' if ws else ' (mặc định)'))
    idx = 0
    for i, fr in enumerate(frames, 1):
        if i in skip:
            continue
        screens, text = analyze(fr, w_prior)
        if not screens:
            print(f'  khung {i}: không thấy màn hình — bỏ qua', file=sys.stderr)
            continue
        if not text:
            print(f'  khung {i}: máy chiếm hết khung, không còn chỗ đặt chữ — bỏ qua', file=sys.stderr)
            continue
        idx += 1
        fid = f'{idx:02d}'
        fr.save(os.path.join(out, fid + '.jpg'), quality=90, optimize=True)
        m = np.zeros((fr.height, fr.width), np.uint8)
        for k, r in enumerate(screens):
            m = np.maximum(m, np.where(r['_mask'] > 0, 255 - k * 60, 0).astype(np.uint8))
        # mỗi màn một mức xám: 255, 195, 135
        Image.fromarray(m).save(os.path.join(out, fid + '-mask.png'), optimize=True)
        band = np.asarray(fr)[text['y0']:text['y1']] if text else np.asarray(fr)
        entry = {'id': fid, 'screens': [{k: v for k, v in r.items() if not k.startswith('_')} for r in screens],
                 'text': text, 'dark': luminance(band) < 120}
        meta['frames'].append(entry)
        print(f'  khung {i} -> {fid}: {len(screens)} màn, chữ {text and text["side"]}, '
              f'góc {[s["angle"] for s in screens]}')
    if os.path.exists(jpath):  # đọc lại ngay trước khi ghi: không đè dữ liệu cỡ khác vừa được nhập song song
        allmeta = json.load(open(jpath))
    allmeta['sizes'][args.size] = {'w': frames[0].width, 'h': frames[0].height, 'aspect': round(ASPECT, 5),
                                  'frames': meta['frames']}
    json.dump(allmeta, open(jpath, 'w'), ensure_ascii=False, indent=1)
    if args.check:
        check(args.name, args.size)


def check(name, size):
    d = os.path.join(TPL, name, size)
    meta = json.load(open(os.path.join(TPL, name, 'template.json')))['sizes'][size]
    tiles = []
    for f in meta['frames']:
        im = cv2.imread(os.path.join(d, f['id'] + '.jpg'))
        mk = cv2.imread(os.path.join(d, f['id'] + '-mask.png'), 0)
        im[mk > 0] = (im[mk > 0] * 0.4 + np.array([60, 200, 255]) * 0.6).astype(np.uint8)
        for s in f['screens']:
            cv2.polylines(im, [np.array(rect_poly(s), np.int32)], True, (0, 0, 255), 5)
        if f['text']:
            cv2.rectangle(im, (0, f['text']['y0']), (im.shape[1], f['text']['y1']), (0, 255, 0), 10)
        tiles.append(cv2.resize(im, (215, round(215 * im.shape[0] / im.shape[1]))))
    sheet = np.hstack(tiles)
    p = os.path.join(TPL, name, f'check-{size}.jpg')
    cv2.imwrite(p, sheet)
    print(p)


if __name__ == '__main__':
    main()
