import csv, json, re
from pathlib import Path
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QListWidget, QLabel,
    QFileDialog, QMessageBox, QLineEdit, QFormLayout, QSplitter, QGraphicsView,
    QGraphicsScene, QGraphicsPixmapItem, QGraphicsItem,
    QSlider, QInputDialog
)
from PyQt6.QtGui import QPixmap, QPen, QColor, QBrush
from PyQt6.QtCore import Qt, QRectF
from PyQt6.QtSvgWidgets import QGraphicsSvgItem

class GlyphCanvas(QGraphicsView):
    def __init__(self):
        super().__init__()
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setBackgroundBrush(QBrush(QColor("#eeeeee")))
        self.setSceneRect(0, 0, 1000, 1000)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.bg = None

    def load_reference(self, path):
        if self.bg: self.scene.removeItem(self.bg)
        pix = QPixmap(path)
        self.bg = QGraphicsPixmapItem(pix)
        self.bg.setOpacity(0.25)
        self.bg.setTransformationMode(Qt.TransformationMode.SmoothTransformation)
        self.bg.setPos((1000-pix.width())/2, (1000-pix.height())/2)
        self.bg.setZValue(-100)
        self.bg.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, False)
        self.scene.addItem(self.bg)

    def add_svg(self, path):
        item = QGraphicsSvgItem(path)
        item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable |
                      QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        item.setPos(250, 250)
        item.setScale(1.0)
        self.scene.addItem(item)
        return item

    def selected_items(self):
        return [i for i in self.scene.selectedItems() if isinstance(i, QGraphicsSvgItem)]

    def transform_selected(self, scale=1.0, rotate=0, mirror=False):
        for item in self.selected_items():
            item.setScale(item.scale() * scale)
            item.setRotation(item.rotation() + rotate)
            if mirror:
                item.setTransformOriginPoint(item.boundingRect().center())
                item.setTransform(item.transform().scale(-1, 1))

    def export_svg(self, path):
        # 导出可编辑的 SVG；保留各零件原始路径及其场景变换。
        import xml.etree.ElementTree as ET
        root = ET.Element("svg", {
            "xmlns":"http://www.w3.org/2000/svg", "width":"1000", "height":"1000",
            "viewBox":"0 0 1000 1000"
        })
        for item in self.scene.items():
            if not isinstance(item, QGraphicsSvgItem): continue
            src = Path(item.renderer().viewBoxF().__str__()) if False else None
            # Qt SVG item 不暴露原始 path；通过零件文件数据读取并包裹 transform。
            source = getattr(item, "source_path", None)
            if not source: continue
            raw = Path(source).read_text(encoding="utf-8")
            import xml.etree.ElementTree as ET2
            svgroot = ET2.fromstring(raw)
            # 将 SVG 原始内容作为嵌套 SVG，矩阵由 sceneTransform 提供。
            t = item.sceneTransform()
            transform = f"matrix({t.m11()} {t.m12()} {t.m21()} {t.m22()} {t.dx()} {t.dy()})"
            nested = ET.SubElement(root, "g", {"transform": transform})
            for child in list(svgroot):
                nested.append(child)
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)

class GlyphTool(QWidget):
    def __init__(self):
        super().__init__()
        self.parts_dir = Path.cwd() / "stroke_parts"
        self.parts_dir.mkdir(parents=True, exist_ok=True)
        self.part_paths = []
        self._build()

    def _build(self):
        root = QHBoxLayout(self)
        split = QSplitter()
        left = QWidget(); ll = QVBoxLayout(left)
        ll.addWidget(QLabel("可复用笔画 / 部件"))
        self.parts = QListWidget()
        ll.addWidget(self.parts)
        b_import = QPushButton("导入 SVG 零件")
        b_import.clicked.connect(self.import_part)
        ll.addWidget(b_import)
        b_add = QPushButton("加入画布")
        b_add.clicked.connect(self.add_part)
        ll.addWidget(b_add)
        b_bg = QPushButton("导入参考 PNG")
        b_bg.clicked.connect(self.import_bg)
        ll.addWidget(b_bg)
        split.addWidget(left)

        center = QWidget(); cl = QVBoxLayout(center)
        cl.addWidget(QLabel("造字画布（1000 × 1000；拖动零件调整位置）"))
        self.canvas = GlyphCanvas()
        cl.addWidget(self.canvas)
        controls = QHBoxLayout()
        for title, scale, rot, mirror in [
            ("放大",1.1,0,False),("缩小",0.9,0,False),
            ("左转",1,-5,False),("右转",1,5,False),("水平镜像",1,0,True)]:
            b = QPushButton(title)
            b.clicked.connect(lambda checked=False,s=scale,r=rot,m=mirror:self.canvas.transform_selected(s,r,m))
            controls.addWidget(b)
        cl.addLayout(controls)
        split.addWidget(center)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(QLabel("当前字形信息"))
        form = QFormLayout()
        self.char_id = QLineEdit()
        self.variant = QLineEdit()
        self.codepoint = QLineEdit()
        self.formula = QLineEdit()
        form.addRow("字集编号", self.char_id)
        form.addRow("异体字组", self.variant)
        form.addRow("Unicode / PUA", self.codepoint)
        form.addRow("零件组合公式", self.formula)
        rl.addLayout(form)
        b_export = QPushButton("导出当前字形 SVG")
        b_export.clicked.connect(self.export_glyph)
        rl.addWidget(b_export)
        b_map = QPushButton("写入 glyph_map.csv")
        b_map.clicked.connect(self.write_map)
        rl.addWidget(b_map)
        rl.addStretch()
        split.addWidget(right)
        split.setSizes([230, 900, 300])
        root.addWidget(split)
        self.refresh_parts()

    def refresh_parts(self):
        self.parts.clear(); self.part_paths = []
        for p in sorted(self.parts_dir.glob("*.svg")):
            self.parts.addItem(p.stem); self.part_paths.append(p)

    def import_part(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "选择 SVG 笔画零件", "", "SVG (*.svg)")
        for src in paths:
            p = Path(src)
            dest = self.parts_dir / p.name
            if p.resolve() != dest.resolve():
                import shutil; shutil.copy2(p, dest)
            meta = dest.with_suffix(".json")
            if not meta.exists():
                meta.write_text(json.dumps({
                    "part_id": dest.stem,
                    "style_tag": "未分类",
                    "anchors": {},
                    "svg_path": dest.name,
                    "base_line": 0
                }, ensure_ascii=False, indent=2), encoding="utf-8")
        self.refresh_parts()

    def add_part(self):
        row = self.parts.currentRow()
        if row < 0: return
        item = self.canvas.add_svg(str(self.part_paths[row]))
        item.source_path = str(self.part_paths[row])

    def import_bg(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择参考单字 PNG", "", "PNG (*.png)")
        if path: self.canvas.load_reference(path)

    def export_glyph(self):
        cid = self.char_id.text().strip() or "UNASSIGNED"
        path, _ = QFileDialog.getSaveFileName(self, "导出字形 SVG", f"{cid}.svg", "SVG (*.svg)")
        if not path: return
        try:
            self.canvas.export_svg(path)
            QMessageBox.information(self, "导出完成", f"SVG 已保存：{path}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))

    def write_map(self):
        cid = self.char_id.text().strip()
        cp = self.codepoint.text().strip()
        if not cid or not cp:
            QMessageBox.warning(self, "信息不足", "请填写字集编号和 Unicode/PUA 码位"); return
        path, _ = QFileDialog.getSaveFileName(self, "保存 glyph_map.csv", "glyph_map.csv", "CSV (*.csv)")
        if not path: return
        fields = ["char_id","variant_group","unicode_or_pua","svg_file","parts_formula"]
        exists = Path(path).exists()
        with open(path, "a", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            if not exists: w.writeheader()
            w.writerow({"char_id":cid,"variant_group":self.variant.text().strip(),
                        "unicode_or_pua":cp,"svg_file":f"glyphs/{cid}.svg",
                        "parts_formula":self.formula.text().strip()})
        QMessageBox.information(self, "完成", "字形映射已写入")

