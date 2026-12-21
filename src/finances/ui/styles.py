from __future__ import annotations

PALETTE = [
    "#ef4444", "#f97316", "#f59e0b", "#84cc16", "#10b981", "#14b8a6",
    "#06b6d4", "#3b82f6", "#6366f1", "#8b5cf6", "#d946ef", "#f43f5e",
    "#64748b", "#a855f7", "#fb923c", "#2dd4bf",
]


class CategoryColorRegistry:
    def __init__(self) -> None:
        self._colors: dict[str, str] = {}

    def get(self, category: str) -> str:
        if category not in self._colors:
            self._colors[category] = PALETTE[len(self._colors) % len(PALETTE)]
        return self._colors[category]


APP_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #f1f5f9;
    color: #1e293b;
    font-family: "Inter", "Segoe UI", "Ubuntu", sans-serif;
    font-size: 13px;
}

QFrame#Sidebar {
    background-color: #0f172a;
    border-right: 1px solid #1e293b;
}

QLabel#AppTitle {
    color: #f8fafc;
    font-size: 18px;
    font-weight: 700;
    background: transparent;
}

QLabel#AppSubtitle {
    color: #94a3b8;
    font-size: 11px;
    background: transparent;
}

QPushButton[nav="true"] {
    background-color: transparent;
    color: #cbd5e1;
    border: none;
    border-radius: 8px;
    padding: 10px 14px;
    text-align: left;
    font-size: 13px;
    font-weight: 600;
}

QPushButton[nav="true"]:hover {
    background-color: #1e293b;
    color: #ffffff;
}

QPushButton[nav="true"][active="true"] {
    background-color: #4f46e5;
    color: #ffffff;
}

QFrame#TopBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e8f0;
}

QFrame[card="true"] {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

QFrame[subcard="true"] {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}

QLabel[heading="true"] {
    font-size: 16px;
    font-weight: 700;
    color: #0f172a;
    background: transparent;
}

QLabel[subheading="true"] {
    font-size: 12px;
    color: #64748b;
    background: transparent;
}

QLabel[kpiLabel="true"] {
    font-size: 11px;
    font-weight: 600;
    color: #64748b;
    background: transparent;
}

QLabel[kpiValue="true"] {
    font-size: 18px;
    font-weight: 800;
    color: #0f172a;
    background: transparent;
}

QPushButton {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 7px;
    padding: 6px 12px;
    font-weight: 600;
}

QPushButton:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton[variant="primary"] {
    background-color: #4f46e5;
    color: #ffffff;
    border: none;
}

QPushButton[variant="primary"]:hover {
    background-color: #4338ca;
}

QPushButton[variant="danger"] {
    background-color: #ef4444;
    color: #ffffff;
    border: none;
}

QPushButton[variant="danger"]:hover {
    background-color: #dc2626;
}

QPushButton[variant="success"] {
    background-color: #10b981;
    color: #ffffff;
    border: none;
}

QPushButton[variant="success"]:hover {
    background-color: #059669;
}

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QTextEdit {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 5px 8px;
    color: #0f172a;
}

QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #4f46e5;
}

QTableWidget, QTableView {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    gridline-color: #f1f5f9;
    selection-background-color: #e0e7ff;
    selection-color: #1e293b;
    alternate-background-color: #f8fafc;
}

QHeaderView::section {
    background-color: #f8fafc;
    color: #475569;
    font-weight: 700;
    font-size: 11px;
    padding: 6px 8px;
    border: none;
    border-bottom: 1px solid #e2e8f0;
}

QProgressBar {
    background-color: #f1f5f9;
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}

QProgressBar::chunk {
    border-radius: 4px;
}

QTabWidget::pane {
    border: 1px solid #e2e8f0;
    border-radius: 10px;
    background: #ffffff;
    top: -1px;
}

QTabBar::tab {
    background: #e2e8f0;
    color: #475569;
    padding: 8px 16px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    margin-right: 4px;
    font-weight: 600;
}

QTabBar::tab:selected {
    background: #ffffff;
    color: #2563eb;
}

QScrollArea {
    border: none;
    background: transparent;
}
"""
