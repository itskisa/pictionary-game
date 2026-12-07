from PyQt6.QtWidgets import (QApplication, QMainWindow, QWidget, QDockWidget, QVBoxLayout, QLabel, QPushButton, QHBoxLayout, QFileDialog, QMessageBox, QComboBox, QSlider, QProgressBar, QStackedWidget, QStyle, QToolBar, QGridLayout, QFrame)
from PyQt6.QtGui import QIcon, QPainter, QPen, QAction, QActionGroup, QPixmap, QColor, QKeySequence, QPalette, QFont, QBrush
from PyQt6.QtCore import Qt, QPoint, QRect, QTimer, QSize
import sys
import os
import csv
import random

TURN_SECONDS = 60  # how long each turn lasts (seconds)
ROUND_CHOICES = ["3", "5", "10"]  # one round = both players get a go at drawing
DEFAULT_ROUNDS = 5
TEXTURE_WASH = 215  # how faded the canvas texture is (255 would be plain white)
UNDO_LIMIT = 10  # how far back undo can go

def applyLightTheme(app):
    '''
    forces a light theme so the text is still readable if the computer is in dark mode.
    '''
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f0f0f0"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#000000"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#e8e8e8"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#000000"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#e6e6e6"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#000000"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#ffffe1"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#000000"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2272c8"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#909090"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, QColor("#909090"))
    app.setPalette(palette)

    font = QFont(app.font())
    font.setPointSize(10)
    app.setFont(font)


def loadStyleSheet(app):
    '''
    loads the styling from style.qss. if the file isn't there the game just runs without it.
    '''
    try:
        with open("style.qss", "r", encoding="utf-8") as f:
            app.setStyleSheet(f.read())
    except OSError:
        print("style.qss not found, using the default look")


class PictionaryGame(QMainWindow):
    '''
    the main window, has the canvas, menus, toolbar, side panel and all the game logic.
    '''
    def __init__(self):
        '''
        sets up everything in the window.
        '''
        super().__init__()

        # set window title
        self.setWindowTitle("Pictionary Game")

        # window size, made smaller on small screens and put in the middle
        available = QApplication.primaryScreen().availableGeometry()
        width = min(1000, available.width() - 40)
        height = min(650, available.height() - 80)
        self.setGeometry(available.x() + (available.width() - width) // 2, available.y() + (available.height() - height) // 2, width, height)
        self.setWindowIcon(QIcon("./icons/paint-brush.png"))

        # the canvas texture we draw on
        self.background = QPixmap("./icons/canvas.png")
        if self.background.isNull():  # just use white if the texture is missing
            self.background = QPixmap(2000, 1333)
            self.background.fill(Qt.GlobalColor.white)
        self.image = self.background.copy()
        self.blankImage(self.image)

        # the eraser just paints the blank canvas back on
        tile = self.background.copy()
        tilePainter = QPainter(tile)
        tilePainter.fillRect(tile.rect(), QColor(255, 255, 255, TEXTURE_WASH))
        tilePainter.end()
        self.eraserBrush = QBrush(tile)

        # default brush settings
        self.drawing = False
        self.brushSize = 3
        self.brushColor = Qt.GlobalColor.black

        # reference to last point recorded by mouse
        self.lastPoint = QPoint()

        # game stuff
        self.playerNames = ["Player 1", "Player 2"]
        self.scores = [0, 0]
        self.drawer = 0
        self.gameRunning = False

        self.turnsPlayed = 0
        self.totalRounds = DEFAULT_ROUNDS
        self.currentWord = ""
        self.wordList = []
        self.timeLeft = TURN_SECONDS

        self.undoStack = []
        self.redoStack = []

        self.timer = QTimer(self)  # goes off every second
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)

        # menus
        mainMenu = self.menuBar()
        mainMenu.setNativeMenuBar(False)
        fileMenu = mainMenu.addMenu(" File")  # the space is needed because mac reserves "file"
        editMenu = mainMenu.addMenu(" Edit")
        brushSizeMenu = mainMenu.addMenu(" Brush Size")
        brushColorMenu = mainMenu.addMenu(" Brush Colour")
        gameMenu = mainMenu.addMenu(" Game")
        helpMenu = mainMenu.addMenu(" Help")

        # open
        openAction = QAction(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogOpenButton), "Open", self)
        openAction.setShortcut(QKeySequence.StandardKey.Open)
        fileMenu.addAction(openAction)
        openAction.triggered.connect(self.open)

        # save
        saveAction = QAction(QIcon("./icons/save.png"), "Save", self)
        saveAction.setShortcut(QKeySequence.StandardKey.Save)
        fileMenu.addAction(saveAction)
        saveAction.triggered.connect(self.save)

        # undo
        self.undoAction = QAction(QIcon("./icons/undo.png"), "Undo", self)
        self.undoAction.setShortcut(QKeySequence.StandardKey.Undo)
        self.undoAction.setToolTip("Undo the last change (Ctrl+Z)")
        self.undoAction.setEnabled(False)
        editMenu.addAction(self.undoAction)
        self.undoAction.triggered.connect(self.undo)

        # redo
        self.redoAction = QAction(QIcon("./icons/redo.png"), "Redo", self)
        self.redoAction.setShortcut(QKeySequence.StandardKey.Redo)
        self.redoAction.setToolTip("Redo the change you just undid (Ctrl+Y)")
        self.redoAction.setEnabled(False)
        editMenu.addAction(self.redoAction)
        self.redoAction.triggered.connect(self.redo)

        # clear
        clearAction = QAction(QIcon("./icons/clear.png"), "Clear", self)
        clearAction.setShortcut("Ctrl+L")
        editMenu.addSeparator()
        editMenu.addAction(clearAction)
        clearAction.triggered.connect(self.clear)

        # exit
        exitAction = QAction(self.style().standardIcon(QStyle.StandardPixmap.SP_DialogCloseButton), "Exit", self)
        exitAction.setShortcut("Ctrl+Q")
        fileMenu.addSeparator()
        fileMenu.addAction(exitAction)
        exitAction.triggered.connect(self.close)

        # brush size menu
        self.sizeActions = []
        for text, size, shortcut in [("3px", 3, "Ctrl+3"), ("5px", 5, "Ctrl+5"), ("7px", 7, "Ctrl+7"), ("9px", 9, "Ctrl+9")]:
            action = QAction(text, self)
            action.setShortcut(shortcut)
            action.setCheckable(True)
            action.setChecked(size == self.brushSize)
            brushSizeMenu.addAction(action)
            action.triggered.connect(lambda checked, s=size: self.setBrushSize(s))
            self.sizeActions.append((size, action))

        # brush colours, the eraser is in the same group so only one can be picked at a time
        self.colorActions = []
        self.colorGroup = QActionGroup(self)
        for text, color, icon in [("Black", Qt.GlobalColor.black, "black.png"), ("Red", Qt.GlobalColor.red, "red.png"), ("Green", Qt.GlobalColor.green, "green.png"), ("Yellow", Qt.GlobalColor.yellow, "yellow.png"), ("Eraser", self.eraserBrush, "eraser.png")]: 
            action = QAction(QIcon("./icons/" + icon), text, self)
            if text == "Eraser":
                brushColorMenu.addSeparator()  # line to separate the eraser from the colours
            brushColorMenu.addAction(action)
            action.setToolTip("Eraser" if text == "Eraser" else text + " brush")
            action.setCheckable(True)
            self.colorGroup.addAction(action)
            action.triggered.connect(lambda checked, c=color, t=text: self.setBrushColor(c, t))
            self.colorActions.append(action)
        self.colorActions[0].setChecked(True)  # start with black

        # game menu, the buttons in the side panel use these same actions
        self.startAction = QAction("Start Game", self)
        self.startAction.setShortcut("Ctrl+G")
        self.startAction.triggered.connect(self.startGame)

        self.skipAction = QAction("Skip Turn", self)
        self.skipAction.setShortcut("Ctrl+K")
        self.skipAction.triggered.connect(self.skipTurn)

        self.correctAction = QAction("Correct Guess", self)
        self.correctAction.setShortcut("Ctrl+R")
        self.correctAction.triggered.connect(self.correctGuess)

        self.endAction = QAction("End Game", self)
        self.endAction.setShortcut("Ctrl+E")
        self.endAction.triggered.connect(self.quitGame)

        for action in (self.startAction, self.correctAction, self.skipAction):  # same order as the buttons in the panel
            gameMenu.addAction(action)
        gameMenu.addSeparator()
        gameMenu.addAction(self.endAction)

        # help menu
        helpAction = QAction("How to play", self)
        helpAction.setShortcut(QKeySequence.StandardKey.HelpContents)  # f1
        helpMenu.addAction(helpAction)
        helpAction.triggered.connect(self.showHelp)

        # toolbar layout: colours | eraser | size | undo, redo, clear, save
        self.toolBar = QToolBar("Tools")
        self.toolBar.setMovable(False)
        self.toolBar.setIconSize(QSize(28, 28))
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.toolBar)

        for action in self.colorActions:
            if action is self.colorActions[-1]:
                self.toolBar.addSeparator()
            self.toolBar.addAction(action)
        self.toolBar.addSeparator()

        # brush size slider, with a preview dot and the size next to it
        self.sizeSlider = QSlider(Qt.Orientation.Horizontal)
        self.sizeSlider.setRange(1, 30)
        self.sizeSlider.setValue(3)
        self.sizeSlider.setFixedWidth(130)
        self.sizeSlider.setToolTip("Brush thickness in pixels")
        self.sizeSlider.valueChanged.connect(self.setBrushSize)

        self.sizeLabel = QLabel("3px")
        self.sizeLabel.setFixedWidth(46)
        self.sizeLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.sizeSample = QLabel()
        self.sizeSample.setFixedSize(34, 34)

        self.toolBar.addWidget(self.sizeSlider)
        self.toolBar.addWidget(self.sizeSample)
        self.toolBar.addWidget(self.sizeLabel)
        self.toolBar.addSeparator()

        # undo, redo, clear and save go at the end of the toolbar
        clearAction.setToolTip("Clear the drawing (Ctrl+L)")
        saveAction.setToolTip("Save the drawing (Ctrl+S)")

        self.toolBar.addAction(self.undoAction)
        self.toolBar.addAction(self.redoAction)
        self.toolBar.addAction(clearAction)
        self.toolBar.addAction(saveAction)

        # side panel (dock)
        self.dockInfo = QDockWidget("Game")
        self.dockInfo.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)  # so it can't be dragged off or closed
        self.dockInfo.setTitleBarWidget(QWidget())  # don't need the title bar
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.dockInfo)

        # widget inside the dock
        playerInfo = QWidget()
        self.sideDock = QVBoxLayout()
        playerInfo.setLayout(self.sideDock)

        playerInfo.setMinimumWidth(210)
        playerInfo.setMaximumWidth(210)
        self.sideDock.setSpacing(4)
        self.sideDock.setContentsMargins(8, 6, 8, 8)

        # the panel has two pages, one before the game and one during it
        self.pages = QStackedWidget()
        self.sideDock.addWidget(self.pages)

        # page 0: start screen
        startPage = QWidget()
        startLayout = QVBoxLayout(startPage)
        startLayout.setContentsMargins(0, 0, 0, 0)
        startLayout.setSpacing(6)

        startTitle = QLabel("New Game")
        startTitle.setObjectName("turnLabel")  # reuses the heading style from the game page
        startLayout.addWidget(startTitle)

        startHint = QLabel("Choose the words and rounds, then press Start Game.")
        startHint.setObjectName("roundLabel")
        startHint.setWordWrap(True)
        startLayout.addWidget(startHint)

        options = QGridLayout()
        options.addWidget(QLabel("Words"), 0, 0)
        self.modeBox = QComboBox()
        self.modeBox.addItems(["Easy", "Hard"])
        self.modeBox.setToolTip("Easy or hard words")
        options.addWidget(self.modeBox, 0, 1)

        options.addWidget(QLabel("Rounds"), 1, 0)
        self.roundsBox = QComboBox()
        self.roundsBox.addItems(ROUND_CHOICES)
        self.roundsBox.setCurrentText(str(DEFAULT_ROUNDS))
        self.roundsBox.setToolTip("Game length: each round, both players draw once")
        options.addWidget(self.roundsBox, 1, 1)
        startLayout.addLayout(options)

        self.startButton = QPushButton("Start Game (Ctrl+G)")
        startLayout.addWidget(self.startButton)
        startLayout.addStretch(1)
        self.pages.addWidget(startPage)

        # page 1: game screen, shows scores, whose turn it is and the time
        gamePage = QWidget()
        gameLayout = QVBoxLayout(gamePage)
        gameLayout.setContentsMargins(0, 0, 0, 0)
        gameLayout.setSpacing(4)

        # scores next to each other, the brush icon shows who's drawing
        scoreRow = QHBoxLayout()
        brushIcon = QPixmap("./icons/paint-brush.png").scaled(16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        self.brushIcon = brushIcon
        self.scoreLabels = [QLabel("Player 1: 0"), QLabel("Player 2: 0")]
        self.drawerMarks = [QLabel(), QLabel()]
        for i in range(2):
            self.drawerMarks[i].setFixedSize(16, 16)  # fixed size so the row doesn't jump around
            self.scoreLabels[i].setObjectName("scoreLabel")
            cell = QHBoxLayout()
            cell.setSpacing(4)
            cell.addWidget(self.drawerMarks[i])
            cell.addWidget(self.scoreLabels[i])
            scoreRow.addLayout(cell)
        gameLayout.addLayout(scoreRow)

        divider = QFrame()  # thin line under the scores
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setObjectName("divider")
        gameLayout.addSpacing(2)
        gameLayout.addWidget(divider)
        gameLayout.addSpacing(4)

        self.turnLabel = QLabel("")
        self.turnLabel.setObjectName("turnLabel")
        gameLayout.addWidget(self.turnLabel)

        self.roundLabel = QLabel("")
        self.roundLabel.setObjectName("roundLabel")

        # timer, goes red when there's 10 seconds left
        self.timerLabel = QLabel(str(TURN_SECONDS) + "s")
        self.timerLabel.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.timerLabel.setObjectName("timerLabel")

        infoRow = QHBoxLayout()  # round on the left, time on the right
        infoRow.addWidget(self.roundLabel)
        infoRow.addWidget(self.timerLabel)
        gameLayout.addLayout(infoRow)

        self.timerBar = QProgressBar()
        self.timerBar.setRange(0, TURN_SECONDS)
        self.timerBar.setValue(TURN_SECONDS)
        self.timerBar.setTextVisible(False)
        gameLayout.addWidget(self.timerBar)

        gameLayout.addSpacing(6)

        # game buttons, with the shortcut written on each one
        self.correctButton = QPushButton("Correct Guess (Ctrl+R)")
        self.skipButton = QPushButton("Skip Turn (Ctrl+K)")
        self.endButton = QPushButton("End Game (Ctrl+E)")

        for button, action, tip in [(self.startButton, self.startAction, "Start a new game and reset the scores"),
                                    (self.correctButton, self.correctAction, "The word was guessed: update scores"),
                                    (self.skipButton, self.skipAction, "Skip Turn: give up on this word, other player draws next"),
                                    (self.endButton, self.endAction, "End Game: stop now, the scores so far decide the winner")]:
            button.setToolTip(tip)
            button.setMinimumHeight(30)
            button.clicked.connect(action.trigger)

        for button in (self.startButton, self.correctButton):  # the main buttons are a bit bigger and bold
            button.setMinimumHeight(36)
            button.setObjectName("mainButton")

        gameLayout.addWidget(self.correctButton)
        gameLayout.addWidget(self.skipButton)
        gameLayout.addSpacing(12)  # little gap so nobody hits end game by accident
        gameLayout.addWidget(self.endButton)
        gameLayout.addStretch(1)
        self.pages.addWidget(gamePage)

        # setting colour of dock to gray
        playerInfo.setAutoFillBackground(True)
        p = playerInfo.palette()
        p.setColor(playerInfo.backgroundRole(), Qt.GlobalColor.lightGray)
        playerInfo.setPalette(p)

        # set widget for dock
        self.dockInfo.setWidget(playerInfo)

        # shows the current colour/tool name in the status bar too, not just the colour
        self.toolLabel = QLabel("Colour: Black")
        self.statusBar().addPermanentWidget(self.toolLabel)
        self.statusBar().showMessage("Press Start Game (Ctrl+G) to begin. You can draw freely until then.")

        self.updateSample()
        self.updateGameInfo()

    def canvasRect(self):
        '''
        works out the area you can actually draw on (so not under the menu, toolbar, dock or status bar).
        '''
        left = self.dockInfo.width()
        top = self.menuBar().height() + self.toolBar.height()
        return QRect(left, top, self.width() - left, self.height() - top - self.statusBar().height())

    # event handlers
    def mousePressEvent(self, event):
        '''
        starts drawing when you left click on the canvas.
        '''
        if event.button() == Qt.MouseButton.LeftButton and self.canvasRect().contains(event.position().toPoint()):
            self.pushUndo()
            self.drawing = True
            self.lastPoint = event.position().toPoint()
            self.drawLine(self.lastPoint, self.lastPoint)  # so just clicking leaves a dot

    def mouseMoveEvent(self, event):
        '''
        keeps drawing while you drag the mouse.
        '''
        if self.drawing:
            point = event.position().toPoint()
            self.drawLine(self.lastPoint, point)
            self.lastPoint = point

    def mouseReleaseEvent(self, event):
        '''
        stops drawing when you let go of the mouse.
        '''
        if event.button() == Qt.MouseButton.LeftButton:
            self.drawing = False

    def pushUndo(self):
        '''
        takes a snapshot of the canvas before something changes, so it can be undone.
        '''
        area = self.canvasRect()
        self.undoStack.append((area.topLeft(), self.image.copy(area)))
        if len(self.undoStack) > UNDO_LIMIT:
            self.undoStack.pop(0)  # get rid of the oldest one
        self.redoStack = []
        self.updateHistoryActions()

    def swapSnapshot(self, fromStack, toStack):
        '''
        undo and redo both use this. it puts a snapshot back and saves the current canvas so you can go the other way.
        '''
        position, snapshot = fromStack.pop()
        toStack.append((position, self.image.copy(QRect(position, snapshot.size()))))

        painter = QPainter(self.image)
        painter.drawPixmap(position, snapshot)
        painter.end()

        self.updateHistoryActions()
        self.update()

    def undo(self):
        '''
        goes back one step (ctrl+z).
        '''
        if not self.undoStack:
            return
        self.swapSnapshot(self.undoStack, self.redoStack)
        self.statusBar().showMessage("Undid the last change")

    def redo(self):
        '''
        brings back what you just undid (ctrl+y).
        '''
        if not self.redoStack:
            return
        self.swapSnapshot(self.redoStack, self.undoStack)
        self.statusBar().showMessage("Redid the change")

    def updateHistoryActions(self):
        '''
        greys out undo/redo when there's nothing to undo or redo.
        '''
        self.undoAction.setEnabled(bool(self.undoStack))
        self.redoAction.setEnabled(bool(self.redoStack))

    def drawLine(self, start, end):
        '''
        draws a line with the current brush, or just a dot if the mouse didn't move.
        '''
        painter = QPainter(self.image)
        painter.setPen(QPen(self.brushColor, self.brushSize, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setClipRect(self.canvasRect())  # stops you drawing under the menu or panel
        if start == end:
            painter.drawPoint(start)
        else:
            painter.drawLine(start, end)
        painter.end()
        self.update()

    # paint events
    def paintEvent(self, event):
        '''
        draws the canvas image onto the window.
        '''
        canvasPainter = QPainter(self)
        canvasPainter.drawPixmap(QPoint(), self.image)
        canvasPainter.end()

    def resizeEvent(self, event):
        '''
        if the window gets bigger, the canvas grows too without stretching what's already drawn.
        '''
        if self.width() > self.image.width() or self.height() > self.image.height():
            bigger = QPixmap(max(self.width(), self.image.width()), max(self.height(), self.image.height()))
            self.blankImage(bigger)
            painter = QPainter(bigger)
            painter.drawPixmap(0, 0, self.image)
            painter.end()
            self.image = bigger

    # slots
    def save(self):
        '''
        saves your drawing as a png, jpg or bmp (ctrl+s).
        '''
        wasRunning = self.timer.isActive()
        self.timer.stop()  # pause the timer while the save window is open
        try:
            filePath, selected = QFileDialog.getSaveFileName(self, "Save Image", "", "PNG(*.png);;JPG(*.jpg *.jpeg);;BMP(*.bmp);;All Files (*.*)")

            if filePath == "":
                return

            if os.path.splitext(filePath)[1] == "":  # add the file extension if you didn't type one
                filePath += ".jpg" if "JPG" in selected else ".bmp" if "BMP" in selected else ".png"

            if self.image.copy(self.canvasRect()).save(filePath):  # only saves the canvas part, not the menus
                self.statusBar().showMessage("Saved " + filePath)
            else:
                QMessageBox.warning(self, "Save failed", "Could not save the image to:\n" + filePath)
        finally:
            if wasRunning:  # carry on the turn once the window is closed
                self.timer.start()

    def clear(self):
        '''
        wipes the canvas (ctrl+l). you can undo it so it doesn't ask "are you sure?".
        '''
        self.pushUndo()
        self.blankImage(self.image)
        self.update()

    def blankImage(self, pixmap):
        '''
        paints the faded canvas texture over an image, basically a blank page.
        '''
        painter = QPainter(pixmap)
        painter.drawTiledPixmap(pixmap.rect(), self.background)
        painter.fillRect(pixmap.rect(), QColor(255, 255, 255, TEXTURE_WASH))
        painter.end()

    def newCanvas(self):
        '''
        gives a fresh canvas at the start of each turn and clears the undo history.
        '''
        self.undoStack = []
        self.redoStack = []
        self.updateHistoryActions()
        self.blankImage(self.image)
        self.update()

    def setBrushSize(self, size):
        '''
        changes the brush size and updates the slider, preview and menu to match.
        '''
        self.brushSize = size
        if self.sizeSlider.value() != size:
            self.sizeSlider.setValue(size)
        self.sizeLabel.setText(str(size) + "px")
        self.updateSample()
        for presetSize, action in self.sizeActions:
            action.setChecked(presetSize == size)

    def setBrushColor(self, color, name):
        '''
        changes the brush colour (or picks the eraser) and shows which one in the status bar.
        '''
        self.brushColor = color
        self.toolLabel.setText(("Tool: " if name == "Eraser" else "Colour: ") + name)
        self.updateSample()

    def updateSample(self):
        '''
        redraws the little preview dot next to the slider.
        '''
        pix = QPixmap(34, 34)
        pix.fill(Qt.GlobalColor.white)

        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        painter.setPen(QPen(QColor("#c8c8c8") if self.brushColor is self.eraserBrush else self.brushColor,  # the eraser shows as grey so you can see it
                            self.brushSize, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawPoint(17, 17)

        painter.setPen(QPen(QColor("#888888"), 1))
        painter.drawRect(0, 0, 33, 33)

        painter.end()
        self.sizeSample.setPixmap(pix)

    # get a random word from the list read from file
    def getWord(self):
        '''
        picks a random word, but not the same one as last time.
        '''
        randomWord = random.choice(self.wordList)
        while randomWord == self.currentWord and len(self.wordList) > 1:
            randomWord = random.choice(self.wordList)
        return randomWord

    # read word list from file
    def getList(self, mode):
        '''
        reads the easy or hard word list. if the file is missing it just uses one backup word.
        '''
        words = []
        try:
            with open("./" + mode + "mode.txt") as csv_file:
                csv_reader = csv.reader(csv_file, delimiter=',')
                for row in csv_reader:
                    words += [w.strip() for w in row if w.strip()]
        except OSError:
            QMessageBox.warning(self, "Word list missing", "Could not read " + mode + "mode.txt from the code folder.")
        self.wordList = list(dict.fromkeys(words)) or ["Tree"]  # get rid of any repeated words

    # open a file
    def open(self):
        '''
        opens a picture and fits it on the canvas (ctrl+o). this can be undone too.
        '''
        wasRunning = self.timer.isActive()
        self.timer.stop()  # pause the timer while the open window is up
        try:
            filePath, _ = QFileDialog.getOpenFileName(self, "Open Image", "", "Images (*.png *.jpg *.jpeg *.bmp);;All Files (*.*)")

            if filePath == "":
                return

            loaded = QPixmap(filePath)
            if loaded.isNull():
                QMessageBox.warning(self, "Open failed", "That file could not be opened as an image.")
                return
        finally:
            if wasRunning:
                self.timer.start()

        self.pushUndo()
        area = self.canvasRect()
        scaled = loaded.scaled(area.width(), area.height(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)

        self.blankImage(self.image)
        painter = QPainter(self.image)
        painter.drawPixmap(area.x() + (area.width() - scaled.width()) // 2, area.y() + (area.height() - scaled.height()) // 2, scaled)  # in the middle
        painter.end()
        self.update()

    # ---- game ----
    def startGame(self):
        '''
        starts a new game (ctrl+g). if one's already going it checks with you first.
        '''
        if self.gameRunning:
            self.timer.stop()  # pause the timer while it asks
            answer = QMessageBox.question(self, "Restart game", "A game is in progress. Restart and reset the scores?")
            if answer != QMessageBox.StandardButton.Yes:
                self.timer.start()
                return

        self.scores = [0, 0]
        self.drawer = 0
        self.turnsPlayed = 0
        self.totalRounds = int(self.roundsBox.currentText())
        self.gameRunning = True
        self.beginTurn()

    def beginTurn(self, notice=""):
        '''
        sets up a turn: clears the canvas, picks a word, shows it to the drawer, then starts the timer.
        '''
        self.timer.stop()
        self.newCanvas()
        self.getList(self.modeBox.currentText().lower())
        self.currentWord = self.getWord()
        self.updateGameInfo()

        drawer = self.playerNames[self.drawer]
        guesser = self.playerNames[1 - self.drawer]

        # the word is hidden behind "show details" so the guesser can't see it
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle(drawer + " - your word")
        box.setText((notice + "\n\n" if notice else "") + drawer + ", see your word:")
        box.setInformativeText(guesser + ", look away! Press Show Details to reveal the word, then Hide Details and OK when you have memorised it.")
        box.setDetailedText(self.currentWord.upper())
        box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.exec()

        self.timeLeft = TURN_SECONDS
        self.updateTimer()
        self.timer.start()
        self.statusBar().showMessage(drawer + " is drawing. " + guesser + ", call out your guesses!")

    def nextTurn(self, notice=""):
        '''
        swaps who's drawing and starts the next turn, or ends the game if that was the last round.
        '''
        self.turnsPlayed += 1
        if self.turnsPlayed >= 2 * self.totalRounds:
            self.endGame(notice)
            return
        self.drawer = 1 - self.drawer
        self.beginTurn(notice)

    def endGame(self, notice=""):
        '''
        ends the game and shows who won.
        '''
        self.timer.stop()
        self.gameRunning = False

        if self.scores[0] == self.scores[1]:
            result = "It's a draw!"
        else:
            winner = 0 if self.scores[0] > self.scores[1] else 1
            result = self.playerNames[winner] + " wins!"

        QMessageBox.information(self, "Game over", (notice + "\n\n" if notice else "") + result + "\n\n" + self.playerNames[0] + ": " + str(self.scores[0]) + "\n" + self.playerNames[1] + ": " + str(self.scores[1]) + "\n\nPress Start Game (Ctrl+G) to play again.")

        self.updateGameInfo()
        self.statusBar().showMessage("Game over. " + result + " Press Start Game (Ctrl+G) to play again.")

    def skipTurn(self):
        '''
        skips the current word, nobody gets points (ctrl+k).
        '''
        if not self.gameRunning:
            return
        self.timer.stop()
        self.nextTurn("Turn skipped. The word was \"" + self.currentWord + "\".")

    def quitGame(self):
        '''
        lets you end the game early (ctrl+e). whoever's ahead at that point wins.
        '''
        if not self.gameRunning:
            return
        self.timer.stop()  # pause the timer while it asks
        answer = QMessageBox.question(self, "End game", "End this game now? The scores so far decide the winner.")
        if answer != QMessageBox.StandardButton.Yes:
            self.timer.start()
            return
        self.endGame()

    def correctGuess(self):
        '''
        for when the word gets guessed (ctrl+r). guesser gets 1 point, drawer gets 2.
        '''
        if not self.gameRunning:
            return
        self.timer.stop()  # pause the timer while it asks
        guesser = 1 - self.drawer
        answer = QMessageBox.question(self, "Confirm guess", "Did " + self.playerNames[guesser] + " correctly guess \"" + self.currentWord + "\"?")
        if answer != QMessageBox.StandardButton.Yes:
            self.timer.start()
            return

        self.scores[guesser] += 1
        self.scores[self.drawer] += 2
        self.nextTurn("Correct! " + self.playerNames[guesser] + " +1 point, " +
                      self.playerNames[self.drawer] + " +2 points.")

    def tick(self):
        '''
        runs every second. when the time hits 0 the turn moves on.
        '''
        self.timeLeft -= 1
        self.updateTimer()
        if self.timeLeft <= 0:
            self.timer.stop()
            self.nextTurn("Time's up! The word was \"" + self.currentWord + "\".")

    def updateTimer(self):
        '''
        updates the countdown and the bar, they both go red in the last 10 seconds.
        '''
        self.timerLabel.setText(str(max(self.timeLeft, 0)) + "s")
        self.timerBar.setValue(max(self.timeLeft, 0))

        # style.qss turns them red when "low" is "true", unpolish/polish makes qt notice the change
        low = "true" if self.timeLeft <= 10 else "false"
        if self.timerLabel.property("low") != low:
            for widget in (self.timerLabel, self.timerBar):
                widget.setProperty("low", low)
                widget.style().unpolish(widget)
                widget.style().polish(widget)

    def updateGameInfo(self):
        '''
        refreshes the side panel: scores, who's drawing, the round, and which page to show.
        '''
        for i in range(2):
            self.scoreLabels[i].setText(self.playerNames[i] + ": " + str(self.scores[i]))
            isDrawer = self.gameRunning and i == self.drawer
            self.drawerMarks[i].setPixmap(self.brushIcon if isDrawer else QPixmap())
            self.scoreLabels[i].setProperty("drawer", "true" if isDrawer else "false")  # style.qss makes the drawer's score bold
            self.scoreLabels[i].style().unpolish(self.scoreLabels[i])
            self.scoreLabels[i].style().polish(self.scoreLabels[i])

        if self.gameRunning:
            self.turnLabel.setText(self.playerNames[self.drawer] + " is drawing")
            self.roundLabel.setText("Round " + str(self.turnsPlayed // 2 + 1) + " of " + str(self.totalRounds))

        self.pages.setCurrentIndex(1 if self.gameRunning else 0)
        for action in (self.skipAction, self.correctAction, self.endAction):
            action.setEnabled(self.gameRunning)  # these only work while a game is on

    def showHelp(self):
        '''
        pops up the how to play instructions (f1).
        '''
        wasRunning = self.timer.isActive()
        self.timer.stop()  # don't let the turn run out while someone's reading the help
        QMessageBox.information(self, "How to play",
                                "1. Press Start Game (Ctrl+G).\n"
                                "2. The drawer sees a secret word and draws it with the left mouse button.\n"
                                "3. The other player guesses out loud.\n"
                                "4. Press Correct Guess (Ctrl+R): guesser +1, drawer +2.\n"
                                "5. Stuck? Skip Turn (Ctrl+K). Each turn lasts " + str(TURN_SECONDS) + " seconds. "
                                "To stop early, use Game > End Game (Ctrl+E).\n"
                                "6. The game ends after the chosen number of rounds (both players draw once per round); highest score wins.\n\n"
                                "Pick colours, the Eraser and thickness in the toolbar or the menus. "
                                "Made a mistake? Edit > Undo (Ctrl+Z) and Redo (Ctrl+Y). File > Save stores your drawing as PNG, JPG or BMP.")
        if wasRunning:
            self.timer.start()

    def closeEvent(self, event):
        '''
        if a game is going, it asks before closing so you don't lose the scores by accident.
        '''
        if self.gameRunning:
            self.timer.stop()
            answer = QMessageBox.question(self, "Exit", "A game is in progress. Exit and lose the scores?")
            if answer != QMessageBox.StandardButton.Yes:
                self.timer.start()
                event.ignore()
                return
        event.accept()


# this is complete
if __name__ == '__main__':
    os.chdir(os.path.dirname(os.path.abspath(__file__)))  # so it finds the icons and word lists from anywhere
    app = QApplication(sys.argv)
    applyLightTheme(app)
    loadStyleSheet(app)

    # mac only - the os sets icons to 'hidden' by default otherwise:
    app.setAttribute(Qt.ApplicationAttribute.AA_DontShowIconsInMenus, False)

    window = PictionaryGame()
    window.show()
    sys.exit(app.exec())
