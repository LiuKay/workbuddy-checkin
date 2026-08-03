#!/usr/bin/env python3
"""安装或移除不依赖 WorkBuddy 客户端的系统定时签到任务。"""

import argparse
import os
import plistlib
import subprocess
import sys
from pathlib import Path


CHECKIN_SCRIPT = Path(__file__).with_name("checkin.py").resolve()
MAC_LABEL = "com.workbuddy.checkin"
MAC_PLIST = Path.home() / "Library/LaunchAgents" / f"{MAC_LABEL}.plist"
MAC_LOG = Path.home() / "Library/Logs" / "workbuddy-checkin.log"
WINDOWS_TASK = "WorkBuddy Check-in"


def parse_time(value):
    try:
        hour_text, minute_text = value.strip().split(":", 1)
        hour, minute = int(hour_text), int(minute_text)
    except (AttributeError, ValueError):
        raise ValueError("时间格式必须是 HH:MM，例如 09:00") from None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("时间必须在 00:00 到 23:59 之间")
    return hour, minute


def run_command(command):
    try:
        return subprocess.run(command, text=True, capture_output=True)
    except FileNotFoundError:
        raise ValueError(f"系统中未找到命令：{command[0]}") from None


def command_error(result, fallback):
    return (result.stderr or result.stdout or fallback).strip()


def ensure_checkin_script():
    if not CHECKIN_SCRIPT.is_file():
        raise ValueError(f"找不到签到脚本：{CHECKIN_SCRIPT}")


def mac_domain():
    return f"gui/{os.getuid()}"


def mac_plist(hour, minute):
    # ponytail: 直接交给 launchd，不维护常驻 Python 调度进程。
    return {
        "Label": MAC_LABEL,
        "ProgramArguments": [str(Path(sys.executable).resolve()), str(CHECKIN_SCRIPT)],
        "StartCalendarInterval": {"Hour": hour, "Minute": minute},
        "StandardOutPath": str(MAC_LOG),
        "StandardErrorPath": str(MAC_LOG),
    }


def install_macos(hour, minute):
    ensure_checkin_script()
    old_task = f"{mac_domain()}/{MAC_LABEL}"
    run_command(["launchctl", "bootout", old_task])

    MAC_PLIST.parent.mkdir(parents=True, exist_ok=True)
    MAC_LOG.parent.mkdir(parents=True, exist_ok=True)
    MAC_PLIST.write_bytes(plistlib.dumps(mac_plist(hour, minute), fmt=plistlib.FMT_XML))
    MAC_PLIST.chmod(0o600)

    result = run_command(["launchctl", "bootstrap", mac_domain(), str(MAC_PLIST)])
    if result.returncode != 0:
        raise ValueError(command_error(result, "macOS 定时任务安装失败"))
    print(f"已安装 macOS 每日 {hour:02d}:{minute:02d} 签到任务")
    print(f"日志：{MAC_LOG}")


def remove_macos():
    task = f"{mac_domain()}/{MAC_LABEL}"
    loaded = run_command(["launchctl", "print", task])
    if loaded.returncode == 0:
        result = run_command(["launchctl", "bootout", task])
        if result.returncode != 0:
            raise ValueError(command_error(result, "macOS 定时任务移除失败"))
    if MAC_PLIST.exists():
        MAC_PLIST.unlink()
    print("已移除 macOS WorkBuddy 签到任务")


def status_macos():
    if not MAC_PLIST.exists():
        print("macOS 定时任务未安装")
        return
    result = run_command(["launchctl", "print", f"{mac_domain()}/{MAC_LABEL}"])
    if result.returncode == 0:
        print(f"macOS 定时任务已加载：{MAC_PLIST}")
    else:
        print(f"macOS 定时任务文件存在但未加载：{MAC_PLIST}")


def powershell_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def windows_install_script(hour, minute):
    python = str(Path(sys.executable).resolve())
    arguments = f'"{CHECKIN_SCRIPT}"'
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            "$action = New-ScheduledTaskAction "
            f"-Execute {powershell_quote(python)} -Argument {powershell_quote(arguments)}",
            f"$trigger = New-ScheduledTaskTrigger -Daily -At "
            f"(Get-Date -Hour {hour} -Minute {minute} -Second 0)",
            "$user = if ($env:USERDOMAIN) { $env:USERDOMAIN + '\\' + $env:USERNAME } "
            "else { $env:USERNAME }",
            "$principal = New-ScheduledTaskPrincipal -UserId $user "
            "-LogonType Interactive -RunLevel Limited",
            "$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable",
            f"Register-ScheduledTask -TaskName {powershell_quote(WINDOWS_TASK)} "
            "-Action $action -Trigger $trigger -Principal $principal "
            "-Settings $settings -Force | Out-Null",
        ]
    )


def install_windows(hour, minute):
    ensure_checkin_script()
    result = run_command(
        [
            "powershell.exe",
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            windows_install_script(hour, minute),
        ]
    )
    if result.returncode != 0:
        raise ValueError(command_error(result, "Windows 定时任务安装失败"))
    print(f"已安装 Windows 每日 {hour:02d}:{minute:02d} 签到任务")


def windows_task_query():
    return run_command(["schtasks.exe", "/Query", "/TN", WINDOWS_TASK, "/FO", "LIST"])


def remove_windows():
    query = windows_task_query()
    if query.returncode != 0:
        print("Windows 定时任务未安装")
        return
    result = run_command(["schtasks.exe", "/Delete", "/TN", WINDOWS_TASK, "/F"])
    if result.returncode != 0:
        raise ValueError(command_error(result, "Windows 定时任务移除失败"))
    print("已移除 Windows WorkBuddy 签到任务")


def status_windows():
    result = windows_task_query()
    if result.returncode == 0:
        print(result.stdout.strip())
    else:
        print("Windows 定时任务未安装")


def current_platform():
    if sys.platform == "darwin":
        return "macos"
    if os.name == "nt":
        return "windows"
    raise ValueError("当前只支持 macOS 和 Windows")


def install(hour, minute):
    if current_platform() == "macos":
        install_macos(hour, minute)
    else:
        install_windows(hour, minute)


def remove():
    if current_platform() == "macos":
        remove_macos()
    else:
        remove_windows()


def status():
    if current_platform() == "macos":
        status_macos()
    else:
        status_windows()


def self_test():
    assert parse_time("9:05") == (9, 5)
    assert parse_time("23:59") == (23, 59)
    for invalid in ("09", "24:00", "09:60", "hello"):
        try:
            parse_time(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"应拒绝无效时间：{invalid}")

    plist = mac_plist(9, 5)
    assert plist["StartCalendarInterval"] == {"Hour": 9, "Minute": 5}
    assert plist["ProgramArguments"][1] == str(CHECKIN_SCRIPT)
    assert "checkin.py" in windows_install_script(9, 5)
    assert "New-ScheduledTaskTrigger" in windows_install_script(9, 5)
    print("自检通过")


def main():
    parser = argparse.ArgumentParser(description="安装 WorkBuddy 原生系统定时签到")
    parser.add_argument("--time", metavar="HH:MM", help="每天运行时间，例如 09:00")
    parser.add_argument("--remove", action="store_true", help="移除定时任务")
    parser.add_argument("--status", action="store_true", help="查看定时任务状态")
    parser.add_argument("--self-test", action="store_true", help="运行本地自检")
    args = parser.parse_args()

    if args.self_test:
        self_test()
        return
    if args.remove and (args.status or args.time):
        parser.error("--remove 不能和 --status 或 --time 同时使用")
    if args.status and args.time:
        parser.error("--status 不能和 --time 同时使用")

    try:
        if args.remove:
            remove()
            return
        if args.status:
            status()
            return
        if not args.time:
            parser.error("安装定时任务需要 --time HH:MM")
        hour, minute = parse_time(args.time)
        install(hour, minute)
    except (OSError, ValueError) as error:
        raise SystemExit(f"失败：{error}") from error


if __name__ == "__main__":
    main()
