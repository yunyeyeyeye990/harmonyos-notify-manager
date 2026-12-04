"""adb 通道封装：定位 adb、枚举设备、执行 shell 命令。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

# Windows 下避免每次调用弹黑框
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


@dataclass
class Device:
    serial: str
    state: str
    model: str = ""
    product: str = ""

    @property
    def display(self) -> str:
        name = self.model or self.product or self.serial
        return f"{name} ({self.serial})" if name != self.serial else self.serial


def find_adb() -> str | None:
    """按优先级查找 adb：程序内置 > 环境变量 > PATH > 常见安装位置。"""
    roots: list[str] = []
    meipass = getattr(sys, "_MEIPASS", None)  # PyInstaller 单文件解包目录
    if meipass:
        roots.append(meipass)
    roots.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    roots.append(os.path.dirname(os.path.abspath(sys.executable)))

    for root in roots:
        for sub in ("bin", ""):
            p = os.path.join(root, sub, "adb.exe") if sub else os.path.join(root, "adb.exe")
            if os.path.isfile(p):
                return p

    env = os.environ.get("ADB_PATH")
    if env and os.path.isfile(env):
        return env

    found = shutil.which("adb")
    if found:
        return found

    for c in (
        r"C:\platform-tools\adb.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
        "/usr/local/bin/adb",
        "/usr/bin/adb",
    ):
        if os.path.isfile(c):
            return c
    return None


class AdbError(RuntimeError):
    pass


class Adb:
    def __init__(self, exe: str | None = None):
        self.exe = exe or find_adb()
        if not self.exe:
            raise AdbError("未找到 adb.exe，请把 platform-tools 放到程序目录下的 bin 文件夹，或设置 ADB_PATH 环境变量。")

    # ---------- 基础 ----------
    def _run(self, args: list[str], timeout: int = 30, binary: bool = False):
        cmd = [self.exe, *args]
        try:
            p = subprocess.run(
                cmd,
                capture_output=True,
                timeout=timeout,
                creationflags=_NO_WINDOW,
            )
        except subprocess.TimeoutExpired as exc:
            raise AdbError(f"adb 执行超时：{' '.join(args)}") from exc
        out = p.stdout if binary else p.stdout.decode("utf-8", errors="replace")
        err = p.stderr.decode("utf-8", errors="replace").strip()
        if p.returncode != 0 and err:
            raise AdbError(err)
        return out

    def shell(self, serial: str, command: str, timeout: int = 30) -> str:
        return self._run(["-s", serial, "shell", command], timeout=timeout)

    # ---------- 设备 ----------
    def devices(self) -> list[Device]:
        out = self._run(["devices", "-l"])
        result: list[Device] = []
        for line in out.splitlines()[1:]:
            line = line.strip()
            if not line or line.startswith("*"):
                continue
            parts = line.split()
            serial, state = parts[0], parts[1]
            info = {}
            for token in parts[2:]:
                if ":" in token:
                    k, v = token.split(":", 1)
                    info[k] = v
            model = info.get("model", "").replace("_", " ")
            result.append(Device(serial=serial, state=state, model=model, product=info.get("product", "")))
        return result

    def ensure_device(self, serial: str) -> None:
        for d in self.devices():
            if d.serial == serial:
                if d.state != "device":
                    raise AdbError(f"设备状态为 {d.state}，请在手机上确认「允许 USB 调试」")
                return
        raise AdbError(f"设备 {serial} 未连接")

    def props(self, serial: str, keys: list[str]) -> dict[str, str]:
        cmd = "; ".join(f"getprop {k}" for k in keys)
        out = self.shell(serial, cmd)
        return dict(zip(keys, [x.strip() for x in out.splitlines()]))

    # ---------- 应用 ----------
    def user_packages(self, serial: str) -> list[str]:
        out = self.shell(serial, "pm list packages -3", timeout=60)
        pkgs = []
        for line in out.splitlines():
            line = line.strip()
            if line.startswith("package:"):
                pkgs.append(line[8:])
        return sorted(pkgs)

    def installed_packages(self, serial: str) -> set[str]:
        """全部已安装包（含系统），用于过滤已卸载但通知库里还留着的包。"""
        out = self.shell(serial, "pm list packages", timeout=60)
        return {ln[8:].strip() for ln in out.splitlines() if ln.startswith("package:")}

    def dumpsys_notification(self, serial: str) -> str:
        return self.shell(serial, "dumpsys notification --noredact", timeout=90)

    # ---------- 屏幕 ----------
    def screen_size(self, serial: str) -> tuple[int, int]:
        out = self.shell(serial, "wm size")
        for line in out.splitlines():
            if "Physical size" in line or "Override size" in line:
                size = line.split(":")[-1].strip()
                w, h = size.split("x")
                return int(w), int(h)
        return 1080, 2400

    def uiautomator_dump(self, serial: str) -> str:
        self.shell(serial, "uiautomator dump /sdcard/_nm_ui.xml >/dev/null 2>&1", timeout=30)
        return self.shell(serial, "cat /sdcard/_nm_ui.xml", timeout=30)

    def tap(self, serial: str, x: int, y: int) -> None:
        self.shell(serial, f"input tap {x} {y}")

    def key_back(self, serial: str) -> None:
        self.shell(serial, "input keyevent KEYCODE_BACK")
