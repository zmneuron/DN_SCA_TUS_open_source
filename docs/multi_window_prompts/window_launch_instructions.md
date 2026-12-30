# 三个窗口的启动指令

## 窗口一

打开新窗口后，粘贴：

```text
请完整执行 docs/multi_window_prompts/window_01_baseline_prompt.md。
先读取主窗口最新的 decision_status、final_audit、optimization_log、manifest 和运行进程。
只在 window_01_baseline 目录工作，不直接修改核心共享文件。
请实际运行必要的最小审查和复算，保存 receipt、日志、哈希和失败记录。
完成一个阶段后写入 window_01_to_main.md，并继续检查仍可能改变判断的问题。
```

## 窗口二

打开新窗口后，粘贴：

```text
请完整执行 docs/multi_window_prompts/window_02_sca_prompt.md。
先读取主窗口最新状态，以及窗口一已经写入的交接文件（如果存在）。
只在 window_02_sca 目录工作，不直接修改核心共享文件。
请实际运行竞争机制、四态交换、分群读出和不可辨识反例，保存 receipt、日志、哈希和失败记录。
完成一个阶段后写入 window_02_to_main.md，并继续检查仍可能改变判断的问题。
```

## 窗口三

打开新窗口后，粘贴：

```text
请完整执行 docs/multi_window_prompts/window_03_tus_prompt.md。
先读取主窗口最新状态，以及窗口一和窗口二已经写入的交接文件（如果存在）。
只在 window_03_tus 目录工作，不直接修改核心共享文件。
请实际运行 TUS 路线控制、双向 transfer、越界和 fail-closed 测试，保存 receipt、日志、哈希和失败记录。
完成一个阶段后写入 window_03_to_main.md，并继续检查仍可能改变判断的问题。
```

## 主窗口读取指令

三个窗口完成阶段后，在主窗口粘贴：

```text
请读取 docs/multi_window_prompts/README.md 和 multi_window/handoff/ 下的所有交接文件。
逐项核对版本、manifest SHA-256、证据等级、失败记录、测试结果和未决分歧。
不要按窗口数量裁决。只合并有明确依据、可独立复算、具备回滚方案且不升级科学证据等级的修改。
更新 coordination_status.md、optimization_log.md 和 final_audit.md。
```
