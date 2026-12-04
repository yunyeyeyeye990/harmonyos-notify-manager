"""通知分类的开关控制。

原理（HarmonyOS 4.2 / EMUI 14 实测）：
  · AOSP 的 ChannelNotificationSettingsActivity 仍然存在，但被华为 shell 转发到
    com.huawei.systemmanager 的通知设置页；
  · 该页面忽略 CHANNEL_ID，按「渠道显示名」聚合成一个页面，只暴露
    「允许通知 / 静默通知 / 锁屏通知 / 通知铃声」四项；
  · 点「允许通知」会同时改掉同名下所有底层渠道的 importance（3 -> 0 或 0 -> 原值）。

所以本模块不依赖 root / Shizuku，靠 am start + input tap 完成写入，
再用 dumpsys 回读校验，保证界面显示的是真实状态。

两种节奏：
  · 精确模式：每组都 uiautomator dump 定位 + 立即回读（约 5s/组），单点开关用；
  · 快速模式：校准一次坐标后批量点击，结束后整体回读，失败项再走精确模式重试（约 1.6s/组）。
"""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Callable

from .adb import Adb, AdbError
from .channels import ChannelGroup, parse, group_by_name

_ACTION = "android.settings.CHANNEL_NOTIFICATION_SETTINGS"
_EXTRA_PKG = "android.provider.extra.APP_PACKAGE"
_EXTRA_CH = "android.provider.extra.CHANNEL_ID"
_ALLOW_TEXT = "允许通知"

Progress = Callable[[int, int, str], None]


@dataclass
class SwitchInfo:
    checked: bool
    cx: int
    cy: int


def _bounds(node: ET.Element) -> tuple[int, int, int, int] | None:
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    return tuple(map(int, m.groups())) if m else None


def _parse_switch(xml: str, want_text: str = _ALLOW_TEXT) -> SwitchInfo | None:
    """从 uiautomator dump 里找「允许通知」那一行的开关。"""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None

    switches: list[SwitchInfo] = []
    for node in root.iter("node"):
        if node.get("class") != "android.widget.Switch":
            continue
        b = _bounds(node)
        if not b:
            continue
        switches.append(
            SwitchInfo(checked=node.get("checked") == "true", cx=(b[0] + b[2]) // 2, cy=(b[1] + b[3]) // 2)
        )
    if not switches:
        return None

    for node in root.iter("node"):
        if node.get("text", "").strip() == want_text:
            b = _bounds(node)
            if b:
                ty = (b[1] + b[3]) // 2
                return min(switches, key=lambda s: abs(s.cy - ty))
            break
    return switches[0]


def _page_ok(output: str) -> bool:
    low = output.lower()
    return "status: ok" in low or "starting:" in low


class ChannelController:
    def __init__(self, adb: Adb, serial: str):
        self.adb = adb
        self.serial = serial
        self._settle = 0.7
        self._tap_point: tuple[int, int] | None = None
        self._calibrated = False

    # ---------- 读取 ----------
    def load(self, user_only: bool = True) -> dict[str, list[ChannelGroup]]:
        text = self.adb.dumpsys_notification(self.serial)
        raw = parse(text)
        if user_only:
            allow = set(self.adb.user_packages(self.serial))
            raw = {p: v for p, v in raw.items() if p in allow}
        self._calibrated = False  # 换设备/重载后重新校准
        return group_by_name(raw)

    def refresh_group(self, pkg: str, name: str) -> ChannelGroup | None:
        groups = group_by_name(parse(self.adb.dumpsys_notification(self.serial))).get(pkg, [])
        return next((g for g in groups if g.name == name), None)

    # ---------- 页面操作 ----------
    def _open_page(self, pkg: str, channel_id: str) -> bool:
        self.adb.key_back(self.serial)
        time.sleep(0.15)
        out = self.adb.shell(
            self.serial,
            f'am start -W -a {_ACTION} --es {_EXTRA_PKG} {pkg} --es {_EXTRA_CH} {channel_id}',
            timeout=15,
        )
        time.sleep(self._settle)
        return _page_ok(out)

    def calibrate(self, group: ChannelGroup) -> bool:
        """打开一个页面，记录「允许通知」开关的位置，供快速模式复用。"""
        try:
            if not self._open_page(group.pkg, group.representative_id):
                return False
            info = _parse_switch(self.adb.uiautomator_dump(self.serial))
            if not info:
                return False
            self._tap_point = (info.cx, info.cy)
            self._calibrated = True
            return True
        except AdbError:
            return False

    # ---------- 写入 ----------
    def set_group(self, group: ChannelGroup, enable: bool, exact: bool = True) -> tuple[bool, str]:
        """把整个分类切到 开/关。exact=True 时逐组 dump 定位并立即校验。"""
        if exact:
            return self._set_exact(group, enable)
        return self._set_fast(group, enable)

    def _set_exact(self, group: ChannelGroup, enable: bool, retries: int = 1) -> tuple[bool, str]:
        msg = ""
        for _ in range(retries + 1):
            try:
                if not self._open_page(group.pkg, group.representative_id):
                    msg = "页面未能打开（应用可能已卸载）"
                    continue
                info = _parse_switch(self.adb.uiautomator_dump(self.serial))
                if info is None:
                    msg = "没找到「允许通知」开关，页面结构可能不同"
                    continue
                if info.checked != enable:
                    self.adb.tap(self.serial, info.cx, info.cy)
                    time.sleep(0.5)
                fresh = self.refresh_group(group.pkg, group.name)
                if fresh is not None and fresh.enabled == enable:
                    self.adb.key_back(self.serial)
                    return True, "已生效"
                msg = "写入后状态未变化，可能被系统策略拦截"
            except AdbError as exc:
                msg = str(exc)
            time.sleep(0.25)
        try:
            self.adb.key_back(self.serial)
        except AdbError:
            pass
        return False, msg or "失败"

    def _set_fast(self, group: ChannelGroup, enable: bool) -> tuple[bool, str]:
        """不逐组 dump 定位，但必须实时回读状态——开关是 toggle，状态过期会点反。"""
        if not self._calibrated or not self._tap_point:
            return False, "未校准"
        try:
            cur = self.refresh_group(group.pkg, group.name)
            if cur is None:
                return False, "分类已不存在"
            if cur.enabled == enable:
                return True, "无需改动"
            if not self._open_page(group.pkg, group.representative_id):
                return False, "页面未能打开"
            self.adb.tap(self.serial, *self._tap_point)
            time.sleep(0.3)
            return True, "已提交"
        except AdbError as exc:
            return False, str(exc)

    def set_many(
        self,
        groups: list[ChannelGroup],
        enable: bool,
        progress: Progress | None = None,
        should_stop: Callable[[], bool] | None = None,
        fast: bool = True,
    ) -> tuple[int, int, list[str]]:
        """批量切换。返回 (成功数, 失败数, 失败明细)。"""
        if not groups:
            return 0, 0, []
        if fast and not self._calibrated:
            self.calibrate(groups[0])

        ok = fail = 0
        errors: list[str] = []
        total = len(groups)
        pending: list[ChannelGroup] = []

        for i, g in enumerate(groups, 1):
            if should_stop and should_stop():
                errors.append("已手动停止")
                break
            if progress:
                progress(i, total, f"{g.pkg} · {g.name}")
            success, msg = self.set_group(g, enable, exact=not fast)
            if success:
                ok += 1
                if fast:
                    pending.append(g)
            else:
                fail += 1
                errors.append(f"{g.pkg} [{g.name}]: {msg}")

        # 快速模式：整批结束后统一回读，不一致的改用精确模式重试
        if fast and pending:
            if progress:
                progress(total, total, "校验中…")
            latest = group_by_name(parse(self.adb.dumpsys_notification(self.serial)))
            for g in pending:
                fresh = next((x for x in latest.get(g.pkg, []) if x.name == g.name), None)
                if fresh is not None and fresh.enabled == enable:
                    continue
                ok -= 1
                success, msg = self._set_exact(g, enable)
                if success:
                    ok += 1
                else:
                    fail += 1
                    errors.append(f"{g.pkg} [{g.name}]: 校验未通过 - {msg}")

        try:
            self.adb.key_back(self.serial)
        except AdbError:
            pass
        return ok, fail, errors
