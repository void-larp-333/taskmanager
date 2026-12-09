import sys
import platform
from collections import deque

import psutil

from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QColor, QPainter, QPen, QFont
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QMessageBox,
    QTabWidget,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QFrame,
    QHeaderView,
    QSizePolicy,
)


# ------------------------------------------------------------
# Windows 10-inspired colors
# ------------------------------------------------------------

WINDOW_BG = "#f3f3f3"
PANEL_BG = "#ffffff"
BORDER = "#d6d6d6"
TEXT = "#202020"
MUTED = "#666666"
ACCENT = "#0078d7"
CPU_COLOR = "#0078d7"
MEMORY_COLOR = "#00a4a6"
DISK_COLOR = "#6b9f25"
NETWORK_COLOR = "#8b5cf6"


def make_label(text="", size=10, bold=False, color=TEXT):
    label = QLabel(text)
    font = label.font()
    font.setPointSize(size)
    font.setBold(bold)
    label.setFont(font)
    label.setStyleSheet(f"color: {color};")
    return label


class UsageGraph(QWidget):
    """Simple live history graph, drawn with QPainter."""

    def __init__(self, title=""):
        super().__init__()
        self.title = title
        self.series = []
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_series(self, series):
        # Each item: (name, values, color, max_value)
        self.series = series
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect().adjusted(12, 12, -12, -12)
        painter.fillRect(self.rect(), QColor(PANEL_BG))

        left = rect.left() + 42
        right = rect.right() - 8
        top = rect.top() + 10
        bottom = rect.bottom() - 26
        graph_width = max(1, right - left)
        graph_height = max(1, bottom - top)

        # Background grid
        grid_pen = QPen(QColor("#e6e6e6"), 1)
        painter.setPen(grid_pen)
        for i in range(5):
            y = top + (graph_height * i / 4)
            painter.drawLine(int(left), int(y), int(right), int(y))
        for i in range(7):
            x = left + (graph_width * i / 6)
            painter.drawLine(int(x), int(top), int(x), int(bottom))

        painter.setPen(QPen(QColor(MUTED)))
        painter.setFont(QFont("Sans Serif", 8))
        for i, value in enumerate(("100", "75", "50", "25", "0")):
            y = top + graph_height * i / 4
            painter.drawText(2, int(y + 4), 34, 14, Qt.AlignmentFlag.AlignRight, value)

        if not self.series:
            painter.end()
            return

        for name, values, color, max_value in self.series:
            if len(values) < 2:
                continue
            max_value = max(float(max_value), 0.001)
            points = []
            count = len(values)
            for index, value in enumerate(values):
                x = left + graph_width * index / max(1, count - 1)
                normalized = max(0.0, min(1.0, float(value) / max_value))
                y = bottom - graph_height * normalized
                points.append((int(x), int(y)))

            pen = QPen(QColor(color), 2)
            painter.setPen(pen)
            for index in range(1, len(points)):
                painter.drawLine(
                    points[index - 1][0],
                    points[index - 1][1],
                    points[index][0],
                    points[index][1],
                )

        painter.setPen(QPen(QColor(MUTED)))
        painter.drawText(int(left), int(rect.bottom()), 80, 16, "60 seconds")
        painter.drawText(
            int(right - 80),
            int(rect.bottom()),
            80,
            16,
            Qt.AlignmentFlag.AlignRight,
            "Now",
        )
        painter.end()


class MetricCard(QFrame):
    def __init__(self, title, value="—", subtitle=""):
        super().__init__()
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setStyleSheet(
            f"QFrame {{ background: {PANEL_BG}; border: 1px solid {BORDER}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(3)
        self.title_label = make_label(title, 9, False, MUTED)
        self.value_label = make_label(value, 17, False, TEXT)
        self.subtitle_label = make_label(subtitle, 9, False, MUTED)
        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.subtitle_label)

    def set_value(self, value, subtitle=None):
        self.value_label.setText(value)
        if subtitle is not None:
            self.subtitle_label.setText(subtitle)


class PerformancePage(QWidget):
    def __init__(self):
        super().__init__()

        self.cpu_history = deque([0.0] * 60, maxlen=60)
        self.memory_history = deque([0.0] * 60, maxlen=60)
        self.disk_read_history = deque([0.0] * 60, maxlen=60)
        self.disk_write_history = deque([0.0] * 60, maxlen=60)
        self.net_down_history = deque([0.0] * 60, maxlen=60)
        self.net_up_history = deque([0.0] * 60, maxlen=60)

        self.old_disk = psutil.disk_io_counters()
        self.old_net = psutil.net_io_counters()
        self.last_disk_read = 0.0
        self.last_disk_write = 0.0
        self.last_net_down = 0.0
        self.last_net_up = 0.0

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = QListWidget()
        self.sidebar.setFixedWidth(190)
        self.sidebar.setStyleSheet(f"""
            QListWidget {{
                background: #f7f7f7;
                border: 0;
                border-right: 1px solid {BORDER};
                outline: 0;
                padding: 5px;
                color: {TEXT};
                font-size: 10pt;
            }}
            QListWidget::item {{
                padding: 12px 8px;
                border-bottom: 1px solid #eeeeee;
            }}
            QListWidget::item:selected {{
                background: #e5f1fb;
                color: {TEXT};
                border-left: 3px solid {ACCENT};
            }}
        """)

        self.stack = QStackedWidget()
        root.addWidget(self.sidebar)
        root.addWidget(self.stack, 1)

        self.pages = {}
        self.graphs = {}
        self.value_labels = {}
        self.detail_labels = {}

        self._add_resource("CPU", "Processor", CPU_COLOR)
        self._add_resource("Memory", "Memory", MEMORY_COLOR)
        self._add_resource("Disk", "Storage", DISK_COLOR)
        self._add_resource("Ethernet", "Network", NETWORK_COLOR)

        self.sidebar.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.sidebar.setCurrentRow(0)

    def _add_resource(self, name, subtitle, color):
        item = QListWidgetItem(name)
        item.setSizeHint(QSize(160, 54))
        self.sidebar.addItem(item)

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(12)

        heading = make_label(name, 19, False)
        layout.addWidget(heading)
        layout.addWidget(make_label(subtitle, 9, False, MUTED))

        main_row = QHBoxLayout()
        main_value = make_label("0%", 25, False, color)
        main_row.addWidget(main_value)
        main_row.addStretch()
        layout.addLayout(main_row)

        graph_title = make_label("Usage history — 60 seconds", 10, True)
        layout.addWidget(graph_title)

        graph = UsageGraph()
        layout.addWidget(graph, 1)

        cards_layout = QGridLayout()
        cards_layout.setSpacing(8)
        card1 = MetricCard("CURRENT", "—")
        card2 = MetricCard("DETAIL", "—")
        card3 = MetricCard("TOTAL", "—")
        cards_layout.addWidget(card1, 0, 0)
        cards_layout.addWidget(card2, 0, 1)
        cards_layout.addWidget(card3, 0, 2)
        layout.addLayout(cards_layout)

        details = make_label("", 9, False, MUTED)
        details.setWordWrap(True)
        layout.addWidget(details)

        self.stack.addWidget(page)
        self.pages[name] = page
        self.graphs[name] = graph
        self.value_labels[name] = main_value
        self.detail_labels[name] = details
        self.pages[name + "_cards"] = (card1, card2, card3)

    def refresh(self):
        # CPU
        cpu = psutil.cpu_percent(interval=None)
        self.cpu_history.append(cpu)
        self.value_labels["CPU"].setText(f"{cpu:.0f}%")
        self.graphs["CPU"].set_series([
            ("CPU", list(self.cpu_history), CPU_COLOR, 100)
        ])
        cpu_freq = psutil.cpu_freq()
        freq_text = f"{cpu_freq.current / 1000:.2f} GHz" if cpu_freq else "Unavailable"
        cpu_name = platform.processor() or platform.machine() or "Unknown processor"
        cpu_cards = self.pages["CPU_cards"]
        cpu_cards[0].set_value(f"{freq_text}", "Current speed")
        cpu_cards[1].set_value(str(psutil.cpu_count(logical=False) or "—"), "Cores")
        cpu_cards[2].set_value(str(psutil.cpu_count(logical=True) or "—"), "Logical processors")
        self.detail_labels["CPU"].setText(cpu_name)

        # Memory
        memory = psutil.virtual_memory()
        self.memory_history.append(memory.percent)
        self.value_labels["Memory"].setText(f"{memory.percent:.0f}%")
        self.graphs["Memory"].set_series([
            ("Memory", list(self.memory_history), MEMORY_COLOR, 100)
        ])
        memory_cards = self.pages["Memory_cards"]
        memory_cards[0].set_value(f"{memory.used / (1024 ** 3):.1f} GB", "In use")
        memory_cards[1].set_value(f"{memory.available / (1024 ** 3):.1f} GB", "Available")
        memory_cards[2].set_value(f"{memory.total / (1024 ** 3):.1f} GB", "Total")
        self.detail_labels["Memory"].setText(
            f"Committed: {memory.used / (1024 ** 3):.1f} GB    "
            f"Cached / available memory is managed by Linux."
        )

        # Disk throughput and capacity
        disk = psutil.disk_io_counters()
        read_rate = write_rate = 0.0
        if disk and self.old_disk:
            read_rate = max(0, disk.read_bytes - self.old_disk.read_bytes) / (1024 ** 2)
            write_rate = max(0, disk.write_bytes - self.old_disk.write_bytes) / (1024 ** 2)
        self.old_disk = disk
        self.last_disk_read = read_rate
        self.last_disk_write = write_rate
        self.disk_read_history.append(read_rate)
        self.disk_write_history.append(write_rate)
        disk_usage = psutil.disk_usage("/")
        self.value_labels["Disk"].setText(f"{disk_usage.percent:.0f}%")
        disk_max = max(1.0, max(self.disk_read_history), max(self.disk_write_history))
        self.graphs["Disk"].set_series([
            ("Read", list(self.disk_read_history), ACCENT, disk_max),
            ("Write", list(self.disk_write_history), DISK_COLOR, disk_max),
        ])
        disk_cards = self.pages["Disk_cards"]
        disk_cards[0].set_value(f"{read_rate:.2f} MB/s", "Read speed")
        disk_cards[1].set_value(f"{write_rate:.2f} MB/s", "Write speed")
        disk_cards[2].set_value(f"{disk_usage.percent:.0f}%", "Root filesystem used")
        self.detail_labels["Disk"].setText(
            f"Filesystem: /    Used: {disk_usage.used / (1024 ** 3):.1f} GB    "
            f"Free: {disk_usage.free / (1024 ** 3):.1f} GB"
        )

        # Network throughput
        net = psutil.net_io_counters()
        down_rate = up_rate = 0.0
        if net and self.old_net:
            down_rate = max(0, net.bytes_recv - self.old_net.bytes_recv) / (1024 ** 2)
            up_rate = max(0, net.bytes_sent - self.old_net.bytes_sent) / (1024 ** 2)
        self.old_net = net
        self.last_net_down = down_rate
        self.last_net_up = up_rate
        self.net_down_history.append(down_rate)
        self.net_up_history.append(up_rate)
        net_max = max(0.1, max(self.net_down_history), max(self.net_up_history))
        self.value_labels["Ethernet"].setText(f"{down_rate:.2f} MB/s")
        self.graphs["Ethernet"].set_series([
            ("Receive", list(self.net_down_history), NETWORK_COLOR, net_max),
            ("Send", list(self.net_up_history), ACCENT, net_max),
        ])
        net_cards = self.pages["Ethernet_cards"]
        net_cards[0].set_value(f"{down_rate:.2f} MB/s", "Receive")
        net_cards[1].set_value(f"{up_rate:.2f} MB/s", "Send")
        net_cards[2].set_value(f"{net.bytes_recv / (1024 ** 3):.2f} GB", "Received total")
        self.detail_labels["Ethernet"].setText(
            f"Total sent: {net.bytes_sent / (1024 ** 3):.2f} GB    "
            f"Total received: {net.bytes_recv / (1024 ** 3):.2f} GB"
        )


class TaskManager(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Task Manager")
        self.resize(1050, 680)
        self.setMinimumSize(820, 540)

        self.setStyleSheet(f"""
            QMainWindow, QWidget {{
                background: {WINDOW_BG};
                color: {TEXT};
                font-family: "Segoe UI", "Ubuntu", sans-serif;
                font-size: 10pt;
            }}
            QTabWidget::pane {{
                border: 1px solid {BORDER};
                background: {PANEL_BG};
            }}
            QTabBar::tab {{
                background: #e9e9e9;
                padding: 9px 22px;
                border: 1px solid {BORDER};
                border-bottom: none;
                min-width: 90px;
            }}
            QTabBar::tab:selected {{
                background: {PANEL_BG};
                color: {ACCENT};
            }}
            QTableWidget {{
                background: {PANEL_BG};
                alternate-background-color: #f7f7f7;
                gridline-color: #e8e8e8;
                border: 1px solid {BORDER};
                selection-background-color: #dceeff;
                selection-color: {TEXT};
            }}
            QHeaderView::section {{
                background: #f1f1f1;
                border: none;
                border-bottom: 1px solid {BORDER};
                padding: 7px;
                color: {TEXT};
            }}
            QPushButton {{
                background: #f7f7f7;
                border: 1px solid #bdbdbd;
                padding: 7px 18px;
            }}
            QPushButton:hover {{ background: #e9f3fb; }}
            QPushButton:pressed {{ background: #d5e9f8; }}
        """)

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.create_processes_tab()
        self.performance_page = PerformancePage()
        self.tabs.addTab(self.performance_page, "USAGE")

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)

        self.refresh()

    def create_processes_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(12, 12, 12, 12)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["PID", "Name", "CPU %", "Memory %"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table)

        button_row = QHBoxLayout()
        button_row.addStretch()
        button = QPushButton("End Task")
        button.clicked.connect(self.end_task)
        button_row.addWidget(button)
        layout.addLayout(button_row)

        self.tabs.addTab(page, "PROCESSES")

    def refresh(self):
        self.performance_page.refresh()

        processes = []
        for process in psutil.process_iter(["pid", "name", "memory_percent"]):
            try:
                processes.append((
                    process.info["pid"],
                    process.info["name"] or "Unknown",
                    process.cpu_percent(),
                    process.info["memory_percent"] or 0.0,
                ))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        self.table.setRowCount(len(processes))
        for row, process in enumerate(processes):
            for col, value in enumerate(process):
                text = f"{value:.1f}" if isinstance(value, float) else str(value)
                self.table.setItem(row, col, QTableWidgetItem(text))

    def end_task(self):
        row = self.table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "Task Manager", "Select a process first!")
            return

        pid_item = self.table.item(row, 0)
        if pid_item is None:
            return

        pid = int(pid_item.text())
        if pid <= 1:
            QMessageBox.warning(self, "Task Manager", "This system process cannot be ended here.")
            return

        answer = QMessageBox.question(
            self,
            "End Task",
            f"End process {pid}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if answer == QMessageBox.StandardButton.Yes:
            try:
                psutil.Process(pid).terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied) as error:
                QMessageBox.warning(self, "Error", str(error))


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = TaskManager()
    window.show()
    sys.exit(app.exec())
