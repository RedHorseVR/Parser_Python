"""A callout: a rounded bubble with a small pointer, shown ABOVE a lit (yellow) button while the mouse is over it, to say why it is lit. It takes no click and no focus, shows only on hover
(never stays), and goes when the mouse leaves, the button is pressed or the button hides. No timer: the button's own enter/leave/press events show and hide it. (Z 2.19.83)"""
from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class CalloutBubble(QWidget):
    """The picture: a rounded rectangle with the words and a pointer at the bottom, towards the button. Its own colors (dark words on a light yellow), not the theme's light-on-dark."""
    FILL = '#fff3b0'
    EDGE = '#8a6d00'
    WORDS = '#1a1a1a'
    PAD = 10
    POINTER = 9
    LONGEST = 320                                   # the words wrap at this width

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setObjectName('callout')
        self.words = ''
        self.hide()

    def set_words(self, words):
        self.words = words
        font = QFont(self.font())
        font.setBold(True)
        self.setFont(font)
        box = self.fontMetrics().boundingRect(0, 0, self.LONGEST, 1000, Qt.TextWordWrap, words)
        self.resize(box.width() + 2 * self.PAD + 2, box.height() + 2 * self.PAD + self.POINTER + 2)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        body = QRectF(1, 1, self.width() - 2, self.height() - self.POINTER - 2)
        shape = QPainterPath()
        shape.addRoundedRect(body, 10, 10)
        middle = self.width() / 2
        shape.moveTo(QPointF(middle - self.POINTER, body.bottom()))
        shape.lineTo(QPointF(middle, body.bottom() + self.POINTER))
        shape.lineTo(QPointF(middle + self.POINTER, body.bottom()))
        painter.setPen(QPen(QColor(self.EDGE), 1.5))
        painter.setBrush(QColor(self.FILL))
        painter.drawPath(shape.simplified())
        painter.setPen(QColor(self.WORDS))
        painter.drawText(body.adjusted(self.PAD, self.PAD, -self.PAD, -self.PAD), Qt.TextWordWrap | Qt.AlignVCenter | Qt.AlignLeft, self.words)


class LitHint(QObject):
    """Owns one bubble for one button. set_reason(text): the words (empty = the button is not lit, nothing shows). The button's events do the rest."""

    def __init__(self, button):
        super().__init__(button)
        self.button = button
        self.reason = ''
        self.bubble = None
        button.installEventFilter(self)

    def set_reason(self, reason):
        self.reason = reason or ''
        if not self.reason:
            self.hide()
        elif self.bubble is not None and self.bubble.isVisible():
            self.show()                                  # the reason changed while the mouse is over it

    def show(self):
        window = self.button.window()
        if self.bubble is None or self.bubble.parent() is not window:
            self.bubble = CalloutBubble(window)
        self.bubble.set_words(self.reason)
        top_left = self.button.mapTo(window, self.button.rect().topLeft())
        left = top_left.x() + (self.button.width() - self.bubble.width()) // 2
        left = max(2, min(left, window.width() - self.bubble.width() - 2))
        self.bubble.move(left, max(0, top_left.y() - self.bubble.height() - 2))
        self.bubble.raise_()
        self.bubble.show()

    def hide(self):
        if self.bubble is not None:
            self.bubble.hide()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind == QEvent.Enter and self.reason:
            self.show()
        elif kind in (QEvent.Leave, QEvent.MouseButtonPress, QEvent.Hide):
            self.hide()
        return False
