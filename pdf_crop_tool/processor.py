import csv
from pathlib import Path
import fitz
import numpy as np
import cv2
from PIL import Image

def render_page(pdf_path, page_index, scale=2.5):
    doc = fitz.open(pdf_path)
    page = doc.load_page(page_index)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    return pix, (pix.width, pix.height)

def crop_to_transparent(page_pix, rect, output_size=512, threshold=210, denoise=True):
    """按渲染像素坐标裁剪；纸张浅色转透明，墨迹保留为深色。"""
    x0 = max(0, int(rect.x()))
    y0 = max(0, int(rect.y()))
    x1 = min(page_pix.width, int(rect.x() + rect.width()))
    y1 = min(page_pix.height, int(rect.y() + rect.height()))
    if x1 <= x0 or y1 <= y0:
        raise ValueError("裁剪框尺寸无效")
    arr = np.frombuffer(page_pix.samples, dtype=np.uint8).reshape(page_pix.height, page_pix.width, page_pix.n)
    crop = arr[y0:y1, x0:x1, :3].copy()
    gray = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    if denoise:
        gray = cv2.medianBlur(gray, 3)
    # 纸张背景透明；保留抗锯齿灰阶作为 alpha，字形统一为黑色
    alpha = np.clip((threshold - gray) * 255.0 / max(threshold, 1), 0, 255).astype(np.uint8)
    ys, xs = np.where(alpha > 8)
    rgba = np.zeros((crop.shape[0], crop.shape[1], 4), dtype=np.uint8)
    if len(xs):
        rgba[:, :, :3] = 0
        rgba[:, :, 3] = alpha
        rgba = rgba[ys.min():ys.max()+1, xs.min():xs.max()+1]
    else:
        rgba[:, :, 3] = 0
    im = Image.fromarray(rgba, "RGBA")
    if im.width and im.height:
        scale = min(output_size * 0.80 / im.width, output_size * 0.80 / im.height)
        nw, nh = max(1, int(im.width * scale)), max(1, int(im.height * scale))
        im = im.resize((nw, nh), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
        canvas.alpha_composite(im, ((output_size-nw)//2, (output_size-nh)//2))
        return canvas
    return Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))

def export_crops(pdf_path, page_index, page_pix, rects, out_dir, char_id="UNASSIGNED", variant_group="", note="", start_index=1):
    out_dir = Path(out_dir)
    png_dir = out_dir / "corpus_png"
    maps_dir = out_dir / "maps"
    png_dir.mkdir(parents=True, exist_ok=True)
    maps_dir.mkdir(parents=True, exist_ok=True)
    csv_path = maps_dir / "crop_manifest.csv"
    rows = []
    for i, rect in enumerate(rects, start_index):
        filename = f"{char_id or 'UNASSIGNED'}_p{page_index+1:04d}_{i:03d}.png"
        img = crop_to_transparent(page_pix, rect)
        img.save(png_dir / filename)
        rows.append({
            "filename": filename, "char_id": char_id or "", "page": page_index+1,
            "x": round(rect.x(), 2), "y": round(rect.y(), 2),
            "w": round(rect.width(), 2), "h": round(rect.height(), 2),
            "variant_group": variant_group, "note": note
        })
    fields = ["filename","char_id","page","x","y","w","h","variant_group","note"]
    exists = csv_path.exists()
    with csv_path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not exists:
            writer.writeheader()
        writer.writerows(rows)
    return png_dir, csv_path, rows
