"""Render the release logo and window icons from the same faceted star."""

from pathlib import Path
import os
import struct

from tempfile import TemporaryDirectory
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

BRAND = Path(__file__).resolve().parents[1] / 'resources/branding/v1'
INK = '#182635'
WHITE = '#ffffff'
STAR = ((50, 0), (64, 29), (94, 25), (78, 50), (94, 75), (64, 71),
        (50, 100), (36, 71), (6, 75), (22, 50), (6, 25), (36, 29))
LIGHT = (.68, .31, .58, .23, .44, .17, .37, .12, .51, .25, .67, .43)


def polygon(points):
    path = G.QPainterPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.closeSubpath()
    return path


def blend(color, backdrop, amount):
    foreground = G.QColor(color)
    background = G.QColor(backdrop)
    return G.QColor.fromRgb(*(
        round(a + (b - a) * amount) for a, b in zip(
            foreground.getRgb()[:3], background.getRgb()[:3]
        )
    )).name()


def star(color, size):
    center = (50, 50)
    inset = {'small': .974, 'micro': .992}[size]
    inner = [(50 + (x - 50) * inset, 50 + (y - 50) * inset) for x, y in STAR]
    light_background = G.QColor(color).lightness() < 128
    backdrop = WHITE if light_background else INK
    strength = 1 if light_background else .72
    shapes = [(polygon(STAR), color)]
    for index, point in enumerate(inner):
        face = polygon((center, point, inner[(index + 1) % len(inner)]))
        shapes.append((face, blend(color, backdrop, LIGHT[index] * strength)))
    return shapes


def transform(shapes, x, y, scale=1):
    operation = G.QTransform().translate(x, y).scale(scale, scale)
    return [(operation.map(path), color) for path, color in shapes]


def icon(size):
    tile = G.QPainterPath()
    tile.addRoundedRect(8, 8, 176, 176, 36, 36)
    return [(tile, INK)] + transform(star(WHITE, size), 26, 26, 1.4), (192, 192)


def svg_data(path):
    commands = []
    index = 0
    while index < path.elementCount():
        element = path.elementAt(index)
        if element.type == G.QPainterPath.ElementType.CurveToElement:
            controls = [path.elementAt(index + offset) for offset in range(3)]
            commands.append('C ' + ' '.join(f'{p.x:.4f} {p.y:.4f}' for p in controls))
            index += 3
        else:
            command = 'M' if element.isMoveTo() else 'L'
            commands.append(f'{command} {element.x:.4f} {element.y:.4f}')
            index += 1
    return ' '.join(commands)


def write_svg(stem, drawing, label='Magister Verbatim'):
    shapes, (width, height) = drawing
    paths = []
    for shape, color in shapes:
        rule = 'nonzero' if shape.fillRule() == C.Qt.FillRule.WindingFill else 'evenodd'
        paths.append(f'<path fill="{color}" fill-rule="{rule}" d="{svg_data(shape)}"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{label}" '
           f'viewBox="0 0 {width:.4f} {height:.4f}"><title>{label}</title>'
           + ''.join(paths) + '</svg>\n')
    (BRAND / 'svg' / f'{stem}.svg').write_text(svg, encoding='utf-8')


def render_png(drawing, destination, height):
    shapes, (width, drawn_height) = drawing
    image = G.QImage(round(width / drawn_height * height), height, G.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(C.Qt.GlobalColor.transparent)
    painter = G.QPainter(image)
    painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    painter.scale(image.width() / width, height / drawn_height)
    for path, color in shapes:
        painter.fillPath(path, G.QColor(color))
    painter.end()
    if not image.save(str(destination)):
        raise OSError(f'Could not write {destination}')


def build():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    app = W.QApplication([])
    mark = (transform(star(INK, 'micro'), 14, 14), (128, 128))
    write_svg('magister_verbatim-mark-micro-navy', mark)
    render_png(mark, BRAND / 'png' / 'magister_verbatim-mark-h128.png', 128)
    build_icons()


def build_icons():
    sizes = (16, 20, 24, 32, 48, 64, 128, 256)
    icons = BRAND / 'icons'
    with TemporaryDirectory() as temporary:
        folder = Path(temporary)
        blobs = []
        for width in sizes:
            path = folder / f'{width}.png'
            render_png(icon('micro' if width <= 24 else 'small'), path, width)
            blobs.append(path.read_bytes())
    (icons / 'magister_verbatim-app-32.png').write_bytes(blobs[sizes.index(32)])
    offset = 6 + 16 * len(sizes)
    entries = []
    for side, blob in zip(sizes, blobs):
        dimension = side if side < 256 else 0
        entries.append(struct.pack('<BBBBHHII', dimension, dimension, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)
    (icons / 'magister_verbatim.ico').write_bytes(
        struct.pack('<HHH', 0, 1, len(sizes)) + b''.join(entries) + b''.join(blobs)
    )


if __name__ == '__main__':
    build()
