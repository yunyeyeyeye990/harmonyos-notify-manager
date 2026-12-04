"""用假数据渲染一张界面截图，用于 README。

不连接真机，避免把个人安装的应用列表带进仓库。
    python tools/demo_screenshot.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

import ui.main_window as m
from core.channels import Channel, ChannelGroup

DEMO = {
    "com.tencent.mm": [("聊天消息", 4, 1), ("服务通知", 2, 1), ("小程序通知", 1, 2)],
    "com.taobao.taobao": [("营销通知", 2, 2), ("物流助手", 3, 1), ("交易消息", 4, 1)],
    "com.xingin.xhs": [("营销通知", 2, 2), ("关注动态", 3, 1), ("评论提醒", 4, 1)],
    "com.ss.android.ugc.aweme": [("推荐提醒", 1, 1), ("互动消息", 4, 1)],
    "com.sankuai.meituan": [("优惠活动", 2, 1), ("订单状态", 3, 1)],
}


def build_groups():
    groups = {}
    for pkg, cats in DEMO.items():
        gs = []
        for name, imp, count in cats:
            chans = [
                Channel(
                    pkg=pkg,
                    channel_id=f"{name}_{i}",
                    name=name,
                    importance=imp,
                    original_importance=max(imp, 3),
                )
                for i in range(count)
            ]
            gs.append(ChannelGroup(pkg=pkg, name=name, channels=chans))
        gs.sort(key=lambda g: (-g.max_importance, g.name))
        groups[pkg] = gs
    return groups


def main():
    app = QApplication([])
    app.setStyleSheet(m.QSS)
    win = m.MainWindow()
    win.resize(1120, 720)
    win.show()

    def work():
        win.cb_device.clear()
        win.cb_device.addItem("Pixel 7 (示例设备)")
        win._on_loaded(build_groups())
        for i in range(win.lst_apps.count()):
            if win.lst_apps.item(i).data(0x0100) == "com.taobao.taobao":
                win.lst_apps.setCurrentRow(i)
                break
        app.processEvents()

        out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")
        os.makedirs(out, exist_ok=True)
        win.grab().save(os.path.join(out, "screenshot.png"))
        print("saved docs/screenshot.png")
        app.quit()

    QTimer.singleShot(500, work)
    app.exec()


if __name__ == "__main__":
    main()
