APP_QSS = """
QMainWindow, QWidget#Root, QWidget#SettingsContent {
    background: #f4f6f9;
    color: #1f2937;
    font-family: "Microsoft YaHei UI", "Segoe UI", sans-serif;
    font-size: 13px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollArea > QWidget > QWidget {
    background: transparent;
}
QFrame#Sidebar {
    background: #ffffff;
    border-right: 1px solid #e5e7eb;
}
QLabel#Brand {
    color: #00aeec;
    font-size: 20px;
    font-weight: 800;
}
QLabel#BrandSub {
    color: #9ca3af;
    font-size: 11px;
}
QLabel#PageTitle {
    color: #111827;
    font-size: 22px;
    font-weight: 700;
}
QLabel#PageSub {
    color: #6b7280;
    font-size: 12px;
}
QFrame#Card {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 12px;
}
QLabel#SectionTitle {
    color: #111827;
    font-size: 14px;
    font-weight: 700;
}
QLabel#Muted {
    color: #6b7280;
    font-size: 12px;
}
QLabel#TinyMuted {
    color: #9ca3af;
    font-size: 11px;
}
QLabel#AccountName {
    color: #111827;
    font-size: 16px;
    font-weight: 700;
}
QLabel#Avatar {
    background: #e0f7fd;
    color: #0284c7;
    border-radius: 24px;
    font-size: 18px;
    font-weight: 700;
}
QLabel#StatusPill {
    border-radius: 11px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 600;
}
QLabel#StatusPill[state="logged_out"] {
    background: #e5e7eb;
    color: #4b5563;
}
QLabel#StatusPill[state="idle"] {
    background: #d1fae5;
    color: #047857;
}
QLabel#StatusPill[state="starting"] {
    background: #fff7ed;
    color: #c2410c;
}
QLabel#StatusPill[state="live"] {
    background: #fef2f2;
    color: #dc2626;
}
QLabel#StatusPill[state="stopping"] {
    background: #fff7ed;
    color: #c2410c;
}
QPushButton {
    background: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 8px;
    padding: 8px 14px;
    color: #374151;
}
QPushButton:hover {
    background: #f9fafb;
    border-color: #9ca3af;
}
QPushButton:pressed {
    background: #f3f4f6;
}
QPushButton:disabled {
    background: #f3f4f6;
    color: #9ca3af;
    border-color: #e5e7eb;
}
QPushButton#Primary {
    background: #00aeec;
    border-color: #00aeec;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#Primary:hover {
    background: #009ed6;
    border-color: #009ed6;
}
QPushButton#Primary:disabled {
    background: #bae6fd;
    border-color: #bae6fd;
    color: #ffffff;
}
QPushButton#Danger {
    background: #ef4444;
    border-color: #ef4444;
    color: #ffffff;
    font-weight: 700;
}
QPushButton#Danger:hover {
    background: #dc2626;
    border-color: #dc2626;
}
QPushButton#Danger:disabled {
    background: #fecaca;
    border-color: #fecaca;
    color: #ffffff;
}
QPushButton#Ghost {
    background: transparent;
    border: 1px solid transparent;
    color: #0284c7;
    padding: 6px 8px;
}
QPushButton#Ghost:hover {
    background: #e0f2fe;
}
QPushButton#SidebarButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: #4b5563;
    text-align: left;
    padding: 10px 12px;
    font-weight: 600;
}
QPushButton#SidebarButton:hover {
    background: #f3f4f6;
}
QPushButton#SidebarButton:checked {
    background: #e0f2fe;
    color: #0369a1;
}
QLineEdit, QComboBox, QSpinBox {
    background: #ffffff;
    border: 1px solid #d1d5db;
    border-radius: 8px;
    padding: 8px 10px;
    min-height: 18px;
    selection-background-color: #00aeec;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border-color: #00aeec;
}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {
    background: #f9fafb;
    color: #9ca3af;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QCheckBox {
    spacing: 8px;
    color: #374151;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
}
QCheckBox::indicator:unchecked {
    border: 1px solid #9ca3af;
    border-radius: 4px;
    background: #ffffff;
}
QCheckBox::indicator:checked {
    background: #00aeec;
    border: 1px solid #00aeec;
    border-radius: 4px;
}
QListWidget {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 8px;
    padding: 4px;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
}
QListWidget::item:hover {
    background: #f0f9ff;
}
QListWidget::item:selected {
    background: #e0f2fe;
    color: #0369a1;
}
QToolButton {
    background: transparent;
    border: none;
    color: #0284c7;
    padding: 4px 6px;
}
QToolButton:hover {
    background: #e0f2fe;
    border-radius: 6px;
}
QDialog {
    background: #f8fafc;
}
QMessageBox {
    background: #ffffff;
}
QLabel#QRCode {
    background: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 10px;
    padding: 12px;
}
QSplitter::handle {
    background: #e5e7eb;
}
"""
