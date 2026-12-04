"""解析 `dumpsys notification` 的渠道信息，并按华为的「渠道显示名」聚合。

为什么要按名字聚合：实测华为的通知设置页忽略 CHANNEL_ID，只按渠道的显示名
（如「营销通知」）渲染一个聚合页面。点一次开关会同时改掉同名下所有渠道，
所以软件的分组口径必须和它保持一致，否则界面显示和实际效果会对不上。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# importance 语义（Android NotificationChannel）
IMP_NONE = 0
IMP_MIN = 1
IMP_LOW = 2
IMP_DEFAULT = 3
IMP_HIGH = 4

IMP_LABEL = {
    IMP_NONE: "已关闭",
    IMP_MIN: "静默",
    IMP_LOW: "低",
    IMP_DEFAULT: "默认",
    IMP_HIGH: "高",
}

_RE_APP = re.compile(r"^\s*AppSettings:\s+(\S+)\s+\((\d+)\)")
_RE_CHANNEL = re.compile(
    r"NotificationChannel\{mId='(?P<id>[^']*)', mName=(?P<name>.*?), mDescription=.*?,"
    r" mImportance=(?P<imp>-?\d+).*?mUserLockedFields=(?P<locked>\d+).*?mDeleted=(?P<deleted>\w+).*?"
    r"mOriginalImp=(?P<orig>-?\d+)"
)


@dataclass
class Channel:
    pkg: str
    channel_id: str
    name: str
    importance: int
    original_importance: int = IMP_DEFAULT
    deleted: bool = False

    @property
    def blocked(self) -> bool:
        return self.importance <= IMP_NONE


@dataclass
class ChannelGroup:
    """一个「渠道显示名」对应的聚合组，也是华为设置页实际操作的粒度。"""

    pkg: str
    name: str
    channels: list[Channel] = field(default_factory=list)

    @property
    def representative_id(self) -> str:
        """传给 am start 的渠道 ID，取组内第一个未删除的。"""
        for ch in self.channels:
            if not ch.deleted:
                return ch.channel_id
        return self.channels[0].channel_id

    @property
    def max_importance(self) -> int:
        return max((c.importance for c in self.channels), default=IMP_NONE)

    @property
    def min_importance(self) -> int:
        return min((c.importance for c in self.channels), default=IMP_NONE)

    @property
    def enabled(self) -> bool:
        """组内只要还有一条没被关掉，就算这个分类还开着。"""
        return any(not c.blocked for c in self.channels)

    @property
    def importance_label(self) -> str:
        if not self.enabled:
            return "已关闭"
        return IMP_LABEL.get(self.max_importance, str(self.max_importance))

    @property
    def is_important(self) -> bool:
        """重要通知判定：分类里存在 DEFAULT(3) 或 HIGH(4) 的渠道。"""
        return self.enabled and self.max_importance >= IMP_DEFAULT

    def toggled_state(self) -> int:
        """点击开关后的重要性：开启时用原始值，关闭时归零。"""
        if self.enabled:
            return IMP_NONE
        orig = max((c.original_importance for c in self.channels), default=IMP_DEFAULT)
        return orig if orig > 0 else IMP_DEFAULT


def parse(text: str) -> dict[str, list[Channel]]:
    """返回 {包名: [Channel, ...]}，只保留第一次出现的 AppSettings（带 uid 的那份）。"""
    result: dict[str, list[Channel]] = {}
    current_pkg: str | None = None

    for line in text.splitlines():
        m = _RE_APP.match(line)
        if m:
            pkg = m.group(1)
            # 同一包会出现两次（一次带 uid、一次不带），保留第一份
            current_pkg = pkg if pkg not in result else None
            if current_pkg:
                result[pkg] = []
            continue

        if not current_pkg:
            continue

        mc = _RE_CHANNEL.search(line)
        if mc:
            result[current_pkg].append(
                Channel(
                    pkg=current_pkg,
                    channel_id=mc.group("id"),
                    name=mc.group("name").strip() or "(未命名)",
                    importance=int(mc.group("imp")),
                    original_importance=int(mc.group("orig")),
                    deleted=mc.group("deleted").lower() == "true",
                )
            )

    return {k: v for k, v in result.items() if v}


def group_by_name(channels: dict[str, list[Channel]]) -> dict[str, list[ChannelGroup]]:
    """把每个包的渠道按显示名聚合成组。"""
    out: dict[str, list[ChannelGroup]] = {}
    for pkg, chans in channels.items():
        buckets: dict[str, ChannelGroup] = {}
        for ch in chans:
            buckets.setdefault(ch.name, ChannelGroup(pkg=pkg, name=ch.name)).channels.append(ch)
        groups = [g for g in buckets.values() if any(not c.deleted for c in g.channels)]
        groups.sort(key=lambda g: (-g.max_importance, g.name))
        if groups:
            out[pkg] = groups
    return out
