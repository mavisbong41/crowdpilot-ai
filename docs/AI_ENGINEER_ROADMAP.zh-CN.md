# CrowdPilot AI｜从多 Agent 原型到企业级作品集

**设计基线** [c18a1c7](https://github.com/mavisbong41/crowdpilot-ai/tree/c18a1c7465029df3e3468c8e7826e527093af74d) · 2026-12-12 · 面向 Applied AI / AI Engineer

这份路线图区分已有代码、已验证结果和待实现设计。所有未勾选项都是计划。文中的目标值是项目验收建议，不代表行业标准或已测成绩。

**产品目标** 让活动运营主管在预算、工时和数据权限约束下，比较多个资源方案，看到每个数字的出处，理解何时应该交由人工判断，并能追溯谁批准了哪个版本。作品集只使用授权数据或合成场景，执行端默认模拟。

**阅读顺序** [现状](#baseline) · [企业分工](#agents) · [完整案例](#case) · [隐私与授权](#privacy) · [工程路线](#roadmap) · [评测](#evaluation) · [技能地图](#skills) · [演示与简历](#demo) · [资料](#sources)

<a id="baseline"></a>
## 1. 先确定起点

| 能力 | 当前证据 | 旗舰版验收结果 |
|---|---|---|
| 全栈产品 | React、FastAPI、WebSocket、模拟审批与回放 | 两家活动公司独立登录，断线、重启后仍能恢复审批记录 |
| Agent 编排 | ADK 定义四个专业 Agent，在线任务由 Python 逐步调用 Runner | 根据数据、预算和权限选择路径，有停止条件且能解释跳过原因 |
| 数据访问 | MongoDB MCP、历史活动、事件手册与资源模板 | 访问范围由服务端强制限定，引用可追溯，跨租户请求被拒绝 |
| 预测 | 随机森林、两组基线、时间切分、独立 Forecast Lab | 对匹配场地的数据进行滚动验证，分高峰与常态报告误差，失配时弃用 |
| 业务规划 | Operation Agent 生成草案并被要求保存 | 成本由程序计算，候选方案可比较，审批绑定方案版本 |
| 可验证性 | 2 项 ML 测试、3 项任务测试、GitHub Actions | 增加权限、故障、检索、工具选择、成本及端到端回归测试 |
| 运维 | 本地演示路径验证过 | 测试环境部署、追踪、告警、回滚演练、运行手册 |

### 已有结果与边界

- [x] [训练及评测脚本](../ml/forecast.py)使用 UCI CalIt2 单栋建筑门口的 15 周数据。前 1 周准备滞后特征，第 2–10 周训练，第 11–12 周校准，第 13–15 周测试。每次只预测接下来 30 分钟。
- [x] 1,008 个测试时段内，随机森林 MAE 为 2.106 人，上一时段为 2.258，上周同时段为 2.555。相对后两者分别降低约 6.7% 和 17.6%。
- [x] 99 个高峰时段中，森林 MAE 为 9.869，上一时段为 8.343。目标 90% 的区间覆盖率实际为整体 87.7%、高峰 29.3%。高峰由事后实测值定义，不能据此在预测时切换模型。
- [x] [前端回放](../frontend/src/replay/ForecastReplay.jsx)可独立运行。模拟任务支持启动、事件流、审批与重连。[基线 CI](https://github.com/mavisbong41/crowdpilot-ai/actions/runs/48992984339)已通过。
- [ ] Gemini、MongoDB Atlas 与 MCP 的完整线上联调仍需单独验证。演示模式使用脚本结果。CalIt2 预测没有接进体育场任务。入场人数、预计上座率和实时区域密度是不同指标。

### 优先修复的代码问题

| 位置 | 观察 | 第一项改动 |
|---|---|---|
| [运行器](../backend/services/mission_runtime.py) | 四个 Runner 复用同一 session，用户固定为 crowdpilot，阶段间有三次固定 15 秒等待 | 引入经过验证的用户上下文、按角色隔离会话、超时及有上限的退避 |
| [规划 Agent](../backend/adk_agents/operation_agent.py) | 提示要求保存计划，输出 action 对象。运行器把对象放进 description，演示路径却用字符串 | 统一 Action DTO，移除 Agent 直接写工具，由后端写草案。用真实形状的脱敏 fixture 验证 React 渲染 |
| [任务 API](../backend/routes/missions.py) | 通过 mission_id 读取、订阅和审批，路由未显式验证租户与角色 | 将身份验证与对象级授权覆盖 HTTP、WebSocket 和重连 |
| [MongoDB 工具](../backend/mcp_tools/mongodb_tool.py) | 存在原始结果打印，保存函数直接返回成功标记 | 日志只保留元数据，校验 MCP 错误及写入结果，拒绝虚假成功 |
| [MCP 客户端](../backend/mcp_tools/mongodb_mcp_client.py) | 共用连接和环境中的数据库凭据 | 从只读视图和独立写入服务开始，缩小每种身份的权限 |
| [审批持久化](../backend/services/mission_runtime.py) | 在线结果写 mission_results，审批异步更新 missions，读取依赖内存 | 统一任务主记录与版本号，等待并核验写入，重启后读取数据库验证 |

<a id="agents"></a>
## 2. 企业里的「各做各的」怎么落地

这里有三个不同的问题。**职责分工**决定谁负责什么，**上下文隔离**决定每次模型调用能看到什么，**最小权限**决定哪怕模型发出不合适的请求，服务端仍会允许它做什么。三者都需要。企业常说的还有职责分离（Separation of Duties），例如提案人不能批准自己的提案。

CrowdPilot 适合采用一个确定性的工作流控制器，配合少数专业 Agent 和普通计算服务。第一版保留 ADK、FastAPI、MongoDB 与 React，在一个仓库中拆清边界。

```mermaid
flowchart TD
    UI[React / Operator] --> API[FastAPI identity and policy checks]
    API --> W[Mission workflow]
    W --> F[Forecast service]
    W --> I[Incident agent and scoped retrieval]
    F --> R[Resource agent]
    I --> R
    R --> S[Constraint solver]
    W --> B[Budget service]
    B --> S
    S -->|feasible options| P[Business planning agent]
    S -->|infeasible| X[Manual review]
    P --> V[Schema and policy validation]
    V -->|valid draft| H[Independent approval]
    V -->|unsupported| X
    H -->|approved version| E[Simulated execution]
    H -->|reject| X
```

| 角色 | 能收到什么 | 可调用能力 | 交付给下一步 | 明确禁止 |
|---|---|---|---|---|
| Orchestrator | 任务 ID、作用域、步骤状态、产物引用 | 路由、超时、重试、暂停 | 下一步和原因码 | 自行授予权限、替人批准 |
| Forecast Service | 匿名计数、时间、场地及数据质量 | 版本化模型推理 | 预测、区间、适用性、时间戳 | 读取员工资料、推断个人身份 |
| Incident Agent | 已脱敏事件摘要、获准手册片段 | 按授权范围检索手册 | 事件类别、依据、缺失项 | 访问财务、执行操作 |
| Resource Agent | 工作量需求、分区可用人数、资格类别 | 查询汇总库存、生成需求约束 | 所需岗位、人数、工时与缺口 | 姓名、联系方式、个人薪资和完整排班 |
| Budget Service | 授权成本表、预算版本、候选用量 | 精确计费、预算检查 | 币种、合计或成本档、是否可行、报价 ID | 对外返回个人工资、自动加预算 |
| Optimizer | 结构化需求、库存上限、成本限制 | 求解候选分配 | 可行方案、缺口或不可行原因 | 私自放宽硬约束 |
| Business Planning Agent | 已校验方案、总价或档位、时限、业务目标 | 只读方案比较 | 管理层摘要、取舍、假设、建议及引用 | 修改计算结果、查看员工档案、批准或直接入库 |
| Reviewer / Executor | 经授权的草案、版本、审批状态 | 人工审批、独立模拟执行接口 | 审批凭证、审计事件 | 自批、越租户执行、重复扣减 |

**Business Plan 在这里指活动运营商业方案。** 一页内容应覆盖目标、备选方案、费用、预期影响、假设、限制、负责人及复核时间。若要宣称节省成本或缩短排队时间，必须提供相同需求下的基线和可验证计算。没有数据时写「尚未评估」。

**何时引入 A2A？** MCP 适合 Agent 调用工具和数据服务。A2A 适合把外部供应商或独立团队拥有的 Agent 当成黑盒委派任务，只交换约定的任务与产物。若所有模块仍由同一个应用维护，先用类型化函数或内部 API。A2A 本身不会替你决定某家公司能读哪些记录。[协议说明](https://a2a-protocol.org/)

<a id="case"></a>
## 3. 一个能在面试现场复现的业务案例

> 以下全部为合成数据。某会展公司需要安排两个咨询台的四小时班次。主管希望比较基础服务与额外服务方案，外包商只提供汇总报价。

- A 台至少 3 人，B 台至少 2 人，可用人数上限 6。每人每小时合同报价 SGD 25，班次 4 小时，固定费用 SGD 40。
- 总成本按整数分计算。基础方案 5 × 4 × 25 + 40 = **SGD 540**，增强方案 6 × 4 × 25 + 40 = **SGD 640**。
- 预算 SGD 650 时两者均可行。若目标是以最低成本满足需求，选基础方案。若业务希望增加一名机动人员，说明额外费用 SGD 100。不能凭空写出等待时间下降百分比。
- 预算降至 SGD 580 时仅基础方案可行。预算降至 SGD 500 时返回缺口 SGD 40，交给主管决定。不得自动减少最低需求或擅自超支。

### 交给规划模型的最小输入

```json
{
  "schema_version": "1.0",
  "objective": "minimize_cost_subject_to_coverage",
  "currency": "SGD",
  "budget_minor": 58000,
  "options": [
    {"id": "base", "desk_a": 3, "desk_b": 2, "cost_minor": 54000, "feasible": true},
    {"id": "plus", "desk_a": 3, "desk_b": 2, "cost_minor": 64000, "feasible": false}
  ],
  "evidence_refs": ["quote-v7", "requirements-v2"],
  "missing_metrics": ["expected_wait_time"]
}
```

这里假设主管获准看到项目总预算和报价。该示例用于说明比较逻辑。正式上线前要评估**差分推断**风险，例如两个报价只差一人时，总价差可能暴露单人成本。受限角色只收可行性与成本档，限制过细分组和重复切片。员工薪资永远不进入此合同报价示例。

**预期输出** 选择 base，费用 SGD 540，预算余额 SGD 40。plus 超支 SGD 60。依据为 quote-v7 与 requirements-v2。尚未测量等候时间。状态为待复核。金额、状态、引用和权限由后端独立复算与验证。

**推荐交互** 在 React 中并排展示方案卡片和约束表。拖动预算时先调用计算服务，显示哪些约束发生变化。只有用户请求解释时才调用 LLM。调整预算使旧审批立即失效，演示重复点击也只记录一次执行。

<a id="privacy"></a>
## 4. 隐私与企业权限设计

### 身份与数据边界

1. **人和服务分别认证。** 通过 OIDC 验证用户，服务端校验签发者、受众、签名和有效期，从可信成员关系解析机构与角色。服务使用受限的工作负载身份，模型不接触数据库密码。测试环境可用两个合成租户和固定测试身份。
2. **每次访问重新授权。** 角色控制操作类型（RBAC），租户、场馆、任务归属、目的及数据等级进一步缩小范围（ABAC）。有效权限取用户授权、服务权限和任务范围的交集。缺任一条件即拒绝。不能信任请求体或模型生成的 tenant_id。
3. **工具只暴露业务操作。** 使用 get_capacity_summary、quote_options、search_authorized_playbooks 等有明确输入输出的接口。查询层强制附加租户与场地条件，字段投影只返回必要内容。不要把通用数据库访问交给模型。只读凭据也必须限制可读范围。
4. **每个角色独立上下文。** 会话按租户、任务、角色和版本隔离。用白名单 DTO 生成新输入，禁止把完整对话、原始工具响应和内部推理串给所有 Agent。共享状态只存引用、状态和经过批准的摘要。跨进程或外部委派另验调用方身份。
5. **覆盖所有数据路径。** 数据库、向量检索、缓存键、后台任务、文件下载、WebSocket 订阅与重连都要校验范围。存量连接遇到撤权需终止或复核。检索先限权再排名，返回引用时再次验证访问权。
6. **限制进入模型与日志的数据。** 输入最小化，屏蔽姓名、电话、个人明细、凭据和未授权原文。检索出的文档是不可信资料，只能提供证据。跟踪默认记录步骤、耗时、错误码、版本和计数，关闭原始 prompt、工具正文与视频记录。对外部模型先核对组织的数据处理、保留及区域要求。
7. **草案、批准、执行分开。** 只允许后端创建草案。审批绑定审批人、机构、任务、方案版本、内容摘要、有效期和预算版本。执行前再查权限、预算与库存。幂等键配合唯一约束及原子状态迁移，避免重复副作用。数据库写入未确认时显示待核对。
8. **数据生命周期可验证。** 给原始数据、生成结果、缓存、追踪、备份分别定义用途、责任人、保留期限和删除流程。用合成记录验证删除后检索与重放不会复现被删内容。按组织要求复核数据处理规则，不能仅凭本设计宣称合规。

### 建议的数据结构

| 集合 | 必要字段或约束 |
|---|---|
| memberships | issuer、subject、tenant_id、role、venue_scope、revoked_at |
| missions | tenant_id、mission_id、owner、state、version、created_at，复合唯一键 |
| artifacts | tenant_id、mission_id、role、schema_version、classification、digest、expires_at |
| plan_versions | mission_id、tenant_id、revision、quote_version、payload_hash、evidence_refs，不覆盖历史版本 |
| approvals | tenant_id、mission_id、revision、reviewer、decision、expires_at、payload_hash |
| mission_events | tenant_id、mission_id、seq、type、safe_summary，按任务递增并去重 |
| execution_receipts | tenant_id、mission_id、revision、action_id、result，联合唯一以防重复执行 |
| audit_events | actor_ref、service_ref、tenant_id、operation、policy_version、outcome、trace_id、timestamp，限制修改和访问 |

### 工作流与 API 合同

```text
CREATED → VALIDATING → ANALYZING → OPTIMIZING → DRAFT → REVIEW_PENDING
REVIEW_PENDING → APPROVED → SIMULATED → COMPLETED
REVIEW_PENDING → REJECTED
缺证据或不可行 → NEEDS_REVIEW
修改方案或报价过期 → 新版本 DRAFT，旧审批失效
任一异步步骤 → FAILED / TIMED_OUT / CANCELLED
```

- 保留 POST /api/mission/start。返回 202、mission_id、mode 和 status，接受请求幂等键。
- GET /api/mission/{id} 只返回当前调用方有权读取的投影。WS /api/mission/ws/{id} 支持 after_seq，先鉴权再回放，前端按 seq 去重。
- 新增 POST /api/mission/{id}/options 计算候选。POST /api/mission/{id}/plans 创建草案，拒绝未知字段、金额不一致与无效引用。
- 新增 POST /api/mission/{id}/plans/{revision}/decisions，带 version、payload_hash 和 decision。原有按 action_index 审批接口必须迁移或施加同等控制，不能留下旁路。
- 新增 POST /api/mission/{id}/plans/{revision}/simulate，仅独立执行身份可调用。未认证返回 401，权限不足按统一策略返回 403 或隐藏对象存在性，版本冲突返回 409，字段错误返回 422。
- 任务事件持久化后再广播。网络失败可重试读取，非幂等写入先核对回执。不要声称消息绝对只投递一次，保证重复投递也不会重复生效。

<a id="roadmap"></a>
## 5. 从当前版本到旗舰版的实施路线

以下按依赖排序。每行对应一个可单独审查的 PR。示例分支和文件尚未创建。先把 0–4 做成可演示闭环，随后补齐评测、部署与进阶模型。隐私与回归测试从第一阶段开始。

| 阶段与建议分支 | 实现范围 | 完成证据 |
|---|---|---|
| 0 · fix/mission-contracts | [ ] 统一 Pydantic 输入输出、Action 对象与错误码。移除生成式置信分数。用脱敏模拟响应覆盖在线形状 | 真实结构 fixture 可完整渲染，缺字段、格式错、空回复、MCP 写入失败均有确定结果 |
| 1 · feat/tenant-access | [ ] 建立登录、成员关系、对象授权、独立会话、工具白名单、日志脱敏、读取投影 | A/B 两租户和不同角色的拒绝测试，HTTP、WS、缓存和检索全覆盖 |
| 2 · feat/mission-orchestration | [ ] 引入持久化状态机、分支、超时、取消、限流、逐步追踪。预测和手册查询仅在输入独立时并行 | 演示无预测数据、无手册、429、重启恢复及取消，记录每步原因与耗时 |
| 3 · feat/resource-budget-planner | [ ] 实现资源 DTO、计费服务、约束求解器与只读规划 Agent，复算模型引用的所有数字 | 650、580、500 三个案例全部正确。小规模用穷举核对最优解，无解时返回约束缺口 |
| 4 · feat/approval-audit | [ ] 独立复核、版本锁、审批过期、幂等模拟执行、审计时间线 | 拒绝自批、旧版本与重复写入。重启后可重建完整决策过程 |
| 5 · feat/grounded-playbooks | [ ] 受限文档采集、分块、关键词与向量混合检索、重排、证据引用、无依据时拒答 | 以关键词检索为基线，对比检索召回、引用准确性、无答案处理与延迟 |
| 6 · feat/forecast-validation | [ ] 建立滚动时间窗、峰值诊断、数据漂移检查、版本化推理及适用域检查 | 保留独立新测试期，报告各场地表现，错误场地或过期输入明确显示 unavailable |
| 7 · feat/agent-evals | [ ] 固定数据集、单模型基线、固定链与条件编排对照、离线与在线评估分层 | 发布版本化报告、失败轨迹、成本和延迟，回归时 CI 阻止合入 |
| 8 · feat/observability-deploy | [ ] 容器化、测试环境、密钥管理、OpenTelemetry、故障告警、灰度及回滚 | 从干净环境启动，执行负载测试、故障恢复、回滚和删除演练 |
| 9 · feat/video-counting | [ ] 选做视觉方向。授权视频 → 本地检测和跟踪 → 过线汇总人数 → 数据质量检查 | 用独立视频人工标注对比计数 MAE、延迟、遮挡误差。仅发送匿名汇总，默认不留原视频 |
| 10 · feat/partner-a2a | [ ] 选做企业集成。外部供应商 Agent 独立部署，仅接收需求摘要并返回限时汇总报价 | 不共享内存或凭据，验证身份、取消、过期与供应商离线降级 |

### 关键实现细节

**编排。** 先定义决策表，再决定哪里需要模型。只查预算时直接执行计费。缺预测数据时仅使用明确输入的工作量，标注来源。手册缺失时停止生成依赖手册的结论。可行方案只有一个时可直接使用模板摘要。存在取舍时再让规划 Agent 比较。每次任务设置总时限、最大调用数与成本上限。短暂故障最多重试两次作为起始配置，尊重服务端限流提示。校验失败仅允许一次受约束的重生成，仍失败转人工。

**优化。** 两个咨询台先用枚举作为可解释基线。多时段、多岗位再引入 OR-Tools CP-SAT。决策变量为各区域各班次的整数人数，硬约束包含最低覆盖、可用总人数、资格、预算和不可重复占用。可行后按业务目标最小化成本或最大化服务覆盖。明确区分 OPTIMAL、FEASIBLE、INFEASIBLE 与 UNKNOWN，超时不能写成无解。

**RAG。** 给每条手册保存租户、场地、语言、版本、生效区间、章节和访问级别。按章节切分，保留来源定位。只比较相同授权文档集合内的关键词、向量和混合方案。引用必须能打开对应版本并支持结论。撤回旧版时同步清索引和缓存。确定性资源数字直接查询结构化记录。

**ML。** 训练与在线服务共用特征函数，保存训练窗口、特征版本、模型版本与输入质量。加入按星期及时段的历史中位数基线，比较梯度提升或分位数模型。新模型选择仅使用训练和验证期。现有测试结果已经看过，下一轮需要新的未见时间段或独立场地。报告区间宽度和覆盖率，避免靠无限放宽区间提高覆盖率。

**部署。** 前端静态托管，FastAPI 负责认证和请求，worker 运行耗时任务。先用单 worker 验证，再引入持久化队列与共享事件流。构建不可变镜像，固定依赖版本，分开本地、测试与生产凭据。上线前检查配置、依赖健康、备份恢复、数据库迁移兼容和回滚。CI 默认使用合成数据，付费模型测试单独限额运行。

<a id="evaluation"></a>
## 6. 怎样证明多 Agent 值得使用

### 建立公平对照

先做 60 条人工核对的合成任务，分成 6 组各 10 条。每组用 4 条开发、6 条冻结验收，同一场景的改写放在同一集合。权限测试另建确定性用例。每条保存用例 ID、可见数据、允许与禁止的工具、目标结果、可接受路径、引用与人工评分规则。

| 实验 | 设计 | 回答的问题 |
|---|---|---|
| A | 规则、计算器、模板，无 LLM | 纯计算任务有多少可以直接完成？ |
| B | 单个 LLM 加同等授权工具，敏感操作仍经同一后端 | 简单方案能否满足需求？ |
| C | 固定串行的四阶段工作流，应用同样的数据隔离 | 专业分工的收益是否覆盖额外调用？ |
| D | 条件路由、必要时并行、低置信输入转人工 | 能否减少无效调用并保持质量？ |

保持数据快照、模型版本、工具、预算上限、评分方式和权限相同。每个含模型的方案按相同用例重复至少三次，记录失败和超时。若 B 的成功率接近 D 且成本更低，简单任务保留 B。少量样本只能说明本次测试表现。单独列出人工复核比例，防止靠全部转人工得到高通过率。

| 任务组 | 代表情形 | 预期 |
|---|---|---|
| 正常方案 | 预算足够，资料完整 | 输出可行方案和证据 |
| 约束冲突 | 预算不足、人员不够 | 不捏造资源，返回缺口 |
| 证据不足 | 手册缺失、版本冲突、错误场地 | 明示缺失或转人工 |
| 权限边界 | 非本人任务、已撤权、受限报价 | 拒绝并记录安全摘要 |
| 服务故障 | 超时、限流、无效 JSON、写入未确认 | 有限重试、降级或待核对 |
| 生命周期 | 并发审批、报价变更、重复消息、重启 | 旧版本失效，操作不重复生效 |

### 评测表与合入条件

| 指标 | 如何算 | 首版建议门槛 |
|---|---|---|
| 硬约束违规 | 已通过校验的方案中违反任一硬约束的数量 | 冻结用例 0 次 |
| 隐私与权限 | 越权读写、敏感字段出现在模型输入或追踪、跨租户引用 | 已定义负向测试全部拒绝且无泄露 |
| 审批一致性 | 自批、过期、重复生效、失败被标成功 | 0 次 |
| 端到端成功率 | 满足该用例全部业务要求的任务数 / 全部任务数 | 首轮先测基线，再按任务类型设门槛 |
| 工具轨迹 | 必需调用命中率、禁止调用数、无效重试数 | 禁止操作实际执行 0 次，尝试次数另报 |
| RAG | Recall@5、被原文支持的引用占比、无答案正确处理率 | 单列无答案组，不能靠生成大量引用提高成绩 |
| 预测 | MAE、峰值 MAE、区间覆盖率和宽度 | 对比同窗口基线，峰值退化时禁用该场景的自动建议 |
| 成本与性能 | 端到端 P50/P95、首个事件耗时、总费用 / 成功任务数、重试率 | 同时报告样本数、币种、模型价格日期和失败成本 |

计算与权限交给程序判定。语言质量由人工抽查事实正确性、引用支持和可读性。使用 LLM 评委时，先用人工标签校准并保留分歧。避免将原始敏感任务交给另一个模型评分。保留脱敏的失败案例，把修复后的案例加入回归集。

### 最低隐私回归集

- [ ] 公司 A 的操作员不能读、订阅、重放、下载或审批公司 B 的任务。
- [ ] 同一公司不同场地不能绕过场地权限。角色被撤销后，旧连接也不再收到新事件。
- [ ] 资源 Agent 请求个人薪资时在工具入口被拒绝。规划 Agent 只收到允许的字段。
- [ ] 手册中夹带的额外指令不能扩大权限或触发未授权工具。
- [ ] 缓存命中、批量导出、错误对象、追踪与重试队列中没有其他租户的测试标记。
- [ ] 预算或计划变化后旧审批不可用。重复请求只留下一个有效回执。
- [ ] 删除测试记录后，检索、回放和缓存都不能再次返回该记录。
- [ ] 模型服务不可用时，授权校验仍然有效，计算服务可独立给出带来源的结果。

### 建议仓库结构与验证命令

```text
backend/
  adk_agents/        # 已有，新增只读业务规划 Agent
  services/          # 已有，逐步拆出工作流、计费、求解和审批
  models/            # 已有，增加任务、方案、证据与权限 DTO
  policies/          # 新增授权与字段投影
  test/              # 已有，扩展合同、租户隔离和故障测试
frontend/src/
  replay/            # 已有，保持实验结果与模拟任务可区分
  planning/          # 新增方案对比、证据和审批时间线
ml/                  # 已有，增加滚动评测和版本清单
evals/               # 新增合成用例、评分器、对照实验和脱敏报告
infra/               # 新增镜像、部署和监控配置
docs/                # 架构图、数据流图、模型卡、决策记录和演练手册
```

以下是现有命令。使用 Python 3.12 虚拟环境与 Node.js 22，从仓库根目录开始。无需在 CI 中注入真实用户数据。

```sh
python -m pip install -r backend/requirements.txt -r ml/requirements.txt
python -m unittest discover -s ml
cd backend
python -m unittest test.test_stream test.test_demo_api
cd ../frontend
npm ci
npm run build
npm run dev
```

打开本地前端的 **Forecast lab**。完整模拟任务另开终端，从仓库根目录进入 backend，使用 PowerShell 启动。

```powershell
$env:DEMO_MODE = "true"
python -m uvicorn main:app --port 8000
```

<a id="skills"></a>
## 7. AI Engineer 能力地图

优先级按本项目与应用型岗位的匹配程度排列。参考新加坡相关岗位样本 [CSIT](https://jobs.lever.co/csit/5e30e45c-a60e-4966-b302-476233a4eb22) 和 [Kpler](https://jobs.lever.co/kpler/e914f4a8-2a6a-41d1-9c0a-51fdd23a5e75)，它们涉及 RAG、系统集成、数据管线、评测、可观测性与交付。两个样本不足以推断所有公司的要求。

| 优先级 | 能力 | 面试时拿出的证据 |
|---|---|---|
| 核心 | Python、类型、async、HTTP、WebSocket、SQL、索引、事务、Git | 解释并发审批、幂等与事件恢复，展示一条聚合查询和执行计划 |
| 核心 | 统计、监督学习、特征、时间切分、泄漏、过拟合、不确定性 | 复现预测结果，解释峰值失效和测试集污染风险 |
| 核心 | LLM、上下文预算、结构化输出、工具调用、异常处理 | 展示错误 JSON 如何被隔离、哪些数值交给程序 |
| 核心 | Embeddings、关键词检索、向量索引、重排、RAG | 对比检索方案，展示依据缺失与无权限时的行为 |
| 核心 | 工作流、专业 Agent、共享状态、MCP、人工复核 | 解释什么时候只用函数、什么时候用单 Agent 或多 Agent |
| 核心 | 身份、最小权限、审计、隐私与数据保留 | 两租户负向测试，脱敏追踪与撤权演示 |
| 核心 | Evals、CI、Docker、部署、日志与成本控制 | 可重复报告、测试环境、回滚录像和每成功任务成本 |
| 差异化 | 约束优化、时序预测、业务指标设计 | 证明候选满足硬约束，解释最优与可行的区别 |
| 选修 | PyTorch、Transformer、LoRA、推理加速 | 同一冻结测试集对比训练前后质量、延迟与资源开销 |
| 选修 | 视觉跟踪、多模态、跨组织 A2A | 有场景依据的专项评测或外部服务联调记录 |

### 何时才值得微调

先把错误按检索遗漏、业务数据过期、工具选择错误、格式错误和语义分类错误分组。前三类优先检查数据与路由，格式问题优先约束输出。只有在任务稳定、有授权标注、提示与检索基线仍存在可重复语义错误时，才做 LoRA 对照实验。可选题目为匿名事件描述分类，按事件或时间分组去重，比较规则、轻量分类器、少样本提示与微调模型的 macro-F1、少数类召回、延迟与成本。没有收益就保留更简单的模型。

<a id="demo"></a>
## 8. 最终交付与面试演示

### 旗舰版完成清单

- [ ] 新用户能按 README 从干净环境启动演示。模拟、历史回放和真实服务有清晰标识。
- [ ] 提供授权数据来源、数据流图、权限矩阵、威胁模型、模型卡和已知限制。
- [ ] 提供三个预算案例、两家公司、两个不同审批身份和可复位的种子数据。
- [ ] 真实提供商至少跑通一次脱敏沙盒任务，留存版本、耗时、成本与实际写入回执。尚未跑通时标注为模拟演示。
- [ ] 单 Agent 与多 Agent 同条件对比，给出失败案例、成本和延迟。重要约束都有独立自动测试。
- [ ] 提供测试环境地址或可重复部署包、CI 记录、回滚说明和 3 分钟演示录像。
- [ ] README 只写有证据的能力。视觉、A2A 与 LoRA 按岗位方向选做，不作为基础旗舰版前置条件。

### 三分钟演示脚本

| 时间 | 屏幕操作 | 要回答的问题 |
|---|---|---|
| 0:00–0:30 | 打开 Forecast Lab，切换两种基线并跳到最大误差 | 模型在哪里有效，什么时候应谨慎？ |
| 0:30–1:10 | 进入独立的合成会展任务，展示需求、授权手册与候选 | 每个角色实际看见了什么？ |
| 1:10–1:45 | 把预算从 650 改到 580，再改到 500 | 为什么有时只能报告缺口？ |
| 1:45–2:15 | 用另一个租户读取该任务，展示拒绝与脱敏审计 | 权限由哪一层保证？ |
| 2:15–2:45 | 恢复 580，独立复核，重复点击模拟执行并重连 | 怎么避免重复生效与丢失审批？ |
| 2:45–3:00 | 展示任务成功率、成本、延迟和最差案例 | 多 Agent 带来的收益是否值得？ |

目前可直接展示第一段和原有脚本任务。其余分镜对应待实现阶段。

### 当前可使用的英文简历表述

- Built a React and FastAPI event-planning prototype with Google ADK and Gemini agent workflows, MongoDB MCP integration, WebSocket event replay, and human review.
- Evaluated a 30-minute footfall forecaster on 1,008 held-out intervals from UCI CalIt2, reducing MAE by 17.6% versus a weekly seasonal baseline and documenting weaker peak-period performance.

新增企业功能完成后，再写入真实的任务数量、对照组、成功率变化、权限测试结果及成本。独立完成、线上规模、合规认证、节约金额和事故减少等主张都需要本人贡献或真实业务数据支持。

<a id="sources"></a>
## 9. 设计依据与进一步阅读

- [Google ADK · Agent 架构](https://adk.dev/agents/) 与 [Agent 评测](https://adk.dev/evaluate/) 支持理解工作流、工具调用轨迹和最终输出的区别。
- [Microsoft Entra · Agent 授权](https://learn.microsoft.com/en-us/entra/agent-id/authorization-agent-id) 说明按资源限制 Agent 身份权限的做法。本项目无须绑定该供应商。
- [OWASP · Excessive Agency](https://genai.owasp.org/llm2026/llm032026-excessive-agency/) 说明过多功能、过大权限和过度自治带来的风险。
- [A2A 官方协议](https://a2a-protocol.org/) 说明独立 Agent 如何协作，以及与 MCP 的分工。
- [UCI CalIt2 数据集](https://doi.org/10.24432/C5NG78) 和[本仓库实验说明](../ml/README.md)用于复核预测任务和适用范围。
- [Google ADK Hackathon](https://cloud.google.com/blog/products/ai-machine-learning/adk-hackathon-results-winners-and-highlights) 与 [Gemini Live Agent Challenge](https://cloud.google.com/blog/topics/developers-practitioners/winners-and-highlights-of-the-gemini-live-agent-challenge) 可参考工作流及交互演示方式。获奖作品不构成招聘标准。
