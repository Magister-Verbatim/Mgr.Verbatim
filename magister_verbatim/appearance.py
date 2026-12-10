"""Shared branding for the desktop and model setup windows."""
import ctypes
import os

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from . import APP_NAME, APP_SLOGAN
from .core import resource

BRAND_PATH = 'resources/branding/v1'


def high_contrast():
    if os.name != 'nt':
        return False

    class HighContrast(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint), ('flags', ctypes.c_uint), ('scheme', ctypes.c_void_p)]

    setting = HighContrast()
    setting.size = ctypes.sizeof(setting)
    return bool(ctypes.windll.user32.SystemParametersInfoW(0x42, setting.size, ctypes.byref(setting), 0)
                and setting.flags & 1)


def apply_appearance(app):
    app.setWindowIcon(G.QIcon(str(resource(f'{BRAND_PATH}/icons/magister_verbatim.ico'))))
    if high_contrast():
        app.setStyleSheet('')
        app.styleHints().unsetColorScheme()
        return
    app.setStyle('Fusion')
    # QSS styles only some surfaces. A dark native palette underneath it makes
    # scroll areas, checkboxes, menus and frames inconsistent with those colors.
    # Set the application scheme and palette; never change Windows settings.
    app.styleHints().setColorScheme(C.Qt.ColorScheme.Light)
    font = G.QFont('Segoe UI')
    font.setPixelSize(14)
    app.setFont(font)
    palette = G.QPalette()
    colors = {
        'Window': '#F5F4F0', 'WindowText': '#25313B', 'Base': '#FFFFFF',
        'AlternateBase': '#F5F4F0', 'Text': '#25313B', 'Button': '#FFFFFF',
        'ButtonText': '#25313B', 'BrightText': '#8E2424', 'Highlight': '#DDE4D8',
        'HighlightedText': '#102B40', 'ToolTipBase': '#102B40', 'ToolTipText': '#FFFFFF',
        'Light': '#FFFFFF', 'Midlight': '#EDF0ED', 'Mid': '#D4D9DA', 'Dark': '#76838A',
        'Shadow': '#4F606D', 'Link': '#08658D', 'LinkVisited': '#08658D',
        'PlaceholderText': '#4F606D', 'Accent': '#08658D',
    }
    for group in (G.QPalette.ColorGroup.Active,G.QPalette.ColorGroup.Inactive,G.QPalette.ColorGroup.Disabled):
        for name, color in colors.items():
            palette.setColor(group, getattr(G.QPalette.ColorRole, name), G.QColor(color))
    for role in (G.QPalette.ColorRole.WindowText,G.QPalette.ColorRole.Text,G.QPalette.ColorRole.ButtonText):
        palette.setColor(G.QPalette.ColorGroup.Disabled, role, G.QColor('#5B6770'))
    for role in (G.QPalette.ColorRole.Base,G.QPalette.ColorRole.Button):
        palette.setColor(G.QPalette.ColorGroup.Disabled, role, G.QColor('#E8EBE8'))
    app.setPalette(palette)
    app.setStyleSheet(resource(f'{BRAND_PATH}/theme.qss').read_text(encoding='utf-8'))


class BrandLockup(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName('brand')
        self.setAccessibleName(APP_NAME)
        self.setSizePolicy(W.QSizePolicy.Policy.Maximum, W.QSizePolicy.Policy.Fixed)
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.mark = W.QLabel()
        self.mark.setAlignment(C.Qt.AlignmentFlag.AlignCenter)
        self.mark.setVisible(not high_contrast())
        self.icon = G.QIcon(str(resource(f'{BRAND_PATH}/svg/magister_verbatim-mark-micro-navy.svg')))
        layout.addWidget(self.mark)
        lines = W.QVBoxLayout()
        lines.setSpacing(0)
        self.name = W.QLabel(APP_NAME)
        self.name.setObjectName('brandName')
        lines.addWidget(self.name)
        self.slogan = W.QLabel(APP_SLOGAN)
        self.slogan.setObjectName('brandSlogan')
        lines.addWidget(self.slogan)
        layout.addLayout(lines)
        self.set_compact(False)

    def set_compact(self, compact):
        edge = 32 if compact else 38
        self.mark.setFixedSize(edge, edge)
        for label, pixels, weight in ((self.name, 17 if compact else 19, G.QFont.Weight.DemiBold),
                                      (self.slogan, 12, G.QFont.Weight.Normal)):
            font = label.font()
            font.setPixelSize(pixels)
            font.setWeight(weight)
            label.setFont(font)
        metrics = self.name.fontMetrics()
        self.name.setFixedHeight(max(metrics.height() - 2, metrics.tightBoundingRect(self.name.text()).height() + 4))
        self._align_wordmark()
        self.update_mark()

    def _align_wordmark(self):
        labels = (self.name, self.slogan)
        bearings = [label.fontMetrics().tightBoundingRect(label.text()).left() for label in labels]
        left = max(bearings)
        for label, bearing in zip(labels, bearings):
            label.setAlignment(C.Qt.AlignmentFlag.AlignLeft | C.Qt.AlignmentFlag.AlignVCenter)
            label.setIndent(left - bearing)

    def update_mark(self):
        pixmap = self.icon.pixmap(self.mark.size(), self.devicePixelRatioF())
        if pixmap.isNull():
            fallback = G.QIcon(str(resource(f'{BRAND_PATH}/png/magister_verbatim-mark-h128.png')))
            pixmap = fallback.pixmap(self.mark.size(), self.devicePixelRatioF())
        self.mark.setPixmap(pixmap)

    def event(self, event):
        result = super().event(event)
        if event.type() == C.QEvent.Type.DevicePixelRatioChange and hasattr(self, 'slogan'):
            self._align_wordmark()
            self.update_mark()
        return result
