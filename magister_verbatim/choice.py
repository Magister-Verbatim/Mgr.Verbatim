"""A native combo box with room for long labels in its popup."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from .appearance import high_contrast


class ChoiceItemDelegate(W.QStyledItemDelegate):
    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        option.features |= W.QStyleOptionViewItem.ViewItemFeature.WrapText
        option.textElideMode = C.Qt.TextElideMode.ElideNone

    def sizeHint(self, option, index):
        item = W.QStyleOptionViewItem(option)
        self.initStyleOption(item, index)
        width = max(80, self.parent().viewport().width() - 24)
        text = G.QTextOption()
        text.setWrapMode(G.QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        layout = G.QTextLayout(item.text, item.font)
        layout.setTextOption(text)
        layout.beginLayout()
        height = 0.0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(width)
            height += line.height()
        layout.endLayout()
        return C.QSize(width, max(32, round(height) + 10))


class ChoiceBox(W.QComboBox):
    def __init__(self):
        super().__init__()
        self.setProperty('widePopup', not high_contrast())
        if self.property('widePopup'):
            self.setMaxVisibleItems(8)
            view = W.QListView()
            view.setObjectName('choicePopup')
            view.setWordWrap(True)
            view.setTextElideMode(C.Qt.TextElideMode.ElideNone)
            view.setItemDelegate(ChoiceItemDelegate(view))
            self.setView(view)

    def showPopup(self):
        if self.property('widePopup') and self.count():
            metrics = self.fontMetrics()
            longest = max(metrics.horizontalAdvance(self.itemText(i)) for i in range(self.count()))
            room = self.screen().availableGeometry().width() - 12
            self.view().setMinimumWidth(min(max(self.width(), longest + 42), room))
        super().showPopup()

    def paintEvent(self, event):
        if not self.property('widePopup') or self.isEditable():
            super().paintEvent(event)
            return
        painter = W.QStylePainter(self)
        option = W.QStyleOptionComboBox()
        self.initStyleOption(option)
        painter.drawComplexControl(W.QStyle.ComplexControl.CC_ComboBox, option)
        field = self.style().subControlRect(W.QStyle.ComplexControl.CC_ComboBox, option,
                                           W.QStyle.SubControl.SC_ComboBoxEditField, self)
        option.currentText = self.fontMetrics().elidedText(
            option.currentText, C.Qt.TextElideMode.ElideRight, max(1, field.width() - 2))
        painter.drawControl(W.QStyle.ControlElement.CE_ComboBoxLabel, option)
        painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
        color = self.palette().color(G.QPalette.ColorRole.ButtonText)
        painter.setPen(G.QPen(color, 1.5, C.Qt.PenStyle.SolidLine, C.Qt.PenCapStyle.RoundCap,
                              C.Qt.PenJoinStyle.RoundJoin))
        x, y = self.width() - 13, self.height() / 2
        painter.drawPolyline(G.QPolygonF([C.QPointF(x - 4, y - 2), C.QPointF(x, y + 2),
                                         C.QPointF(x + 4, y - 2)]))
