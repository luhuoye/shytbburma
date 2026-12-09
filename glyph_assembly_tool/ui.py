import csv,json,math,xml.etree.ElementTree as ET
from pathlib import Path
from PyQt6.QtWidgets import QWidget,QHBoxLayout,QVBoxLayout,QPushButton,QListWidget,QLabel,QFileDialog,QMessageBox,QLineEdit,QFormLayout,QSplitter,QGraphicsView,QGraphicsScene,QGraphicsPixmapItem,QGraphicsItem,QComboBox,QDoubleSpinBox,QSpinBox,QInputDialog,QColorDialog,QMenu,QGraphicsPathItem,QGraphicsTextItem,QGraphicsItemGroup
from PyQt6.QtGui import QPixmap,QPen,QColor,QBrush,QPainterPath,QPainter,QTransform
from PyQt6.QtCore import Qt,QRectF,QPointF
from PyQt6.QtSvgWidgets import QGraphicsSvgItem

class GlyphCanvas(QGraphicsView):
    """面向字形构造的CAD式画布：网格、正交、对象捕捉、缩放和平移。"""
    def __init__(self):
        super().__init__()
        self.scene=QGraphicsScene(self); self.setScene(self.scene); self.setSceneRect(0,0,1000,1000)
        self.setBackgroundBrush(QBrush(QColor('#f8f9fb')))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.bg=None; self.tool='select'; self.start=None; self.preview_item=None
        self.polygon_points=[]; self.snap_enabled=True; self.snap_divisions=4
        self.show_grid=True; self.ortho_enabled=False; self.grid_spacing=25
        self.stroke_width=12; self.stroke_color=QColor('#171717'); self.polygon_sides=6
        self.letter_frames=[]; self.basic_items=[]; self.anchor_marks=[]; self._pan_pos=None

    def drawBackground(self,painter,rect):
        super().drawBackground(painter,rect)
        if not self.show_grid:return
        left=int(math.floor(rect.left()/self.grid_spacing)*self.grid_spacing)
        top=int(math.floor(rect.top()/self.grid_spacing)*self.grid_spacing)
        pen=QPen(QColor('#e2e6ec'),0); pen.setCosmetic(True); painter.setPen(pen)
        x=left
        while x<=rect.right():
            painter.drawLine(QPointF(x,rect.top()),QPointF(x,rect.bottom())); x+=self.grid_spacing
        y=top
        while y<=rect.bottom():
            painter.drawLine(QPointF(rect.left(),y),QPointF(rect.right(),y)); y+=self.grid_spacing
        axis=QPen(QColor('#aab4c0'),0); axis.setCosmetic(True); painter.setPen(axis)
        painter.drawLine(QPointF(0,rect.top()),QPointF(0,rect.bottom()))
        painter.drawLine(QPointF(rect.left(),0),QPointF(rect.right(),0))

    def set_grid(self,value):
        self.show_grid=bool(value); self.viewport().update()
    def set_ortho(self,value): self.ortho_enabled=bool(value)
    def load_reference(self,path):
        if self.bg:self.scene.removeItem(self.bg)
        pix=QPixmap(path); self.bg=QGraphicsPixmapItem(pix); self.bg.setOpacity(.22)
        self.bg.setPos((1000-pix.width())/2,(1000-pix.height())/2); self.bg.setZValue(-100); self.scene.addItem(self.bg)
    def set_tool(self,tool):
        self.tool=tool; self.polygon_points=[]; self.start=None
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag if tool=='select' else QGraphicsView.DragMode.NoDrag)
        if self.preview_item and self.preview_item.scene():self.scene.removeItem(self.preview_item)
        self.preview_item=None
    def _object_points(self,item):
        r=item.boundingRect()
        local=[r.topLeft(),QPointF(r.center().x(),r.top()),r.topRight(),
               QPointF(r.right(),r.center().y()),r.bottomRight(),
               QPointF(r.center().x(),r.bottom()),r.bottomLeft(),
               QPointF(r.left(),r.center().y()),r.center()]
        pts=[item.mapToScene(q) for q in local]
        n=max(2,self.snap_divisions)
        for k in range(1,n):
            t=k/n
            pts.extend([item.mapToScene(QPointF(r.left()+r.width()*t,r.top())),
                        item.mapToScene(QPointF(r.left()+r.width()*t,r.bottom())),
                        item.mapToScene(QPointF(r.left(),r.top()+r.height()*t)),
                        item.mapToScene(QPointF(r.right(),r.top()+r.height()*t))])
        return pts
    def _snap(self,p):
        if not self.snap_enabled:return p
        best=p; bestd=10.0; mouse=self.mapFromScene(p)
        for item in self.scene.items():
            if item is self.bg or not isinstance(item,(QGraphicsPathItem,QGraphicsSvgItem)):
                continue
            for q in self._object_points(item):
                d=QLineF(QPointF(mouse),self.mapFromScene(q)).length()
                if d<bestd:best,bestd=q,d
        return best
    def _constrain(self,p):
        if not self.ortho_enabled or self.start is None:return p
        dx=p.x()-self.start.x(); dy=p.y()-self.start.y()
        return QPointF(p.x(),self.start.y()) if abs(dx)>=abs(dy) else QPointF(self.start.x(),p.y())
    def _make_path(self,tool,r):
        p=QPainterPath(); r=r.normalized()
        if tool in ('rect','letter_rect'):p.addRect(r)
        elif tool in ('ellipse','circle','letter_circle'):
            if tool=='circle':
                side=min(r.width(),r.height()); r=QRectF(r.left(),r.top(),side,side)
            p.addEllipse(r)
        elif tool=='line':p.moveTo(r.topLeft());p.lineTo(r.bottomRight())
        elif tool=='hline':p.moveTo(r.left(),r.center().y());p.lineTo(r.right(),r.center().y())
        elif tool=='vline':p.moveTo(r.center().x(),r.top());p.lineTo(r.center().x(),r.bottom())
        elif tool=='triangle':p.moveTo(r.center().x(),r.top());p.lineTo(r.right(),r.bottom());p.lineTo(r.left(),r.bottom());p.closeSubpath()
        elif tool=='square':
            side=min(r.width(),r.height());p.addRect(QRectF(r.left(),r.top(),side,side))
        elif tool in ('pentagon','hexagon','polygon'):
            n=5 if tool=='pentagon' else (6 if tool=='hexagon' else self.polygon_sides)
            for i in range(n):
                a=-math.pi/2+2*math.pi*i/n
                q=QPointF(r.center().x()+r.width()/2*math.cos(a),r.center().y()+r.height()/2*math.sin(a))
                p.moveTo(q) if i==0 else p.lineTo(q)
            p.closeSubpath()
        elif tool=='arc':p.arcMoveTo(r,0);p.arcTo(r,0,180)
        elif tool=='spline':p.moveTo(r.topLeft());p.cubicTo(r.right(),r.top(),r.left(),r.bottom(),r.bottomRight())
        return p
    def _add_path(self,path,letter=False):
        item=QGraphicsPathItem(path); color=QColor('#d0008f') if letter else self.stroke_color
        pen=QPen(color,self.stroke_width if not letter else max(2,self.stroke_width*.45))
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin); pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        item.setPen(pen); item.setBrush(QBrush(QColor(208,0,143,18)) if letter else QBrush(Qt.BrushStyle.NoBrush))
        item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        item.setZValue(10 if letter else 1); item.setData(0,'字线' if letter else '图形'); self.scene.addItem(item)
        if letter:self.letter_frames.append(item)
        return item
    def _finish_points(self,close=False):
        if len(self.polygon_points)<2:self.polygon_points=[];return
        path=QPainterPath(self.polygon_points[0])
        for q in self.polygon_points[1:]:path.lineTo(q)
        if close:path.closeSubpath()
        self._add_path(path,close); self.polygon_points=[]
        if self.preview_item and self.preview_item.scene():self.scene.removeItem(self.preview_item)
        self.preview_item=None
    def mousePressEvent(self,e):
        if e.button()==Qt.MouseButton.MiddleButton:
            self._pan_pos=e.position().toPoint(); self.setCursor(Qt.CursorShape.ClosedHandCursor); e.accept();return
        if e.button()==Qt.MouseButton.RightButton and self.tool in ('polyline','letter_free'):
            self._finish_points(self.tool=='letter_free'); e.accept();return
        if e.button()==Qt.MouseButton.LeftButton and self.tool!='select':
            p=self._snap(self.mapToScene(e.position().toPoint()))
            if self.tool in ('polyline','letter_free'):
                if self.tool=='letter_free' and len(self.polygon_points)>2 and QLineF(self.mapFromScene(p),self.mapFromScene(self.polygon_points[0])).length()<10:
                    self._finish_points(True)
                else:self.polygon_points.append(p)
                e.accept();return
            self.start=p; self.preview_item=None; e.accept();return
        super().mousePressEvent(e)
    def mouseMoveEvent(self,e):
        if self._pan_pos is not None:
            d=e.position().toPoint()-self._pan_pos;self._pan_pos=e.position().toPoint()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-d.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-d.y());e.accept();return
        if self.start is not None:
            p=self._constrain(self._snap(self.mapToScene(e.position().toPoint())))
            path=self._make_path(self.tool,QRectF(self.start,p))
            if self.preview_item and self.preview_item.scene():self.scene.removeItem(self.preview_item)
            self.preview_item=QGraphicsPathItem(path);pen=QPen(QColor('#008bd2'),1,Qt.PenStyle.DashLine);pen.setCosmetic(True)
            self.preview_item.setPen(pen);self.preview_item.setBrush(QBrush(Qt.BrushStyle.NoBrush));self.scene.addItem(self.preview_item);e.accept();return
        super().mouseMoveEvent(e)
    def mouseReleaseEvent(self,e):
        if e.button()==Qt.MouseButton.MiddleButton and self._pan_pos is not None:
            self._pan_pos=None;self.setCursor(Qt.CursorShape.ArrowCursor);e.accept();return
        if e.button()==Qt.MouseButton.LeftButton and self.start is not None:
            p=self._constrain(self._snap(self.mapToScene(e.position().toPoint())))
            path=self._make_path(self.tool,QRectF(self.start,p))
            if self.preview_item and self.preview_item.scene():self.scene.removeItem(self.preview_item)
            self.preview_item=None;self._add_path(path,self.tool.startswith('letter_'));self.start=None;e.accept();return
        super().mouseReleaseEvent(e)
    def mouseDoubleClickEvent(self,e):
        if self.tool in ('polyline','letter_free'):
            self._finish_points(self.tool=='letter_free');e.accept();return
        super().mouseDoubleClickEvent(e)
    def wheelEvent(self,e):
        factor=1.15 if e.angleDelta().y()>0 else 1/1.15
        self.scale(factor,factor);e.accept()
    def contextMenuEvent(self,e):
        items=self.selected_items()
        if not items:return
        menu=QMenu(self);delete=menu.addAction('删除所选图形');duplicate=menu.addAction('复制所选图形');menu.addSeparator()
        front=menu.addAction('置于顶层');back=menu.addAction('置于底层');chosen=menu.exec(e.globalPos())
        if chosen==delete:
            for item in items:self.scene.removeItem(item)
        elif chosen==duplicate:
            for item in items:
                if isinstance(item,QGraphicsPathItem):
                    cp=QGraphicsPathItem(item.path());cp.setPen(item.pen());cp.setBrush(item.brush());cp.setPos(item.pos()+QPointF(15,15));cp.setRotation(item.rotation());cp.setScale(item.scale());cp.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);cp.setData(0,item.data(0));self.scene.addItem(cp)
        elif chosen==front:
            for item in items:item.setZValue(50)
        elif chosen==back:
            for item in items:item.setZValue(0)
    def keyPressEvent(self,e):
        if e.key()==Qt.Key.Key_Delete or e.key()==Qt.Key.Key_Backspace:
            for item in self.selected_items():self.scene.removeItem(item)
            e.accept();return
        if e.matches(QKeySequence.StandardKey.SelectAll):
            for item in self.scene.items():
                if item is not self.bg and item.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable:item.setSelected(True)
            e.accept();return
        if e.key()==Qt.Key.Key_Escape:
            self.start=None;self.polygon_points=[]
            if self.preview_item and self.preview_item.scene():self.scene.removeItem(self.preview_item)
            self.preview_item=None;e.accept();return
        super().keyPressEvent(e)
    def selected_items(self):return [i for i in self.scene.selectedItems() if i is not self.bg]
    def transform_selected(self,scale=1,rotate=0,mirror=False):
        for i in self.selected_items():
            i.setTransformOriginPoint(i.boundingRect().center());i.setScale(i.scale()*scale);i.setRotation(i.rotation()+rotate)
            if mirror:i.setTransform(i.transform().scale(-1,1))
    def change_color(self,color):
        for i in self.selected_items():
            if hasattr(i,'pen'):
                pen=i.pen();pen.setColor(color);i.setPen(pen)
    def set_width(self,w):
        self.stroke_width=w
        for i in self.selected_items():
            if hasattr(i,'pen'):
                pen=i.pen();pen.setWidthF(w);i.setPen(pen)
    def mark_basic(self):
        for i in self.selected_items():i.setData(0,'基本笔画');i.setData(1,True)
    def group_selected(self):
        items=self.selected_items()
        if len(items)<2:return
        group=self.scene.createItemGroup(items);group.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
    def ungroup_selected(self):
        for i in self.selected_items():
            if isinstance(i,QGraphicsItemGroup):self.scene.destroyItemGroup(i)
    def divide_selected(self,count=2):
        for i in self.selected_items():
            r=i.mapRectToScene(i.boundingRect())
            for k in range(1,count):
                x=r.left()+r.width()*k/count;line=self.scene.addLine(x,r.top(),x,r.bottom(),QPen(QColor('#00a0ff'),1,Qt.PenStyle.DashLine));line.setZValue(20)
    def divide_by_distance(self,distance=100):
        for i in self.selected_items():
            r=i.mapRectToScene(i.boundingRect());count=max(1,int(r.width()/max(1,distance)))
            for k in range(1,count+1):
                x=r.left()+min(k*distance,r.width());line=self.scene.addLine(x,r.top(),x,r.bottom(),QPen(QColor('#00a0ff'),1,Qt.PenStyle.DashLine));line.setZValue(20)
    def fill_selected(self):
        for i in self.selected_items():
            if hasattr(i,'setBrush'):i.setBrush(QBrush(self.stroke_color))
    def offset_copy(self,dx=20,dy=20):
        for i in self.selected_items():
            if isinstance(i,QGraphicsPathItem):
                cp=QGraphicsPathItem(i.path());cp.setPen(i.pen());cp.setBrush(i.brush());cp.setPos(i.pos().x()+dx,i.pos().y()+dy);cp.setRotation(i.rotation());cp.setScale(i.scale());cp.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);cp.setData(0,'偏移副本');self.scene.addItem(cp)
    def merge_selected(self):
        items=[i for i in self.selected_items() if isinstance(i,QGraphicsPathItem)]
        if len(items)<2:return
        merged=QPainterPath()
        for i in items:merged=merged.united(i.mapToScene(i.path()))
        for i in items:self.scene.removeItem(i)
        item=QGraphicsPathItem(merged);item.setPen(QPen(self.stroke_color,self.stroke_width));item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);self.scene.addItem(item)
    def add_dimensions(self):
        for i in self.selected_items():
            r=i.mapRectToScene(i.boundingRect());pen=QPen(QColor('#0077aa'),1);pen.setCosmetic(True)
            self.scene.addLine(r.left(),r.bottom()+18,r.right(),r.bottom()+18,pen);t=self.scene.addText(f'{r.width():.1f}');t.setDefaultTextColor(QColor('#0077aa'));t.setPos(r.center().x()-15,r.bottom()+20)
            self.scene.addLine(r.right()+18,r.top(),r.right()+18,r.bottom(),pen);t2=self.scene.addText(f'{r.height():.1f}');t2.setDefaultTextColor(QColor('#0077aa'));t2.setPos(r.right()+20,r.center().y())
    def export_svg(self,path):
        root=ET.Element('svg',{'xmlns':'http://www.w3.org/2000/svg','width':'1000','height':'1000','viewBox':'0 0 1000 1000'})
        for i in self.scene.items():
            if i is self.bg:continue
            if isinstance(i,QGraphicsPathItem):
                subpaths=[]
                for poly in i.path().toSubpathPolygons():
                    if not poly:continue
                    commands=[f'M{poly[0].x():.2f},{poly[0].y():.2f}']+[f'L{pt.x():.2f},{pt.y():.2f}' for pt in list(poly)[1:]]
                    if len(poly)>2 and (poly[0]-poly[-1]).manhattanLength()<.01:commands.append('Z')
                    subpaths.append(' '.join(commands))
                t=i.sceneTransform();fill=i.brush().color().name() if i.brush().style()!=Qt.BrushStyle.NoBrush else 'none'
                attrs={'d':' '.join(subpaths),'fill':fill,'stroke':i.pen().color().name(),'stroke-width':str(i.pen().widthF()),'transform':f'matrix({t.m11()} {t.m12()} {t.m21()} {t.m22()} {t.dx()} {t.dy()})'}
                if i.data(0)=='字线':attrs['data-role']='letter-frame'
                if i.data(0)=='基本笔画':attrs['data-role']='basic-stroke'
                ET.SubElement(root,'path',attrs)
            elif isinstance(i,QGraphicsSvgItem):
                src=getattr(i,'source_path',None)
                if src:
                    sr=ET.fromstring(Path(src).read_text(encoding='utf-8'));t=i.sceneTransform();g=ET.SubElement(root,'g',{'transform':f'matrix({t.m11()} {t.m12()} {t.m21()} {t.m22()} {t.dx()} {t.dy()})'});[g.append(ch) for ch in list(sr)]
        ET.ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
    def export_png(self,path):
        from PyQt6.QtGui import QImage
        image=QImage(1000,1000,QImage.Format.Format_ARGB32);image.fill(Qt.GlobalColor.transparent);p=QPainter(image)
        old_bg=self.bg;old_brush=self.scene.backgroundBrush();self.scene.setBackgroundBrush(QBrush(Qt.BrushStyle.NoBrush))
        if old_bg:old_bg.setVisible(False)
        self.scene.render(p,QRectF(0,0,1000,1000),QRectF(0,0,1000,1000));p.end();self.scene.setBackgroundBrush(old_brush)
        if old_bg:old_bg.setVisible(True)
        image.save(path)

class GlyphTool(QWidget):
    def __init__(self):
        super().__init__();self.parts_dir=Path.cwd()/'stroke_parts';self.parts_dir.mkdir(parents=True,exist_ok=True);self.part_paths=[];self._build()
    def _build(self):
        root=QHBoxLayout(self);split=QSplitter();left=QWidget();ll=QVBoxLayout(left);ll.addWidget(QLabel('可复用笔画 / 部件'));self.parts=QListWidget();ll.addWidget(self.parts)
        for label,fn in [('导入 SVG 零件',self.import_part),('加入画布',self.add_part),('导入参考 PNG',self.import_bg)]:
            b=QPushButton(label);b.clicked.connect(fn);ll.addWidget(b)
        split.addWidget(left);center=QWidget();cl=QVBoxLayout(center);cl.addWidget(QLabel('CAD 造字画布：网格 / 正交 / 对象捕捉 / 滚轮缩放 / 中键平移'))
        self.canvas=GlyphCanvas();cl.addWidget(self.canvas)
        tools=QHBoxLayout();self.tool=QComboBox();self.tool.addItems(['选择/移动','直线','横线','竖线','正圆','椭圆','矩形','正方形','正三角形','弧线','样条曲线','正五边形','正六边形','正多边形','多段线','字线-矩形','字线-圆形','字线-自由封闭'])
        self.tool.currentIndexChanged.connect(self.change_tool);tools.addWidget(self.tool)
        for text,scale,rot,mir in [('放大',1.1,0,False),('缩小',.9,0,False),('左转',1,-5,False),('右转',1,5,False),('镜像',1,0,True)]:
            b=QPushButton(text);b.clicked.connect(lambda checked=False,s=scale,r=rot,m=mir:self.canvas.transform_selected(s,r,m));tools.addWidget(b)
        cl.addLayout(tools);ops=QHBoxLayout()
        for text,fn in [('设为基本笔画',self.canvas.mark_basic),('组合',self.canvas.group_selected),('分解组合',self.canvas.ungroup_selected),('合并图形',self.canvas.merge_selected),('填充',self.canvas.fill_selected),('偏移复制',self.offset),('尺寸标注',self.canvas.add_dimensions),('颜色',self.choose_color),('定数划分',self.divide),('定距划分',self.divide_distance),('导出字线/图形 PNG',self.export_png),('导出 SVG',self.export_svg)]:
            b=QPushButton(text);b.clicked.connect(fn);ops.addWidget(b)
        cl.addLayout(ops);split.addWidget(center)
        right=QWidget();rl=QVBoxLayout(right);rl.addWidget(QLabel('字形信息'));form=QFormLayout();self.char_id=QLineEdit();self.variant=QLineEdit();self.codepoint=QLineEdit();self.formula=QLineEdit();form.addRow('字集编号',self.char_id);form.addRow('异体字组',self.variant);form.addRow('Unicode / PUA',self.codepoint);form.addRow('零件组合公式',self.formula);rl.addLayout(form)
        self.width=QDoubleSpinBox();self.width.setRange(1,100);self.width.setValue(12);self.width.valueChanged.connect(self.canvas.set_width);rl.addWidget(QLabel('统一笔画粗细'));rl.addWidget(self.width)
        self.polygon_count=QSpinBox();self.polygon_count.setRange(3,100);self.polygon_count.setValue(6);self.polygon_count.valueChanged.connect(lambda v:setattr(self.canvas,'polygon_sides',v));rl.addWidget(QLabel('正多边形边数'));rl.addWidget(self.polygon_count)
        self.divisions=QSpinBox();self.divisions.setRange(2,100);self.divisions.setValue(4);rl.addWidget(QLabel('锚点细分数量'));rl.addWidget(self.divisions);self.divisions.valueChanged.connect(lambda v:setattr(self.canvas,'snap_divisions',v))
        self.snap=QPushButton('锚点吸附：开启');self.snap.setCheckable(True);self.snap.setChecked(True);self.snap.toggled.connect(self.toggle_snap);rl.addWidget(self.snap)
        self.grid=QPushButton('网格：显示');self.grid.setCheckable(True);self.grid.setChecked(True);self.grid.toggled.connect(self.toggle_grid);rl.addWidget(self.grid)
        self.ortho=QPushButton('正交约束：关闭');self.ortho.setCheckable(True);self.ortho.setChecked(False);self.ortho.toggled.connect(self.toggle_ortho);rl.addWidget(self.ortho)
        rl.addWidget(QLabel('CAD 操作：鼠标滚轮缩放；按住中键平移；Delete 删除；Ctrl+A 全选；Esc 取消当前绘制。'))
        b=QPushButton('导出当前字形 SVG');b.clicked.connect(self.export_svg);rl.addWidget(b);b=QPushButton('导出字线 PNG');b.clicked.connect(self.export_png);rl.addWidget(b);b=QPushButton('写入 glyph_map.csv');b.clicked.connect(self.write_map);rl.addWidget(b);rl.addStretch();split.addWidget(right);split.setSizes([210,950,300]);root.addWidget(split);self.refresh_parts()
    def change_tool(self,i):
        mapping=['select','line','hline','vline','circle','ellipse','rect','square','triangle','arc','spline','pentagon','hexagon','polygon','polyline','letter_rect','letter_circle','letter_free'];self.canvas.set_tool(mapping[i])
    def toggle_snap(self,v):self.canvas.snap_enabled=v;self.snap.setText('锚点吸附：开启' if v else '锚点吸附：关闭')
    def toggle_grid(self,v):self.canvas.set_grid(v);self.grid.setText('网格：显示' if v else '网格：隐藏')
    def toggle_ortho(self,v):self.canvas.set_ortho(v);self.ortho.setText('正交约束：开启' if v else '正交约束：关闭')
    def choose_color(self):
        c=QColorDialog.getColor(self.canvas.stroke_color,self)
        if c.isValid():self.canvas.stroke_color=c;self.canvas.change_color(c)
    def divide(self):
        n,ok=QInputDialog.getInt(self,'定数划分','划分份数',4,2,100)
        if ok:self.canvas.divide_selected(n)
    def divide_distance(self):
        n,ok=QInputDialog.getInt(self,'定距划分','间距（画布单位）',100,1,1000)
        if ok:self.canvas.divide_by_distance(n)
    def offset(self):
        dx,ok=QInputDialog.getInt(self,'偏移复制','水平偏移量',20,-1000,1000)
        if not ok:return
        dy,ok=QInputDialog.getInt(self,'偏移复制','垂直偏移量',20,-1000,1000)
        if ok:self.canvas.offset_copy(dx,dy)
    def export_svg(self):
        cid=self.char_id.text().strip() or 'UNASSIGNED';p,_=QFileDialog.getSaveFileName(self,'导出 SVG',f'{cid}.svg','SVG (*.svg)')
        if p:
            try:self.canvas.export_svg(p);QMessageBox.information(self,'完成',f'SVG 已保存：{p}')
            except Exception as e:QMessageBox.critical(self,'导出失败',str(e))
    def export_png(self):
        cid=self.char_id.text().strip() or 'UNASSIGNED';p,_=QFileDialog.getSaveFileName(self,'导出 PNG',f'{cid}.png','PNG (*.png)')
        if p:self.canvas.export_png(p);QMessageBox.information(self,'完成',f'PNG 已保存：{p}')
    def refresh_parts(self):
        self.parts.clear();self.part_paths=[]
        for p in sorted(self.parts_dir.glob('*.svg')):self.parts.addItem(p.stem);self.part_paths.append(p)
    def import_part(self):
        paths,_=QFileDialog.getOpenFileNames(self,'选择 SVG 笔画零件','','SVG (*.svg)')
        for src in paths:
            p=Path(src);dest=self.parts_dir/p.name
            if p.resolve()!=dest.resolve():import shutil;shutil.copy2(p,dest)
            meta=dest.with_suffix('.json')
            if not meta.exists():meta.write_text(json.dumps({'part_id':dest.stem,'style_tag':'未分类','anchors':{},'svg_path':dest.name,'base_line':0},ensure_ascii=False,indent=2),encoding='utf-8')
        self.refresh_parts()
    def add_part(self):
        row=self.parts.currentRow()
        if row<0:return
        item=QGraphicsSvgItem(str(self.part_paths[row]));item.source_path=str(self.part_paths[row]);item.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable);item.setPos(250,250);self.canvas.scene.addItem(item)
    def import_bg(self):
        p,_=QFileDialog.getOpenFileName(self,'选择参考单字 PNG','','PNG (*.png)')
        if p:self.canvas.load_reference(p)
    def write_map(self):
        cid=self.char_id.text().strip();cp=self.codepoint.text().strip()
        if not cid or not cp:QMessageBox.warning(self,'信息不足','请填写字集编号和 Unicode/PUA 码位');return
        p,_=QFileDialog.getSaveFileName(self,'保存 glyph_map.csv','glyph_map.csv','CSV (*.csv)')
        if not p:return
        fields=['char_id','variant_group','unicode_or_pua','svg_file','parts_formula'];exists=Path(p).exists()
        with open(p,'a',newline='',encoding='utf-8-sig') as f:
            w=csv.DictWriter(f,fieldnames=fields)
            if not exists:w.writeheader()
            w.writerow({'char_id':cid,'variant_group':self.variant.text().strip(),'unicode_or_pua':cp,'svg_file':f'glyphs/{cid}.svg','parts_formula':self.formula.text().strip()})
        QMessageBox.information(self,'完成','字形映射已写入')
