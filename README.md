# 代码审查与修复智能体

一个基于 DSH(DeepSeek Harness)的智能体插件:用 Semgrep 和大模型审查代码,解释问题,**经过开发者批准后**才修改代码,并用测试和重新扫描来验证。

清华大学《系统创意设计》课程 · 第 2 组

> **English summary.** A code review and repair agent packaged as a DSH (DeepSeek Harness) plugin and skill. Semgrep plus an LLM find problems, every change needs the developer's Allow or Reject, and fixes are checked with tests and a re-scan. Python and C/C++ (CUDA is scan-only so far). Tested only on Windows. This is a course prototype, not a production tool.

## 功能

- **Semgrep + 大模型**:Semgrep 做规则扫描,大模型阅读代码,补充规则发现不了的问题。
- **人工审批**:每次修改文件或运行命令前都弹出确认(Allow / Reject)。扫描是只读的,不需要确认。
- **修复和验证**:逐个打补丁,然后用一次 `code_verify` 完成编译检查、运行测试(如果有)、重新扫描,只需批准一次。
- **最终报告**:每个问题的位置、原因、影响、来源、你的决定和结果,以及没有检查的部分。
- **两种模式**:全量审查,以及 `--diff` 增量审查(本地 git 仓库,只看改动,并附上调用者和被调用者)。
- **语言**:Python、C/C++、CUDA(CUDA 目前只做扫描)。

## 流程

```mermaid
flowchart LR
    A[扫描<br/>Semgrep] --> B[说明<br/>位置、原因、影响]
    B --> C{审批<br/>Allow / Reject}
    C -->|Allow| D[修复]
    C -->|Reject| E[不修改]
    D --> F[测试和复扫]
    E --> F
    F --> G[报告]
```

## 安装

需要:Windows、Python 3.10+、Node.js 24.9+、git、DSH(测试版本 0.2.2-rc.5)、网络。检查 C 代码时还需要 `gcc`。

1. 先打开一次 DSH,然后完全关闭(让它创建配置文件夹)。
   - 桌面版:打开 DeepSeek Harness 再退出。
   - 网页版:运行 `npx --yes @deepseek-ai/dsh@0.2.2-rc.5 web`,页面打开后按 Ctrl+C。
2. 安装(会自动创建虚拟环境并 `pip install semgrep pytest`):

```powershell
git clone <仓库地址>
cd <仓库文件夹>\dsh-code-review
python install.py
```

网页版请用 `python install.py --profile web`。

3. **自己**在 DSH 界面里输入 API key:Settings → Models。官方 DeepSeek 直接填 key;其他服务选 Add model provider → Custom model API。
   不要把 key 写进任何文件或提交到 git。

可选:`python install.py --auto-verify on` 让编译检查和复扫不再每次询问(默认关闭;修改文件和运行测试仍然询问)。

安装程序会在 `~/.dsh` 里放插件、扫描器和 Skill,并在当前配置里加一行插件条目(有备份)。它不读取也不写入 API key。

**注意**:审查的代码会发送给你选择的模型服务商。审批插件对该 DSH 配置下的所有工作区生效。

## 使用

在 DSH 里新建会话,选择要审查的文件夹,然后输入:

```text
/review-repair .
```

只审查改动:

```text
/review-repair --diff HEAD~1
```

## 演示

在 `dsh-code-review` 文件夹里:

```powershell
python demo\reset.py
```

恢复小示例(`demo\work`,以及两次提交的 `demo\work-diff`,可用于 `--diff`)。

```powershell
python demo\library\reset.py
```

在 `~\campus-library` 生成一个图书馆小项目(1 次提交),用于全量审查。

测试用例和给参观者的步骤见 [docs/test-cases.md](docs/test-cases.md)。

### 演示结果(如实记录)

图书馆项目:6 个文件、432 行(Python + C),我们自己放入了 5 个问题。2026-12-14 的一次运行(模型 deepseek-flash,3.4 分钟):

| 指标 | 结果 |
|---|---|
| 发现的问题 | 5 / 5 |
| 正确修复(隐藏测试) | 4 / 5(另 1 个是人工 Reject) |
| 误报 | 1(Semgrep 的误报,AI 没有识别出来,做了无害的改写) |

- 这 5 个问题都是 AI 读代码发现的,Semgrep 一个也没有发现。
- **这只是在我们自己写的项目上运行一次的结果,不代表准确率。**
- 为了保证演示公平,隐藏测试和答案没有放进仓库。所以图书馆项目的 `--diff` 模式和打分无法在克隆版本里运行。

## 用户测试反馈与改进

小组评审者的试用反馈(两条,样本很小):

1. **批准请求太长、看不懂**(例:为编译 `report.c` 运行很长的 pwsh + `vcvars64.bat` 脚本)→ AI 必须先用简单的话说明;新增固定的 `code_verify`,自己找 gcc / clang / MSVC。
2. **验证阶段要确认很多次** → 编译检查、测试、复扫合并成一次批准;可选的 `autoVerify`(默认关闭)。

修改文件仍然逐个批准;`pytest` 会运行工作区代码,所以始终询问。**还没有用真实模型重新做用户测试,没有"次数减少多少"的数据。** 详见 [docs/test-cases.md](docs/test-cases.md)。

## 现状和局限

- CUDA:只做了扫描,**没有编译和运行测试**(没有 nvcc)。
- 没有 GitHub PR 或 CI 集成;`--diff` 只支持本地 git 仓库。
- 只在 Windows 上测试过(DSH 桌面版和网页版)。Linux/macOS 未测试。
- 扫描结果为 0 不代表没有 bug;AI 可能漏报、误报,每次结果也可能不同。
- 问题来源标签由 AI 填写,偶尔会标错。

## 目录结构

```
dsh-code-review/
  install.py, install.ps1, install.sh   安装程序
  plugin/      DSH 插件:审批拦截和 code_scan 工具
  scanner/     scan.py(扫描)、verify.py(编译检查、测试、复扫)和 Semgrep 规则
  skill/       /review-repair 的流程说明
  demo/        示例、测试、图书馆项目
docs/          说明和测试用例
```

插件自检:安装时会自动运行 `plugin/test.mjs`。更详细的印尼语说明见 [docs/README.md](docs/README.md)。

## 许可证

本项目代码采用 [MIT License](LICENSE)。

## 第三方组件

- [Semgrep](https://github.com/semgrep/semgrep):LGPL-2.1,通过 pip 安装,本仓库不包含其代码。运行时下载的规则集有各自的许可条款。
- [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness):MIT,需自行安装。
- pytest:MIT,通过 pip 安装。

## 演示视频

链接:(待补充)
