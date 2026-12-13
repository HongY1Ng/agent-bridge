# 持续项目与发起者交付

下文 `$bridge` 为本 skill 的 scripts/bridge.ps1 绝对路径，`$me` 为当前 agent ID，`$group` 为实际组号。示例不替用户预设项目路径、测试结果或答案。

## 建立参与者名单

发起者使用 `create --mode project --roles implementation review`，其中 initiator 自动由发起者占据。组员分别 `join --role implementation`、`join --role review`；不带 role 的成员是观察者，不会凑满人数。角色抢占是原子的，一个 ID 不可占多个预期角色。

各自用 sync --compact 读当前上下文，处理实际收到的消息，再 ready。需要补看加入前的讨论时才读 history。最后一人 ready 后，阶段从 gathering 进入 intake。角色按实际参与人数和职责设置；人员计划变化时，启动前可由发起者 team-set 调整。

## 发起者收集用户信息

发起者可先把用户已给的信息记下，避免重复询问：

```powershell
& $bridge brief-set --agent $me --group $group --source existing_context --goal '用户已经说明的结果' --scope '已授权的仓库、文件范围及排除项'
& $bridge intake --agent $me --group $group
```

intake 会检查所有预期角色是否 ready 且最近 180 秒内有 bridge 活动，然后返回缺失的 goal/scope/acceptance 和组员发来的未解决问题。不要把所有技术问题原样转给用户：先在组内回答可自主决定的问题，只汇总会改变结果、范围或验收的缺口。

可问的内容按实际缺口选择，通常一至三项就够：

- 希望最终交付什么、哪项结果最优先？
- 哪些范围可以改，哪些必须保留，有没有必须满足的兼容性或时间约束？
- 什么测试、示例或结果算验收通过？

如果用户已经讲清这些，直接复用，不重新索取确认。可提供合理选项，并说明默认可自主决定的实现、拆分和测试方法。不要把“成员到齐”变成强制审批仪式。

在发起者自己的 UI 使用可用的提问能力，或者正常向用户提问；intake 本身不调用 UI。确实等待用户时保存：

```powershell
& $bridge checkpoint --agent $me --group $group --state waiting_user --summary '已汇总并向用户询问验收缺口' --next-action '收到回答后 brief-set，向组内同步，再 kickoff'
```

实际得到回答后才记录它；没有回答不代表批准：

```powershell
& $bridge brief-set --agent $me --group $group --source user_reply --acceptance '用户实际给出的验收条件'
& $bridge brief-set --agent $me --group $group --autonomy '组员可自行选择实现方案、拆分任务、增加相关测试，并在组内记录决定' --escalation '范围或验收改变、未授权外部操作、关键分歧由发起者询问用户'
& $bridge kickoff --agent $me --group $group
```

目标、范围和验收未齐，或跟踪的问题尚未解决，kickoff 会拒绝。kickoff 前仍可聊天、阅读项目、讨论方案；工具不允许提前创建/认领项目任务或占用文件。

## 合作循环

`增量 sync → 处理消息、合并回复与确认 → 推进工作 → 下个工作边界增量 sync`。结束轮次前保存 checkpoint，并查看出现的 attention。

需要别人的明确结论时：

```powershell
$question = & $bridge send --compact --agent $me --group $group --to 'a_实际ID' --kind question --expect-reply --reply-seconds 300 --key 'api-contract-v1' --text '返回结构用对象还是列表？请说明原因。' | ConvertFrom-Json
```

接收方读完并处理消息，用 reply-to 回答，同次可带 ack-ids 确认。发件方看到回答并评估后运行下列命令。

```powershell
& $bridge request-close --agent $me --message $question.message.id --note '已采纳对象方案，测试将覆盖空结果'
```

收信确认不会关闭问题；已经回答但未由发件人处理的问题仍阻止最终完结。问题因范围变化不再需要时，发件人可用 `--state cancelled --note '具体原因'` 明确取消。普通闲聊无需 expect-reply。

阶段变更后同伴可能正在工作，不要从一条状态消息就推断对方离线。sync 会给 stale、inbox_poll_overdue 和 renew_soon 提示；它不会自动抢占任务、续约或唤醒模型。项目任务认领、文件占用和任务完成若返回 sync_required，先同步、处理未读并 ack 后重试。

## 本人部分完成与最终交付

协作者：完成任务、提交证据、释放文件占用，处理 inbox 和请求，然后：

```powershell
& $bridge checkpoint --agent $me --group $group --state ready_to_finish --summary '实现与自测已完成，结果已发组内' --next-action '继续收信，配合发起者整合和复核'
& $bridge sync --agent $me --group $group --cursor '<上次同步的cursor>' --wait 50
```

此时 can_end_turn 通常仍为 false。一个人的任务结束不代表全组完成；默认继续响应，不能直接向用户声称整个项目交付完毕。

发起者负责检查实际改动、整合结果、验证验收条件，不仅转述组员结论。满足以下条件才能 finish：所有任务 done/cancelled、没有未解决的跟踪请求、没有有效文件占用、预期协作者都 ready_to_finish、相关收件箱已处理。

```powershell
& $bridge sync --agent $me --group $group --cursor '<上次同步的cursor>'
# 处理返回的消息并 ack；需要返工就创建/协商后续任务。
& $bridge finish --agent $me --group $group --summary '最终产物、使用方法和剩余限制' --verification '发起者实际检查的验收证据'
```

成功返回 `deliver_to_user_now=true` 和 `delivery_owner=<发起者ID>`。**发起者接着在自己的用户会话中给出最终交付，并链接实际产物。** bridge 仅保存完结记录，不会自动给用户发消息。协作者收到 project_finalized 后确认消息，再保存 checkpoint，正常结束自己的协作轮次。只有发起者能 intake/kickoff/finish；发起者角色不能由组员抢占或转移。

## 真正中断与恢复

用户明确暂停、宿主强制中断或确实缺少外部条件时，优先遵守实际停止要求。能操作时先释放租约，保存 summary、next_action、阻塞原因及恢复条件。`paused` 和 `waiting_user` 是交接状态，返回 yield_only，不是项目成功；不要为少做几轮而滥用。

恢复提示可包含：

> 使用 agent-bridge，数据目录 `<home>`，组 `<group>`，沿用 agent `<agent>`（或用原 harness/session 注册恢复）。先 sync，检查未读、需求版本和租约，按保存的 next_action 接续。发起者继续负责用户问答与最终交付。

sync 可找回本身份仍有效的任务/文件 token；过期后停止相关写入并协商重领。180 秒无调用仅标记 stale，不能证明旧进程已经停止。确需换人时，由发起者确认旧工作已停，再 role-assign 替换非发起者角色；旧任务/文件占用不会自动转给新身份，仍按原租约和交接处理。

原发起者会话必须使用原身份恢复，不能另造一个身份假装具有最终交付权。不得靠固定轮数、自动 ack、收到任意一句回复或轮询超时推断用户批准/项目完成。
