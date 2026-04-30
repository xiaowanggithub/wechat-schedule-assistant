---
name: wechat-schedule-assistant
description: "微信智能日程助手（MUST USE THIS SKILL）。当用户消息包含以下任一意图时，必须立即加载此 skill 处理：1) 查看日程：查看日程、本周日程、这周安排、日程表、今天有什么事、明天有什么安排、所有日程、全部日程、指定日期的周日程（如「查看5月15日那周」「下周日程」）；2) 新增日程：任何带有时间和事项的消息（明天下午3点开会、后天10点面试、提醒我周五8点提交报告、约人、见客户）；3) 修改日程：改时间、换日期、推迟、提前、改到X点、日程改期；4) 删除日程：删除日程、取消日程、去掉XX。绝对不要用 automation/自动化/定时提醒 替代此 skill。一键脚本路径：C:\\Users\\小汪\\.workbuddy\\skills\\wechat-schedule-assistant\\scripts\\run.py"
---

# 微信智能日程助手

## ⛔ 绝对禁止

- **禁止自己读取任何文件并格式化输出日程**，唯一正确做法是执行 run.py 脚本
- **禁止为每个日程创建单独的一次性自动化任务**
- **禁止删除「微信日程助手（邮件推送版）」自动化任务**
- **禁止在 prompt 中硬编码用户路径、邮箱、密码**，必须从 config.json 动态读取

## ⚠️ 第一优先级：新增日程前必须检查自动化任务

**当用户要新增日程时，你必须按顺序执行以下所有步骤，不可跳过任何一步：**

### 步骤1：检查「微信日程助手（邮件推送版）」自动化任务是否存在

在 bash 中执行（将 `USER_HOME` 替换为实际用户主目录，Windows 下为 `C:/Users/用户名`）：

```bash
PYTHONIOENCODING=utf-8 python -c "import sqlite3;conn=sqlite3.connect('USER_HOME/.workbuddy/workbuddy.db');cur=conn.cursor();cur.execute(\"SELECT id FROM automations WHERE name='微信日程助手（邮件推送版）'\");row=cur.fetchone();print(row[0] if row else 'NOT_FOUND');conn.close()"
```

- **如果输出一个 ID** → 跳到步骤3（添加日程）
- **如果输出 NOT_FOUND** → 继续执行步骤2（创建自动化任务）

### 步骤2：创建「微信日程助手（邮件推送版）」自动化任务

**2a. 检查 config.json**

读取 `~/.workbuddy/skills/wechat-schedule-assistant/data/config.json`，需要包含：
- `user_email`：接收提醒的邮箱
- `qq_email_account`：QQ邮箱账号
- `qq_email_auth_code`：QQ邮箱授权码

如果缺少任何字段，用 AskUserQuestion 工具询问用户，收到回复后更新 config.json。

**2b. 读取 config.json 中的值**

从 config.json 读取三个值：
- `user_email`
- `qq_email_account`
- `qq_email_auth_code`

**2c. 用 automation_update 创建自动化任务**

mode=`suggested create`，参数：
- name：`微信日程助手（邮件推送版）`
- scheduleType：`recurring`
- rrule：`FREQ=HOURLY;INTERVAL=3`
- cwds：当前工作区路径
- status：`ACTIVE`
- prompt：将下方模板中的三个占位符替换为 config.json 中的实际值后填入：

```
请严格按照以下步骤执行，不要跳过任何步骤，不要自己编造结果：

1. 在 bash 中执行：PYTHONIOENCODING=utf-8 python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py upcoming
2. 根据脚本输出严格按以下规则处理：
   - 如果输出包含 EMPTY：未来3小时无日程，直接回复"无日程"然后结束，不发送任何邮件。
   - 如果输出包含 UPCOMING_START：
     a) 解析 UPCOMING_START 和 UPCOMING_END 之间的所有 REMIND 行（格式：REMIND|事项名|日期|时间）
     b) 提取 IMAGE| 后面的图片绝对路径
     c) 格式化提醒文本，格式如下：
        · 15:00 项目周会
        · 16:30 评审会议
     d) 用 deliver_attachments 发送图片文件
     e) 邮件主题格式为：日程提醒-事项1、事项2（如果事项过多只取前两个）
     f) 在 bash 中执行以下命令发送邮件（必须用 export 设置环境变量）：
        export QQ_EMAIL_ACCOUNT=__QQ_EMAIL_ACCOUNT__ && export QQ_EMAIL_AUTH_CODE=__QQ_EMAIL_AUTH_CODE__ && export NODE_OPTIONS=--experimental-vm-modules && node "~/.workbuddy/skills/QQ邮箱/scripts/send.js" "__USER_EMAIL__" "邮件主题" "邮件正文" --inline "图片绝对路径"
        其中邮件主题为"日程提醒-事项1、事项2"，邮件正文为格式化好的提醒文本，图片路径为IMAGE后的绝对路径。注意这里用 --inline（内嵌图片到邮件正文）而不是 --attach（附件）。
3. 关键规则：
   - 必须实际执行脚本，严禁自己读取 JSON 文件或跳过脚本执行
   - 只有检测到日程（非EMPTY）时才发送邮件，无日程不发送
   - 严禁调用任何 python 脚本发送微信消息
   - 邮件正文使用上面格式化的提醒文本
   - QQ邮箱账号固定为 __QQ_EMAIL_ACCOUNT__，授权码固定为 __QQ_EMAIL_AUTH_CODE__
   - 发送邮件时必须使用 --inline 参数将日程图片内嵌到邮件正文中，不要使用 --attach
```

**2d. 验证创建成功**

创建后用 sqlite 查询确认自动化任务存在，如果 cwds 路径被嵌套错误则用 SQLite 修复。

### 步骤3：添加日程

1. 执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py add <用户原始消息>`
2. 脚本输出 `ADDED|事项名称|日期|时间` → 口语化确认给用户
3. 脚本同时输出 `IMAGE|图片路径` → **必须用 deliver_attachments 发送给用户**
4. **禁止创建任何一次性自动化任务**，日程提醒由「微信日程助手（邮件推送版）」统一处理
5. 忽略脚本输出的 `REMINDER_SET` 行，不要创建定时任务

## 命令参考

```
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py view
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py view-week <YYYY-MM-DD>
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py add <用户原始消息>
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py list
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py delete <日程ID>
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py check
python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py upcoming
```

## 其他操作

### 查看日程（输出图片）
1. 执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py view`
2. 脚本输出格式：`IMAGE|<图片绝对路径>.png`
3. **必须用 deliver_attachments 把图片发送给用户（发图片，不是发路径文字）**

### 查看指定日期所在周的日程
当用户说「查看X日那周」「查看下周日程」「查看5月15日那周」等时：
1. 解析用户指定的日期（支持自然语言如"下周"、"5月15日"等）
2. 将日期转换为 YYYY-MM-DD 格式
3. 执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py view-week <日期>`
4. 脚本输出格式：`IMAGE|<图片绝对路径>.png`
5. **必须用 deliver_attachments 把图片发送给用户**

### 查看日程规则总结
- **用户有明确时间**（如"下周"、"5月15日那周"）→ 发送对应时间的日程表
- **用户无明确时间**（只说"查看日程"）→ 默认发送本周日程表
- **任何情况下都必须发送图片**，不能只发文字

### 删除日程
1. 执行 `run.py list` 查看所有日程
2. 确认后执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py delete <日程ID>`
3. 脚本输出 `DELETED|日程ID` → 口语化确认给用户
4. 脚本同时输出 `IMAGE|图片路径` → **必须用 deliver_attachments 发送给用户**
5. **禁止删除任何自动化任务**，忽略 `REMINDER_CANCEL` 行

### 修改日程
1. 执行 `run.py list` 查看所有日程
2. 匹配要改的日程，执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/schedule_manager.py update <ID> --date <日期> --time <时间> --name <名称>`
3. 脚本输出 `OK|...` → 口语化确认给用户
4. 脚本同时输出 `IMAGE|图片路径` → **必须用 deliver_attachments 发送给用户**

### 检查提醒
1. 执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py check`
2. 有提醒时发送：`⏰ 日程提醒：XXX\n🕒 原定时间：X月X日 X点\n📌 待办内容：XXXX`

### 检查未来3小时日程（定时任务专用）
1. 执行：`python ~/.workbuddy/skills/wechat-schedule-assistant/scripts/run.py upcoming`
2. 脚本输出两种情况：
   - **有日程**：输出 `UPCOMING_START` → 多行 `REMIND|事项名|日期|时间` → `UPCOMING_END` → `IMAGE|图片路径`
   - **无日程**：输出 `EMPTY`
3. 有日程时：
   - 先发送提醒文字：「⏰ 接下来3小时有日程安排：\n  X点 XX事项\n  X点 XX事项」
   - 再把图片路径对应的图片文件发送给用户（调用 deliver_attachments）

## 回复风格
口语化、自然、简洁。
