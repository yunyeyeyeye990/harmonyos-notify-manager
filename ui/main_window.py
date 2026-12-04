"""主界面：设备接入 -> 拉取 -> 按应用/分类管理通知。"""
from __future__ import annotations

import os
import sys
from functools import partial

from PySide6.QtCore import Qt, QThread, QRect, QSize, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

_AVATAR_COLORS = ["#5b8ff9", "#5ad8a6", "#f6bd16", "#e86452", "#6dc8ec", "#945fb9", "#ff9845", "#1e9493"]


def make_avatar(text: str, size: int = 24) -> QIcon:
    """用应用名首字生成圆形头像，避免列表全是纯文字。"""
    idx = sum(ord(c) for c in text) % len(_AVATAR_COLORS)
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(_AVATAR_COLORS[idx]))
    p.setPen(Qt.NoPen)
    p.drawEllipse(0, 0, size, size)
    p.setPen(QColor("#ffffff"))
    f = QFont("Microsoft YaHei UI")
    f.setPixelSize(int(size * 0.5))
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRect(0, 0, size, size), Qt.AlignCenter, text[:1].upper())
    p.end()
    return QIcon(pm)

from core.adb import Adb, AdbError
from core.appnames import app_label
from core.channels import IMP_DEFAULT, ChannelGroup
from core.controller import ChannelController

QSS = """
#root { background: #f2f3f5; }
QLabel#title { font-size: 15px; font-weight: 600; color: #1a1c1f; }
QLabel#sub { color: #8a8f99; font-size: 12px; }
QFrame#card { background: #ffffff; border-radius: 10px; }
QPushButton {
    background: #ffffff; border: 1px solid #dcdfe6; border-radius: 6px;
    padding: 6px 14px; color: #1a1c1f;
}
QPushButton:hover { border-color: #b8bec9; background: #fafbfc; }
QPushButton:pressed { background: #f0f2f5; }
QPushButton:disabled { color: #b6bac2; border-color: #e8eaee; background: #f7f8fa; }
QPushButton#primary {
    background: #1966ff; border: 1px solid #1966ff; color: #ffffff; font-weight: 600;
}
QPushButton#primary:hover { background: #0d5be0; border-color: #0d5be0; }
QPushButton#primary:disabled { background: #b7cdf9; border-color: #b7cdf9; }
QPushButton#danger { color: #d93026; border-color: #f0c2be; }
QPushButton#danger:hover { background: #fff5f4; }
QLineEdit {
    border: 1px solid #dcdfe6; border-radius: 6px; padding: 6px 10px;
    background: #ffffff; selection-background-color: #1966ff;
}
QLineEdit:focus { border-color: #1966ff; }
QComboBox {
    border: 1px solid #dcdfe6; border-radius: 6px; padding: 5px 10px;
    background: #ffffff; min-width: 180px;
}
QComboBox::drop-down { border: none; width: 22px; }
QListWidget {
    border: none; background: transparent; outline: none;
}
QListWidget::item {
    padding: 4px 8px; border-radius: 7px; margin: 1px 4px;
}
QListWidget::item:selected { background: #e8f0ff; color: #1966ff; }
QListWidget::item:hover { background: #f2f4f7; }
QTableWidget {
    border: none; background: transparent; gridline-color: transparent;
    selection-background-color: transparent;
}
QTableWidget::item {
    border-bottom: 1px solid #f3f4f6; padding-left: 2px;
}
QTableWidget::item:hover { background: #fafbfc; }
QHeaderView::section {
    background: transparent; border: none; color: #8a8f99;
    font-size: 12px; padding: 6px 4px; text-align: left;
}
QProgressBar {
    border: none; background: #e8eaee; border-radius: 3px; height: 6px;
    text-align: center; color: transparent;
}
QProgressBar::chunk { background: #1966ff; border-radius: 3px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }
QScrollBar::handle:vertical { background: #d0d4da; border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover { background: #b6bac2; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
QSplitter::handle { background: transparent; width: 8px; }
"""


class LoadWorker(QThread):
    ok = Signal(dict)
    fail = Signal(str)

    def __init__(self, ctrl: ChannelController):
        super().__init__()
        self.ctrl = ctrl

    def run(self) -> None:
        try:
            self.ok.emit(self.ctrl.load())
        except Exception as exc:  # noqa: BLE001
            self.fail.emit(str(exc))


class OpWorker(QThread):
    progress = Signal(int, int, str)
    done = Signal(int, int, list)

    def __init__(self, ctrl: ChannelController, groups: list[ChannelGroup], enable: bool, fast: bool = True):
        super().__init__()
        self.ctrl = ctrl
        self.groups = groups
        self.enable = enable
        self.fast = fast
        self._stop = False

    def stop(self) -> None:
        self._stop = True

    def run(self) -> None:
        try:
            ok, fail, errs = self.ctrl.set_many(
                self.groups,
                self.enable,
                progress=lambda i, n, s: self.progress.emit(i, n, s),
                should_stop=lambda: self._stop,
                fast=self.fast,
            )
            self.done.emit(ok, fail, errs)
        except Exception as exc:  # noqa: BLE001
            self.done.emit(0, len(self.groups), [str(exc)])


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("通知分类管家 · Notification Channel Manager")
        self.resize(1120, 720)
        self.setMinimumSize(900, 560)

        self.adb: Adb | None = None
        self.ctrl: ChannelController | None = None
        self.groups: dict[str, list[ChannelGroup]] = {}
        self.current_pkg: str | None = None
        self.worker: OpWorker | None = None
        self.loader: LoadWorker | None = None

        self._build_ui()
        self._render_table()
        self._refresh_devices()

    # ---------------- UI ----------------
    def _build_ui(self) -> None:
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(10)

        # 顶部设备栏
        top = QFrame(objectName="card")
        tl = QHBoxLayout(top)
        tl.setContentsMargins(16, 10, 16, 10)
        tl.setSpacing(10)

        tl.addWidget(QLabel("设备", objectName="title"))
        self.cb_device = QComboBox()
        self.cb_device.setMinimumWidth(230)
        tl.addWidget(self.cb_device)

        self.btn_refresh = QPushButton("刷新设备")
        self.btn_refresh.clicked.connect(self._refresh_devices)
        tl.addWidget(self.btn_refresh)

        self.btn_pull = QPushButton("拉取通知", objectName="primary")
        self.btn_pull.clicked.connect(self._pull)
        tl.addWidget(self.btn_pull)

        tl.addStretch(1)
        self.lbl_status = QLabel("未连接")
        self.lbl_status.setObjectName("sub")
        tl.addWidget(self.lbl_status)
        outer.addWidget(top)

        # 主体
        split = QSplitter(Qt.Horizontal)

        left = QFrame(objectName="card")
        ll = QVBoxLayout(left)
        ll.setContentsMargins(8, 12, 8, 8)
        ll.setSpacing(6)
        self.ed_search = QLineEdit()
        self.ed_search.setPlaceholderText("搜索应用…")
        self.ed_search.textChanged.connect(self._fill_app_list)
        ll.addWidget(self.ed_search)

        self.cb_filter = QComboBox()
        self.cb_filter.addItems(["全部应用", "含非重要通知", "含已关闭通知"])
        self.cb_filter.currentIndexChanged.connect(self._fill_app_list)
        ll.addWidget(self.cb_filter)

        self.lst_apps = QListWidget()
        self.lst_apps.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lst_apps.setTextElideMode(Qt.ElideRight)
        self.lst_apps.setIconSize(QSize(24, 24))
        self.lst_apps.setSpacing(1)
        self.lst_apps.currentItemChanged.connect(self._on_app_selected)
        ll.addWidget(self.lst_apps, 1)
        split.addWidget(left)

        right = QFrame(objectName="card")
        rl = QVBoxLayout(right)
        rl.setContentsMargins(14, 12, 14, 10)
        rl.setSpacing(8)

        head = QHBoxLayout()
        self.lbl_app = QLabel("未选择应用", objectName="title")
        head.addWidget(self.lbl_app)
        head.addStretch(1)
        self.btn_all_on = QPushButton("全部开启")
        self.btn_all_off = QPushButton("全部关闭")
        for b in (self.btn_all_on, self.btn_all_off):
            b.setEnabled(False)
            head.addWidget(b)
        self.btn_all_on.clicked.connect(lambda: self._toggle_app(True))
        self.btn_all_off.clicked.connect(lambda: self._toggle_app(False))
        rl.addLayout(head)

        self.lbl_pkg = QLabel("", objectName="sub")
        rl.addWidget(self.lbl_pkg)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["通知分类", "级别", "开关"])
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        self.table.setSelectionMode(QTableWidget.NoSelection)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Fixed)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Fixed)
        self.table.setColumnWidth(1, 76)
        self.table.setColumnWidth(2, 62)

        # 空状态
        empty = QWidget()
        el = QVBoxLayout(empty)
        el.setContentsMargins(0, 0, 0, 0)
        el.addStretch(1)
        tip = QLabel("从左侧选择一个应用")
        tip.setAlignment(Qt.AlignCenter)
        tip.setStyleSheet("color:#a0a5ae; font-size:15px;")
        sub = QLabel("查看它的通知分类，逐项开关，或一键关掉所有非重要通知")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet("color:#c2c6cd; font-size:12px;")
        el.addWidget(tip)
        el.addSpacing(6)
        el.addWidget(sub)
        el.addStretch(2)

        self.stack = QStackedWidget()
        self.stack.addWidget(self.table)
        self.stack.addWidget(empty)
        rl.addWidget(self.stack, 1)
        split.addWidget(right)

        split.setSizes([300, 760])
        split.setChildrenCollapsible(False)
        outer.addWidget(split, 1)

        # 底部批量栏
        bottom = QFrame(objectName="card")
        bl = QVBoxLayout(bottom)
        bl.setContentsMargins(16, 10, 16, 10)
        bl.setSpacing(6)
        row = QHBoxLayout()
        self.btn_batch_off = QPushButton("一键关闭所有非重要通知", objectName="primary")
        self.btn_batch_off.clicked.connect(self._batch_off)
        row.addWidget(self.btn_batch_off)

        self.btn_batch_on = QPushButton("恢复所有已关闭的通知")
        self.btn_batch_on.clicked.connect(self._batch_on)
        row.addWidget(self.btn_batch_on)

        self.btn_stop = QPushButton("停止")
        self.btn_stop.setObjectName("danger")
        self.btn_stop.setEnabled(False)
        self.btn_stop.clicked.connect(self._stop)
        row.addWidget(self.btn_stop)

        row.addStretch(1)
        self.lbl_hint = QLabel("非重要 = 重要性不高于「低」")
        self.lbl_hint.setObjectName("sub")
        self.lbl_hint.setToolTip("营销、推广、活动类通知通常都落在「静默」或「低」这一档；\n默认、高重要性（聊天消息、验证码、支付提醒等）不会被一键关闭。")
        row.addWidget(self.lbl_hint)
        bl.addLayout(row)

        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        self.bar.hide()
        bl.addWidget(self.bar)
        outer.addWidget(bottom)

    # ---------------- 设备 ----------------
    def _refresh_devices(self) -> None:
        try:
            if self.adb is None:
                self.adb = Adb()
        except AdbError as exc:
            self.lbl_status.setText(str(exc))
            return

        self.cb_device.clear()
        try:
            devices = [d for d in self.adb.devices() if d.state == "device"]
        except AdbError as exc:
            self.lbl_status.setText(str(exc))
            return

        for d in devices:
            self.cb_device.addItem(d.display, d.serial)

        if devices:
            self.lbl_status.setText(f"已连接 {len(devices)} 台设备")
            self.btn_pull.setEnabled(True)
        else:
            self.lbl_status.setText("未检测到设备，请检查 USB 调试授权")
            self.btn_pull.setEnabled(False)

    def _current_serial(self) -> str | None:
        return self.cb_device.currentData()

    # ---------------- 拉取 ----------------
    def _pull(self) -> None:
        serial = self._current_serial()
        if not serial or not self.adb:
            return
        try:
            self.adb.ensure_device(serial)
        except AdbError as exc:
            QMessageBox.warning(self, "设备不可用", str(exc))
            return

        self.ctrl = ChannelController(self.adb, serial)
        self.btn_pull.setEnabled(False)
        self.lbl_status.setText("正在读取通知配置…")
        self.loader = LoadWorker(self.ctrl)
        self.loader.ok.connect(self._on_loaded)
        self.loader.fail.connect(self._on_load_fail)
        self.loader.start()

    def _on_load_fail(self, msg: str) -> None:
        self.btn_pull.setEnabled(True)
        self.lbl_status.setText("读取失败")
        QMessageBox.critical(self, "读取失败", msg)

    def _on_loaded(self, groups: dict[str, list[ChannelGroup]]) -> None:
        self.groups = groups
        self.btn_pull.setEnabled(True)
        total_groups = sum(len(v) for v in groups.values())
        self.lbl_status.setText(f"已载入 {len(groups)} 个应用 · {total_groups} 个通知分类")
        self._fill_app_list()

    # ---------------- 列表 ----------------
    def _fill_app_list(self) -> None:
        if not self.groups:
            self.lst_apps.clear()
            return

        keyword = self.ed_search.text().strip().lower()
        mode = self.cb_filter.currentIndex()

        keep = self.current_pkg
        scroll_pos = self.lst_apps.verticalScrollBar().value()
        self.lst_apps.blockSignals(True)
        self.lst_apps.clear()
        selected_row = 0

        def sort_key(kv):
            pkg, gs = kv
            low = sum(1 for g in gs if g.enabled and g.max_importance < IMP_DEFAULT)
            known = 0 if app_label(pkg) != pkg else 1
            # 有非重要通知的排前面，数量多的更靠前；同档内已知中文名优先
            return (0 if low else 1, -low, known, app_label(pkg))

        for i, (pkg, gs) in enumerate(sorted(self.groups.items(), key=sort_key)):
            label = app_label(pkg)
            if keyword and keyword not in label.lower() and keyword not in pkg.lower():
                continue
            if mode == 1 and not any(g.enabled and g.max_importance < IMP_DEFAULT for g in gs):
                continue
            if mode == 2 and not any(not g.enabled for g in gs):
                continue

            low = sum(1 for g in gs if g.enabled and g.max_importance < IMP_DEFAULT)
            text = f"{label}  ·  {low}" if low else label
            item = QListWidgetItem(text)
            item.setIcon(make_avatar(label))
            item.setSizeHint(QSize(0, 36))
            item.setData(Qt.UserRole, pkg)
            item.setToolTip(f"{pkg}\n{len(gs)} 个通知分类，其中 {low} 项非重要" if low else f"{pkg}\n{len(gs)} 个通知分类")
            self.lst_apps.addItem(item)
            if pkg == keep:
                selected_row = self.lst_apps.count() - 1
        self.lst_apps.blockSignals(False)

        if self.lst_apps.count():
            self.lst_apps.setCurrentRow(selected_row)
            self.lst_apps.verticalScrollBar().setValue(scroll_pos)
        else:
            self.current_pkg = None
            self._render_table()

    def _on_app_selected(self, cur: QListWidgetItem | None, _prev) -> None:
        if cur is None:
            return
        self.current_pkg = cur.data(Qt.UserRole)
        self._render_table()

    def _render_table(self) -> None:
        pkg = self.current_pkg
        gs = self.groups.get(pkg or "", [])
        self.table.setRowCount(0)
        if not pkg:
            self.lbl_app.setText("未选择应用")
            self.lbl_pkg.setText("")
            self.btn_all_on.setEnabled(False)
            self.btn_all_off.setEnabled(False)
            self.stack.setCurrentIndex(1)
            return

        self.stack.setCurrentIndex(0)
        self.lbl_app.setText(app_label(pkg))
        self.lbl_pkg.setText(pkg)
        self.btn_all_on.setEnabled(bool(gs))
        self.btn_all_off.setEnabled(bool(gs))

        busy = self.worker is not None and self.worker.isRunning()
        self.table.setRowCount(len(gs))
        for r, g in enumerate(gs):
            label = g.name if len(g.channels) == 1 else f"{g.name}   ({len(g.channels)})"
            name_item = QTableWidgetItem(label)
            name_item.setToolTip(f"{g.name} · {len(g.channels)} 个底层渠道")
            name_item.setData(Qt.UserRole, g.name)
            name_item.setForeground(QColor("#1a1c1f") if g.enabled else QColor("#a0a5ae"))
            self.table.setItem(r, 0, name_item)

            lvl = QTableWidgetItem(g.importance_label)
            lvl.setTextAlignment(Qt.AlignCenter)
            lvl.setForeground(self._lvl_color(g))
            self.table.setItem(r, 1, lvl)

            cb = QCheckBox()
            cb.setChecked(g.enabled)
            cb.setEnabled(not busy)
            cb.stateChanged.connect(partial(self._on_toggle, pkg, g.name, cb))
            holder = QWidget()
            hl = QHBoxLayout(holder)
            hl.setContentsMargins(0, 0, 4, 0)
            hl.addStretch(1)
            hl.addWidget(cb)
            self.table.setCellWidget(r, 2, holder)
            self.table.setRowHeight(r, 40)

    # ---------------- 单点开关 ----------------
    def _on_toggle(self, pkg: str, name: str, cb: QCheckBox, _state: int) -> None:
        if not self.ctrl or self.worker:
            return
        target = cb.isChecked()
        group = next((g for g in self.groups.get(pkg, []) if g.name == name), None)
        if group is None:
            return

        cb.setEnabled(False)
        self._run_ops([group], target, fast=False, single=(cb, group), scope="single")

    def _run_ops(self, groups: list[ChannelGroup], enable: bool, fast: bool, single=None, scope: str = "global") -> None:
        """scope: single=单点一项 / app=当前应用全部 / global=全局批量。"""
        self._set_busy(True)
        self.bar.setRange(0, len(groups))
        self.bar.setValue(0)
        self.bar.show()

        w = OpWorker(self.ctrl, groups, enable, fast=fast)
        w.progress.connect(lambda i, n, s: (self.bar.setValue(i), self.lbl_status.setText(f"{i}/{n}  {s}")))
        w.done.connect(partial(self._on_ops_done, single, scope))
        self.worker = w
        w.start()

    def _on_ops_done(self, single, scope: str, ok: int, fail: int, errs: list[str]) -> None:
        self.worker = None
        self._set_busy(False)
        self.bar.hide()

        # 局部刷新：绝不因为一次开关就把整个列表重排，否则用户找不到刚才点的应用
        if scope == "single" and single:
            cb, group = single
            fresh = self.ctrl.refresh_group(group.pkg, group.name) if self.ctrl else None
            if fresh is not None:
                group.channels = fresh.channels
                cb.blockSignals(True)
                cb.setChecked(fresh.enabled)
                cb.blockSignals(False)
            cb.setEnabled(True)
            self._update_row(group)
            self._update_app_item(group.pkg)
        elif scope == "app":
            self._render_table()
            if self.current_pkg:
                self._update_app_item(self.current_pkg)
        else:
            self._fill_app_list()

        if fail:
            self.lbl_status.setText(f"完成：成功 {ok}，失败 {fail}")
            detail = "\n".join(errs[:12])
            if len(errs) > 12:
                detail += f"\n… 另有 {len(errs) - 12} 条"
            QMessageBox.warning(self, "部分操作未成功", f"成功 {ok} 项，失败 {fail} 项。\n\n{detail}")
        else:
            self.lbl_status.setText(f"完成：{ok} 项已更新")

    @staticmethod
    def _lvl_color(group: ChannelGroup) -> QColor:
        if not group.enabled:
            return QColor("#a0a5ae")
        if group.max_importance >= 4:
            return QColor("#d93026")
        if group.max_importance == IMP_DEFAULT:
            return QColor("#1a1c1f")
        return QColor("#8a8f99")

    def _update_row(self, group: ChannelGroup) -> None:
        """就地刷新表格里某一行，不重建整个表格。"""
        if self.current_pkg != group.pkg:
            return
        for r in range(self.table.rowCount()):
            item = self.table.item(r, 0)
            if item is not None and item.data(Qt.UserRole) == group.name:
                item.setForeground(QColor("#1a1c1f") if group.enabled else QColor("#a0a5ae"))
                lvl = self.table.item(r, 1)
                if lvl is not None:
                    lvl.setText(group.importance_label)
                    lvl.setForeground(self._lvl_color(group))
                break

    def _update_app_item(self, pkg: str) -> None:
        """只改左侧那一条的文字（非重要计数），不动顺序。"""
        gs = self.groups.get(pkg, [])
        low = sum(1 for g in gs if g.enabled and g.max_importance < IMP_DEFAULT)
        label = app_label(pkg)
        text = f"{label}  ·  {low}" if low else label
        for i in range(self.lst_apps.count()):
            it = self.lst_apps.item(i)
            if it.data(Qt.UserRole) == pkg:
                it.setText(text)
                it.setToolTip(
                    f"{pkg}\n{len(gs)} 个通知分类，其中 {low} 项非重要" if low else f"{pkg}\n{len(gs)} 个通知分类"
                )
                break

    def _set_busy(self, busy: bool) -> None:
        self.btn_pull.setEnabled(not busy)
        self.btn_refresh.setEnabled(not busy)
        self.btn_batch_off.setEnabled(not busy)
        self.btn_batch_on.setEnabled(not busy)
        self.btn_stop.setEnabled(busy)
        self.btn_all_on.setEnabled(not busy and bool(self.current_pkg))
        self.btn_all_off.setEnabled(not busy and bool(self.current_pkg))
        self.cb_device.setEnabled(not busy)
        if busy:
            self.table.setEnabled(False)
        else:
            self.table.setEnabled(True)

    def _stop(self) -> None:
        if self.worker:
            self.worker.stop()
            self.btn_stop.setEnabled(False)

    # ---------------- 批量 ----------------
    def _app_groups(self) -> list[ChannelGroup]:
        return self.groups.get(self.current_pkg or "", [])

    def _toggle_app(self, enable: bool) -> None:
        gs = [g for g in self._app_groups() if g.enabled != enable]
        if not gs:
            return
        self._run_ops(gs, enable, fast=True, scope="app")

    def _batch_off(self) -> None:
        targets = [
            g
            for gs in self.groups.values()
            for g in gs
            if g.enabled and g.max_importance < IMP_DEFAULT
        ]
        if not targets:
            QMessageBox.information(self, "无需操作", "当前没有处于开启状态的非重要通知分类。")
            return
        est = len(targets) * 2.2 / 60
        ret = QMessageBox.question(
            self,
            "确认关闭",
            f"将关闭 {len(targets)} 个非重要通知分类（营销/推广/活动等）。\n"
            f"预计耗时约 {est:.0f} 分钟，过程中请勿操作手机。\n\n"
            "重要通知（默认/高重要性）不受影响。是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret == QMessageBox.Yes:
            self._run_ops(targets, False, fast=True)

    def _batch_on(self) -> None:
        targets = [g for gs in self.groups.values() for g in gs if not g.enabled]
        if not targets:
            QMessageBox.information(self, "无需操作", "当前没有被关闭的通知分类。")
            return
        ret = QMessageBox.question(
            self,
            "确认恢复",
            f"将重新开启 {len(targets)} 个已关闭的通知分类，包括你可能手动关掉的。\n"
            f"预计耗时约 {len(targets) * 2.2 / 60:.0f} 分钟。是否继续？",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ret == QMessageBox.Yes:
            self._run_ops(targets, True, fast=True)

    def closeEvent(self, event) -> None:
        if self.worker and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(3000)
        event.accept()


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("通知分类管家")
    app.setStyleSheet(QSS)
    win = MainWindow()
    win.show()
    return app.exec()
