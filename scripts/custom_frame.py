"""Dùng mẫu thiết kế CÓ SẴN của bạn (xuất PNG từ Figma/Canva/Photoshop... bằng tay) làm khung.

Không gọi API nào: chỉ cần 1 ảnh mẫu đã xuất + đúng ảnh màn hình đang nằm trong mẫu đó.
Script tự tìm vị trí, tỉ lệ, góc bo của màn hình trong khung, rồi thay bằng ảnh chụp mới.
Khung, nền, chữ, tai thỏ giữ nguyên từng pixel.

Cách dùng:
  python custom_frame.py <mẫu_đã_xuất.png> <ảnh_màn_hình_trong_mẫu.png> <ảnh_chụp_mới.png> <ra.png>

- ảnh_chụp_mới phải cùng tỉ lệ với ảnh màn hình trong mẫu (cắt thanh trạng thái nếu mẫu đã cắt).
- In ra self-test: ghép lại chính ảnh cũ phải gần như bản gốc (< ~3/255). err > 8 = không khớp.
- Chữ tiêu đề trong mẫu KHÔNG đổi được bằng cách này; muốn đổi chữ thì dùng render.py.
"""
import sys
import numpy as np
from PIL import Image, ImageFilter


def place(img, size, scale, dx, dy):
    w, h = round(img.width * scale), round(img.height * scale)
    canvas = Image.new('RGB', size, (0, 0, 0))
    canvas.paste(img.resize((w, h), Image.LANCZOS), (dx, dy))
    return canvas, (w, h)


def align(E, C):
    """Tìm (scale, dx, dy); thử điện thoại ở nửa trên lẫn nửa dưới ảnh, lấy kết quả khớp nhất."""
    results = [align_region(E, C, top) for top in (0.06, 0.55)]
    return min(r for r in results if r is not None)


def align_region(E, C, top):
    Ea = np.asarray(E).astype(np.float32)
    H, W = Ea.shape[:2]
    # Vùng so sánh: một dải giữa ảnh, tránh viền khung
    ry0, ry1, rx0, rx1 = int(H * top), int(H * (top + 0.36)), int(W * 0.25), int(W * 0.75)

    def score(s, dx, dy, step):
        w, h = round(C.width * s), round(C.height * s)
        ys, xs = ry0 - dy, rx0 - dx
        if ys < 0 or xs < 0 or ys + (ry1 - ry0) > h or xs + (rx1 - rx0) > w:
            return None
        Ca = cache.get(s)
        if Ca is None:
            Ca = np.asarray(C.resize((w, h), Image.LANCZOS)).astype(np.float32)
            cache[s] = Ca
        return float(np.mean(np.abs(Ea[ry0:ry1:step, rx0:rx1:step] - Ca[ys:ys + (ry1 - ry0):step, xs:xs + (rx1 - rx0):step])))

    cache = {}
    best = None
    # Thô: quét rộng
    for s in np.arange(0.70, 1.001, 0.01):
        s = round(float(s), 3)
        w, h = round(C.width * s), round(C.height * s)
        for dx in range(-40, W - w + 41, 8):
            for dy in range(-h // 2, H - h // 4, 12):
                d = score(s, dx, dy, 12)
                if d is not None and (best is None or d < best[0]):
                    best = (d, s, dx, dy)
    if best is None:
        return None
    # Mịn quanh kết quả thô
    _, s0, dx0, dy0 = best
    best = None
    for s in np.arange(s0 - 0.012, s0 + 0.0121, 0.001):
        s = round(float(s), 3)
        for dx in range(dx0 - 10, dx0 + 11):
            for dy in range(dy0 - 14, dy0 + 15):
                d = score(s, dx, dy, 4)
                if d is not None and (best is None or d < best[0]):
                    best = (d, s, dx, dy)
    return best


def build_mask(E, old_placed, dx, w, dy, h):
    Ea = np.asarray(E).astype(np.int16)
    D = np.abs(Ea - np.asarray(old_placed).astype(np.int16)).max(axis=2)
    match = D < 26
    mask = np.zeros(match.shape, np.uint8)
    y_end = min(E.height, dy + h)
    x0 = max(dx, 0)
    for y in range(max(dy, 0), y_end):
        row = match[y, x0:dx + w]
        run = np.convolve(row.astype(int), np.ones(10, int), 'valid') == 10
        idx = np.where(run)[0]
        if len(idx) == 0:
            continue
        l, r = idx[0] + x0, idx[-1] + 9 + x0
        if r - l < 200:
            continue
        mask[y, l:r + 1] = 255
    rows = [y for y in range(mask.shape[0]) if mask[y].any()]
    mid = rows[len(rows) // 10: len(rows) * 9 // 10] or rows
    L = int(np.median([np.argmax(mask[y] > 0) for y in mid]))
    R = int(np.median([mask.shape[1] - 1 - np.argmax(mask[y][::-1] > 0) for y in mid]))
    # Chỉ thay pixel đang là màn hình: giữ tai thỏ, camera, nút nổi của khung
    screen = np.zeros_like(mask)
    screen[max(dy, 0):y_end, L:R + 1] = 255
    exact = np.where(match, 255, 0).astype(np.uint8) & screen
    closed = Image.fromarray(exact).filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    mask = np.asarray(closed).copy() & mask
    last = max(rows)
    for y in range(last + 1, y_end):
        mask[y] = mask[last]
    return mask


def main():
    export_p, old_crop_p, new_crop_p, out_p = sys.argv[1:5]
    E = Image.open(export_p).convert('RGB')
    old = Image.open(old_crop_p).convert('RGB')
    new = Image.open(new_crop_p).convert('RGB')
    if new.size != old.size:
        new = new.resize(old.size, Image.LANCZOS)
    err, s, dx, dy = align(E, old)
    print(f'align: scale={s} dx={dx} dy={dy} err={err:.2f}')
    if err > 8:
        sys.exit('Không khớp được ảnh cũ vào khung (err > 8) — kiểm tra lại cặp export/cropped cũ.')
    old_p, (w, h) = place(old, E.size, s, dx, dy)
    new_p, _ = place(new, E.size, s, dx, dy)
    mask = build_mask(E, old_p, dx, w, dy, h)
    m = Image.fromarray(mask).filter(ImageFilter.GaussianBlur(0.6))
    Image.composite(new_p, E, m).save(out_p)
    selftest = np.abs(np.asarray(Image.composite(old_p, E, m)).astype(int) - np.asarray(E).astype(int)).mean()
    print(f'self-test={selftest:.2f} (nên < 3) -> {out_p}')


if __name__ == '__main__':
    main()
