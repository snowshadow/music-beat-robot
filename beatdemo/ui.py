"""A local Qt window: waveform, detected beats and confirmed tracking states."""
from collections import deque
import math
from pathlib import Path
import queue
import time

from PySide6.QtCore import Qt, QRectF, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel,
                              QMainWindow, QPushButton, QToolTip, QVBoxLayout, QWidget)

from . import __version__
from .engine import Session
from .tracking import LABELS

COLORS = {"waiting": "#6c7889", "capturing": "#e7af55", "stable": "#63d9b5", "recapturing": "#ec8e70"}
TEXT = "#e3e9ef"
MUTED = "#91a0b3"


class Timeline(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumHeight(340)
        self.setMouseTracking(True)
        self.reset()

    def reset(self):
        self.wave = deque()
        self.beats = deque()
        self.states = deque([{"time_ms": 0, "state": "waiting"}])
        self.now = 0
        self.running = False
        self.update()

    def ingest(self, event):
        kind = event["type"]
        if kind == "wave":
            self.wave.extend(event["points"])
            self.now = max(self.now, event["time"])
        elif kind == "beat":
            self.beats.append(event)
        elif kind == "state":
            self.states.append(event)
        elif kind == "status":
            self.now = max(self.now, event["time"])
        oldest = self.now - 12
        while self.wave and self.wave[0][0] < oldest:
            self.wave.popleft()
        while self.beats and self.beats[0]["beat_time_ms"] / 1000 < oldest:
            self.beats.popleft()
        while len(self.states) > 1 and self.states[1]["time_ms"] / 1000 < oldest:
            self.states.popleft()
        self.update()

    def geometry_values(self):
        return 34, self.width() - 64, 64, self.height() - 165

    def x_at(self, t):
        left, width, _, _ = self.geometry_values()
        return left + (t - (self.now - 10)) / 10 * width

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#151e2a"))
        left, width, top, height = self.geometry_values()
        center = top + height / 2
        p.setFont(QFont("Arial", 10))
        p.setPen(QColor(MUTED))
        p.drawText(left, 28, "实时音频 / 最近 10 秒")
        p.drawText(left + width - 166, 28, "波形自适应缩放 · 不改变检测")
        for sec in range(math.ceil(max(0, self.now - 10)), math.floor(self.now) + 1):
            x = self.x_at(sec)
            p.setPen(QPen(QColor("#273342"), 1))
            p.drawLine(int(x), top, int(x), top + height)
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(x - 25, top + height + 6, 50, 22), Qt.AlignCenter, f"{sec}s")
        p.setPen(QPen(QColor("#344353"), 1))
        p.drawLine(left, int(center), left + width, int(center))
        visible = [v for v in self.wave if v[0] >= self.now - 10]
        maximum = max(.02, max((max(abs(v[1]), abs(v[2])) for v in visible), default=.02))
        scale = height * .41 / maximum
        p.setPen(QPen(QColor("#718aa4"), 1.3))
        for t, low, high in visible:
            x = self.x_at(t)
            p.drawLine(int(x), int(center - high * scale), int(x), int(center - low * scale))
        for event in self.beats:
            x = self.x_at(event["beat_time_ms"] / 1000)
            if x < left or x > left + width:
                continue
            color = QColor(COLORS.get(event.get("state", "capturing"), COLORS["capturing"]))
            p.setPen(QPen(color, 1.5))
            p.drawLine(int(x), top - 8, int(x), top + height)
            p.setBrush(color)
            p.drawEllipse(QRectF(x - 3, top - 15, 6, 6))
            p.drawText(QRectF(x - 22, top - 38, 44, 18), Qt.AlignCenter, str(event["beat_index"]))
        # State band and boundaries use confirmation time, never beat time.
        band_y = top + height + 40
        states = list(self.states)
        for i, event in enumerate(states):
            a = max(left, self.x_at(event["time_ms"] / 1000))
            b = min(left + width, self.x_at(states[i + 1]["time_ms"] / 1000) if i + 1 < len(states) else left + width)
            if b <= a:
                continue
            color = QColor(COLORS[event["state"]])
            translucent = QColor(color)
            translucent.setAlpha(48)
            p.fillRect(QRectF(a, band_y, b - a, 30), translucent)
            p.setPen(color)
            if b - a > 68:
                p.drawText(QRectF(a + 7, band_y, b - a - 14, 30), Qt.AlignVCenter, LABELS[event["state"]])
            if event["state"] == "stable":
                x = self.x_at(event["time_ms"] / 1000)
                if left <= x <= left + width:
                    p.setPen(QPen(color, 1, Qt.DashLine))
                    p.drawLine(int(x), top, int(x), band_y)
                    p.setPen(color)
                    label_x = min(max(left, x + 5), left + width - 180)
                    p.drawText(int(label_x), band_y + 53, f"{event['time_ms']/1000:.2f}s 确认进入稳态")
        p.setPen(QPen(QColor(TEXT), 1))
        p.drawLine(left + width, top, left + width, top + height)
        p.setPen(QColor(TEXT))
        p.drawText(left + width - 48, top + height + 28, "当前")
        if not self.wave:
            p.setFont(QFont("Arial", 14))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(left, center - 22, width, 44), Qt.AlignCenter, "开始收音后，音频波形与拍点会在这里出现")
        p.end()

    def mouseMoveEvent(self, event):
        candidates = [(abs(self.x_at(b["beat_time_ms"] / 1000) - event.position().x()), b) for b in self.beats]
        nearest = min(candidates, key=lambda x: x[0]) if candidates else None
        if nearest and nearest[0] < 9:
            b = nearest[1]
            lag = b["emitted_time_ms"] - b["beat_time_ms"]
            QToolTip.showText(event.globalPosition().toPoint(),
                             f"Beat #{b['beat_index']}\n拍点：{b['beat_time_ms']/1000:.3f} s\n输出：{b['emitted_time_ms']/1000:.3f} s\n滞后：{lag:.1f} ms", self)
        else:
            QToolTip.hideText()


class Window(QMainWindow):
    def __init__(self, args):
        super().__init__()
        self.args, self.session = args, None
        from .stage import Stage
        self.stage = Stage()
        self.last_flash = 0
        self.setWindowTitle(f"Music Beat Robot · v{__version__}")
        self.resize(1120, 790)
        self.setMinimumSize(900, 700)
        self.setStyleSheet("""
            QMainWindow, QWidget { background: #0f1722; color: #e3e9ef; font-size: 13px; }
            QLabel { background: transparent; }
            QPushButton { background: #63d9b5; color: #10241e; border: none; border-radius: 7px; padding: 11px 23px; font-weight: 600; }
            QPushButton:disabled { background: #293644; color: #91a0b3; }
            QComboBox { background: #1d2937; border: 1px solid #344353; border-radius: 6px; padding: 9px; }
            QToolTip { color: #e3e9ef; background: #253345; border: 1px solid #718aa4; padding: 8px; }
            QCheckBox { spacing: 8px; }
        """)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 20)
        layout.setSpacing(18)
        title = QLabel("Music Beat Robot")
        title.setStyleSheet("font-size: 26px; font-weight: 600;")
        row = QHBoxLayout()
        row.addWidget(title)
        row.addStretch()
        version = QLabel(f"LOCAL AUDIO   /   v{__version__}")
        version.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        row.addWidget(version)
        layout.addLayout(row)
        subtitle = QLabel("手机播放音乐，让电脑听见节奏。竖线标记检测拍点，状态带记录捕捉过程。")
        subtitle.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(subtitle)

        controls = QHBoxLayout()
        self.devices = QComboBox()
        self.devices.setMinimumWidth(240)
        if args.file:
            self.devices.addItem(f"文件回放 · {Path(args.file).name}", None)
        else:
            try:
                import sounddevice as sd
                default = sd.default.device[0]
                for i, info in enumerate(sd.query_devices()):
                    if info["max_input_channels"] > 0:
                        self.devices.addItem(info["name"], i)
                        if (args.device is not None and i == args.device) or (args.device is None and i == default):
                            self.devices.setCurrentIndex(self.devices.count() - 1)
            except Exception as exc:
                self.devices.addItem(f"音频设备读取失败：{exc}", None)
        controls.addWidget(self.devices, 1)
        self.gain = QComboBox()
        self.gain.addItem("自动电平（推荐）", None)
        for value in (1, 2, 4, 8):
            self.gain.addItem(f"检测增益 ×{value}", value)
        controls.addWidget(self.gain)
        self.record = QCheckBox("保存验证录音")
        self.record.setChecked(args.record)
        controls.addWidget(self.record)
        self.button = QPushButton("开始收音" if not args.file else "开始回放")
        self.button.clicked.connect(self.toggle)
        controls.addWidget(self.button)
        layout.addLayout(controls)
        self.stage_button = QPushButton("打开舞蹈舞台 ↗")
        self.stage_button.clicked.connect(self.open_stage)
        layout.addWidget(self.stage_button)

        metrics = QHBoxLayout()
        self.state = self.metric(metrics, "跟踪状态", "等待开始")
        self.bpm = self.metric(metrics, "BPM", "—")
        self.progress = self.metric(metrics, "连续稳定拍间隔", "0 / 8")
        self.count = self.metric(metrics, "已检测拍点", "0")
        self.flash = self.metric(metrics, "事件到达", "●")
        self.flash.setStyleSheet("color: #344353; font-size: 27px;")
        layout.addLayout(metrics)
        self.plot = Timeline()
        layout.addWidget(self.plot, 1)
        self.capture = QLabel("进入稳态后，此处显示确认时刻与捕捉耗时。")
        self.capture.setStyleSheet(f"color: {MUTED};")
        layout.addWidget(self.capture)
        self.health = QLabel("默认自动适配输入电平；请选择内置麦克风，系统麦克风模式使用「标准」。")
        self.health.setWordWrap(True)
        self.health.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        layout.addWidget(self.health)
        self.footer = QLabel("稳态表示拍间隔连续一致，不保证音乐拍点正确。全部分析在本机完成。")
        self.footer.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        self.footer.setWordWrap(True)
        layout.addWidget(self.footer)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(33)
        self.closing = False
        self.last_warning = ""
        if args.autostart:
            QTimer.singleShot(200, self.toggle)
        if args.avatar:
            QTimer.singleShot(300, self.open_stage)

    @staticmethod
    def metric(row, label, value):
        col = QVBoxLayout()
        name = QLabel(label)
        name.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        number = QLabel(value)
        number.setStyleSheet("font-size: 26px; font-weight: 500;")
        col.addWidget(name)
        col.addWidget(number)
        row.addLayout(col, 1)
        return number

    def open_stage(self):
        import webbrowser
        try:
            url = self.stage.start()
            print(f"Avatar stage: {url}", flush=True)
            webbrowser.open(url)
        except OSError as exc:
            self.health.setText(f"舞台打开失败：{exc}；节拍检测仍可继续。")

    def toggle(self):
        if self.session and self.session.thread.is_alive():
            self.session.stop()
            self.button.setText("正在停止…")
            self.button.setEnabled(False)
            return
        self.plot.reset()
        self.bpm.setText("—")
        self.progress.setText("0 / 8")
        self.count.setText("0")
        self.capture.setText("等待有效声音，检测到声音后开始计时。")
        self.last_warning = ""
        self.session = Session(device=self.devices.currentData(), file=self.args.file,
                               record=self.record.isChecked(), duration=self.args.duration,
                               gain=self.gain.currentData(), log_dir=self.args.log_dir,
                               event_sink=self.stage.publish)
        self.health.setStyleSheet(f"color: {MUTED}; font-size: 12px;")
        for widget in (self.devices, self.gain, self.record):
            widget.setEnabled(False)
        self.button.setText("停止")
        self.session.start()

    def poll(self):
        if not self.session:
            return
        for _ in range(500):
            try:
                event = self.session.events.get_nowait()
            except queue.Empty:
                break
            self.handle(event)
        if time.monotonic() - self.last_flash > .11:
            self.flash.setStyleSheet("color: #344353; font-size: 27px;")
        if self.closing and not self.session.thread.is_alive():
            self.close()

    def handle(self, event):
        kind = event["type"]
        self.plot.ingest(event)
        if kind == "loading":
            self.state.setText("加载模型")
            self.health.setText(event["message"])
        elif kind == "ready":
            self.state.setText("等待声音")
            self.health.setText(event["source"])
        elif kind == "wave":
            warning = "输入削波，请调低手机音量" if event["peak"] >= .99 else "等待有效声音" if event["db"] < -60 else "正在分析"
            self.health.setText(f"原始 {event['db']:.1f} → 检测 {event['effective_db']:.1f} dBFS  ·  增益 ×{event['gain']:.1f}  ·  {warning}  ·  音频中断 {event['discontinuities']} 次" + (f"  ·  {self.last_warning}" if self.last_warning else ""))
        elif kind == "beat":
            self.last_flash = time.monotonic()
            self.flash.setStyleSheet(f"color: {COLORS.get(event.get('state'), '#63d9b5')}; font-size: 27px;")
        elif kind == "status":
            state = event["state"]
            self.state.setText(LABELS[state])
            self.state.setStyleSheet(f"font-size: 26px; color: {COLORS[state]};")
            self.bpm.setText(str(event["bpm"]) if event["bpm"] else "暂不可靠" if event["count"] >= 4 else "估计中")
            self.progress.setText(f"{event['progress']} / 8")
            self.count.setText(str(event["count"]))
            if event["stable_since"] is not None:
                self.capture.setText(f"第 {event['stable_since']:.2f} 秒进入稳态  ·  本轮捕捉耗时 {event['capture_seconds']:.2f} 秒")
                self.capture.setStyleSheet("color: #63d9b5;")
            else:
                self.capture.setText("正在重新捕捉；之前的状态仍保留在时间轴。" if state == "recapturing" else "等待连续 8 个稳定拍间隔，计数会随不稳定间隔重新累计。")
                self.capture.setStyleSheet(f"color: {MUTED};")
        elif kind == "warning":
            self.last_warning = event["message"]
        elif kind == "session":
            self.footer.setText(f"日志：{event['log_path']}\n稳态只表示连续一致；半速、倍速或固定偏移仍需人工核对。")
        elif kind == "error":
            self.health.setText("无法继续：" + event["message"] + "。如为麦克风权限问题，请在系统设置 → 隐私与安全性 → 麦克风中允许启动本程序的终端。")
            self.health.setStyleSheet("color: #ec8e70; font-size: 12px;")
            self.state.setText("运行出错")
        elif kind == "finished":
            self.button.setEnabled(True)
            self.button.setText("重新开始")
            for widget in (self.devices, self.gain, self.record):
                widget.setEnabled(True)
            if not event.get("error"):
                self.state.setText("已停止")
            if self.args.screenshot:
                QTimer.singleShot(200, self.save_screenshot)
            elif self.args.quit_when_finished:
                QTimer.singleShot(200, self.close)

    def save_screenshot(self):
        path = Path(self.args.screenshot)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.grab().save(str(path))
        if self.args.quit_when_finished:
            self.close()

    def closeEvent(self, event):
        if self.session and self.session.thread.is_alive():
            self.closing = True
            self.session.stop()
            event.ignore()
        else:
            self.stage.close()
            event.accept()


def run_ui(args):
    app = QApplication([])
    app.setApplicationName("Music Beat Robot")
    app.setFont(QFont("Arial", 13))
    window = Window(args)
    window.show()
    return app.exec()
