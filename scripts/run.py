#!/usr/bin/env python3
"""
微信日程助手 - 一键入口脚本
供 WorkBuddy ClawBot 自动化直接调用，无需 AI 自行解析数据。

用法：
  python run.py view          → 输出本周日程（已格式化的文字，直接发用户）
  python run.py add <消息>     → 从自然语言消息中解析并添加日程
  python run.py list           → 列出所有日程（文字版）
  python run.py delete <ID>    → 删除指定日程
  python run.py check          → 检查到期提醒
  python run.py upcoming       → 检查未来3小时内是否有日程（含图片）

注意：view 命令的输出是格式化好的文字，ClawBot 直接原样发给用户即可。
"""

import json
import sys
import os
import io
import re
from datetime import datetime, timedelta
from pathlib import Path

# 导入核心模块
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))
from schedule_manager import (
    add_schedule,
    delete_schedule,
    update_schedule,
    list_all_schedules,
    check_reminders,
    format_reminder_message,
    generate_week_image,
    REMINDER_ADVANCE_HOURS,
    TIME_SLOTS,
    WEEKDAY_NAMES,
    _load_schedules,
    _find_nearest_slot,
)

# ============================================================
# 自然语言解析（内置于 wrapper，AI 不需要自己解析）
# ============================================================

def _parse_natural_date(text: str) -> str:
    """从自然语言中解析日期，返回 YYYY-MM-DD"""
    today = datetime.now().date()

    # 绝对日期：X月X日
    m = re.search(r'(\d{1,2})月(\d{1,2})[日号]', text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        return f"2026-{month:02d}-{day:02d}"

    # YYYY-MM-DD
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"

    # 下周X
    m = re.search(r'下(周|星期)([一二三四五六七日天])', text)
    if m:
        weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "七": 6}
        w = weekday_map.get(m.group(2), 0)
        days_ahead = w - today.weekday() + 7
        target = today + timedelta(days=days_ahead)
        return target.strftime("%Y-%m-%d")

    # 本周X / 周X
    m = re.search(r'(?:本周|这周)?(周|星期)([一二三四五六七日天])', text)
    if m:
        weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "七": 6}
        w = weekday_map.get(m.group(2), 0)
        days_ahead = w - today.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        target = today + timedelta(days=days_ahead)
        return target.strftime("%Y-%m-%d")

    # 大后天
    if "大后天" in text:
        target = today + timedelta(days=3)
        return target.strftime("%Y-%m-%d")

    # 后天
    if "后天" in text:
        target = today + timedelta(days=2)
        return target.strftime("%Y-%m-%d")

    # 明天
    if "明天" in text or "明早" in text or "明晚" in text:
        target = today + timedelta(days=1)
        return target.strftime("%Y-%m-%d")

    # 今天
    if "今天" in text or "今晚" in text:
        return today.strftime("%Y-%m-%d")

    # 无日期，默认明天
    return (today + timedelta(days=1)).strftime("%Y-%m-%d")


def _parse_natural_time(text: str) -> str:
    """从自然语言中解析时间，返回 HH:MM"""
    # HH:MM 格式
    m = re.search(r'(\d{1,2}):(\d{2})', text)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"

    hour = None

    # 晚上
    m = re.search(r'晚上(\d{1,2})[点时:](\d{1,2})?', text)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        if h <= 6:
            h += 12  # 晚上7点 = 19:00
        return f"{h:02d}:{minute:02d}"

    # 下午
    m = re.search(r'下午(\d{1,2})[点时:](\d{1,2})?', text)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        if h <= 6:
            h += 12
        return f"{h:02d}:{minute:02d}"

    # 上午
    m = re.search(r'上午(\d{1,2})[点时:](\d{1,2})?', text)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        return f"{h:02d}:{minute:02d}"

    # 中午
    m = re.search(r'中午(\d{1,2})[点时:](\d{1,2})?', text)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        return f"{h:02d}:{minute:02d}"

    # 早上 / 早
    m = re.search(r'早上?(\d{1,2})[点时:](\d{1,2})?', text)
    if m:
        h = int(m.group(1))
        minute = int(m.group(2)) if m.group(2) else 0
        return f"{h:02d}:{minute:02d}"

    # 纯数字+点
    m = re.search(r'(\d{1,2})点', text)
    if m:
        h = int(m.group(1))
        # 优先下午
        if h <= 6:
            h += 12
        return f"{h:02d}:00"

    # 无时间，默认 09:00
    return "09:00"


def _extract_event_name(text: str) -> str:
    """从消息中提取事项名称"""
    # 去掉常见动词前缀
    cleaned = text
    for prefix in ["提醒我", "提醒", "约", "记得", "帮我", "安排", "定一个", "设置一个", "创建一个"]:
        cleaned = cleaned.replace(prefix, "")

    # 去掉时间相关词汇
    time_patterns = [
        r'(?:今天|明天|后天|大后天)',
        r'(?:本周|下周|这周)',
        r'(?:周|星期)[一二三四五六七日天]',
        r'\d{1,2}[月号]\d{1,2}[日号]',
        r'\d{4}[-/]\d{1,2}[-/]\d{1,2}',
        r'(?:上午|下午|晚上|中午|早上?|凌晨|清晨|傍晚|半夜)',
        r'\d{1,2}[:点时]\d{0,2}',
    ]
    for pattern in time_patterns:
        cleaned = re.sub(pattern, '', cleaned)

    cleaned = re.sub(r'\s+', ' ', cleaned).strip()
    # 去掉开头的标点
    cleaned = cleaned.lstrip('，。、：；！？,.;:!?')
    return cleaned if cleaned else "待办事项"


def _parse_view_week_date(text: str) -> str:
    """
    从自然语言中解析查看周日程的日期，返回 YYYY-MM-DD。
    支持：下周、下周一、X月X日、YYYY-MM-DD 等格式。
    如果只有"下周"没有具体星期，默认返回下周一。
    """
    today = datetime.now().date()

    # 下周X（具体星期几）
    m = re.search(r'下(周|星期)([一二三四五六七日天])', text)
    if m:
        weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "七": 6}
        w = weekday_map.get(m.group(2), 0)
        days_ahead = w - today.weekday() + 7
        target = today + timedelta(days=days_ahead)
        return target.strftime("%Y-%m-%d")

    # 纯"下周"（没有具体星期，默认下周一的日期）
    if "下周" in text and not any(w in text for w in ["周一", "周二", "周三", "周四", "周五", "周六", "周日", "星期"]):
        # 计算下周一的日期
        # 下周是指从今天起算的下一周（不包括本周剩余天数）
        weekday = today.weekday()
        if weekday == 0:  # 今天是周一，下周一是 today + 7 天
            next_monday = today + timedelta(days=7)
        else:  # 其他情况，下周一是 today + (7 - weekday) 天
            next_monday = today + timedelta(days=7 - weekday)
        return next_monday.strftime("%Y-%m-%d")

    # 本周X / 周X
    m = re.search(r'(?:本周|这周)?(周|星期)([一二三四五六七日天])', text)
    if m:
        weekday_map = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "七": 6}
        w = weekday_map.get(m.group(2), 0)
        days_ahead = w - today.weekday()
        if days_ahead <= 0:
            days_ahead += 7
        target = today + timedelta(days=days_ahead)
        return target.strftime("%Y-%m-%d")

    # X月X日（可能后面跟着"那周"、"这周"等）
    m = re.search(r'(\d{1,2})月(\d{1,2})[日号]', text)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        return f"2026-{month:02d}-{day:02d}"

    # YYYY-MM-DD
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', text)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"

    # 无有效日期，默认今天所在周
    return today.strftime("%Y-%m-%d")


def parse_and_add(text: str) -> dict:
    """从自然语言消息解析日程并添加，返回结果字典"""
    date = _parse_natural_date(text)
    time = _parse_natural_time(text)
    name = _extract_event_name(text)

    result = add_schedule(name, date, time)
    return {
        "action": "add",
        "id": result["id"],
        "event_name": result["event_name"],
        "date": result["date"],
        "time": result["time"],
        "remind_time": result["remind_time"],
    }


# ============================================================
# 微信友好的日程格式化输出（逐条列表，不依赖等宽字体）
# ============================================================

def generate_week_text() -> str:
    """
    生成本周日程的逐条列表格式，适合微信消息直接发送。
    不使用表格对齐，避免非等宽字体排版混乱。
    """
    schedules = _load_schedules()
    today = datetime.now().date()

    weekday = today.weekday()
    monday = today - timedelta(days=weekday)
    sunday = monday + timedelta(days=6)

    # 筛选本周日程
    week_schedules = []
    for s in schedules:
        s_date = datetime.strptime(s["date"], "%Y-%m-%d").date()
        if monday <= s_date <= sunday:
            week_schedules.append(s)

    # 日期范围
    date_range = f"{monday.month}月{monday.day}日（周一）— {sunday.month}月{sunday.day}日（周日）"
    lines = [f"📅 本周日程 {date_range}"]

    if not week_schedules:
        lines.append("")
        lines.append("本周暂无日程安排")
        return "\n".join(lines)

    # 按日期分组输出
    lines.append("")
    for day_offset in range(7):
        day_date = monday + timedelta(days=day_offset)
        date_str = day_date.strftime("%Y-%m-%d")
        day_name = WEEKDAY_NAMES[day_offset]
        is_today = (day_date == today)

        # 找出这一天的事项
        day_events = []
        for s in week_schedules:
            if s["date"] == date_str:
                h, m = s["time"].split(":")
                display_time = f"{int(h)}:{m}"
                day_events.append((s["time"], display_time, s["event_name"]))
        day_events.sort(key=lambda x: x[0])  # 按原始时间排序

        if not day_events:
            continue

        # 日期标题，今天加标记
        today_mark = " 👈今天" if is_today else ""
        lines.append(f"—— {day_name}({day_date.day}){today_mark} ——")
        for _, display_time, name in day_events:
            lines.append(f"  ⏰ {display_time}  {name}")
        lines.append("")

    return "\n".join(lines)


# ============================================================
# CLI 入口
# ============================================================

def main():
    if len(sys.argv) < 2:
        print("用法: run.py <view|view-week|add|list|delete|check|upcoming> [参数]")
        print("  view           → 输出本周日程图片")
        print("  view-week <日期> → 输出指定日期所在周的日程图片")
        print("  add <消息>     → 从自然语言添加日程")
        print("  list           → 列出所有日程")
        print("  delete <ID>    → 删除日程")
        print("  check          → 检查到期提醒")
        print("  upcoming       → 检查未来3小时内的日程（含图片）")
        sys.exit(1)

    cmd = sys.argv[1].lower()

    if cmd == "view":
        # 生成图片并输出路径
        image_path = generate_week_image()
        print(f"IMAGE|{image_path}")

    elif cmd == "view-week":
        # 生成指定日期所在周的日程图片
        # 支持两种输入方式：
        # 1. YYYY-MM-DD 格式：python run.py view-week 2026-05-15
        # 2. 自然语言：python run.py view-week 下周 / 下周一 / 5月15日那周
        if len(sys.argv) < 3:
            print("ERROR|请提供日期，例如：python run.py view-week 2026-05-15 或 python run.py view-week 下周")
            sys.exit(1)
        
        raw_input = sys.argv[2]
        
        # 先尝试 YYYY-MM-DD 格式
        try:
            datetime.strptime(raw_input, "%Y-%m-%d")
            target_date = raw_input
        except ValueError:
            # 不是标准格式，尝试自然语言解析
            target_date = _parse_view_week_date(raw_input)
        
        image_path = generate_week_image(target_date=target_date)
        print(f"IMAGE|{image_path}")

    elif cmd == "add":
        if len(sys.argv) < 3:
            print("ERROR|请提供日程描述，例如：python run.py add 明天下午3点开会")
            sys.exit(1)
        message = " ".join(sys.argv[2:])
        result = parse_and_add(message)
        # 输出结构化结果，AI 可以直接格式化回复
        date_obj = datetime.strptime(result["date"], "%Y-%m-%d")
        h, m = result["time"].split(":")
        display_time = f"{int(h)}:{m}"
        display_date = f"{date_obj.month}月{date_obj.day}日"
        print(f"ADDED|{result['event_name']}|{display_date}|{display_time}")
        # 提醒任务标记：AI 收到此标记后必须创建一次性定时任务
        # 格式：REMINDER_SET|日程ID|提醒ISO时间|事项名称|原定日期时间
        schedule_id = result["id"]
        remind_time = result["remind_time"]  # YYYY-MM-DD HH:MM
        original_time = f"{result['date']} {result['time']}"
        print(f"REMINDER_SET|{schedule_id}|{remind_time}|{result['event_name']}|{original_time}")
        # 操作完成后默认展示当前周日程图片
        image_path = generate_week_image()
        print(f"IMAGE|{image_path}")

    elif cmd == "list":
        schedules = list_all_schedules()
        if not schedules:
            print("EMPTY|当前没有任何日程")
        else:
            print(f"TOTAL|{len(schedules)}")
            for s in schedules:
                status = "R" if s.get("reminded") else "P"
                print(f"I|{s['id']}|{s['date']}|{s['time']}|{s['event_name']}|{status}")

    elif cmd == "delete":
        if len(sys.argv) < 3:
            print("ERROR|请提供日程ID")
            sys.exit(1)
        sid = sys.argv[2]
        # 先查出日程信息（特别是关联的自动化 ID）
        schedules = _load_schedules()
        target = None
        for s in schedules:
            if s["id"] == sid:
                target = s
                break
        if delete_schedule(sid):
            print(f"DELETED|{sid}")
            # 如果该日程有关联的自动化，通知 AI 删除
            if target and target.get("automation_id"):
                print(f"REMINDER_CANCEL|{target['automation_id']}")
            # 操作完成后默认展示当前周日程图片
            image_path = generate_week_image()
            print(f"IMAGE|{image_path}")

    elif cmd == "check":
        reminders = check_reminders()
        if not reminders:
            print("EMPTY")
        else:
            for r in reminders:
                date_obj = datetime.strptime(r["date"], "%Y-%m-%d")
                h, m = r["time"].split(":")
                display_time = f"{int(h)}:{m}"
                display_date = f"{date_obj.month}月{date_obj.day}日"
                print(f"REMIND|{r['event_name']}|{display_date}|{display_time}")

    elif cmd == "upcoming":
        # 检查从当前时间起未来3小时内是否有日程安排
        # 如果有，输出日程详情并生成图片；如果没有，输出 EMPTY
        now = datetime.now()
        window_end = now + timedelta(hours=3)
        schedules = _load_schedules()
        found = []
        for s in schedules:
            event_dt = datetime.strptime(f"{s['date']} {s['time']}", "%Y-%m-%d %H:%M")
            if now <= event_dt <= window_end:
                found.append(s)
        if not found:
            print("EMPTY")
        else:
            # 输出即将到来的日程详情
            print("UPCOMING_START")
            for s in found:
                date_obj = datetime.strptime(s["date"], "%Y-%m-%d")
                h, m = s["time"].split(":")
                display_time = f"{int(h)}:{m}"
                display_date = f"{date_obj.month}月{date_obj.day}日"
                print(f"REMIND|{s['event_name']}|{display_date}|{display_time}")
            print("UPCOMING_END")
            # 生成本周日程图片
            image_path = generate_week_image()
            print(f"IMAGE|{image_path}")

    else:
        print(f"ERROR|未知命令: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
