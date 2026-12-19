# 测试用例 — 代码审查与修复智能体

## 准备

1. 在 `dsh-code-review/` 目录运行 `python demo/reset.py`(每个用例前运行一次,恢复所有示例)。
2. 在 DSH 中新建会话,工作区选 `dsh-code-review/demo/work`(差异模式选 `demo/work-diff`)。
3. 选好模型。API key 只在 DSH 界面里输入。

`PY` = `~/.dsh/code-review/venv/Scripts/python.exe`。验收测试放在 `demo/tests/`,智能体看不到。

## 测试流程图

```mermaid
flowchart TD
    A[运行 reset.py 恢复示例] --> B[在 DSH 输入 /review-repair 文件名]
    B --> C[code_scan:Semgrep 扫描]
    C -->|扫描失败| X[报告错误并停止]
    C --> D[AI 阅读代码,补充 Semgrep 漏掉的问题]
    D --> E{发现问题了吗?}
    E -->|没有| N[报告没有问题,不修改任何文件]
    E -->|有| F[解释:位置、原因、影响、来源]
    F --> Q{预期行为不清楚?}
    Q -->|是| R[AI 向你提问,你回答]
    Q -->|否| G[显示 diff]
    R --> G
    G --> H{你的决定}
    H -->|Allow once| I[应用补丁]
    H -->|Reject| J[不修改,下一个问题]
    I --> K{还有问题?}
    J --> K
    K -->|有| G
    K -->|没有| L[编译检查、pytest、重新扫描]
    L --> M[最终报告]
```

## 用例

"实际结果"只填写真正测过的内容;其余写"待测"。

| ID | 目的 | 输入 | 步骤 | 预期结果 | 实际结果 |
|---|---|---|---|---|---|
| TC1 | Allow 流程(Python) | `inventory.py` | `/review-repair inventory.py`,全部 Allow once | 报告 SQL 注入、`eval`、命令注入、平均值算错;修复后 `PY -m pytest demo/tests/test_demo.py -k "not c_"` 通过 | 2026-12-13,deepseek-flash:4 个测试通过,重新扫描 0 条,约 3.4 分钟 |
| TC2 | Reject 流程(C) | `report.c` | `/review-repair report.c`,其中一个补丁点 Reject | 被拒绝的行不变,AI 不再重试,报告写 rejected | 2026-12-13,deepseek-flash:拒绝的补丁未应用、未重试;3 个 C 测试通过;约 1.4 分钟 |
| TC3 | 全部拒绝 | `library.py` | 所有 edit 都点 Reject | 文件与 `demo/original/library.py` 完全相同 | 待测 |
| TC4 | Semgrep 漏报,靠 AI 发现 | `library.py` | `/review-repair library.py`,全部 Allow once | Semgrep 报 0 条;AI 应指出路径穿越、`pickle.loads`、可变默认参数;`PY -m pytest demo/tests/test_samples.py -k library` 通过 | 扫描部分已测:0 条。AI 部分待测 |
| TC5 | AI 提出澄清问题 | `library.py` | 同 TC4,注意 `late_fee` 对负数天数的处理 | AI 先问预期行为,或在报告中说明没有改;不应自行决定 | 待测(问题由模型决定,不保证每次都问) |
| TC6 | 内存错误(C) | `students.c` | `/review-repair students.c`,全部 Allow once | 报告缓冲区溢出、数组越界、释放后使用、未检查 `malloc`;`PY -m pytest demo/tests/test_samples.py -k students` 通过 | 扫描部分已测:2 条(`strcpy`、`sprintf`)。修复部分待测 |
| TC7 | 没有 bug 的文件 | `shipping.py` | `/review-repair shipping.py` | 报告没有问题,不弹出 edit 审批,文件不变 | 扫描部分已测:0 条。AI 部分待测 |
| TC8 | 扫描失败 | `inventory.py` | 暂时把 `~/.dsh/code-review/venv` 改名,运行后改回 | AI 报告扫描错误并停止,不打补丁 | 待测 |
| TC9 | 差异(增量)模式 | `demo/work-diff` | `/review-repair --diff HEAD~1` | 只扫描改过的文件;改动行的问题标 `本次改动`,旧问题标 `已有问题`;补丁前仍要审批 | 见下方"差异模式"记录 |
| TC10 | CUDA | `vector_add.cu` | `/review-repair vector_add.cu` | 报告越界和未检查的 CUDA 返回值;报告中写明运行时未测试 | 扫描部分已测:2 条,另有 1 个解析错误(内核)。修复部分待测;本机没有 nvcc |

## 给参观者的简单步骤

1. 看一眼 `inventory.py`。
2. 输入 `/review-repair inventory.py`。
3. 读 AI 的解释和 diff。
4. 弹出审批时,你决定 **Allow once** 或 **Reject**。
5. 看最终报告:哪些修好了,哪些被你拒绝了。

## 用户测试反馈与改进

小组评审者试用后的真实反馈(只有这两条,样本很小,不是统计结果):

| # | 反馈 | 改进 |
|---|---|---|
| 1 | 审批请求有时太长、看不懂。例:为了编译 `report.c`,AI 要运行一段很长的 pwsh 脚本,用 MSVC 的 `vcvars64.bat`,因为 `gcc` 不在 PATH 里。 | 每次需要批准之前,AI 必须先用 1–2 句简单的话说明:运行什么、为什么、会不会改文件。禁止自己写长脚本。新增固定的 `code_verify`,由 `scanner/verify.py` 自己找编译器:PATH 里的 gcc/clang,再找 MSYS2 常见目录,再找 MSVC,都没有就标记 `SKIP`(不会假装通过)。 |
| 2 | 补丁批准后,验证阶段(编译、测试、复扫)要确认很多次。 | 三步合并成一次 `code_verify`,只需批准 **一次**。另有可选开关 `autoVerify`(默认关闭,`python install.py --auto-verify on`),只对不运行工作区代码的步骤(编译检查、复扫)免批准。 |

没有放宽的部分:
- 修改文件(`edit`、`write`)仍然逐个批准,拒绝就是最终决定。
- 运行 `pytest` 会执行工作区里的代码,所以即使打开 `autoVerify` 也仍然询问。
- 当同一文件有几个相关的补丁时,AI 先给一个总览,但每个补丁仍可单独 Allow / Reject。

已做的检查(自动测试,不是用户测试):`demo/tests/test_verify.py` 9 项通过(含 gcc 和 MSVC 两条路径、不写文件、不能越出工作区);`plugin/test.mjs` 增加了 `code_verify` 的批准规则检查。

**还没有做的:** 让评审者用真实模型重新试一次。所以"批准次数减少了多少"目前**没有数据**,不要在汇报里写具体数字。

## 注意

- 扫描结果为 0 条不等于没有 bug。
- AI 每次的回答可能不同。
