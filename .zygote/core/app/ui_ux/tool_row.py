"""The grey bar of a bottom tab (Z 2.19.57; the buttons of the main toolbar since 2.19.58): the one look for the Log, the Console, a shell, the Project log and the Chatbot.

The text buttons are the buttons of the main toolbar (the same look and height, nothing of their own). The bar is only as tall as they are, plus a little space (MARGIN).
A picture-only button (stop sign, trash can) keeps the 'toolbutton' look and is as tall as a text button, so a row never has two heights.
The buttons sit on the left. At the far right of every bar is the raise button (a square with a chevron, two states): the owner (the main window) moves the drag bar
between the workbench and the bottom area with it. The look of the bar (grey, bold black words, a clear tick) is in theme.py under #chatbar."""
from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QWidget


class ChevronPicture:
    """The picture of the raise button: an up chevron (the bottom area can be raised) or a down chevron (it is raised: press to go back)."""
    SIZE = 18

    @classmethod
    def icon(cls, up):
        picture = QPixmap(cls.SIZE, cls.SIZE)
        picture.fill(Qt.transparent)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.Antialiasing, True)
        pen = QPen(QColor('#000000'))
        pen.setWidthF(2.6)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        middle = cls.SIZE / 2
        tip = 5.0 if up else cls.SIZE - 5.0
        foot = cls.SIZE - 6.0 if up else 6.0
        painter.drawLine(QPointF(3.5, foot), QPointF(middle, tip))
        painter.drawLine(QPointF(middle, tip), QPointF(cls.SIZE - 3.5, foot))
        painter.end()
        return QIcon(picture)


class ToolRow(QWidget):
    MARGIN = 4                                                 # the free space above and below the buttons

    def __init__(self):
        super().__init__()
        self.setObjectName('chatbar')
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.outer = QHBoxLayout(self)
        self.outer.setContentsMargins(6, self.MARGIN, 6, self.MARGIN)
        self.outer.setSpacing(6)
        self.row = QHBoxLayout()                               # the buttons of the tab
        self.row.setContentsMargins(0, 0, 0, 0)
        self.row.setSpacing(6)
        self.outer.addLayout(self.row, 1)
        self.raised = False
        self.raise_button = QPushButton()                      # the far right: a square, a chevron
        self.raise_button.setObjectName('toolbutton')
        self.raise_button.setIconSize(QSize(ChevronPicture.SIZE, ChevronPicture.SIZE))
        self.raise_button.setIcon(ChevronPicture.icon(True))
        self.raise_button.setToolTip('Raise the bottom area: the drag bar above it goes as far up as it goes (press again to put it back).')
        self.outer.addWidget(self.raise_button)
        self.fit()

    @staticmethod
    def button_height():
        """The height of a button of the main toolbar (the plain look of the theme)."""
        return QPushButton('Ag').sizeHint().height()

    @classmethod
    def bar_height(cls):
        return cls.button_height() + 2 * cls.MARGIN

    def fit(self):
        """The bar is as tall as a toolbar button plus the space; the raise button is a square of that button height."""
        height = self.button_height()
        self.setFixedHeight(height + 2 * self.MARGIN)
        self.raise_button.setFixedSize(height, height)

    def showEvent(self, event):
        super().showEvent(event)
        self.fit()                                             # the theme may have been applied after the bar was made

    def set_raised(self, raised):
        """The icon says what the next press does: up chevron = it will raise the bottom area; down chevron = it will put it back."""
        self.raised = raised
        self.raise_button.setIcon(ChevronPicture.icon(not raised))
        self.raise_button.setToolTip('Put the drag bar back where it was.' if raised else
                                     'Raise the bottom area: the drag bar above it goes as far up as it goes (press again to put it back).')

    def add_button(self, button):
        """A push button of the bar. A text button is the toolbar's own; a picture-only one is as tall as a text button."""
        if not button.text():
            button.setObjectName('toolbutton')
            button.setFixedHeight(self.button_height())
        self.row.addWidget(button)

    def add_widget(self, widget):
        """Something else (a tick box)."""
        self.row.addWidget(widget)

    def add_gap(self):
        self.row.addSpacing(16)

    def add_stretch(self):
        """Everything added after this goes to the right end (of the buttons' part; the raise button stays at the far right)."""
        self.row.addStretch(1)
