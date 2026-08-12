# WorkBuddy 自动签到

这是一个 WorkBuddy 技能，可以帮你完成一次签到，也可以让电脑每天在指定时间自动签到。目前支持 macOS 和 Windows。

设置好以后，签到由 macOS 或 Windows 自己执行：不需要每天打开 WorkBuddy，也不需要每天再次调用这个技能。

## 最简单的使用方法

### 1. 安装技能

在 WorkBuddy 的“技能”页面选择“添加技能”，导入这个项目：

[下载 workbuddy-checkin](https://github.com/LiuKay/workbuddy-checkin)

也可以直接对 WorkBuddy 说：

> 请帮我安装这个技能：https://github.com/LiuKay/workbuddy-checkin

### 2. 先登录一次 WorkBuddy

第一次设置自动签到前，请先打开 WorkBuddy 并登录账号。登录成功后，不需要一直开着 WorkBuddy。

### 3. 直接告诉 WorkBuddy 要做什么

不需要打开终端或输入命令，直接在对话框里说：

> 帮我签到。

> 帮我设置每天早上 9 点自动签到。

> 查看自动签到状态。

> 取消自动签到。

想改时间也直接说，例如：

> 把自动签到改成每天晚上 10 点。

如果没有说具体时间，WorkBuddy 会先问你每天几点签到。

### 自动签到用哪一种方式？

默认会优先设置电脑自己的系统定时任务。设置前，WorkBuddy 会先询问你是否允许修改系统定时设置。

- 选择“允许”：电脑到点直接签到，不需要打开 WorkBuddy。
- 选择“不允许”：自动改用 WorkBuddy 自带的“自动化”功能。
- 系统权限申请失败或系统定时任务不可用：也会自动改用 WorkBuddy 的“自动化”功能。

两种方式只会使用一种，不会重复签到。以后想改用另一种，直接告诉 WorkBuddy 即可。

## 设置后会发生什么

- 如果系统定时任务设置成功，macOS 和 Windows 都使用系统自带的定时功能，不需要安装其他软件。
- 系统任务模式下，到点后系统直接运行签到脚本，不会打开 WorkBuddy。
- 电脑关机时无法签到；建议设置的时间电脑处于开机状态，并登录当前用户。
- 取消或改时间也只要告诉 WorkBuddy，不需要重新安装技能。

如果你拒绝了系统定时任务，WorkBuddy 会使用自己的自动化功能；这种方式可能需要 WorkBuddy 按自身规则保持运行或登录。

## 登录状态需要多久确认一次？

自动签到使用电脑里保存的 WorkBuddy / CodeBuddy CN 登录状态，不会自动登录或刷新登录状态。

按当前登录状态的有效期，建议至少每 **60 天打开一次 WorkBuddy**，确认账号仍然登录。不是每天都要打开。

如果签到提示“WorkBuddy 已退出登录”：

1. 打开 WorkBuddy，重新登录。
2. 对 WorkBuddy 说“帮我签到”，确认能正常签到。
3. 通常不需要重新安装或设置定时任务。

## 如果你想自己输入命令（一般不需要）

macOS：

```sh
python3 "<技能文件夹>/scripts/schedule.py" --time 09:00
```

Windows PowerShell：

```powershell
py "<技能文件夹>\scripts\schedule.py" --time 09:00
```

查看状态时使用 `--status`，取消任务时使用 `--remove`。其中 `09:00` 可以换成你想设置的时间。

如果你已经在使用 WorkBuddy 自带的“自动化”功能，也可以继续使用；上面的系统定时任务适合希望 WorkBuddy 不打开也能自动签到的情况。
