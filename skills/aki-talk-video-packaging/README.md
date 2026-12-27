# 口播视频包装

给真人口播配图解和重点字幕。先看三版设计图，再审带原声的样片。确认后才做全片。

[看横竖屏演示](https://hcnuu1tvbvbb.feishu.cn/wiki/HKJkwcUSIi3HFikzgN4ctEqwnyb) · [审片流程](references/workflow.md)

## 安装

复制这段话，发给智能体。

```text
请把 https://github.com/akiai666/aki-ai-skills 里的 aki-talk-video-packaging 装到当前项目。只装这一个。装好后验证能否使用，缺什么依赖就告诉我。
```

<details>
<summary>手动安装与环境要求</summary>

在项目目录运行以下命令，或将本目录复制到项目的 `.agents/skills/` 下。

```sh
npx skills add akiai666/aki-ai-skills --skill aki-talk-video-packaging --agent codex --project
```

需要支持本地剪辑的智能体。脚本适用于 macOS、Linux 或 WSL。请安装 Python 3.9+、FFmpeg 8+ 和 ffprobe。FFmpeg 需包含 libx264 和 drawtext。

</details>

## 使用

把这句话发给智能体，附上你的口播视频，或贴上视频路径。

```text
$aki-talk-video-packaging 帮我包装一下这条口播视频。
```

<details>
<summary>参考片与横竖屏设置</summary>

开源版不含参考片。还没配置时，智能体会请你提供。

单独给参考片时，沿用它的画幅。想按时长自动选，就在本 Skill 下的 `assets/` 目录放好两条参考片。

| 完整口播时长 | 默认画幅 | 参照文件 |
| --- | --- | --- |
| 不超过 3 分钟 | 竖屏 9:16 | `portrait.mp4` |
| 超过 3 分钟 | 横屏 16:9 | `landscape.mp4` |

可以直接指定横屏或竖屏。确认后，全片沿用同一画幅。

</details>

## 分工

智能体配合本地工具制作图解、字幕和运镜。脚本检查画幅、记录审片进度、生成匿名 A/B 对照。盲评需要独立评审。最终交付视频、SRT 和可编辑工程。

请自备有权使用的素材。仓库不含人像、参考视频或字体。演示视频不属于代码许可范围。

在本目录运行 `python3 tests/test_review.py` 可用合成画面离线测试。
