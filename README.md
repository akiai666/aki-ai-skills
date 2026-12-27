# 阿奇Aki 的 AI 技能库

我把日常使用的四个 AI 技能整理成了开源模板。

| 技能 | 用途 |
| --- | --- |
| [知识讲解动画](skills/aki-remotion-explainer)<br>`aki-remotion-explainer` | 用自己的卡通 IP 做讲解动画。附动作素材包、提示词和 Remotion 工程模板。 |
| [个人 IP 角色包](skills/aki-ip-character-pack/README.md)<br>`aki-ip-character-pack` | 上传照片或视频，生成写实和 3D 卡通两套角色。附多角度独立图片和离线 HTML 图库。 |
| [个人 IP 封面](skills/aki-ip-viral-cover/SKILL.md)<br>`aki-ip-viral-cover` | 输入一个标题，生成三版黑绿科技风的个人 IP 封面。 |
| [口播视频包装](skills/aki-talk-video-packaging)<br>`aki-talk-video-packaging` | 给真人口播配图解和字幕。先选设计，再审原声样片。 |

## 使用方法

每个技能都放在 `skills/<skill-name>/` 下。打开对应目录的 `SKILL.md`，按说明准备本地素材。

公开模板不含私人人像、个人风格参考素材、账号凭据或生成的草稿。

## 维护与同步

可以直接在本仓库修改技能。个人工作区会记录上次同步的公开仓库版本。

- **先改公开仓库**　推送后，在个人工作区运行 `pull-public`。
- **先改个人工作区**　在个人工作区运行 `publish-public`。若公开仓库中的同一文件在上次同步后也有改动，命令会拒绝覆盖。

## 许可证

[MIT](LICENSE)

[阿奇Aki · AI 资料大全](https://hcnuu1tvbvbb.feishu.cn/wiki/DLqtwVo2eimVKMkl3iQcIyN1nGf)
