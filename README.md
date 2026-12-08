# 古彝文字体制作工作站（Windows）

面向《滇川黔贵彝文字集》字体项目的开源桌面软件原型。包含：

- **工具 A：PDF 单字裁剪**：PDF 页面渲染、矩形框选、框移动/删除、批量导出透明 PNG、CSV 清单、框选模板保存/加载。
- **工具 B：零件组装造字**：导入 PNG 参考底图、管理 SVG 笔画零件、拖入画布、移动/缩放/旋转/镜像、保存单字 SVG。
- **字体生成**：从软件导出的 SVG 字形批量生成 TTF（实验性基础实现）；保留字集编号、异体字组、码位映射 CSV。

> 当前版本定位为可运行 MVP。复杂的自动笔画切分、智能形近检索、自动布尔合并和高质量曲线拟合需要人工校正/后续迭代。古彝文异体字的判定与 Unicode/PUA 分配必须由项目人员审核，软件不会自行编造字集编号。

## 运行环境

- Windows 10/11 64 位
- Python 3.10–3.12
- 建议安装 Python 时勾选 **Add Python to PATH**

## 安装与启动

在项目目录打开 PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

如果 PowerShell 禁止激活脚本，可直接运行：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

## 工具 A：PDF 裁剪步骤

1. 打开“PDF 单字裁剪”页签，点击“打开 PDF”。
2. 左侧选择页面；中间按住鼠标左键拖动，框住一个古彝文单字。
3. 可在框上单击选中后拖动调整；选中框后按 Delete 删除，Ctrl+Z 撤销最近新增框。
4. 右侧列表显示本页框选序号。填写字集编号（可留空，之后补录）。
5. 选择输出目录，点击“导出本页框选”。每个区域导出为透明背景、512×512 PNG，并写入 `maps/crop_manifest.csv`。
6. “保存框选模板”可保存当前 PDF 的页面框选坐标；以后可重新加载继续工作。

导出目录示例：

```text
项目数据/
  corpus_png/
    CHAR001_p0001_001.png
  maps/
    crop_manifest.csv
```

## 工具 B：零件组装步骤

1. 打开“零件组装造字”页签，点击“导入参考 PNG”加载裁剪字作为底图。
2. 点击“导入 SVG 零件”把已整理的矢量笔画加入零件库。也可以先用 Inkscape 等工具描出 SVG。
3. 在左侧零件列表选择零件，点击“加入画布”。画布上的零件可拖动。
4. 选中画布零件后，可缩放、旋转、水平镜像；可多次添加同一零件。
5. 点击“导出当前字形 SVG”，保存到 `glyphs/`。
6. 填写字集编号、异体字组和码位，点击“写入映射 CSV”。

**关于位图矢量化：** 可选安装 Potrace，并在 PATH 中提供 `potrace.exe`。本 MVP 暂不把 Potrace 当作强制依赖；软件允许先从外部 SVG 导入，避免自动追踪把古彝文字形细节错误简化。

## 字体生成（实验性）

将字形 SVG 放入同一目录，并准备 `maps/glyph_map.csv`，字段至少包含：

```csv
char_id,variant_group,unicode_or_pua,svg_file,parts_formula
CHAR001,,U+E000,glyphs/CHAR001.svg,
```

执行：

```powershell
python build_font.py --map maps/glyph_map.csv --output build/YiAncientDraft.ttf
```

支持 `U+E000`、`E000`、`U+ A000`（请勿在 U+ 与数字间加入空格）形式的码位。字体轮廓会按 SVG 的 `viewBox` 缩放到 1000 UPM。此生成器适合验证流程，不替代正式字体工程的字宽、侧边距、hinting、字形拓扑和专家校对。

## GitHub 与 Windows EXE

仓库包含 `.github/workflows/windows-build.yml`。推送到 GitHub 后，在 Actions 中运行 Windows 构建，产物为 PyInstaller 打包的 `YiGlyphWorkstation` 文件夹。

本地打包：

```powershell
pip install pyinstaller
pyinstaller --noconfirm --windowed --name YiGlyphWorkstation main.py
```

如果 PDF 渲染或 Qt 插件在打包后缺失，需要根据实际运行环境补充 PyInstaller hidden-import / data 配置。

## 数据安全与备份

- 原始 PDF 不会被修改。
- 建议将项目数据目录放在独立硬盘，并定期备份 `corpus_png/`、`stroke_parts/`、`glyphs/`、`maps/`。
- 每个字的 `char_id` 应使用用户真实字集编号；不要把示例 `CHAR001` 当成真实编号。
- 私有区码位仅作为暂存方案；正式发布前需检查冲突、保留映射表并评估标准编码状态。
- 使用扫描资料和生成字体前，请确认资料及字体的使用授权。
