---
name: github-repo-management
description: GitHub 仓库管理规范落地、健康巡检、月度报告与语义化版本号递增（bump version）。当用户要求规范化 GitHub 仓库（分支模型、PR 规则、CI 卡口、分支保护、PR/Issue 模板、CODEOWNERS、Dependabot、stale、文档体系）、生成仓库月报或健康度报告、巡检/清理陈旧分支，或需要根据提交判定/执行版本号升级（feat→minor、breaking→major、fix→patch）与打 tag 时使用。
---

# GitHub 仓库管理（规范落地 + 健康巡检 + 月报 + bump version）

## 概览

完整规范见 `references/repo-management-plan.md`（决策点、规则、阈值、附录）。四种工作模式：

- **模式 A**：把管理规范落地到目标仓库（复制模板 + 输出 GitHub 设置清单）
- **模式 B**：月度巡检与月报（指标 + 陈旧分支 + 月报归档）
- **模式 C**：版本号递增 bump version（判定 + 写版本文件 + 打 tag）
- **模式 D**：规则答疑

默认技术栈 **Python**（ruff / mypy / pytest / build）。目标仓库是其他栈（如 Node/TypeScript）时保留 job 结构，替换命令与依赖文件：`npm ci`、`npm run lint`、`npm run typecheck`、`npm test`、`npm run build`；Dependabot 生态用 `npm`；版本文件用 `package.json`。

## 前置检查

- 仓库用 `<owner>/<repo>` 表示；GitHub 相关脚本依赖 `gh` CLI 已登录（`gh auth status`）。
- 任何远端写操作（分支 archive/delete、改 GitHub 设置、git push）必须先展示计划并获用户确认。

## 模式 A：把管理规范落地到仓库

触发示例："给 Report Agent 仓库配好 CI 和分支保护"、"帮我规范化这个仓库"。

1. 确认参数（括号内为缺省，可直接用默认并说明）：`<owner>/<repo>`、维护团队 handle（`@org/team` 形式）、核心目录路径、CI 技术栈（Python）、团队人数（5）。
2. 将 `assets/` 复制到**目标仓库根目录**下：

| 源（本技能目录） | 目标路径 |
| --- | --- |
| `assets/ci.yml` | `.github/workflows/ci.yml` |
| `assets/stale.yml` | `.github/workflows/stale.yml` |
| `assets/dependabot.yml` | `.github/dependabot.yml` |
| `assets/PULL_REQUEST_TEMPLATE.md` | `.github/PULL_REQUEST_TEMPLATE.md` |
| `assets/ISSUE_TEMPLATE/*` | `.github/ISSUE_TEMPLATE/` |
| `assets/CODEOWNERS` | `.github/CODEOWNERS`（替换 `{{ORG}}`/`{{TEAM}}`，按实际改核心目录并取消注释） |
| `assets/quickref.md` | 追加到 `CONTRIBUTING.md` 顶部（无则新建，并补环境搭建/本地测试/发布流程） |
| `references/repo-management-plan.md` | `docs/repo-management.md` |
| `scripts/repo_health.py`、`scripts/stale_branches.py`、`scripts/bump_version.py` | `scripts/` |

3. 技术栈适配：
   - Python 未配置 mypy → 删除 `ci.yml` 中 `mypy .` 一行。
   - 非 Python → 按上面「概览」替换各 job 命令与 `dependabot.yml` 生态。
   - `ISSUE_TEMPLATE/config.yml` 中 `{{OWNER}}`/`{{REPO}}` 必须替换。
4. 输出「GitHub 设置清单」（文件覆盖不到、需在 Settings 点选或用户授权后 `gh api` 设置）：
   - **Rulesets / 分支保护（main）**：必须 PR；1 approval + dismiss stale + require Code Owners；required checks = `lint` `typecheck` `test` `build`（观察期后加 `security`）；分支需最新；conversation resolution；linear history；禁 force push / 删除；限制推送人；「Do not allow bypassing」**第 4 周再开**。
   - **合并选项**：仅 Allow squash merging；Automatically delete head branches。
   - **Code security**：Secret scanning + Push protection；Dependabot alerts + security updates；CodeQL default setup；Private vulnerability reporting（私有库）。
   - **落地节奏**：先观察后强制（参考方案 §9，W1–W4）。若用户要代为配置，用 `gh api` 改 Rulesets/仓库设置前先确认，且不得覆盖既有规则。
5. 交付时列出已写入文件与仍未替换的占位符；提醒按本规范提 PR 合入。

## 模式 B：月度巡检与月报

触发示例："出这个月的仓库健康月报"、"看看仓库健康度 / 清理陈旧分支"。

1. 采集指标：`python scripts/repo_health.py <owner>/<repo> --team-size <N>`（需要原始数据加 `--json`）。把输出表格填入月报「关键数字」；与 `docs/reports/` 上一份月报对比得到环比。
2. 陈旧分支巡检（只读）：`python scripts/stale_branches.py <owner>/<repo> --days 90`。把清单交给用户确认；**确认后**才执行 `--mode archive --yes`（推荐，可恢复）或 `--mode delete --yes`。
3. 补齐脚本拿不到的信息：
   - 规则绕过次数：Settings → Audit log（人工核对）
   - 无模板 PR 数：`gh pr list --repo <owner>/<repo> --state merged --limit 30 --json number,body`
   - 上月改进项是否完成
4. 用 `assets/monthly-report.md` 五段结构写月报，保存为目标仓库 `docs/reports/YYYY-MM.md`（月份按北京时间）。异常项必须写原因；「下月一项改进」只写一项，含负责人与验收方式。
5. 输出月报全文，提醒同步到团队频道。

## 模式 C：版本号递增（bump version）

触发示例："帮我升个版本 / bump version"、"根据这批提交判断版本号"。

### 规则（SemVer，优先级 Major > Minor > Patch）

| 触发（上一个 tag 至 HEAD 的提交） | 类型 | 计算 | 示例 |
| --- | --- | --- | --- |
| 破坏性变更：`<type>!:` / `<type>(scope)!:`，或 footer 含 `BREAKING CHANGE:` / `BREAKING-CHANGE:`，或 PR 标签 `breaking` / `compat` | **major** | `X.Y.Z → (X+1).0.0` | 1.2.3 → 2.0.0 |
| 新功能：`feat:` / `feat(scope):` | **minor** | `X.Y.Z → X.(Y+1).0` | 1.2.3 → 1.3.0 |
| 修复：`fix:` / `fix(scope):` | **patch** | `X.Y.Z → X.Y.(Z+1)` | 1.2.3 → 1.2.4 |
| 仅 `docs` / `chore` / `ci` / `test` / `refactor` 等 | 不递增 | — | 需显式 `--type` |

- 多种类型并存取最高级；`fix` 无特殊标签即按 patch（标准兜底）。
- Squash merge 下提交信息即 PR 标题，因此 PR 标题须符合 Conventional Commits 判定才准确。
- PR 带 `breaking`/`compat` 标签但标题未写 `!:` 时，人工用 `--type major` 指定，并在 PR 描述注明依据。
- `0.x` 阶段不想因破坏性变更跳大版本，可显式 `--type minor`。

### 执行

```bash
# 1) 预演：读当前版本 → 自动判定类型 → 输出新版本（不改文件）
python scripts/bump_version.py --repo .

# 2) 写入版本文件（自动探测 package.json / pyproject.toml / VERSION），提交并打附注标签
python scripts/bump_version.py --repo . --apply --commit --tag

# 3) 手动指定类型 / 只取 JSON 结果
python scripts/bump_version.py --repo . --type major --apply
python scripts/bump_version.py --repo . --json
```

- 当前版本优先级：`--current X.Y.Z` → 版本文件 → 最新 `v*` tag；判定范围为最新 `v*` tag 到 HEAD。
- `--file` 可重复指定要写的版本文件；脚本**不执行 git push**，确认后由用户执行 `git push origin <branch> --follow-tags`。
- 把「旧版本 → 新版本、类型、依据」写进月报「仓库卫生」一节的版本发布记录。

## 模式 D：规则答疑

阈值以 `references/repo-management-plan.md` 为准，常用：首响 ≤ 4 工作小时、评审结论 1 工作日、PR 合并周期 ≤ 2 工作日、CI 通过率 ≥ 90%、陈旧 PR 比例 ≤ 10%、未合并 PR ≤ 团队人数 × 1.5、安全告警 Critical 7 天 / High 14 天 / Medium 30 天、分支 90 天无活动巡检。

## 关键约束

- 巡检脚本默认只读；任何远端写操作先确认。
- 不伪造数据：脚本失败（gh 未登录、无 Dependabot 权限等）说明原因并标 `n/a`，不要猜数字。
- `CODEOWNERS`、`config.yml` 中的 `{{...}}` 占位符交付前全部替换。
- 时间口径统一北京时间（Asia/Shanghai），`YYYY-MM` 取当前北京时间月份。
- 项目若已有自定义规则，以项目现状为准做增量，不整仓覆盖。

## 资源

- `references/repo-management-plan.md` — 完整方案（决策点、规范、阈值、bump 规则、附录），按需查阅，不必整篇载入。
- `scripts/bump_version.py` — 按提交判定版本递增并写版本文件/提交/打 tag（默认预演）。
- `scripts/repo_health.py` — 指标采集（PR、评审响应、合并周期、CI 通过率、Dependabot SLA），输出 Markdown 表或 JSON。
- `scripts/stale_branches.py` — 陈旧分支巡检；`--mode archive/delete --yes` 执行清理。
- `assets/` — 可复制的 CI、stale、Dependabot、PR/Issue 模板、CODEOWNERS、月报模板、速查。
