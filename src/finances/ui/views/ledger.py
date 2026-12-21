from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QTimer
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from finances.db.repository import FinanceRepository
from finances.domain.ai_export import format_eur
from finances.domain.csv_importer import parse_csv_file
from finances.domain.models import Transaction


class TransactionsTableModel(QAbstractTableModel):
    HEADERS = ["Fecha", "Cuenta", "Concepto", "Categoría", "Importe", "Estado"]

    def __init__(self) -> None:
        super().__init__()
        self._rows: list[Transaction] = []
        self._sort_col: int = 0
        self._sort_order: Qt.SortOrder = Qt.SortOrder.DescendingOrder

    def set_rows(self, rows: list[Transaction]) -> None:
        self.beginResetModel()
        self._rows = rows
        self._apply_sort()
        self.endResetModel()

    def transaction_at(self, row: int) -> Transaction | None:
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return 0 if parent.isValid() else 6

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.HEADERS[section]
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        tx = self._rows[index.row()]
        col = index.column()

        if role == Qt.ItemDataRole.DisplayRole:
            if col == 0:
                return tx.tx_date
            if col == 1:
                return tx.account
            if col == 2:
                return tx.concept
            if col == 3:
                return tx.category
            if col == 4:
                return format_eur(tx.amount)
            if col == 5:
                return "Ignorado" if tx.is_ignored else "Activo"

        elif role == Qt.ItemDataRole.TextAlignmentRole:
            if col == 4:
                return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        elif role == Qt.ItemDataRole.ForegroundRole:
            if col == 4 and tx.amount > 0:
                return QColor("#2563eb")
            if col == 5 and tx.is_ignored:
                return QColor("#dc2626")

        return None

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        self._sort_col = column
        self._sort_order = order
        self.layoutAboutToBeChanged.emit()
        self._apply_sort()
        self.layoutChanged.emit()

    def _apply_sort(self) -> None:
        rev = self._sort_order == Qt.SortOrder.DescendingOrder
        col = self._sort_col
        if col == 0:
            self._rows.sort(key=lambda t: t.tx_date, reverse=rev)
        elif col == 1:
            self._rows.sort(key=lambda t: t.account, reverse=rev)
        elif col == 2:
            self._rows.sort(key=lambda t: t.concept.lower(), reverse=rev)
        elif col == 3:
            self._rows.sort(key=lambda t: t.category.lower(), reverse=rev)
        elif col == 4:
            self._rows.sort(key=lambda t: t.amount, reverse=rev)
        elif col == 5:
            self._rows.sort(key=lambda t: t.is_ignored, reverse=rev)


class CsvDropCard(QFrame):
    def __init__(
        self,
        account: str,
        title: str,
        subtitle: str,
        accent: str,
        on_files: Callable[[str, list[str]], None],
        on_clear: Callable[[str], None],
    ) -> None:
        super().__init__()
        self.account = account
        self.on_files = on_files
        self.setAcceptDrops(True)
        self.setProperty("subcard", True)
        self.setStyleSheet(
            "QFrame[subcard='true'] { border: 2px dashed #cbd5e1; border-radius: 10px; background: #ffffff; }"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        t = QLabel(title)
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t.setStyleSheet(f"font-size: 14px; font-weight: 800; color: {accent}; background: transparent;")
        s = QLabel(subtitle)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        s.setProperty("subheading", True)

        self.count_lbl = QLabel("0 movimientos guardados")
        self.count_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #059669; background: transparent;")

        btns = QHBoxLayout()
        btn_import = QPushButton("Importar CSV...")
        btn_import.setProperty("variant", "primary")
        btn_import.clicked.connect(self._browse)
        btn_clear = QPushButton("Vaciar")
        btn_clear.clicked.connect(lambda: on_clear(self.account))
        btns.addWidget(btn_import)
        btns.addWidget(btn_clear)

        layout.addWidget(t)
        layout.addWidget(s)
        layout.addWidget(self.count_lbl)
        layout.addLayout(btns)

    def set_count(self, count: int) -> None:
        self.count_lbl.setText(f"{count:,} movimientos en SQLite".replace(",", "."))

    def _browse(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, f"Seleccionar CSV para {self.account}", "", "Archivos CSV (*.csv);;Todos (*)"
        )
        if files:
            self.on_files(self.account, files)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        paths = [
            url.toLocalFile()
            for url in event.mimeData().urls()
            if url.toLocalFile().lower().endswith(".csv")
        ]
        if paths:
            self.on_files(self.account, paths)


class EditTransactionDialog(QDialog):
    def __init__(self, tx: Transaction, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Editar Movimiento")
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        form.addRow("Cuenta:", QLabel(tx.account))
        form.addRow("Fecha:", QLabel(tx.tx_date))
        form.addRow("Concepto:", QLabel(tx.concept))
        form.addRow("Importe:", QLabel(format_eur(tx.amount)))
        form.addRow("Categoría original:", QLabel(tx.raw_category))

        self.inp_category = QLineEdit(tx.category)
        self.chk_ignored = QCheckBox("Ignorar este movimiento en métricas y gráficos")
        self.chk_ignored.setChecked(tx.is_ignored)

        form.addRow("Categoría efectiva:", self.inp_category)
        form.addRow("", self.chk_ignored)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class LedgerView(QWidget):
    def __init__(self, repo: FinanceRepository, on_changed: Callable[[], None]) -> None:
        super().__init__()
        self.repo = repo
        self.on_changed = on_changed
        self._all_txs: list[Transaction] = []

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(150)
        self._search_timer.timeout.connect(self._apply_filters)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 20)
        root.setSpacing(14)

        # 1. Import cards
        import_card = QFrame()
        import_card.setProperty("card", True)
        il = QVBoxLayout(import_card)
        il.setContentsMargins(16, 12, 16, 12)
        ih = QLabel("Importar Datos CSV (Persistencia Local SQLite — Sin Duplicados)")
        ih.setProperty("heading", True)
        il.addWidget(ih)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(12)
        self.drop_cards = {
            "Pau": CsvDropCard("Pau", "CSV Pau", "Arrastra o selecciona uno o varios .csv", "#2563eb", self._import_files, self._clear_account),
            "Alba": CsvDropCard("Alba", "CSV Alba", "Arrastra o selecciona uno o varios .csv", "#db2777", self._import_files, self._clear_account),
            "Comun": CsvDropCard("Comun", "CSV Cuenta Común", "Extracto común + Carrefour Pass", "#ea580c", self._import_files, self._clear_account),
        }
        for c in self.drop_cards.values():
            cards_row.addWidget(c)
        il.addLayout(cards_row)
        root.addWidget(import_card)

        # 2. Virtualized Ledger table card
        table_card = QFrame()
        table_card.setProperty("card", True)
        tl = QVBoxLayout(table_card)
        tl.setContentsMargins(16, 12, 16, 12)
        tl.setSpacing(10)

        bar = QHBoxLayout()
        th = QLabel("Detalle de Movimientos")
        th.setProperty("heading", True)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar concepto o categoría...")
        self.search_input.textChanged.connect(lambda: self._search_timer.start())

        self.account_filter = QComboBox()
        self.account_filter.addItems(["Todas las cuentas", "Pau", "Alba", "Comun"])
        self.account_filter.currentIndexChanged.connect(self._apply_filters)

        self.month_filter = QComboBox()
        self.month_filter.addItem("Todos los meses", "all")
        self.month_filter.currentIndexChanged.connect(self._apply_filters)

        btn_edit = QPushButton("Editar seleccionado")
        btn_edit.clicked.connect(self._edit_selected)

        bar.addWidget(th)
        bar.addStretch()
        bar.addWidget(self.search_input)
        bar.addWidget(self.account_filter)
        bar.addWidget(self.month_filter)
        bar.addWidget(btn_edit)
        tl.addLayout(bar)

        self.model = TransactionsTableModel()
        self.table = QTableView()
        self.table.setModel(self.model)
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableView.SelectionMode.SingleSelection)
        self.table.setSortingEnabled(True)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit_selected)
        tl.addWidget(self.table)

        self.status_lbl = QLabel("Doble clic en un movimiento para editar su categoría o ignorarlo.")
        self.status_lbl.setProperty("subheading", True)
        tl.addWidget(self.status_lbl)

        root.addWidget(table_card, 1)

    def _import_files(self, account: str, paths: list[str]) -> None:
        total_inserted = 0
        total_skipped = 0
        for p in paths:
            txs = parse_csv_file(p, account=account)
            ins, skp = self.repo.insert_transactions(txs)
            total_inserted += ins
            total_skipped += skp
        QMessageBox.information(
            self,
            "Importación completada",
            f"Cuenta {account}:\n• {total_inserted} movimientos nuevos importados\n• {total_skipped} duplicados omitidos",
        )
        self.on_changed()

    def _clear_account(self, account: str) -> None:
        reply = QMessageBox.question(
            self,
            "Confirmar borrado",
            f"¿Seguro que deseas eliminar todos los movimientos guardados de la cuenta '{account}'?",
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.repo.delete_account_transactions(account)
            self.on_changed()

    def update_data(self, raw_transactions: list[Transaction], account_counts: dict[str, int]) -> None:
        self._all_txs = raw_transactions
        for acc, card in self.drop_cards.items():
            card.set_count(account_counts.get(acc, 0))

        prev_month = self.month_filter.currentData()
        months = sorted({t.year_month for t in raw_transactions}, reverse=True)
        self.month_filter.blockSignals(True)
        self.month_filter.clear()
        self.month_filter.addItem("Todos los meses", "all")
        for m in months:
            self.month_filter.addItem(m, m)
        idx = self.month_filter.findData(prev_month)
        self.month_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.month_filter.blockSignals(False)

        self._apply_filters()

    def _apply_filters(self) -> None:
        q = self.search_input.text().strip().lower()
        acc = self.account_filter.currentText()
        month = self.month_filter.currentData()

        filtered = [
            t
            for t in self._all_txs
            if (acc == "Todas las cuentas" or t.account == acc)
            and (not month or month == "all" or t.year_month == month)
            and (not q or q in t.concept.lower() or q in t.category.lower())
        ]

        self.model.set_rows(filtered)
        self.status_lbl.setText(
            f"Mostrando {len(filtered):,} de {len(self._all_txs):,} movimientos. Doble clic para editar categoría o ignorar.".replace(",", ".")
        )

    def _edit_selected(self) -> None:
        idx = self.table.currentIndex()
        if not idx.isValid():
            return
        tx = self.model.transaction_at(idx.row())
        if not tx or tx.id is None:
            return
        dlg = EditTransactionDialog(tx, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_cat = dlg.inp_category.text().strip() or tx.raw_category
            self.repo.update_transaction(tx.id, category=new_cat, is_ignored=dlg.chk_ignored.isChecked())
            self.on_changed()
