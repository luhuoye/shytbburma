import json
from pathlib import Path
import fitz
from PyQt6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QPushButton, QListWidget, QLabel,
    QFileDialog, QLineEdit, QMessageBox, QSplitter, QGroupBox, QFormLayout,
    QInputDialog
)
from PyQt6.QtGui import QPixmap, QImage, QKeySequence, QShortcut
from PyQt6.QtCore import Qt
from .canvas import CropCanvas
from .processor import export_crops

class CropTool(QWidget):
    def __init__(self):
        super().__init__()
        self.pdf_path = None
        self.doc = None
        self.page_index = 0
        self.page_pix = None
        self.scale = 2.5
        self._build_ui()
        QShortcut(QKeySequence("Ctrl+Z"), self, activated=self.canvas.remove_last)

    def _build_ui(self):
        root = QHBoxLayout(self)
        split = QSplitter()
        left = QWidget(); ll = QVBoxLayout(left)
        self.btn_open = QPushButton("打开 PDF")
        self.btn_open.clicked.connect(self.open_pdf)
        ll.addWidget(self.btn_open)
        ll.addWidget(QLabel("PDF 页面"))
        self.pages = QListWidget()
        self.pages.currentRowChanged.connect(self.load_page)
        ll.addWidget(self.pages)
        split.addWidget(left)

        center = QWidget(); cl = QVBoxLayout(center)
        bar = QHBoxLayout()
        self.page_label = QLabel("请先打开 PDF")
        self.btn_fit = QPushButton("适合窗口")
        self.btn_fit.clicked.connect(self.fit_page)
        self.btn_del = QPushButton("删除选中框")
        self.btn_del.clicked.connect(self.canvas_delete)
        bar.addWidget(self.page_label); bar.addStretch(); bar.addWidget(self.btn_fit); bar.addWidget(self.btn_del)
        cl.addLayout(bar)
        self.canvas = CropCanvas(self.refresh_box_list)
        cl.addWidget(self.canvas)
        split.addWidget(center)

        right = QWidget(); rl = QVBoxLayout(right)
        rl.addWidget(QLabel("本页已框选单字"))
        self.box_list = QListWidget()
        rl.addWidget(self.box_list)
        form = QFormLayout()
        self.char_id = QLineEdit()
        self.char_id.setPlaceholderText("填写真实字集编号；可稍后补录")
        self.variant = QLineEdit()
        self.note = QLineEdit()
        form.addRow("字集编号", self.char_id)
        form.addRow("异体字组", self.variant)
        form.addRow("备注", self.note)
        rl.addLayout(form)
        self.out_dir = QLineEdit(str(Path.cwd() / "yi_project_data"))
        btn_dir = QPushButton("选择输出目录")
        btn_dir.clicked.connect(self.choose_dir)
        rl.addWidget(self.out_dir); rl.addWidget(btn_dir)
        self.btn_export = QPushButton("导出本页框选")
        self.btn_export.clicked.connect(self.export_page)
        rl.addWidget(self.btn_export)
        self.btn_save = QPushButton("保存框选模板")
        self.btn_save.clicked.connect(self.save_template)
        self.btn_load = QPushButton("加载框选模板")
        self.btn_load.clicked.connect(self.load_template)
        rl.addWidget(self.btn_save); rl.addWidget(self.btn_load)
        rl.addStretch()
        split.addWidget(right)
        split.setSizes([210, 900, 300])
        root.addWidget(split)

    def open_pdf(self):
        path, _ = QFileDialog.getOpenFileName(self, "选择扫描版 PDF", "", "PDF 文件 (*.pdf)")
        if not path: return
        try:
            self.doc = fitz.open(path)
            self.pdf_path = path
            self.pages.clear()
            for i in range(len(self.doc)):
                self.pages.addItem(f"第 {i+1} 页")
            self.pages.setCurrentRow(0)
        except Exception as e:
            QMessageBox.critical(self, "打开失败", str(e))

    def load_page(self, index):
        if not self.doc or index < 0: return
        self.page_index = index
        page = self.doc.load_page(index)
        pix = page.get_pixmap(matrix=fitz.Matrix(self.scale, self.scale), alpha=False)
        self.page_pix = pix
        image = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
        self.canvas.set_page(QPixmap.fromImage(image))
        self.page_label.setText(f"{Path(self.pdf_path).name}  |  第 {index+1}/{len(self.doc)} 页")
        self.refresh_box_list()

    def fit_page(self):
        if self.canvas.scene.sceneRect().isValid():
            self.canvas.fitInView(self.canvas.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def canvas_delete(self):
        self.canvas.delete_selected()

    def refresh_box_list(self):
        self.box_list.clear()
        for i, _ in enumerate(self.canvas.get_rects(), 1):
            self.box_list.addItem(f"框选 {i:03d}")

    def choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择项目数据输出目录", self.out_dir.text())
        if d: self.out_dir.setText(d)

    def export_page(self):
        if not self.page_pix:
            QMessageBox.warning(self, "提示", "请先打开 PDF 并选择页面"); return
        rects = self.canvas.get_rects()
        if not rects:
            QMessageBox.warning(self, "提示", "当前页面还没有框选区域"); return
        try:
            result = export_crops(self.pdf_path, self.page_index, self.page_pix, rects,
                                  self.out_dir.text(), self.char_id.text().strip(),
                                  self.variant.text().strip(), self.note.text().strip())
            QMessageBox.information(self, "导出完成", f"已导出 {len(rects)} 个 PNG\n{result[0]}\n清单：{result[1]}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))

    def save_template(self):
        if not self.pdf_path: return
        path, _ = QFileDialog.getSaveFileName(self, "保存框选模板", "crop_template.json", "JSON (*.json)")
        if not path: return
        data = {"pdf_path": self.pdf_path, "page_index": self.page_index,
                "scale": self.scale, "boxes": [[r.x(),r.y(),r.width(),r.height()] for r in self.canvas.get_rects()]}
        Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        QMessageBox.information(self, "完成", "框选模板已保存")

    def load_template(self):
        path, _ = QFileDialog.getOpenFileName(self, "加载框选模板", "", "JSON (*.json)")
        if not path: return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            pdf = data["pdf_path"]
            if not self.doc or self.pdf_path != pdf:
                self.doc = fitz.open(pdf); self.pdf_path = pdf
                self.pages.clear()
                for i in range(len(self.doc)): self.pages.addItem(f"第 {i+1} 页")
            self.pages.setCurrentRow(data["page_index"])
            self.canvas.set_page(self.canvas.pixmap_item.pixmap() if self.canvas.pixmap_item else QPixmap())
            for x,y,w,h in data["boxes"]:
                from PyQt6.QtCore import QRectF
                self.canvas.add_box(QRectF(x,y,w,h))
        except Exception as e:
            QMessageBox.critical(self, "加载失败", str(e))
