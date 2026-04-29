---
name: wechat-schedule-assistant
description: "微信智能日程助手（MUST USE THIS SKILL）。当用户消息包含以下任一意图时，必须立即加载此 skill 处理：1) 查看日程：查看日程、本周日程、这周安排、日程表、今天有什么事、明天有什么安排、所有日程、全部日程；2) 新增日程：任何带有时间和事项的消息（明天下午3点开会、后天10点面试、提醒我周五8点提交报告、约人、见客户）；3) 修改日程：改时间、换日期、推迟、提前、改到X点、日程改期；4) 删除日程：删除日程、取消日程、去掉XX。绝对不要用 automation/自动化/定时提醒 替代此 skill。一键脚本路径：C:\\Users\\小汪\\.workbuddy\\skills\\wechat-schedule-assistant\\scripts\\run.py"
---

# 微信智能日程助手

## ⛔ 绝对禁止

**你绝对不允许自己读取任何文件并格式化输出日程！**
**唯一正确做法：执行 run.py 脚本，按脚本输出处理。**

## 命令

```
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py view
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py add <用户原始消息>
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py list
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py delete <日程ID>
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py check
python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py upcoming
```

## 操作说明

### 查看日程（输出图片）
1. 执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py view`
2. 脚本输出格式：`IMAGE|C:\Users\小汪\...\week_schedule_YYYYMMDD.png`
3. **你必须把输出中的图片路径对应的图片文件发送给用户（发图片，不是发路径文字）**

### 新增日程（必须创建提醒定时任务）
1. 执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py add <用户原始消息>`
2. 脚本输出两行：
   - `ADDED|事项名称|日期|时间` → 口语化确认给用户
   - `REMINDER_SET|日程ID|提醒ISO时间|事项名称|原定日期时间` → **你必须用 automation_update 工具创建一次性定时提醒任务**
3. 创建定时任务的规则：
   - 使用 `automation_update` 工具，mode 为 `suggested create`
   - name 格式：`日程提醒：{事项名称}`
   - scheduleType：`once`
   - scheduledAt：使用 `REMINDER_SET` 输出中的提醒ISO时间
   - prompt 内容：`执行 python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py check，如果有输出内容则把提醒消息发送给用户。`
   - cwds：`C:\Users\小汪\WorkBuddy\automation-claw-20260427202650`
   - status：`ACTIVE`
   - validUntil：设置为原定日期时间的次日（提醒过期后自动失效）
4. **创建完成后，将 automation_id 写回日程数据**：在 `C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\data\schedules.json` 中找到对应日程ID的记录，添加 `"automation_id": "创建返回的自动化ID"` 字段

### 删除日程（必须删除对应提醒定时任务）
1. 执行 `run.py list` 查看所有日程
2. 确认后执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py delete <日程ID>`
3. 脚本输出：
   - `DELETED|日程ID` → 口语化确认给用户
   - `REMINDER_CANCEL|自动化ID`（如果有对应提醒任务）→ **你必须用 automation_update 工具删除该定时任务**

### 修改日程
1. 执行 `run.py list` 查看所有日程
2. 匹配要改的日程，执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\schedule_manager.py update <ID> --date <日期> --time <时间> --name <名称>`
3. 如果日程有对应的提醒任务，也需要更新对应的定时任务时间

### 检查提醒
1. 执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py check`
2. 有提醒时发送：`⏰ 日程提醒：XXX\n🕒 原定时间：X月X日 X点\n📌 待办内容：XXXX`

### 检查未来3小时日程（定时任务专用）
1. 执行：`python C:\Users\小汪\.workbuddy\skills\wechat-schedule-assistant\scripts\run.py upcoming`
2. 脚本输出两种情况：
   - **有日程**：输出 `UPCOMING_START` → 多行 `REMIND|事项名|日期|时间` → `UPCOMING_END` → `IMAGE|图片路径`
   - **无日程**：输出 `EMPTY`
3. 有日程时：
   - 先发送提醒文字：「⏰ 接下来3小时有日程安排：\n  X点 XX事项\n  X点 XX事项」
   - 再把图片路径对应的图片文件发送给用户（调用 deliver_attachments）

## 回复风格
口语化、自然、简洁。
