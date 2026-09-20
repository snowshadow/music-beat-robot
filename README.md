# Beat Monitor · v0.3.0

手机播放音乐，Mac 麦克风收音，本地检测 beat。窗口显示最近 10 秒波形、拍点、BPM，以及「捕捉 → 稳定 → 重新捕捉」的过程。

## 启动

双击 `启动Beat检测.command`，选择 **MacBook Pro 麦克风**，点击「开始收音」，再用手机播放音乐。首次运行会加载模型；若系统询问麦克风权限，允许启动程序的终端访问即可。Mac 麦克风模式使用「标准」。

默认使用「自动电平」，无需先调手机音量或手动增益。界面同时显示原始电平、模型输入电平和实际增益；原始录音不被修改。输入削波时降低手机音量。点击「停止」后保留最后一屏，可以检查标记或重新开始。

## 虚拟形象跳舞

在检测窗口点击「打开舞蹈舞台」，浏览器会打开本机 3D 机器人。再点击检测窗口的「开始收音」，手机照常播放音乐。

- 捕捉阶段：真实拍点触发轻微律动，不自行持续跳舞。
- 稳态：已有舞蹈动画按 BPM 变速，用最近拍点平滑校正相位。
- 失锁、静音、停止或断连：收回舞蹈，回到待机。舞台可单独暂停动作，不影响检测。

模型使用开源 RobotExpressive（CC0），渲染使用 Three.js（MIT）。所有资源已放在项目内，运行时不用 CDN；浏览器只收到拍点、BPM 和状态，不收到音频。舞台只监听 `127.0.0.1`，地址每次启动自动分配。详见 [舞台说明](docs/AVATAR-v0.3.0.md)。

也可在本目录运行：

```sh
uv sync --locked
uv run --locked python -m beatdemo
# 启动时同时打开舞台
uv run --locked python -m beatdemo --avatar
```

需要 uv；Python 3.11 与依赖由项目独立环境管理。本机已安装完成。运行时不上传音频，不调用云端服务。

## 如何读界面

- **竖实线**：检测拍点在音频中的位置。悬停查看拍点时间、事件输出时间和滞后；右上指示灯在收到新事件时闪烁。
- **黄色／绿色／橙色状态带**：正在捕捉／稳定跟拍／重新捕捉；绿色虚线是实际确认进入稳态的时刻。
- **稳定进度**：连续 8 个拍间隔的偏差均在近期参考周期 ±10% 内才进入稳态。半速、倍速或固定偏移也可能稳定，不能把稳态当作准确率。

状态变化和逐拍事件自动保存在 `logs/*.jsonl`。只有勾选「保存验证录音」才会另外保存本地 WAV；日志和录音均不进入 Git。

## 验证与版本

```sh
uv run --locked pytest -q
uv run --locked python -m beatdemo --list-devices
uv run --locked python scripts/make_fixture.py
uv run --locked python -m beatdemo --file artifacts/drums-120.wav
```

文件回放也按真实时间逐块进入同一检测器，不使用未来音频。已知节拍的合成鼓点仅用于时间与功能验证，不代表真实歌曲准确率。当前结果见 [v0.2.0 优化记录](docs/OPTIMIZATION-v0.2.0.md)，历史结果见 [v0.1.0 验证](docs/VALIDATION.md)，确认的方案见 [PLAN.md](docs/PLAN.md)。

本目录为独立 Git 仓库，依赖锁定在 `uv.lock`，BeatNet 固定到具体提交。各版本用 Git 标签保留；当前只保存在本地，未创建远端仓库。更新后关闭旧窗口并重新启动，标题应显示 `v0.3.0`。CLIManager 的原有启动入口继续有效。

技术来源：[BeatNet](https://github.com/mjhydri/BeatNet)，[madmom](https://github.com/CPJKU/madmom)。本项目复用已安装的模型与算法；相关模型、库及其许可归各自作者所有。
