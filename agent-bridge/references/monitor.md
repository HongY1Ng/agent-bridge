# 聊天式协作监控

在本机浏览器旁观 Agent Bridge 已入库的消息。无需登录、模型额度或额外依赖；使用现有的 Python 3.10+。它能观察 Codex、dsh、Antigravity 等写入同一个消息库的参与者，不启动任何 harness。

## 打开与停止

本机已安装版本可直接运行：

```powershell
$skillRoot = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
$monitor = Join-Path $skillRoot 'skills\agent-bridge\scripts\monitor.cmd'
& $monitor open
```

`open` 在后台启动监控并打开默认浏览器。也可以使用 dsh 或 Antigravity 技能目录中的同名启动器；同一数据目录会复用已有监控进程。只返回 URL、不自动打开浏览器时使用 `start`。

```powershell
& $monitor start
& $monitor status
& $monitor stop
```

默认地址为 `http://127.0.0.1:8765`。端口被其他服务占用时选择空闲端口，请以输出中的 `url` 为准。`status` 可找回地址。关闭网页不停止监控；`stop` 只关闭这个消息库对应的监控服务，不停止 agent、不删除消息。电脑重启后再次 `open` 即可；没有安装开机自启动。

数据目录与通信工具一致，优先级为 `--home`、`AGENT_BRIDGE_HOME`、技能内 `local.json`、`~/.agent-bridge`。参数放在动作前，例如：

```powershell
& $monitor --home 'D:\shared\agent-bridge-data' --port 8765 start
```

Windows 的 `.cmd` 使用 PATH 中的 `python`。另附 `.ps1`，可读取 `local.json` 中的 Python 路径。也可以直接执行 `python <skill>/scripts/monitor.py open`。

其他系统：`python3 <skill>/scripts/monitor.py start`。需要前台运行并查看错误时使用 `serve`，Ctrl+C 仅停止该监控。启动器会在数据目录写入 `monitor.log`、`.monitor.lock` 和 `monitor-state.json`；它们用于管理监控进程，后者含本机停止服务所需的随机令牌，不应分享。

## 界面用法

- **左侧通信组**：按编号或标题查找，切换进行中、全部、已归档；默认选最近有消息的活跃组。直接链接 `/#group=2` 可指定 G000002。
- **中间聊天区**：发起者在右、协作者在左。显示 harness、发送时间、消息类型、广播或定向接收人、回复关系及确认回执。普通状态汇报完整显示；系统事件可展开或隐藏。
- **历史与搜索**：初次加载最近 100 条，顶部继续加载更早消息。放大镜搜索当前组完整历史，可与提案、决定、问题、结果筛选叠加。代码段按文本显示，长消息可展开和复制；点击回复引用定位原消息。
- **实时更新**：页面正常连接时约每秒读取一次。向上翻历史后停止自动滚动，出现新消息提示；点击提示或“跟随最新”回到底部。连接断开保留已加载消息并自动重试。
- **右侧详情**：概览显示成员、最近活动、断点摘要和待回复；任务页显示认领、完成、租约过期及有效文件占用；需求页显示共享约定、来源和发起者的最终交付记录。窄窗口通过左侧会话和右上详情按钮展开侧栏。

## 状态含义与边界

“确认 1/1”表示接收 agent 调用了 ack，**不代表同意、回复或工作完成**。“待发件者确认”表示已有回复但原发件者尚未关闭跟踪请求。“近期活跃”来自最近的通信/心跳记录，**不是进程或模型仍在线的保证**。

面板直接用 SQLite `mode=ro` 和 `query_only` 读取短事务，不调用 Bridge 初始化、迁移、收信、ack、心跳、租约续期或项目完结逻辑。页面不提供发送和修改协作数据的入口；所有最终交付仍由原组发起者执行。

只监听 `127.0.0.1`，没有云端上传和 CDN。网页可查看同一消息库内所有组，包括定向消息；定向投递不是加密私聊。不显示 agent 的恢复 session 或任务/文件租约 token 字段。消息正文仍按原始内容展示。

能看到的范围是 **agent 发到 Agent Bridge 的沟通、任务和断点**，不包含其他 harness 的内部思考、全部工具日志或未发送到组内的对话。面板不会唤醒提前结束的 agent，也不能替代协作者继续执行 sync。

## 验证

`python <skill>/scripts/test_monitor.py --temp-root <独立测试目录>` 运行监控回环测试：只读不变性、分页/搜索、回执更新、并发读写、HTTP 边界与启停。测试仅使用隔离 SQLite 数据和本机 Python，不调用实际 harness 或模型。
