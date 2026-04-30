#!/usr/bin/env python3
"""
微信日程助手 - 日程管理核心脚本
功能：CRUD 日程存储 / 周视图表格生成 / 到期提醒检查
数据存储：JSON 文件（每条日程一个对象）
"""

import json
import sys
import os
import io
import math
from datetime import datetime, timedelta
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# 修复 Windows 控制台 UTF-8 输出
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

# ============================================================
# 配置
# ============================================================

DEFAULT_DATA_DIR = Path.home() / ".workbuddy" / "skills" / "wechat-schedule-assistant" / "data"
DEFAULT_DATA_FILE = DEFAULT_DATA_DIR / "schedules.json"
REMINDER_ADVANCE_HOURS = 3  # 默认提前提醒小时数
TIME_SLOTS = ["06:00", "08:00", "10:00", "12:00", "14:00", "16:00", "18:00", "20:00", "22:00"]
WEEKDAY_NAMES = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


def _load_schedules(data_file: str = None) -> list:
    """加载所有日程，返回列表"""
    fp = Path(data_file) if data_file else DEFAULT_DATA_FILE
    if not fp.exists():
        return []
    with open(fp, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def _save_schedules(schedules: list, data_file: str = None):
    """保存所有日程"""
    fp = Path(data_file) if data_file else DEFAULT_DATA_FILE
    fp.parent.mkdir(parents=True, exist_ok=True)
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(schedules, f, ensure_ascii=False, indent=2)


def _find_nearest_slot(target_time: str) -> str:
    """
    将任意时间映射到最近的预设时间槽（每 2 小时一个）。
    例如 07:30 → 08:00，13:20 → 14:00，21:30 → 22:00
    """
    target_minutes = _time_to_minutes(target_time)
    slot_minutes = [_time_to_minutes(s) for s in TIME_SLOTS]
    
    best = TIME_SLOTS[0]
    best_diff = abs(target_minutes - slot_minutes[0])
    
    for i, sm in enumerate(slot_minutes):
        diff = abs(target_minutes - sm)
        if diff < best_diff:
            best_diff = diff
            best = TIME_SLOTS[i]
    
    return best


def _time_to_minutes(t: str) -> int:
    """将 HH:MM 转为分钟数"""
    parts = t.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def add_schedule(event_name: str, event_date: str, event_time: str,
                 remind_hours: int = REMINDER_ADVANCE_HOURS,
                 data_file: str = None) -> dict:
    """
    添加一条日程
    
    参数:
        event_name: 事项名称
        event_date: 日期，格式 YYYY-MM-DD
        event_time: 时间，格式 HH:MM（24小时制）
        remind_hours: 提前提醒小时数，默认3
        data_file: 数据文件路径（可选）
    
    返回: 新增的日程对象
    """
    schedules = _load_schedules(data_file)
    
    # 计算提醒时间
    event_dt = datetime.strptime(f"{event_date} {event_time}", "%Y-%m-%d %H:%M")
    remind_dt = event_dt - timedelta(hours=remind_hours)
    
    schedule = {
        "id": f"{int(datetime.now().timestamp() * 1000)}",
        "event_name": event_name,
        "date": event_date,
        "time": event_time,
        "remind_time": remind_dt.strftime("%Y-%m-%d %H:%M"),
        "reminded": False,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    
    schedules.append(schedule)
    _save_schedules(schedules, data_file)
    
    return schedule


def delete_schedule(schedule_id: str, data_file: str = None) -> bool:
    """
    删除指定日程
    
    参数:
        schedule_id: 日程ID
        data_file: 数据文件路径（可选）
    
    返回: 是否删除成功
    """
    schedules = _load_schedules(data_file)
    original_len = len(schedules)
    schedules = [s for s in schedules if s.get("id") != schedule_id]
    
    if len(schedules) < original_len:
        _save_schedules(schedules, data_file)
        return True
    return False


def update_schedule(schedule_id: str, event_date: str = None, event_time: str = None,
                    event_name: str = None, remind_hours: int = None,
                    data_file: str = None) -> dict:
    """
    修改指定日程

    参数:
        schedule_id: 日程ID
        event_date: 新日期，格式 YYYY-MM-DD（可选）
        event_time: 新时间，格式 HH:MM（可选）
        event_name: 新事项名称（可选）
        remind_hours: 新提前提醒小时数（可选）

    返回: 更新后的日程对象，如果未找到则返回 None
    """
    schedules = _load_schedules(data_file)

    for s in schedules:
        if s.get("id") == schedule_id:
            if event_date:
                s["date"] = event_date
            if event_time:
                s["time"] = event_time
            if event_name:
                s["event_name"] = event_name
            # 重新计算提醒时间
            rh = remind_hours if remind_hours else REMINDER_ADVANCE_HOURS
            event_dt = datetime.strptime(f"{s['date']} {s['time']}", "%Y-%m-%d %H:%M")
            remind_dt = event_dt - timedelta(hours=rh)
            s["remind_time"] = remind_dt.strftime("%Y-%m-%d %H:%M")
            s["reminded"] = False  # 修改后重置提醒状态

            _save_schedules(schedules, data_file)
            return s

    return None


def check_reminders(data_file: str = None) -> list:
    """
    检查是否有需要提醒的日程（当前时间 >= 提醒时间 且 尚未提醒）
    
    返回: 需要提醒的日程列表
    """
    schedules = _load_schedules(data_file)
    now = datetime.now()
    reminders = []
    
    for s in schedules:
        if s.get("reminded", False):
            continue
        remind_dt = datetime.strptime(s["remind_time"], "%Y-%m-%d %H:%M")
        if now >= remind_dt:
            reminders.append(s)
            s["reminded"] = True
    
    if reminders:
        _save_schedules(schedules, data_file)
    
    return reminders


def format_reminder_message(schedule: dict) -> str:
    """生成提醒消息文本"""
    date_obj = datetime.strptime(schedule["date"], "%Y-%m-%d")
    time_str = schedule["time"]
    # 去掉时间中的前导零，如 09:00 → 9:00
    hour, minute = time_str.split(":")
    display_time = f"{int(hour)}:{minute}"
    display_date = f"{date_obj.month}月{date_obj.day}日"
    
    return (
        f"⏰ 日程提醒：{schedule['event_name']}\n"
        f"🕒 原定时间：{display_date} {display_time}\n"
        f"📌 待办内容：{schedule['event_name']}"
    )


def generate_week_table(data_file: str = None) -> str:
    """
    生成本周日程表格（Markdown 格式）
    
    表头: 周一 | 周二 | ... | 周日
    行: 09:00 / 12:00 / 15:00 / 18:00 / 20:00
    单元格: 对应时间的事项或「无」
    
    返回: Markdown 表格字符串
    """
    schedules = _load_schedules(data_file)
    today = datetime.now().date()
    
    # 计算本周一到周日
    weekday = today.weekday()  # 0=Monday
    monday = today - timedelta(days=weekday)
    sunday = monday + timedelta(days=6)
    
    # 筛选本周日程
    week_schedules = []
    for s in schedules:
        s_date = datetime.strptime(s["date"], "%Y-%m-%d").date()
        if monday <= s_date <= sunday:
            week_schedules.append(s)
    
    # 构建表格
    header = "| 时间 | " + " | ".join(WEEKDAY_NAMES) + " |"
    separator = "|------|" + "|".join(["------" for _ in WEEKDAY_NAMES]) + "|"
    
    rows = []
    for slot in TIME_SLOTS:
        cells = []
        for day_offset in range(7):
            day_date = monday + timedelta(days=day_offset)
            date_str = day_date.strftime("%Y-%m-%d")
            
            # 查找该日期+时间槽的日程
            matched = []
            for s in week_schedules:
                if s["date"] == date_str:
                    # 将日程时间映射到最近的时间槽
                    nearest = _find_nearest_slot(s["time"])
                    if nearest == slot:
                        matched.append(s["event_name"])
            
            cells.append("、".join(matched) if matched else "无")
        
        row = f"| {slot} | " + " | ".join(cells) + " |"
        rows.append(row)
    
    # 添加周日期范围信息
    date_range = f"📅 {monday.month}月{monday.day}日（周一）— {sunday.month}月{sunday.day}日（周日）"
    
    table = "\n".join([date_range, "", header, separator] + rows)
    return table


def _find_cjk_font(size: int = 28) -> ImageFont.FreeTypeFont:
    """
    查找系统中可用的中文字体，返回 Pillow FreeTypeFont 对象。
    优先使用微软雅黑，fallback 到其他常见中文字体。
    """
    font_candidates = [
        # Windows
        "C:/Windows/Fonts/msyh.ttc",       # 微软雅黑
        "C:/Windows/Fonts/msyhbd.ttc",      # 微软雅黑 Bold
        "C:/Windows/Fonts/simhei.ttf",      # 黑体
        "C:/Windows/Fonts/simsun.ttc",      # 宋体
        # macOS
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Light.ttc",
        # Linux
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    ]
    for font_path in font_candidates:
        if os.path.exists(font_path):
            try:
                return ImageFont.truetype(font_path, size)
            except Exception:
                continue
    # 最终 fallback 到默认字体
    return ImageFont.load_default()


def _draw_rounded_rect(draw: ImageDraw.Draw, bbox, radius: int, fill=None, outline=None, width: int = 1):
    """绘制圆角矩形"""
    x1, y1, x2, y2 = bbox
    if fill:
        draw.rectangle([x1 + radius, y1, x2 - radius, y2], fill=fill)
        draw.rectangle([x1, y1 + radius, x2, y2 - radius], fill=fill)
        draw.pieslice([x1, y1, x1 + 2 * radius, y1 + 2 * radius], 180, 270, fill=fill)
        draw.pieslice([x2 - 2 * radius, y1, x2, y1 + 2 * radius], 270, 360, fill=fill)
        draw.pieslice([x1, y2 - 2 * radius, x1 + 2 * radius, y2], 90, 180, fill=fill)
        draw.pieslice([x2 - 2 * radius, y2 - 2 * radius, x2, y2], 0, 90, fill=fill)
    if outline:
        draw.arc([x1, y1, x1 + 2 * radius, y1 + 2 * radius], 180, 270, fill=outline, width=width)
        draw.arc([x2 - 2 * radius, y1, x2, y1 + 2 * radius], 270, 360, fill=outline, width=width)
        draw.arc([x1, y2 - 2 * radius, x1 + 2 * radius, y2], 90, 180, fill=outline, width=width)
        draw.arc([x2 - 2 * radius, y2 - 2 * radius, x2, y2], 0, 90, fill=outline, width=width)
        draw.line([x1 + radius, y1, x2 - radius, y1], fill=outline, width=width)
        draw.line([x1 + radius, y2, x2 - radius, y2], fill=outline, width=width)
        draw.line([x1, y1 + radius, x1, y2 - radius], fill=outline, width=width)
        draw.line([x2, y1 + radius, x2, y2 - radius], fill=outline, width=width)


def generate_week_image(data_file: str = None, output_dir: str = None, target_date: str = None) -> str:
    """
    生成指定日期所在周的日程表格图片。
    布局：表头 周一~周日（含日期），第一列 时间，有日程显示内容，空白格留空。
    今天列高亮（如果目标日期在当周）。行高自适应。

    参数:
        data_file: 数据文件路径（可选）
        output_dir: 输出目录（可选）
        target_date: 目标日期，格式 YYYY-MM-DD（可选，默认本周）

    返回: 生成的图片文件绝对路径
    """
    schedules = _load_schedules(data_file)
    
    if target_date:
        target = datetime.strptime(target_date, "%Y-%m-%d").date()
    else:
        target = datetime.now().date()

    # 计算目标日期所在周周一到周日
    weekday = target.weekday()
    monday = target - timedelta(days=weekday)
    sunday = monday + timedelta(days=6)

    # 筛选本周日程
    week_schedules = []
    for s in schedules:
        s_date = datetime.strptime(s["date"], "%Y-%m-%d").date()
        if monday <= s_date <= sunday:
            week_schedules.append(s)

    # ========== 字体 ==========
    font_title = _find_cjk_font(28)
    font_header = _find_cjk_font(20)
    font_header_sub = _find_cjk_font(14)
    font_time = _find_cjk_font(20)
    font_cell = _find_cjk_font(18)

    # ========== 颜色 ==========
    BG_COLOR = (250, 251, 253)
    TITLE_COLOR = (30, 41, 59)

    HEADER_BG = (79, 70, 229)           # 靛蓝紫 表头
    HEADER_TEXT = (255, 255, 255)
    HEADER_SUB_TEXT = (210, 208, 255)   # 表头副行（日期数字）
    WEEKEND_BG = (109, 40, 217)         # 周末表头稍深

    TIME_COL_BG = (241, 243, 248)       # 时间列背景
    TIME_COLOR = (79, 70, 229)

    GRID_LINE = (218, 222, 232)         # 网格线
    CELL_BG = (255, 255, 255)
    TODAY_CELL_BG = (237, 233, 254)     # 今天淡紫背景
    EVENT_TEXT = (30, 41, 59)
    TODAY_TAG_BG = (79, 70, 229)        # "今天"标签
    TODAY_TAG_TEXT = (255, 255, 255)

    # ========== 布局参数 ==========
    CELL_W = 124                         # 每列宽度
    TIME_COL_W = 80                      # 时间列宽度
    HEADER_H = 50                        # 表头高度（双行：周几 + 日期）
    TITLE_AREA_H = 58                    # 标题区域
    MIN_ROW_H = 44                       # 最小行高（空行）
    EVENT_LINE_H = 22                    # 每条事项行高
    CELL_PAD_Y = 6                       # 单元格上下内边距
    PADDING_X = 16                       # 左右外边距
    PADDING_TOP = 12                     # 顶部外边距
    PADDING_BOT = 12                     # 底部外边距

    TABLE_W = TIME_COL_W + CELL_W * 7

    # ========== 预计算每行高度（考虑文字自动换行） ==========
    max_text_w_per_cell = CELL_W - 16  # 单元格可用文字宽度（左右各 8px）
    row_heights = []
    for slot in TIME_SLOTS:
        max_lines = 0
        for day_offset in range(7):
            day_date = monday + timedelta(days=day_offset)
            date_str = day_date.strftime("%Y-%m-%d")
            total_lines = 0
            for s in week_schedules:
                if s["date"] == date_str:
                    nearest = _find_nearest_slot(s["time"])
                    if nearest == slot:
                        # 计算该事项需要多少行（自动换行）
                        evt = s["event_name"]
                        lines_needed = 1
                        line = ""
                        for ch in evt:
                            test = line + ch
                            # 用 font_cell 预估宽度
                            tb = font_cell.getbbox(test)
                            if tb[2] - tb[0] > max_text_w_per_cell and line:
                                lines_needed += 1
                                line = ch
                            else:
                                line = test
                        total_lines += lines_needed
            max_lines = max(max_lines, total_lines)
        # 有事项的行高 = 内边距 + 总行数 × 行高；空行取最小行高
        if max_lines > 0:
            row_h = CELL_PAD_Y * 2 + max_lines * EVENT_LINE_H
        else:
            row_h = MIN_ROW_H
        row_heights.append(row_h)

    CANVAS_W = TABLE_W + PADDING_X * 2
    CANVAS_H = PADDING_TOP + TITLE_AREA_H + HEADER_H + sum(row_heights) + PADDING_BOT

    # ========== 创建画布 ==========
    img = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_COLOR)
    draw = ImageDraw.Draw(img)

    x0 = PADDING_X
    y = PADDING_TOP

    # ========== 标题 ==========
    date_range_str = f"{monday.month}月{monday.day}日 — {sunday.month}月{sunday.day}日"
    draw.text((x0, y + 12), "本周日程", fill=TITLE_COLOR, font=font_title)
    bbox_dr = draw.textbbox((0, 0), date_range_str, font=font_header_sub)
    dr_w = bbox_dr[2] - bbox_dr[0]
    draw.text((x0 + TABLE_W - dr_w, y + 20), date_range_str, fill=(120, 126, 145), font=font_header_sub)
    y += TITLE_AREA_H

    # ========== 表头：时间列表头 + 周一~周日 ==========
    # 时间列表头
    draw.rectangle([x0, y, x0 + TIME_COL_W, y + HEADER_H], fill=TIME_COL_BG)
    bbox_t = draw.textbbox((0, 0), "时间", font=font_header)
    tw = bbox_t[2] - bbox_t[0]
    draw.text((x0 + (TIME_COL_W - tw) // 2, y + 14), "时间", fill=TIME_COLOR, font=font_header)

    # 每天列表头
    for i in range(7):
        cx = x0 + TIME_COL_W + i * CELL_W
        is_weekend = i >= 5
        is_today_col = (monday + timedelta(days=i) == target)
        bg = WEEKEND_BG if is_weekend else HEADER_BG
        draw.rectangle([cx, y, cx + CELL_W, y + HEADER_H], fill=bg)

        # 第一行：周几
        name = WEEKDAY_NAMES[i]
        bbox_n = draw.textbbox((0, 0), name, font=font_header)
        nw = bbox_n[2] - bbox_n[0]
        draw.text((cx + (CELL_W - nw) // 2, y + 4), name, fill=HEADER_TEXT, font=font_header)

        # 第二行：日期数字
        day_date = monday + timedelta(days=i)
        date_label = f"{day_date.day}日"
        bbox_d = draw.textbbox((0, 0), date_label, font=font_header_sub)
        dw = bbox_d[2] - bbox_d[0]
        draw.text((cx + (CELL_W - dw) // 2, y + 30), date_label, fill=HEADER_SUB_TEXT, font=font_header_sub)

    # 表头底边线
    y += HEADER_H
    draw.line([x0, y, x0 + TABLE_W, y], fill=GRID_LINE, width=1)

    # ========== 数据行 ==========
    for row_idx, slot in enumerate(TIME_SLOTS):
        row_h = row_heights[row_idx]

        # 时间列
        draw.rectangle([x0, y, x0 + TIME_COL_W, y + row_h], fill=TIME_COL_BG)
        bbox_s = draw.textbbox((0, 0), slot, font=font_time)
        sw = bbox_s[2] - bbox_s[0]
        sh = bbox_s[3] - bbox_s[1]
        draw.text((x0 + (TIME_COL_W - sw) // 2, y + (row_h - sh) // 2), slot, fill=TIME_COLOR, font=font_time)

        # 每天的单元格
        for day_offset in range(7):
            cx = x0 + TIME_COL_W + day_offset * CELL_W
            day_date = monday + timedelta(days=day_offset)
            date_str = day_date.strftime("%Y-%m-%d")
            is_today = (day_date == target)

            # 单元格背景
            cell_bg = TODAY_CELL_BG if is_today else CELL_BG
            draw.rectangle([cx, y, cx + CELL_W, y + row_h], fill=cell_bg)

            # 查找该格事项
            matched = []
            for s in week_schedules:
                if s["date"] == date_str:
                    nearest = _find_nearest_slot(s["time"])
                    if nearest == slot:
                        matched.append(s["event_name"])

            # 绘制事项（自动换行，不截断）
            if matched:
                ey = y + CELL_PAD_Y
                max_text_w = CELL_W - 16  # 左右各 8px 内边距
                for evt in matched:
                    # 逐字符换行：计算每行能放多少个字符
                    lines = []
                    line = ""
                    for ch in evt:
                        test = line + ch
                        tb = draw.textbbox((0, 0), test, font=font_cell)
                        if tb[2] - tb[0] > max_text_w and line:
                            lines.append(line)
                            line = ch
                        else:
                            line = test
                    if line:
                        lines.append(line)
                    # 如果事项多行，需要更新行高（此处不影响已有 row_heights，保持最小行高）
                    for line_text in lines:
                        draw.text((cx + 8, ey), line_text, fill=EVENT_TEXT, font=font_cell)
                        ey += EVENT_LINE_H
            # 没有事项 → 空白格，不画任何文字

            # 右边和底边网格线
            draw.line([cx + CELL_W, y, cx + CELL_W, y + row_h], fill=GRID_LINE, width=1)

        # 底边线
        draw.line([x0, y + row_h, x0 + TABLE_W, y + row_h], fill=GRID_LINE, width=1)

        y += row_h

    # 目标日期所在列的左侧高亮条（如果目标日期在当周范围内）
    target_offset = target.weekday()
    today_cx = x0 + TIME_COL_W + target_offset * CELL_W
    today_top = PADDING_TOP + TITLE_AREA_H
    draw.rectangle([today_cx, today_top, today_cx + 3, today_top + HEADER_H + sum(row_heights)],
                   fill=HEADER_BG)

    # ========== 保存图片 ==========
    if output_dir is None:
        output_dir = Path.home() / ".workbuddy" / "skills" / "wechat-schedule-assistant" / "data"
    else:
        output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = f"week_schedule_{target.strftime('%Y%m%d')}.png"
    filepath = output_dir / filename
    img.save(str(filepath), "PNG")

    return str(filepath)


def list_all_schedules(data_file: str = None) -> list:
    """列出所有日程（按日期时间排序）"""
    schedules = _load_schedules(data_file)
    schedules.sort(key=lambda s: f"{s['date']} {s['time']}")
    return schedules


def mark_reminded(schedule_id: str, data_file: str = None):
    """将指定日程标记为已提醒"""
    schedules = _load_schedules(data_file)
    for s in schedules:
        if s.get("id") == schedule_id:
            s["reminded"] = True
            break
    _save_schedules(schedules, data_file)


# ============================================================
# CLI 入口（供脚本直接调用测试）
# ============================================================

def main():
    """命令行入口，支持以下命令：
    - add <事项> <日期> <时间> [提前小时数]
    - update <日程ID> [--date YYYY-MM-DD] [--time HH:MM] [--name 事项名称]
    - delete <日程ID>
    - list
    - week
    - week-image
    - check
    """
    if len(sys.argv) < 2:
        print("用法: schedule_manager.py <add|update|delete|list|week|week-image|check> [参数...]")
        sys.exit(1)
    
    cmd = sys.argv[1]
    
    if cmd == "add":
        if len(sys.argv) < 5:
            print("用法: schedule_manager.py add <事项> <YYYY-MM-DD> <HH:MM> [提前提醒小时数]")
            sys.exit(1)
        event_name = sys.argv[2]
        event_date = sys.argv[3]
        event_time = sys.argv[4]
        remind_hours = int(sys.argv[5]) if len(sys.argv) > 5 else REMINDER_ADVANCE_HOURS
        
        result = add_schedule(event_name, event_date, event_time, remind_hours)
        print(f"OK|{result['id']}|{result['event_name']}|{result['date']}|{result['time']}|{result['remind_time']}")
    
    elif cmd == "update":
        if len(sys.argv) < 3:
            print("用法: schedule_manager.py update <日程ID> [--date YYYY-MM-DD] [--time HH:MM] [--name 事项名称]")
            sys.exit(1)
        sid = sys.argv[2]
        new_date = None
        new_time = None
        new_name = None
        i = 3
        while i < len(sys.argv):
            if sys.argv[i] == "--date" and i + 1 < len(sys.argv):
                new_date = sys.argv[i + 1]
                i += 2
            elif sys.argv[i] == "--time" and i + 1 < len(sys.argv):
                new_time = sys.argv[i + 1]
                i += 2
            elif sys.argv[i] == "--name" and i + 1 < len(sys.argv):
                new_name = sys.argv[i + 1]
                i += 2
            else:
                i += 1
        result = update_schedule(sid, event_date=new_date, event_time=new_time, event_name=new_name)
        if result:
            print(f"OK|{result['id']}|{result['event_name']}|{result['date']}|{result['time']}|{result['remind_time']}")
            # 操作完成后默认展示当前周日程图片
            image_path = generate_week_image()
            print(f"IMAGE|{image_path}")
        else:
            print(f"FAIL|未找到日程 {sid}")
    
    elif cmd == "delete":
        if len(sys.argv) < 3:
            print("用法: schedule_manager.py delete <日程ID>")
            sys.exit(1)
        sid = sys.argv[2]
        if delete_schedule(sid):
            print(f"OK|已删除日程 {sid}")
        else:
            print(f"FAIL|未找到日程 {sid}")
    
    elif cmd == "list":
        schedules = list_all_schedules()
        if not schedules:
            print("EMPTY|当前没有任何日程")
        else:
            print(f"TOTAL|{len(schedules)}")
            for s in schedules:
                status = "reminded" if s.get("reminded") else "pending"
                print(f"ITEM|{s['id']}|{s['date']}|{s['time']}|{s['event_name']}|{s['remind_time']}|{status}")
    
    elif cmd == "week":
        print(generate_week_table())

    elif cmd == "week-image":
        output = generate_week_image()
        print(output)
    
    elif cmd == "check":
        reminders = check_reminders()
        if not reminders:
            print("EMPTY|当前无需提醒")
        else:
            for r in reminders:
                print(f"REMIND|{r['id']}|{r['event_name']}|{r['date']}|{r['time']}")
    
    else:
        print(f"FAIL|未知命令: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
