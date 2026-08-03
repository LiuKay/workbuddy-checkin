---
name: workbuddy-checkin
description: 使用当前 WorkBuddy 或 CodeBuddy CN 账号签到，并按用户要求安装、查看或取消每天自动签到。用户要求签到、打卡、check in 或设置自动签到时使用。
---

# WorkBuddy 签到

用户明确要求签到后，直接运行，不要先读脚本：

```sh
python3 <skill-directory>/scripts/checkin.py
```

只回复一次：签到成功、`今天已经签到过了`或错误；有奖励/连续天数才附上。不要泄露凭据或重试。

## 系统定时签到

用户说“每天几点自动签到”“设置定时签到”时，使用用户指定的时间；没有时间才询问一次。不要把命令展示给用户，直接在当前用户环境执行：

- macOS：`python3 <skill-directory>/scripts/schedule.py --time HH:MM`
- Windows：`py <skill-directory>\scripts\schedule.py --time HH:MM`

用户说“取消/卸载自动签到”时执行对应平台的 `schedule.py --remove`；用户说“查看自动签到”时执行 `schedule.py --status`。成功后只回复已设置、已取消或当前状态；失败只回复错误，不重试，不泄露路径或凭据。

把“早上 9 点”“晚上 10:30”等自然语言时间转换成 24 小时制 `HH:MM`。该任务只调用现有签到脚本，不打开 WorkBuddy。
