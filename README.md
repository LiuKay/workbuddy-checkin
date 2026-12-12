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

## 新版客户端：手动提供 access token（兜底方案）

如果签到提示「登录文件中的 access token 已被新版 WorkBuddy 加密，脚本无法解密」，这不是登录失效，也不需要重新安装技能。

原因是新版客户端把 token 放进了加密信封，解密密钥只在客户端进程内存中，由客户端自己使用；独立运行的签到脚本读不到，也无法解密。这是客户端的安全设计。遇到这种情况有两条路：

- **推荐**：使用客户端自带的签到入口。
- **高级用法**：自己提供 token，让脚本走环境变量路径。

环境变量方式（把 `你的 token` 换成真实 token）：

Windows PowerShell（仅当前终端会话）：

```powershell
$env:WORKBUDDY_ACCESS_TOKEN = "你的 token"
python3 "<技能文件夹>\scripts\checkin.py"
```

macOS / Linux：

```sh
WORKBUDDY_ACCESS_TOKEN="你的 token" python3 "<技能文件夹>/scripts/checkin.py"
```

也支持 `CODEBUDDY_ACCESS_TOKEN`。通常不必填其他字段；如果签到接口提示缺少用户或企业信息，可再设置 `WORKBUDDY_UID`、`WORKBUDDY_ENTERPRISE_ID`、`WORKBUDDY_DOMAIN`。

临时验证可以用 `python3 <技能文件夹>/scripts/checkin.py --token "你的 token"`，但命令行历史可能留存凭据，日常不推荐。

**关于获取 token**：客户端没有提供官方的 token 导出入口。这个兜底方式适合能从自己的客户端会话中取得 token 的用户（例如从开发者工具里查看客户端发出的请求）。token 等同于账号凭据：不要发给别人，不要贴进聊天或公开仓库。普通用户建议直接用客户端自带签到入口。

**自动签到注意**：环境变量只对设置了它的进程生效。如果用系统定时任务，环境变量必须写进任务定义（Windows 计划任务用包装脚本设置变量，macOS 在 launchd plist 里写 `EnvironmentVariables`），否则到点运行时读不到。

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
