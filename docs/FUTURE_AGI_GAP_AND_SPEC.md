# TicketGuard-AI 参赛差距与接入规范

**核查日期为 2026-12-30。当前只授权本地开发和公开资料核查，canSubmit=false。** 未报名、未登录、未公开仓库、未申请密钥、未上传数据或交稿。离线通过不能代替参赛资格、云端回执或奖金核验。

## 一、先报名，后交稿

| 节点 | 官方 IST | UTC | UTC+8 |
|---|---|---|---|
| 报名截止 | 2026-12-31 23:59 | 2026-12-31 18:29 | **2027-01-01 02:29** |
| 项目截止 | 2027-01-07 23:59 | 2027-01-07 18:29 | **2027-01-08 02:29** |

[赛事页](https://spaces.geekroom.co.in/hackathons/future-agi-hacks) 的报名时间字段为 `2026-12-31T18:29:00.000Z`，交稿用 FAQ 和[九页参赛指南](https://spaces.geekroom.co.in/images/programs/future-agi-hacks/participant-guide.pdf) 第 1、8 页的 IST 换算。核查时开放，线上、全球、1–4 人，报名与参赛免费。1 月 9–10 日导师轮筛选，1 月 16 日决赛。平台允许报名与开发并行。按 12 月 30 日 10:50（UTC+8）算，距报名还有约 39 小时 39 分。

**选题 04 · Customer support and experience，赛道 01 · Best agent for a real job。** 以客服主管接手一批待分流工单为场景。完成分队、定级、待审回复和交接，不能将自动分流率解释成问题解决率。评委会带来新任务并中途打断。演示必须能读新输入、从安全检查点恢复、给出最终分流清单。只展示固定 80 条或视频不够。

| 官方要求与依据 | 项目对应证据或仍缺项 |
|---|---|
| 赛道 01 指定 Omega，指南第 4 页 | 使用真正的 Omega 工具与本地函数模型，单独记录 SDK 运行。纯 Python 快速路径不能冒充 Omega。 |
| FAQ 要求每份作品用 Future AGI 评估、观察或约束代理 | 优先给出 Omega 原生本地评估和工具序列。另备 Observe 导出器，须向主办方确认本地证据可否满足正式要求。 |
| 第 6、8 页把实际追踪和评估展示列为加分项，最高 +10 | 演示一步步的完整运行、小型测试集评分及一次据此修复的问题。截图须来自真实运行。离线 OTLP 与本地回执不得冒充云端截图。 |
| 第 8 页四项各占 25% | 真实价值、现场可运行、减少幻觉、代理设计。未做真实客户效果研究。 |
| 第 8 页交稿清单 | 问题与赛道、公开 GitHub、README 与安装复现步骤、技术栈、至多三分钟视频、一段防幻觉说明。仓主另行审定公开许可、链接、录像和加分截图。 |
| 公平规则 | 披露 12 月 15 日前已有的工作。禁止按测试编号、整句查表或预制测试答案。允许评委换输入。阈值 Macro-F1 ≥ 0.92、20/20、回显 0 是本地验收标准。 |

## 二、Omega 无密钥路径

- [官方仓库](https://github.com/future-agi/omega)、[示例目录](https://github.com/future-agi/omega/tree/main/examples/cookbook)、[快速入门](https://docs.futureagi.com/docs/omega/get-started/quickstart) 区分仓内作用域 `@omega/core` 和发布包 `@future-agi/omega-core`。指南第 7 页要求 Node ≥ 22.18。CLI 的 echo 仅可检查安装。源码示例需先在官方 checkout 完成依赖和构建。此项目不运行安装器、服务或在线模型。
- [02 工具调用](https://github.com/future-agi/omega/tree/v1.17.0/examples/cookbook/02-tool-calling-agent) 展示参数验证、轮次上限、失败工具记录和无密钥脚本模型。[26 文档问答](https://github.com/future-agi/omega/tree/v1.17.0/examples/cookbook/26-document-qa-rag) 展示无需模型的索引检索和来源约束，动态记忆 ID 不适合作确定性断言。这里不用客户记忆库。
- [客服护栏](https://docs.futureagi.com/docs/omega/tutorials/guard-a-support-agent) 和[人工审批策略示例](https://docs.futureagi.com/docs/omega/cookbook/production/customer-support-hitl-firewall) 区分输入、输出与工具授权。此处没有退款、外发或账户写工具，任何金额均无授权，不能把样例额度当成企业政策。
- [39 恢复](https://docs.futureagi.com/docs/omega/cookbook/39-crash-safe-workflow) 提醒在途步骤可能重跑。采用应用层原子检查点，持久化有限信号和已经完成的结果，未完成项只重跑纯函数。单写者，本地恢复无外部“恰好一次”承诺。
- [55 轨迹评估](https://docs.futureagi.com/docs/omega/cookbook/55-regression-and-trajectory-evals) 与[官方评测套件](https://docs.futureagi.com/docs/omega/how-to/production/write-an-eval-suite) 用工具次序、成功率、禁用工具、步数和失败事件做裁判。逐项检查 `caseResults` 和 `judgeResults`，进程成功本身不等于评测通过。无模型供应商密钥，无远程推理。

## 三、Trace 与 Eval 的真实分界

1. [Future AGI 平台](https://github.com/future-agi/future-agi) 和[手工埋点](https://docs.futureagi.com/docs/cookbook/quickstart/manual-tracing) 提供 `fi-instrumentation-otel`、`register(project_type=ProjectType.OBSERVE, ...)`、`FITracer` 及父子 span。SDK 使用后需关闭 provider。无 OpenAI 调用时无需 OpenAI 自动埋点或密钥。
2. [Omega OTLP](https://docs.futureagi.com/docs/omega/how-to/production/export-traces-to-otlp) 支持 OTLP/HTTP。为避免隐式采集用户正文，本项目选择[官方直接采集契约](https://docs.futureagi.com/docs/observe/reference/otlp-ingestion) 的 JSON 路径，离线每行一个完整 `ExportTraceServiceRequest`，含 `resourceSpans → scopeSpans → spans`。根 span 关联子步骤，标识为非零十六进制，纳秒为十进制字符串。离线固定逻辑时间与稳定 ID 只供重放。护栏回执另存，禁止把整个 JSONL 当一次 HTTP 请求。
3. 只有仓主另行授权后，在运行进程设置 `TICKETGUARD_TRACE=futureagi`、`FI_API_KEY`、`FI_SECRET_KEY`。单个 Key 不够。优先限写入权限的密钥对。固定 HTTPS 目标 `https://api.futureagi.com/tracer/v1/traces`，`Content-Type: application/json`、`X-Api-Key`、`X-Secret-Key`，资源带 `project_name=TicketGuard-AI`、`project_type=observe`、`service.name`。可能在工作区新建 Observe 项目。禁用重定向，不用环境覆盖主机。[API](https://docs.futureagi.com/docs/api/observability/otlp-ingestion) 同列出 /v1/traces。拒绝非 200、异常响应及部分拒收。成功回执仍需人工复核看板。离线校验不走此开关。
4. [Agent Learning Kit](https://docs.futureagi.com/docs/sdk/evals/evaluate) 的 `from fi.alk.evals import evaluate` 支持本地字符串指标，返回分数与通过标记。托管评估和第三方模型另需凭据与额度。本地队列 Macro-F1、PII 与 Omega 轨迹规则有各自分母，Trace 上的分数字段不会自动变成托管 Eval。未调用托管裁判或 ALK 云服务。

## 四、仓主放行清单

[奖金表](https://spaces.geekroom.co.in/hackathons/future-agi-hacks) 为 $5,000，综合第一 $1,500、第二 $1,000、五条赛道各 $500，每队最多一奖，未中为 0。[Spaces 条款第 4、5 节](https://spaces.geekroom.co.in/legal/terms-and-conditions) 保留资格验证、适用税费和赞助方附加条件，提交授予署名展示权限。请仓主在登记前确认以下事项，未确认时维持关闭。

- 是否允许本人所在地区领奖，是否有无自拍、无人脸、无生物识别的验证方式，所需文件与数据保留期。
- 实付币种、付款渠道、手续费、预扣税、时间、团队收款与分配规则。奖池符号不能证明净到账金额。
- 报名与队员资格、项目既有代码披露、开源权利、现场安排、对无密钥 Omega Eval 的认可，以及免费额度是否覆盖追踪和截图。免费参赛不保证免费 API 或获奖。
- 仅有公开资料证据。未经单独授权，不登录、开户、购额、发消息、推送、报名或提交。

## 五、取证范围

先读 W42-06 报告第 57–75 行及来源索引，再于 2026-12-30 通过无登录 GET 复核。参赛指南 SHA-256 为 `9d79b142d5a65061efd1a02018fcd6eaf335c5dac75951ef5d7eadc20828cdb1`，与上游一致。公开 URL、读取时间和字节摘要见 [证据索引](../evidence/public_sources.json)。赛事 HTML 会随报名人数改变。离线 drift 仅指固定的上游文件，不声称网页永不变化。
