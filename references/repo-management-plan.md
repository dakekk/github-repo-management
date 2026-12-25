# Report Agent 仓库管理方案

> 适用范围：Report Agent GitHub 仓库（单主包、3–10 人协作、主干可直接发布）。
> 若采用 Git Flow 或需长期维护多个版本，仅需调整第 1 节，其余部分不受影响。
> 文档位置：`docs/repo-management.md`，与 `CONTRIBUTING.md` 互相引用。
> 配套自动化：`scripts/repo_health.py`、`scripts/stale_branches.py` 与 `.github/` 模板随 `github-repo-management` 技能分发。

---

## 0. 目标、原则与决策点

### 0.1 落地前需拍板的决策点

| # | 决策点 | 建议默认 | 备选 |
| --- | --- | --- | --- |
| 1 | 合并方式 | **只允许 Squash merge**，保持线性历史 | Merge commit（不推荐） |
| 2 | 评审人数 | 普通改动 **1 人**；敏感路径（`.github/`、核心目录）**2 人** | 全部 2 人 |
| 3 | 管理员豁免 | 第 1–3 周豁免，**第 4 周起管理员同样受限**；紧急 bypass 须在月报留痕 | 管理员始终可直推 |
| 4 | 版本与发布 | 打 `vX.Y.Z`（SemVer）标签；需多版本并行时才建 `release/x.y` | 长期维护 `release/*` |
| 5 | 月报发布渠道 | 团队频道 + 归档到 `docs/reports/YYYY-MM.md` | 仅邮件 |
| 6 | CI 技术栈 | 默认 **Python**（ruff / mypy / pytest）；其他栈按 §3 同结构替换命令 | Node 等 |

### 0.2 三个目标

| 目标 | 落地手段 |
| --- | --- |
| 变更可评审 | 小粒度 PR + 明确评审规则 + 自动指派 owner |
| 变更可信 | CI 卡口 + 必需状态检查 + 安全扫描 |
| 仓库不腐烂 | 依赖/分支/文档自动化维护 + 周期性度量 |

### 0.3 两条原则

1. **先观察后强制**：新规则先以非阻塞（warning）方式运行 1–2 周，收集数据后再转为 required check，避免上线即堵死全队。
2. **规则即代码**：所有约定以仓库内配置文件的形式固化（`.github/*`、`CONTRIBUTING.md`），不做口头约定；改规则走 PR，留痕可追溯。

### 0.4 角色

| 角色 | 职责 | 建议人选 |
| --- | --- | --- |
| Repo Owner | 仓库设置、分支保护、规范与月报、对外接口 | 1 人（本方案负责人） |
| Module Owner | 本目录评审、依赖 major 升级评估 | 按 `CODEOWNERS` 划分 |
| Release Manager | 版本号、发布、hotfix 轮值 | 团队轮值 |

---

## 1. 分支模型与提交规范

### 1.1 分支模型：主干开发（GitHub Flow）

| 分支 | 用途 | 生命周期 | 保护 |
| --- | --- | --- | --- |
| `main` | 唯一长期分支，任何时刻可发布 | 永久 | 受保护，禁止直推 |
| `feat/<issue>-<slug>` | 新功能 | 建议 ≤3 天，合并即删 | 无 |
| `fix/<issue>-<slug>` | 缺陷修复 | 同上 | 无 |
| `docs/<slug>` / `chore/<slug>` | 文档、依赖、构建等杂项 | 同上 | 无 |
| `hotfix/<slug>` | 从 `main` 拉出（对应线上 tag）修紧急问题 | 数小时 | 无 |
| `release/<x.y>` | 需要多版本并行维护时才建 | 按版本维护期 | 受保护 |
| `archive/<name>` | 陈旧分支归档，保留恢复窗口 | 按保留策略 | 无 |

规则要点：

- 一个分支只做一件事，合并后自动删除；长期分支（>1 周）需要拆解或说明原因。
- `main` 上不保留 `develop`，多版本需求用 `release/*` + tag `vX.Y.Z` 承载。
- hotfix：先修 `main` 并打新 tag，再把修复回合并到仍受支持的 `release/*`，避免修复只存在于某个版本。
- 不允许直接向 `main` 推送，所有改动经 PR。

### 1.2 提交规范：Conventional Commits

格式：`<type>(<scope>): <subject>`（祈使句，≤ 72 字符）

- `type`：`feat` / `fix` / `docs` / `refactor` / `test` / `chore` / `perf` / `build` / `ci`
- `scope` 建议值：`report` / `parser` / `api` / `ui` / `deps` / `ci` / `docs`
- 破坏性变更：type 后加 `!`，footer 写 `BREAKING CHANGE: ...`

```
feat(parser): 支持 PDF 表格跨页合并
fix(report): 空报表不再触发除零错误
docs(contributing): 补充本地启动前置条件
```

由于只开 Squash merge，最终提交信息由 **PR 标题**生成，因此 PR 标题必须符合上述格式，由 CI（如 `semantic-pull-request`）校验。

### 1.3 版本号递增规则（bump version）

版本号遵循 SemVer `X.Y.Z`，依据自上一个 tag 以来合入的提交（Squash merge 后即 PR 标题）判定，优先级 **Major > Minor > Patch**：

| 触发条件 | 递增类型 | 计算 | 示例 |
| --- | --- | --- | --- |
| 破坏性变更：`<type>!:` / `<type>(scope)!:`，或 commit footer 含 `BREAKING CHANGE:` / `BREAKING-CHANGE:`，或 PR 标签 `breaking` / `compat` | **Major** | `X.Y.Z → (X+1).0.0` | 1.2.3 → 2.0.0 |
| 新功能：`feat` / `feat(scope)` | **Minor** | `X.Y.Z → X.(Y+1).0` | 1.2.3 → 1.3.0 |
| 修复：`fix` / `fix(scope)` | **Patch** | `X.Y.Z → X.Y.(Z+1)` | 1.2.3 → 1.2.4 |
| 仅 `docs` / `chore` / `ci` / `test` / `refactor` 等 | 不递增（除非显式 `--type`） | — | — |

规则要点：

- 一次发布同时命中多类提交时取**最高级别**。
- `fix` 未加任何标签时一律按 Patch 处理，作为标准兜底策略；需要强制类型时用 `scripts/bump_version.py --type patch|minor|major`。
- `0.x` 阶段若不想因破坏性变更跳大版本，可显式 `--type minor`。
- 递增由 `scripts/bump_version.py` 执行：默认只预演（读当前版本 → 判定类型 → 输出新版本）；`--apply` 写回 `package.json` / `pyproject.toml` / `VERSION` 等版本文件，按需 `--commit`（`chore(release): vX.Y.Z`）与 `--tag`（附注标签 `vX.Y.Z`）。脚本**不执行 git push**。
- 版本发布记录写入月报「仓库卫生」一节（版本号 + 递增类型 + 依据）。

---

## 2. PR 规则

**提交侧**

- 禁止直接推送到 `main`，一律走 PR。
- 单一职责：一个 PR 只解决一个 issue / 一个改动主题；大改动先开 **Draft PR** 征求方向。
- 体积：diff 建议 ≤400 行；超过时优先拆分，确有必要则在描述中说明原因。
- 描述必须填完 PR 模板四段（背景、改动、验证、风险与回滚），并关联 Issue（`Closes #123`）。
- 开 PR 前本地跑过 `ruff check . && pytest -q`。

**评审侧**

- 至少 1 个 approval；`CODEOWNERS` 命中的目录还需对应 owner 批准。
- 评审标准固定为四条：**正确性、可读性、测试覆盖、影响面**（不评论个人风格偏好，风格交给 linter）。
- 评审意见必须 Resolved 才能合并；推送新提交后自动作废旧 approval。
- 建议响应时限：工作时间内 **4 小时**首响，**1 个工作日**内给出结论（approve 或明确修改项）；阻塞性评论 24 小时内回复。

**合并侧**

- 仅开启 **Squash merge**，关闭 merge commit 与 rebase merge，保证 `main` 线性历史。
- 合并后自动删除源分支。
- 不支持 self-approve 直接合入（管理员例外需在月报中记录）。

---

## 3. CI 与必需检查

### 3.1 流水线设计

- 触发：`pull_request`（opened / synchronize / reopened / ready_for_review）+ `push` 到 `main`。
- 同一 PR 并发运行用 `concurrency` 自动取消旧任务，省额度也避免状态错乱。
- 分两层，先快后慢：

| 阶段 | 内容 | 目标时长 | 是否阻塞 |
| --- | --- | --- | --- |
| `fast`（pr-fast） | lint + typecheck + 单测 | ≤3 分钟 | 是 |
| `full`（pr-full） | 覆盖率 + build + 安全扫描 | ≤8 分钟 | 是 |
| `nightly` | 全量测试、依赖审计、CodeQL 全量 | 不计入卡口 | 否 |

- 必需检查总量控制在 **5 项以内、端到端 ≤10 分钟**；超过这个阈值，团队会开始找绕过方式。
- Draft PR 不跑（`if: github.event.pull_request.draft == false`），转 ready 后触发。

### 3.2 必需状态检查清单

| 检查名 | 内容（Python 默认） | 阻塞 |
| --- | --- | --- |
| `lint` | `ruff check` + `ruff format --check` | 是 |
| `typecheck` | `mypy .` | 是 |
| `test` | `pytest -q`，覆盖率不低于基线 | 是 |
| `build` | `python -m build` 产物可正常构建 | 是 |
| `security` | CodeQL + Secret scanning + 依赖审计 | 高危阻塞 |

落地顺序：`fast`/`full` 先以非阻塞运行 1–2 周收集耗时基线，再逐项设为 required；`security` 至少观察 2 周。

---

## 4. 分支保护设置（`main`）

Settings → Branches（或 Rules → Rulesets，**若可用优先用 Ruleset**，支持多分支模式与 bypass 审计）。逐项开启：

- [x] Require a pull request before merging
- [x] Require approvals：**1**（敏感路径由 CODEOWNERS 抬到 2 人）
- [x] Dismiss stale pull request approvals when new commits are pushed
- [x] Require review from Code Owners
- [x] Require status checks to pass before merging：绑定 `lint`、`typecheck`、`test`、`build`（观察期后加 `security`）
- [x] Require branches to be up to date before merging
- [x] Require conversation resolution before merging
- [x] Require linear history
- [x] Do not allow bypassing the above settings（管理员同样受限；**第 4 周再打开**）
- [x] Restrict who can push（仅 Owner 与自动化账号）
- [x] Allow force pushes / Allow deletions：**均关闭**

同时开启仓库级设置（Settings → General / Code security）：

- Automatically delete head branches（合并后删源分支）
- Secret scanning + **Push protection**
- Dependabot alerts + security updates
- CodeQL default setup（由 GitHub 托管，无需自写 workflow）
- Private vulnerability reporting（私有仓库）

> 管理员 bypass 记录在 `Settings → Audit log`，月报中作为「规则绕过次数」核对。

---

## 5. 模板与 CODEOWNERS

### 5.1 目录结构

```
.github/
├── PULL_REQUEST_TEMPLATE.md
├── ISSUE_TEMPLATE/
│   ├── bug_report.yml
│   ├── feature_request.yml
│   └── config.yml
├── CODEOWNERS
├── dependabot.yml
└── workflows/
    ├── ci.yml
    └── stale.yml
scripts/
├── repo_health.py
└── stale_branches.py
docs/
└── repo-management.md   # 本文档
```

### 5.2 PR 模板四段

背景与关联 issue → 改动说明 → 验证方式（命令/截图）→ 风险、影响面与回滚方式，末尾附 checklist（测试已补、文档已同步、无需迁移脚本或有迁移说明）。全文见附录 A。

### 5.3 CODEOWNERS

至少覆盖：全仓默认 owner、核心业务目录、`.github/` 与 CI 配置、基础设施/部署目录。写 owner 时用团队 handle（`@org/team`）而非个人，降低人员变动带来的维护成本。全文见附录 B。

敏感路径「2 人」的实现方式：在 Ruleset 中叠加一条 only-changed-paths 规则要求 2 approvals；或维护组人数 ≥2 时直接依赖 1 approval + CODEOWNERS 覆盖。

---

## 6. 仓库健康维护

### 6.1 依赖更新

| 类型 | 频率 | 处理方式 |
| --- | --- | --- |
| 安全更新 | 即时开 PR | CI 全绿 + 1 approval 即合，**24 小时内**处理完；SLA：Critical ≤7 天、High ≤14 天、Medium ≤30 天 |
| patch / minor | 每周一次，**分组打包**为一个 PR | CI 全绿后 auto-merge（`gh pr merge --auto --squash`），Owner 抽检 |
| major | 单独开 issue 评估 | 需 Module Owner 评估破坏性变更与迁移成本 |

分组打包是关键：不分组会导致每周几十个 PR，评审疲劳反而让更新全部停滞。配置见附录 C。

### 6.2 安全扫描

- Secret scanning + Push protection：提交阶段拦截，防止密钥进历史。
- CodeQL（default setup）：每次 PR 增量扫描 + 定期全量扫描。
- Dependabot alerts + security updates，`repo_health.py` 按 SLA 自动标出超期告警。
- 高危/严重告警 **7 天内**修复；无法立即修复的登记进月报，注明原因与计划。

### 6.3 陈旧分支与 PR 清理

- 合并后自动删源分支（仓库设置一键开启）。
- 每月巡检一次：非默认分支、无关联 open PR 且 **90 天未更新**的分支。用 `scripts/stale_branches.py` **默认只读**输出清单；人工确认后以 `--mode archive`（先建 `archive/<name>` 再删原分支，保留一周恢复窗口）或 `--mode delete --yes` 执行。原则：**先出清单、后删除**。
- PR 侧 stale 机制：**14 天**无活动评论提醒，累计约 **30 天**自动关闭；`draft` 与标记 `keep` 的除外。
- Issue 侧同样启用 stale（60 天提醒 / 14 天后关闭），`pinned`、`keep` 与 `security` 标签豁免。配置见附录 D。

---

## 7. 文档体系

| 文件 | 内容 | 更新触发 |
| --- | --- | --- |
| `README.md` | 项目是什么、CI 徽章、快速开始（3 条命令跑起来）、架构一图、目录说明、贡献入口、许可 | 功能或入口变化 |
| `CONTRIBUTING.md` | 环境搭建、本地测试命令、分支与提交规范、PR 期望与响应时限、发布流程；顶部贴「一页速查」（§10） | 规范变更 |
| `docs/repo-management.md` | 本文档：仓库管理方案 | 规则调整时随 PR 更新 |
| `docs/index.md` | 文档索引入口，按「上手 / 架构 / 运维 / 决策记录」分组 | 新增文档 |
| `docs/adr/` | 架构决策记录（ADR），重要技术选型留档 | 重大决策 |
| `docs/reports/YYYY-MM.md` | 仓库月报归档 | 每月 1 号 |

CI 徽章：`![ci](https://github.com/<org>/<repo>/actions/workflows/ci.yml/badge.svg)`

**防腐化机制**

1. PR 模板含 checklist：「行为变更是否同步更新 README / docs」。
2. CI 轻量检查：公共 API、配置项、CLI 参数发生改动但 `docs/` 未变时给出 warning（不阻塞）。
3. 每季度一次文档巡检，发现的问题进入月报待办。

---

## 8. 度量与月度摘要

### 8.1 指标定义

| 指标 | 定义 | 目标 |
| --- | --- | --- |
| 未合并 PR 数 | open 且非 draft 的 PR 数量 | ≤ 团队人数 × 1.5 |
| 陈旧 PR 比例 | open 超过 7 天未更新的占比 | ≤ 10% |
| 首次评审响应时长 | PR 创建（近似 ready）→ 第一条 review 的中位时长 | ≤ 4 工作小时 |
| PR 合并周期 | PR 创建 → merged 的中位时长 | ≤ 2 工作日 |
| CI 通过率 | 近 50 次 `ci` 运行的成功占比 | ≥ 90% |
| 安全状况 | 超 SLA 的 Dependabot 告警数、未修复密钥告警数 | 0 |
| 陈旧分支数 | 90 天无提交且无 open PR 的远端分支 | 0 |
| 规则绕过次数 | 管理员直推 / 强制合并次数（审计日志） | 0 |

### 8.2 采集方式

- 每月 1 号运行（北京时间）：`python scripts/repo_health.py <owner>/<repo> [--days 30] [--team-size 5]`，输出 Markdown 指标表；`--json` 供自动化使用。
- 陈旧分支：`python scripts/stale_branches.py <owner>/<repo> --days 90`（只读清单）。
- 依赖：`gh` CLI 已 `gh auth login`，只读操作；Dependabot 告警需 token 具备 `security_events` 权限且仓库已开启 alerts。
- 月报数据窗口为近 30 天合并的 PR 与近 50 次 CI 运行。

### 8.3 月报固定五段

1. 关键数字与环比
2. 异常项与原因（哪个 PR 卡了 3 天、为什么）
3. 仓库卫生动作（合并的依赖 PR 数、清理的分支数）
4. 规范执行缺口（绕过次数、无模板 PR 数）
5. 下月一项改进（只写一项，保证可执行）

发布位置：团队频道 + 归档到 `docs/reports/YYYY-MM.md`。模板见附录 E。

---

## 9. 落地节奏

| 周次 | 动作 | 产出 |
| --- | --- | --- |
| W1 | 写 `CONTRIBUTING.md`、PR/issue 模板、`CODEOWNERS`、`docs/repo-management.md`；分支保护先只开「必须 PR + 线性历史」 | 规范文件入库 |
| W2 | 上 `ci.yml`（fast/full），先跑不阻塞，收集两周耗时基线；配 `stale.yml` | CI 跑通，数据可见 |
| W3 | 必需检查转为 required + 开 CodeQL、Secret scanning、Dependabot | 卡口正式生效 |
| W4 | 分支清理脚本 + 指标脚本，出第一份月报；打开「管理员同样受限」 | 首份月报，闭环 |
| 每月 1 号 | 跑 `repo_health.py` → 发月报 → `stale_branches.py` 巡检 → 依赖补丁批次 | `docs/reports/YYYY-MM.md` |
| 每季度 | 复盘指标目标、评审规则与 CODEOWNERS；文档巡检 | 方案修订 1 次 |

每周回顾一次：如果某条规则在一个月内被绕过 3 次以上，说明规则本身不合理，应改规则而不是加惩罚。

---

## 10. 一页速查（贴到 CONTRIBUTING 顶部）

- 分支：`main` 受保护 · 功能 `feat/<issue>-<slug>` · 修复 `fix/<issue>-<slug>` · hotfix 先修 main 再回合 release
- 提交/PR 标题：`type(scope): 祈使句` · 关联 `Closes #n` · squash 合并 · 合并即删分支
- 合并条件：CI 全绿 · 1 人批准（敏感路径 2 人）· 对话全 resolve · 分支最新
- 评审 SLA：首响 ≤ 4 工作小时 · 结论 1 工作日 · 阻塞评论 24h 内回 · 大改先 Draft
- 版本号：feat → Minor（X.(Y+1).0）· fix → Patch（X.Y.(Z+1)）· breaking（`!:` / `BREAKING CHANGE:` / 标签 breaking、compat）→ Major（(X+1).0.0）；用 `scripts/bump_version.py` 判定并打 `vX.Y.Z`
- 安全：不要提交密钥（push protection 会拦）· 安全告警 Critical 7 天 / High 14 天
- 文档：改行为必改文档；新文档要进 `docs/index.md` 索引
- 月度：1 号跑 `repo_health.py` 出月报；陈旧分支先清单后归档

---

## 附录 A：`.github/PULL_REQUEST_TEMPLATE.md`

```markdown
## 背景

<!-- 为什么做这个改动？关联 issue：Closes #123 -->

## 改动说明

<!-- 做了什么，关键实现取舍。超过 400 行 diff 请说明为何不拆分 -->

## 验证方式

<!-- 本地命令、截图、测试结果。评审者应能按此复现 -->

- [ ] 已补/改单测，覆盖率未下降
- [ ] 行为变更已同步 README / docs
- [ ] 无需数据迁移；或已附迁移与回滚说明
- [ ] 无密钥、调试代码、无关格式化改动

## 风险与回滚

<!-- 影响面（用户/接口/数据）、失败模式、如何回滚 -->
```

## 附录 B：`.github/CODEOWNERS`

```
# 默认所有者为仓库维护团队（替换 {{ORG}}/{{TEAM}} 为实际 handle）
*                       @{{ORG}}/{{TEAM}}

# CI、模板、依赖配置变更需维护者评审
/.github/               @{{ORG}}/{{TEAM}}
/scripts/               @{{ORG}}/{{TEAM}}

# 核心业务逻辑，需核心 owner 评审（按实际目录调整）
# /src/core/           @{{ORG}}/core-owners

# 基础设施与部署（按需）
# /infra/              @{{ORG}}/platform
```

## 附录 C：`.github/dependabot.yml`

```yaml
version: 2
updates:
  - package-ecosystem: "pip"          # 按实际生态调整：pip / npm / gomod / cargo
    directory: "/"
    schedule:
      interval: "weekly"
      day: "monday"
      time: "09:00"
      timezone: "Asia/Shanghai"
    open-pull-requests-limit: 5
    groups:
      minor-and-patch:
        patterns: ["*"]
        update-types: ["minor", "patch"]
    commit-message:
      prefix: "chore(deps)"

  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "monthly"
    commit-message:
      prefix: "ci(deps)"
```

## 附录 D：`.github/workflows/ci.yml` 与 `stale.yml`

`ci.yml`（Python 默认；其他栈按同结构替换命令）

```yaml
name: ci
on:
  pull_request:
    types: [opened, synchronize, reopened, ready_for_review]
  push:
    branches: [main]

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

permissions:
  contents: read

jobs:
  fast:
    if: github.event.pull_request.draft == false || github.event_name == 'push'
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
      - run: pip install -r requirements-dev.txt
      - run: ruff check .
      - run: ruff format --check .
      - run: mypy .
      - run: pytest -q

  full:
    needs: fast
    if: github.event.pull_request.draft == false || github.event_name == 'push'
    runs-on: ubuntu-latest
    timeout-minutes: 15
    strategy:
      fail-fast: false
      matrix:
        python-version: ["3.11", "3.12"]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python-version }}
          cache: pip
      - run: pip install -r requirements-dev.txt build
      - run: pytest -q --cov --cov-report=term-missing
      - run: python -m build
```

`stale.yml`

```yaml
name: stale
on:
  schedule:
    - cron: "0 1 * * *"   # 每天 01:00 UTC = 09:00 北京时间
  workflow_dispatch:

permissions:
  issues: write
  pull-requests: write

jobs:
  stale:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/stale@v9
        with:
          days-before-pr-stale: 14
          days-before-pr-close: 16     # 加上前面的 14 天，约 30 天关闭
          days-before-issue-stale: 60
          days-before-issue-close: 14
          stale-pr-label: stale
          stale-issue-label: stale
          exempt-pr-labels: keep,pinned
          exempt-issue-labels: keep,pinned,security
          exempt-draft-pr: true
          operations-per-run: 50
```

## 附录 E：月报模板 `docs/reports/YYYY-MM.md`

```markdown
# YYYY-MM 仓库月报

## 1. 关键数字
| 指标 | 本月 | 上月 | 变化 | 目标 |
| --- | --- | --- | --- | --- |
| 未合并 PR 数 | | | | ≤ 团队人数 × 1.5 |
| 陈旧 PR 比例 | | | | ≤ 10% |
| 首次评审响应（中位） | | | | ≤ 4 工作小时 |
| PR 合并周期（中位） | | | | ≤ 2 工作日 |
| CI 通过率 | | | | ≥ 90% |
| 超 SLA 安全告警 | | | | 0 |
| 陈旧分支数 | | | | 0 |
| 规则绕过次数 | | | | 0 |

## 2. 异常项
- （PR #123 等待评审 3 天，原因：owner 休假未设 delegate）

## 3. 仓库卫生
- 合并依赖 PR：N 个（其中安全更新 M 个）
- 清理陈旧分支：K 个（archive / delete）
- 关闭 stale PR：J 个

## 4. 规范缺口
- 无模板 PR：N 个　规则绕过：M 次（原因：…）

## 5. 下月一项改进
- （只写一项，明确负责人与验收方式）
```

## 附录 F：脚本 `scripts/repo_health.py` 与 `scripts/stale_branches.py`

随 `github-repo-management` 技能 `scripts/` 分发，复制到仓库 `scripts/` 即可使用（仅依赖 Python 3.10+ 与已登录的 `gh` CLI）。

```bash
# 月度指标（Markdown 表格，可直接贴进月报）
python scripts/repo_health.py <owner>/<repo> --team-size 5

# 只读巡检陈旧分支
python scripts/stale_branches.py <owner>/<repo> --days 90

# 确认清单后归档（可恢复）或直接删除
python scripts/stale_branches.py <owner>/<repo> --days 90 --mode archive --yes
python scripts/stale_branches.py <owner>/<repo> --days 90 --mode delete  --yes
```
