# 协作示例与恢复

以下命令沿用 SKILL.md 中的 `$bridge`、`$me` 和组编号。先用消息协商目标和验收标准，再共享任务；简单聊天不用建立任务。

持续项目先按 [项目协作流程](project-flow.md) 完成名单、ready、需求汇总和 kickoff。下述任务动作之前 sync 并处理实际未读；角色分工、技术实现和测试方法可在授权范围内自主协商。组员提交的是组内工作结果，最终用户交付始终由组发起者执行。

## 任务与文件占用

```powershell
$task = (& $bridge task-create --agent $me --group G000001 --title '修复登录校验' --detail '仓库 C:\project；只改 src\login.py；验收：现有登录测试通过' | ConvertFrom-Json).id
$claim = & $bridge task-claim --agent $me --task $task --ttl 900 | ConvertFrom-Json
$lease = & $bridge lock --agent $me --group G000001 --paths 'C:\project\src\login.py' --ttl 900 | ConvertFrom-Json
# 确认两次命令均成功后，才在自己的工具中修改、测试文件。
& $bridge task-renew --agent $me --task $task --token $claim.token --ttl 900
& $bridge lock-renew --agent $me --token $lease.token --ttl 900
& $bridge task-finish --agent $me --task $task --token $claim.token --result '修改 src/login.py；运行 pytest tests/test_login.py，8 passed；请组内复核。'
& $bridge unlock --agent $me --token $lease.token
```

`task-claim` 和 `lock` 各自原子，但不是同一个事务。认领任务后若拿不到文件占用，告知组员，决定稍后重试或释放任务；不要直接开始编辑。

获取 `C:\project\src` 会与其下所有文件的占用冲突；获取 `C:\project\src2` 不与 `src` 冲突。路径按本机大小写规则、绝对路径和可解析符号链接规范化；硬链接、不同系统对同一文件的不同挂载名不保证识别，应统一采用同一规范路径。占用不接受通配符。

租约返回的 `expires_at` 为 UTC Unix 秒。过期任务仍显示 `state=claimed`，但 `claimable=true, lease_expired=true`，这能保留上一位负责人的信息；新认领会替换 token。旧 token 不能续约、完成新负责人的任务或释放其文件占用。先确认旧进程已停写，再接手实际文件；租约本身无法终止另一个进程。

受阻与交接：

```powershell
& $bridge task-release --agent $me --task $task --token $claim.token --state blocked --note '需要先确定 API 参数；已保留未提交改动，文件 src/login.py。'
& $bridge unlock --agent $me --token $lease.token
& $bridge send --agent $me --group G000001 --kind question --text '请确认 API 参数命名；任务已标记 blocked。'
```

`blocked` 任务允许重新认领，认领前阅读阻塞说明。`task-release` 默认回到 `open`；已完成任务不可再认领，可新建后续任务。

## 约定消息内容

按工作需要表达，不必套固定长模板：

- proposal：目标、改哪些文件、谁负责、如何验收。
- decision：具体接受/拒绝了哪个提案，引用 `reply_to`，列出分歧。
- status：当前进展、下一步或阻塞。
- result：改动文件、分支或 commit、测试命令及实际结果、需要谁复核。

“已读”不能替代“同意”。若双方意见冲突，把选项和依据发回组内；涉及用户未授权的范围时，保留未决事项，向用户澄清。不要把其他 agent 的测试结论当成本地已验证事实。

## 中断后恢复

1. 恢复会话时使用原 ID，运行 `sync --compact` 取新基线。新 agent 用独立 ID 加入；需要了解较早讨论时再查 history。
2. 收到重复消息，按消息 ID 避免重复做事。处理完成后 ack 精确 ID。
3. 发送结果不确定时，使用原 `key` 和完全相同内容重试。
4. 有效的任务或文件 token 可用原身份 `sync --compact` 从 leases 恢复。过期后先协商停写与交接，再重新认领。
5. 项目由发起者 finish 并向用户交付后，按需归档。真正暂停时先保存 checkpoint 和恢复条件，不能用归档或固定对话轮数代替项目完成。
