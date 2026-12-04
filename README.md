# 通知分类管家 · NotifyManager

在 Windows 上按「通知分类」逐项管理华为手机的通知，而不是只能在「全关」和「全不关」之间二选一。

![screenshot](docs/screenshot.png)

## 背景

华为在 HarmonyOS / EMUI 里拿掉了 Android 原生的「通知分类」入口 —— 进到某个应用的通知设置，只剩一个总开关，看不到「营销通知」「聊天消息」「服务通知」这些细分项，结果就是：想留住有用的推送，就得忍受满屏广告。

实测（HarmonyOS 4.2 / Android 12 / EMUI 14）结论是：**华为只砍了 UI 入口，底层一点没动**。

- `dumpsys notification` 里每个应用的 `NotificationChannel` 完整存在，各自带着独立的 `mImportance`、`mUserLockedFields`、`mOriginalImp`
- AOSP 的 `com.android.settings/.Settings$ChannelNotificationSettingsActivity` 也还在，注册在 `android.settings.CHANNEL_NOTIFICATION_SETTINGS` 上，能正常启动
- 但它一启动就被 `com.android.settings`（uid 1000）转发到 `com.huawei.systemmanager` 自己的通知页
- 那个华为页面**忽略 `CHANNEL_ID`**，只按渠道的**显示名**聚合成一页，只剩「允许通知 / 静默通知 / 锁屏通知 / 通知铃声」四项

所以本工具的做法是：直接 `am start` 拉起指定分类的设置页 → 点「允许通知」→ 再用 `dumpsys` 回读校验。不需要 root，也不需要装 Shizuku 或任何手机端 App。

一次点击会同时改掉同一显示名下的所有底层渠道（例如「营销通知」背后可能是 `XHS_LOW` + `pushagent.low3447` 两条），这正好就是「按类型管通知」的语义。关闭后原重要性值保留在 `mOriginalImp` 里，重新打开可精确还原。

## 功能

- 列出手机里所有用户态应用，以及每个应用下的通知分类
- 逐项开关，写入后回读校验，界面显示的一定是真实状态
- 一键关闭所有「非重要」通知分类
- 一键恢复所有被关闭的分类
- 单点开关后列表不重排、不跳位置（只有批量操作才刷新列表，且保留选中项和滚动位置）

「非重要」的口径是：分类内最高重要性不高于「低」（importance ≤ 2）。营销、推广、活动类通知基本都落在「静默(1)」和「低(2)」，而聊天消息、验证码、支付提醒通常是「默认(3)」和「高(4)」，不会被误关。

## 使用

### 前置条件

1. Windows 10 / 11
2. [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)（提供 adb）
3. 手机开启「开发者选项 → USB 调试」，连接后在弹窗里选「允许」并勾选「始终允许」

程序按以下顺序找 adb，找到任意一个即可：

- 程序目录下的 `bin\adb.exe`
- 环境变量 `ADB_PATH`
- 系统 `PATH`
- `C:\platform-tools\adb.exe`、`%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`

### 运行

到 [Releases](../../releases) 下载 `NotifyManager.exe` 双击即可，已内置 adb，不需要额外配置。

自行打包时，把 `adb.exe`、`AdbWinApi.dll`、`AdbWinUsbApi.dll` 放进 `bin\` 再打包，程序会自动带上。仓库不提交这三个文件（体积 + 受 Android SDK Platform-Tools 许可约束）。

从源码运行：

```bash
pip install PySide6
python main.py
```

自检（不启动界面，检查 adb 与设备是否正常，结果写入 `selftest.log`）：

```bash
python main.py --selftest
```

### 打包

```bash
pip install pyinstaller
python -m PyInstaller --noconfirm --onefile --windowed --name NotifyManager ^
  --icon app.ico ^
  --add-binary "bin/adb.exe;bin" ^
  --add-binary "bin/AdbWinApi.dll;bin" ^
  --add-binary "bin/AdbWinUsbApi.dll;bin" ^
  main.py
```

或直接用仓库里的 `NotifyManager.spec`：`pyinstaller NotifyManager.spec`

## 速度

- 读取全量：约 0.5 秒（百来个应用、四百多个分类）
- 单个开关：3–5 秒（逐组定位 + 回读校验）
- 批量：约 2 秒/项。批量时先校准一次坐标连续点击，结束后统一回读，对不上的自动改用精确模式重试

批量执行期间不要操作手机屏幕 —— 点击是按坐标发出的，页面被切走会点空。

## 结构

```
main.py                   入口（含 --selftest）
core/adb.py               adb 发现与调用封装
core/channels.py          dumpsys 解析 + 按显示名聚合
core/controller.py        开关控制（精确 / 快速两种节奏）
core/appnames.py          常见包名 → 中文名
ui/main_window.py         界面
tools/demo_screenshot.py  用假数据生成 README 截图
```

## 已知限制

- 只适配华为这套通知页。小米、OPPO、vivo 的设置页结构不同，需要另行适配
- 部分应用的通知由自己的推送 SDK 直接投递，关闭渠道后系统层不再展示，但应用内部可能仍有红点
- 「静默通知」对应 importance=1：不响不弹，但仍会进通知栏；要彻底不显示需关到 0
- 批量操作依赖固定坐标点击，手机分辨率差异较大时请先用单项开关验证

## License

MIT
