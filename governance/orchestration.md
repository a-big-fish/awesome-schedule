# Agent 编排操作手册

[根治理](../AGENTS.md) 定义职责、授权和验收。本手册用于委派、恢复与 Git 集成。

## 从需求到交付

1. 确定用户要得到的结果、涉及模块和交付级别。读取相应规范，检查实际 Git 状态、发布基线和其他任务。
2. 列出受影响页面、API、数据、旧客户端及发布渠道。T2/T3 记录依赖和验收，T3 补每阶段停止点、风险与回退方案。先确认公共契约，再启动消费者实现。
3. 按默认单写者执行。可用环境下选择只读调查或隔离写入委派，列明文件范围、资源租用、基线、回传条件。
4. 汇总结果，独立复核差异、真实测试证据和平台日志。合并前、合并后分别验证。失败时保留有效工作与错误证据，从最近可信检查点继续。
5. 完成任务授权内的合并、推送、构建安装、发布和公网核验，逐项记录。依实际需要保留可恢复的分支、工作树和交付证据。

## 角色与权限

| 角色 | 默认读取 | 允许写入或执行 | Git 和交付权限 |
| --- | --- | --- | --- |
| 主 Agent | 任务所需代码、状态、运行证据 | 授权范围内编排、实现、验收、版本管理 | 管理任务树、主线集成与推送。main 与正式发布须符合用户授权。 |
| Explorer | 契约指定的代码、历史 | 只读调查 | 读取状态和历史。 |
| Web / Windows / Android / iOS Developer | 对应规范、接口与依赖 | 契约的文件、对应本端日志与验收材料 | 按契约在独立工作树建立临时分支并提交。 |
| Shared Developer | 公共模块与各消费者契约 | 契约列出的公共路径及共享日志 | 同开发角色。公共接口以主 Agent 已协调的契约为准。 |
| Reviewer | 代码差异、契约、测试证据 | 只读审查并回传问题 | 读取状态和历史。 |
| QA | 任务构建与测试入口 | 在隔离环境测试，可写契约指定的证据目录 | 读取状态和历史。 |
| Release Worker | 平台手册、源码 SHA、制品计划 | 只运行明确授权的构建、暂存或上传步骤 | 版本、正式 Tag 与最终发布验收归主 Agent。 |

Sub-agent 禁止自行切换他人工作树、更新 main、推送、打正式 Tag、删分支或调整全局规则。超范围发现回传主 Agent。表内路径和指令是任务约束；技术权限参照宿主能力。

## 任务契约与回传

以下字段模板直接填进委派消息，任务达不到的选项可省略。所有真实提交、资源和路径填入实际值。

~~~yaml
task_id: <任务 ID>
parent_task: <父任务 ID>
role: <逻辑角色>
objective: <可验收的结果>
required_documents: [AGENTS.md, <相关规范或手册>]
baseline: {branch: <基线分支>, sha: <已核对 SHA>}
workspace: {branch: <任务分支>, path: <指定工作树>}
scope:
  writable: [<允许修改路径>]
  readonly: [<只读依赖>]
  excluded: [<任务外事项>]
depends_on: [<任务或已确认的契约>]
resources: [<隔离的数据库、端口、缓存或输出目录>]
permissions:
  modify_shared_api: false
  modify_global_policy: false
  create_task_branch: true
  commit_task_branch: true
  update_main: false
  push_remote: false
  publish: false
acceptance: [<测试和实际用户主流程>]
deliverables: [文件清单, 测试记录, 风险与跨端影响]
~~~

返回任务状态、修改文件、关键实现、实际测试命令与结果、未完成项及阻塞、已知风险和跨端影响。若有提交，附真实 SHA；有验收材料时附证据路径。主 Agent 查验后再更新任务状态。

## 任务状态与恢复

T2/T3 使用被 Git 忽略的 `docs/tasks/<task-id>/`。按需使用 `plan.md`、`status.json`、`contracts.md`、`decisions.md`、`acceptance.md`，小任务可以在消息和平台日志中完成记录。

~~~json
{
  "task_id": "<任务 ID>",
  "objective": "<交付目标>",
  "level": "T2",
  "phase": "<当前阶段>",
  "baseline": "<SHA>",
  "branch": "<分支>",
  "worktree": "<路径>",
  "subtasks": [{"id": "<子任务>", "depends_on": [], "state": "<状态>"}],
  "completed": [],
  "checks": [{"command": "<实际命令>", "result": "<结果及证据>"}],
  "risks": [],
  "next": [],
  "release": "<平台、版本、构建 SHA 与授权交付阶段>"
}
~~~

主 Agent 汇总并单写状态。恢复时用 `git status --short --branch`、`git worktree list`、`git log` 及差异复核分支、提交和未提交工作，重查关键结果。跨机器接续以 Git 上的提交、开发日志及验收证据为依据；本地文件只记录当前执行需要。历史试错标为历史或待验证，证实后才更新正式规则。被替代规则在决策中注明原位置及生效版本。

## Git 集成与治理同步

1. 检查 `git status --short --branch`、`git branch -avv`、`git worktree list`，获取并核对远端 `main`。用 `git rev-list --left-right --count main...origin/main` 比较本地与远端。保存各任务的分支、基线与回传 SHA，遇到分叉先审阅双方独有提交。
2. 分配任务分支时明确基线、工作树路径和写入范围。可由主 Agent 用 `git worktree add --detach <path> <sha>` 分配独立检出，子 Agent 再在该路径执行 `git switch -c <task-branch>` 并提交。已有任务工作树先检查状态，禁止让两位执行者共享同一分支或索引。
3. 主 Agent 对回传的提交做范围审查，在临时整合分支按依赖顺序重放。常见形式为 `git rebase --onto <integration-head> <reported-base> <temporary-replay-branch>`。共享祖先只纳入一次。遇到冲突逐个检查局部规范、业务兼容和测试；中止时用 `git rebase --abort` 保护当前检查点。
4. 在整合结果上跑影响范围所需的回归检查。确认本地与远端的 `main` 都是整合结果的祖先，再由主 Agent 快进本地 `main`。推送前核对远端是否移动；并发更新时同步新提交，重新整合并验证后正常推送。推送成功后用 `git ls-remote --heads origin main` 对比本地 SHA。
5. 记录实际任务提交、测试、主线提交和同步结果。登记部署与产品发布各自的验收状态。根治理用独立提交合入 main，新任务从最新规则启动。历史平台分支保留既有提交，常规工作不再向这些分支回流。已有发布修复需要独立补丁时，明确来源与回到主线的方式。
6. 清理前检查任务分支与工作树是否已有提交归档、是否仍有未提交文件或其他执行者。使用可追溯的 revert 回退已推送的改动。

## 当前 Codex Harness

| 能力 | 本次确认情况 | 实际用法与降级 |
| --- | --- | --- |
| 创建与委派 | 当前协作契约暴露创建、列举、消息、跟进、中断和等待；启动须有上级指令允许。 | 按需要动态启用逻辑角色。本次由主 Agent 执行；委派不可用时，按职责串行。 |
| 上下文 | 创建接口支持继承聊天或从无历史的上下文开始。 | 使用独立上下文时提供路径、基线、必要摘要和任务契约。 |
| 工作目录 | 创建 Agent 的接口没有 cwd 参数。已用 Git 创建独立工作树并关联当前聊天；Agent 默认共享文件系统。 | 明示工作树，执行命令指定工作目录。无法隔离资源时串行。 |
| 并行和回传 | 当前运行上限为 4 个活跃 Agent，含主 Agent；接口定义支持并行与消息及最终结果回传。 | 上限取宿主可用额度、授权及实际隔离能支持的最小值；同一工作区一个写入者。 |
| 中断恢复 | 接口定义支持中断和对仍存在的 Agent 下达跟进；跨聊天或宿主重启后的进程恢复未验证。 | 通过状态文件、Git 和证据恢复，可另启 Agent 接手。 |
| 自定义角色 | 当前工具按任务消息分配角色；此仓库未部署自定义角色配置。 | 角色名不授予额外工具或权限。 |
| 权限隔离 | 本次宿主为完整文件系统访问，没有每 Agent 独立权限配置的证据。 | 契约是行为边界。需要强制只读或凭据隔离时，使用具备实际隔离的环境；否则主 Agent 串行执行。 |
| Git Worktree | 已实测 `git worktree add`，可用来隔离索引和检出路径。 | 共用 Git 对象及 refs，数据库、端口、凭据和构建输出需要分别隔离。 |

协作能力以上述运行时接口为证，实际运行依宿主和授权。 [Codex Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [AGENTS.md 加载](https://learn.chatgpt.com/docs/agent-configuration/agents-md) · [Git Worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees)
