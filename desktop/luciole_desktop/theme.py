"""Couleurs et style de l'appli (thème Luciole : fond sombre, vert lime)."""

ACCENT = "#B6F23A"
BG = "#0E1210"
PANEL = "#151A17"
LINE = "#252D28"
TEXT = "#E9EEEA"
SOFT = "#AEB8B2"
MUTED = "#8A958E"

QSS = """
* { font-family: "Inter", "Cantarell", "Noto Sans", sans-serif; font-size: 15px; color: %(TEXT)s; }
QMainWindow, QWidget#root, QStackedWidget { background: %(BG)s; }
QWidget#side { background: #0B0F0D; border-right: 1px solid %(LINE)s; }
QLabel#brand { font-size: 22px; font-weight: 700; color: #F4F7F4; padding: 18px 16px 14px 16px; }
QLabel#h1 { font-size: 26px; font-weight: 700; color: #F6F9F6; }
QLabel#h2 { font-size: 13px; font-weight: 600; color: %(MUTED)s; letter-spacing: 1px; }
QLabel.muted, QLabel#muted { color: %(MUTED)s; }
QLabel#soft { color: %(SOFT)s; }
QLabel#err { color: #FF8A80; }

QListWidget { background: transparent; border: none; outline: 0; }
QListWidget::item { padding: 9px 14px; border-radius: 10px; margin: 1px 8px; color: %(SOFT)s; }
QListWidget::item:hover { background: #1B221E; color: %(TEXT)s; }
QListWidget::item:selected { background: #26331C; color: %(ACCENT)s; }
QListWidget#nav::item { padding: 11px 14px; font-size: 16px; }
QListWidget#channels::item { padding: 0; margin: 0 8px; }

QLineEdit, QComboBox, QSpinBox { background: %(PANEL)s; border: 1px solid %(LINE)s; border-radius: 10px; padding: 9px 12px; }
QLineEdit:focus, QComboBox:focus { border-color: %(ACCENT)s; }
QComboBox QAbstractItemView { background: %(PANEL)s; border: 1px solid %(LINE)s; selection-background-color: #26331C; }
QPushButton { background: #1E2521; border: 1px solid %(LINE)s; border-radius: 10px; padding: 9px 18px; }
QPushButton:hover { background: #26302A; }
QPushButton:focus { border-color: %(ACCENT)s; }
QPushButton#primary { background: %(ACCENT)s; color: #0F1A02; border: none; font-weight: 600; }
QPushButton#primary:hover { background: #C7FF55; }
QCheckBox { spacing: 10px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #2E3832; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QFrame#card { background: %(PANEL)s; border: 1px solid %(LINE)s; border-radius: 16px; }

QWidget#osd { background: transparent; }
QFrame#osdTop, QFrame#osdBottom { background: rgba(8,10,9,190); border-radius: 14px; }
QLabel#osdTitle { font-size: 24px; font-weight: 700; color: #FFFFFF; }
QLabel#osdSub { font-size: 16px; color: #D8DED9; }
QLabel#osdBig { font-size: 64px; font-weight: 700; color: %(ACCENT)s; }
QLabel#toast { background: rgba(8,10,9,215); border-radius: 12px; padding: 12px 18px; font-size: 16px; }
QProgressBar { background: rgba(255,255,255,40); border: none; border-radius: 3px; max-height: 6px; }
QProgressBar::chunk { background: %(ACCENT)s; border-radius: 3px; }
""" % dict(ACCENT=ACCENT, BG=BG, PANEL=PANEL, LINE=LINE, TEXT=TEXT, SOFT=SOFT, MUTED=MUTED)
