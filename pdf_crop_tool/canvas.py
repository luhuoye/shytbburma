from PyQt6.QtWidgets import QGraphicsView, QGraphicsScene, QGraphicsPixmapItem, QGraphicsRectItem
from PyQt6.QtGui import QPixmap, QPen, QColor, QBrush
from PyQt6.QtCore import Qt, QRectF, QPointF

class CropCanvas(QGraphicsView):
    """PDF 页面画布。框选坐标始终使用 PDF 渲染图的像素坐标。"""
    def __init__(self, on_boxes_changed=None):
        super().__init__()
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setMouseTracking(True)
        self.pixmap_item = None
        self.boxes = []   # {'rect': QRectF, 'item': QGraphicsRectItem}
        self.start = None
        self.rubber = None
        self.on_boxes_changed = on_boxes_changed
        self.setBackgroundBrush(QBrush(QColor("#333333")))

    def set_page(self, pixmap):
        self.scene.clear()
        self.boxes.clear()
        self.pixmap_item = self.scene.addPixmap(pixmap)
        self.pixmap_item.setZValue(-10)
        self.scene.setSceneRect(QRectF(pixmap.rect()))
        self.fitInView(self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def add_box(self, rect):
        rect = rect.normalized().intersected(self.scene.sceneRect())
        if rect.width() < 3 or rect.height() < 3:
            return
        item = QGraphicsRectItem(rect)
        item.setPen(QPen(QColor("#ff4040"), 2))
        item.setBrush(QBrush(QColor(255, 50, 50, 28)))
        item.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsSelectable, True)
        item.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable, True)
        item.setZValue(5)
        self.scene.addItem(item)
        self.boxes.append({"rect": rect, "item": item})
        self._sync()
        if self.on_boxes_changed:
            self.on_boxes_changed()

    def _sync(self):
        for box in self.boxes:
            box["rect"] = box["item"].sceneBoundingRect().intersected(self.scene.sceneRect())

    def delete_selected(self):
        selected = [b for b in self.boxes if b["item"].isSelected()]
        for b in selected:
            self.scene.removeItem(b["item"])
            self.boxes.remove(b)
        self._sync()
        if self.on_boxes_changed:
            self.on_boxes_changed()

    def remove_last(self):
        if self.boxes:
            b = self.boxes.pop()
            self.scene.removeItem(b["item"])
            if self.on_boxes_changed:
                self.on_boxes_changed()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            p = self.mapToScene(event.position().toPoint())
            hit = self.scene.itemAt(p, self.transform())
            if hit is None or hit == self.pixmap_item:
                self.start = p
                self.rubber = QGraphicsRectItem(QRectF(p, p))
                self.rubber.setPen(QPen(QColor("#00d7ff"), 2, Qt.PenStyle.DashLine))
                self.rubber.setZValue(20)
                self.scene.addItem(self.rubber)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.start is not None and self.rubber is not None:
            p = self.mapToScene(event.position().toPoint())
            self.rubber.setRect(QRectF(self.start, p).normalized())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.start is not None and self.rubber is not None:
            rect = self.rubber.rect()
            self.scene.removeItem(self.rubber)
            self.rubber = None
            self.start = None
            self.add_box(rect)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete:
            self.delete_selected()
        else:
            super().keyPressEvent(event)

    def get_rects(self):
        self._sync()
        return [QRectF(b["rect"]) for b in self.boxes]
