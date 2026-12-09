
import sys
import psutil

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout,
    QHBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
    QPushButton, QMessageBox, QTabWidget, QProgressBar
)
from PySide6.QtCore import QTimer


class TaskManager(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Task Manager")
        self.resize(900, 600)

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)

        self.create_processes_tab()
        self.create_usage_tab()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1500)

        self.refresh()

    def create_processes_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["PID", "Name", "CPU %", "Memory %"]
        )
        self.table.horizontalHeader().setStretchLastSection(True)

        layout.addWidget(self.table)

        button = QPushButton("End Task")
        button.clicked.connect(self.end_task)
        layout.addWidget(button)

        self.tabs.addTab(page, "PROCESSES")

    def create_usage_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)

        self.usage_bars = {}

        for name in ["CPU", "RAM", "DISK"]:
            label = QLabel(name + " Usage")
            bar = QProgressBar()
            bar.setRange(0, 100)

            layout.addWidget(label)
            layout.addWidget(bar)

            self.usage_bars[name] = bar

        self.network_label = QLabel("Network: Loading...")
        layout.addWidget(self.network_label)

        layout.addStretch()

        self.tabs.addTab(page, "USAGE")

        self.net_old = psutil.net_io_counters()

    def refresh(self):
        self.usage_bars["CPU"].setValue(
            int(psutil.cpu_percent())
        )

        memory = psutil.virtual_memory()
        self.usage_bars["RAM"].setValue(
            int(memory.percent)
        )

        disk = psutil.disk_usage("/")
        self.usage_bars["DISK"].setValue(
            int(disk.percent)
        )

        net = psutil.net_io_counters()

        download = (net.bytes_recv - self.net_old.bytes_recv) / 1536
        upload = (net.bytes_sent - self.net_old.bytes_sent) / 1536

        self.network_label.setText(
            f"Network | Download: {download:.1f} KB/s"
            f" | Upload: {upload:.1f} KB/s"
        )

        self.net_old = net

        processes = []

        for p in psutil.process_iter(
            ["pid", "name", "memory_percent"]
        ):
            try:
                processes.append((
                    p.info["pid"],
                    p.info["name"] or "Unknown",
                    p.cpu_percent(),
                    p.info["memory_percent"] or 0
                ))
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue

        self.table.setRowCount(len(processes))

        for row, process in enumerate(processes):
            for col, value in enumerate(process):
                text = (
                    f"{value:.2f}"
                    if isinstance(value, float)
                    else str(value)
                )
                self.table.setItem(
                    row, col, QTableWidgetItem(text)
                )

    def end_task(self):
        row = self.table.currentRow()

        if row < 0:
            QMessageBox.warning(
                self, "Task Manager", "Select a process first!"
            )
            return

        pid = int(self.table.item(row, 0).text())

        if pid <= 1:
            return

        answer = QMessageBox.question(
            self, "End Task",
            "End this process?"
        )

        if answer == QMessageBox.StandardButton.Yes:
            try:
                psutil.Process(pid).terminate()
            except (psutil.NoSuchProcess, psutil.AccessDenied) as e:
                QMessageBox.warning(self, "Error", str(e))


app = QApplication(sys.argv)
window = TaskManager()
window.show()
sys.exit(app.exec())

