"""通知分类管家 —— 入口。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _selftest() -> None:
    """打包后自检：确认内置 adb 可用、能读设备、能解析通知分类。结果写入 selftest.log。"""
    from core.adb import Adb
    from core.controller import ChannelController

    lines = []
    try:
        adb = Adb()
        lines.append(f"adb={adb.exe}")
        devs = [d for d in adb.devices() if d.state == "device"]
        lines.append(f"devices={[(d.serial, d.model) for d in devs]}")
        if devs:
            ctrl = ChannelController(adb, devs[0].serial)
            groups = ctrl.load()
            lines.append(f"apps={len(groups)} categories={sum(len(v) for v in groups.values())}")
            lines.append("SELFTEST=OK")
        else:
            lines.append("SELFTEST=NO_DEVICE")
    except Exception as exc:  # noqa: BLE001
        lines.append(f"ERROR={exc}")
        lines.append("SELFTEST=FAIL")

    out = os.path.join(os.getcwd(), "selftest.log")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
        sys.exit(0)

    from ui.main_window import run

    sys.exit(run())
