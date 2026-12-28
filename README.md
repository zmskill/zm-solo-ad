<div align="center">

<img src=".claude-plugin/icon.svg" width="62" height="62" alt="">

# 一个人的广告公司

**没有广告团队，也能给自己的产品拍广告。发一两张商品照片，从找卖点、想创意到制作成片，全交给 AI**

`zm-solo-ad` · [v1.2.0](VERSION) · [安装](#安装) · [第一条广告](#第一条广告) · [五支案例](#看看它怎么想创意) · [条款](LICENSE.md)

</div>

<p align="center">
<a href="skills/zm-solo-ad/assets/five-more.mp4"><img width="24%" src=".github/preview/five-more.jpg" alt="播放《再听五分钟。》，耳机套住闹钟"></a>
<a href="skills/zm-solo-ad/assets/snow.mp4"><img width="24%" src=".github/preview/snow.jpg" alt="播放《一卷雪》，橡皮在纸上擦出雪道"></a>
<a href="skills/zm-solo-ad/assets/cookie.mp4"><img width="24%" src=".github/preview/cookie.jpg" alt="播放《连牛奶都馋。》，牛奶追着咬饼干"></a>
<a href="skills/zm-solo-ad/assets/perfume.mp4"><img width="24%" src=".github/preview/perfume.jpg" alt="播放香水广告《巴黎，随身。》，车灯绕过香水瓶盖上的巴黎街角"></a>
</p>

<p align="center"><sub>点图看原片，记得开声音。还有一支 <a href="skills/zm-solo-ad/assets/sauce.mp4">老干妈《妈，再来一碗。》</a>。在 GitHub 文件页可下载。</sub></p>

**如果给每天早上叫你起床的闹钟戴上耳机，它还舍得叫你吗？**

[《再听五分钟。》](skills/zm-solo-ad/assets/five-more.mp4)从两张耳机随手拍开始。听到第 4 秒，耳垫压住铃铛。小锤又敲了一下，这次只剩一声闷响。几秒后，闹钟的脚跟着音乐动了起来。

在电脑上打开 **Codex 或 Claude**，发一两张商品照片，告诉它哪些地方不能改。它会先想几个不同的点子，挑出最值得拍的一个。开拍后先试最难的动作，再完成画面、音乐、音效和剪辑。你可以先听点子，也可以直接收一条有声音的 MP4。

**[v1.2.0 更新](https://github.com/zmskill/zm-solo-ad/releases/tag/v1.2.0)**　挑创意时，先看商品替顾客做到了什么。写片尾时，先试试只留下品牌和品名。现在也可以把拍好的片子发来，单独改一句广告语。

## 安装

**把下面这段话发给电脑上的 AI 助手（Agent），Codex 或 Claude 都可以。** 想让它直接在你的电脑上安装和出片，请用能读写本地文件、运行命令的 Codex 或 Claude Code。

```text
请帮我安装「一个人的广告公司」zm-solo-ad。仓库是 https://github.com/zmskill/zm-solo-ad ，技能在 skills/zm-solo-ad。只装到我正在使用的客户端，保留完整技能文件和条款。若已安装，先核对版本，别覆盖。如果不能操作本机，请告诉我适合当前客户端的安装方法。装好只检查环境，告诉我能做什么、缺什么。缺软件先问我，先别开拍。
```

**手里已经有 ZIP？** 按你用的客户端选一种。

- **Codex 或 Claude Code**　解压[完整仓库包](https://github.com/zmskill/zm-solo-ad/releases/download/v1.2.0/zm-solo-ad-v1.2.0.zip)，把文件夹拖进对话，说「请从这个文件夹安装 zm-solo-ad，只检查环境，先别开拍」。安装后新开对话。
- **Claude 网页或桌面端**　如果菜单里有「上传技能」，选择 [Claude 专用技能包](https://github.com/zmskill/zm-solo-ad/releases/download/v1.2.0/zm-solo-ad-claude-v1.2.0.zip)，保留 ZIP 格式。需要启用代码执行并有上传权限。上传会把技能和五支案例交给 Claude 处理。参阅 [Claude 技能使用说明](https://support.claude.com/en/articles/12512180-use-skills-in-claude)。

只想先听创意、看分镜，聊天就能开始。出片前让助手检查当前环境。Claude 聊天里的代码执行环境和你电脑上安装的 Blender 可能彼此隔离。

<details>
<summary>在 Codex 或 Claude Code 用命令行安装，或手动复制</summary>

第一次安装可用 [skills CLI](https://github.com/vercel-labs/skills)。以下版本需要 Node.js 22.20.0 或更高版本。只运行自己客户端对应的一条命令。

**Codex**

```sh
npx -y skills@1.12.1 add zmskill/zm-solo-ad -g -a codex --skill zm-solo-ad
```

**Claude Code**

```sh
npx -y skills@1.12.1 add zmskill/zm-solo-ad -g -a claude-code --skill zm-solo-ad
```

手动安装时，把 [skills/zm-solo-ad](skills/zm-solo-ad/) 整个文件夹复制到对应个人技能目录。已有同名目录或链接时先备份，不要覆盖。

| 客户端 | 安装后应能找到 | 新对话里调用 |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `~/.agents/skills/zm-solo-ad/SKILL.md` | `$zm-solo-ad` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/zm-solo-ad/SKILL.md` | `/zm-solo-ad` |

Windows 可从 `%USERPROFILE%` 打开个人目录，再进入对应子目录。

</details>

<details>
<summary>Claude Code 也可以用插件安装</summary>

如果已用上面的方式安装，跳过此项。用插件时在 Claude Code 里依次输入这三行。

```text
/plugin marketplace add zmskill/zm-solo-ad
/plugin install zm-ad@zm-solo-ad
/reload-plugins
```

装好后用 `/zm-ad:zm-solo-ad` 调用。详见 [Claude Code 插件安装说明](https://code.claude.com/docs/en/plugins/install)。

</details>

## 第一条广告

默认用音乐、环境声和动作声讲故事，不配旁白。你主动要求并提供或授权合适的配音工具时，才会配旁白。

新作和重新制作都会先试关键片段、查实帧，再看听同一条成片。试片单独保存。技术检查只能核对文件与制作记录，创意还要靠实际观看判断。

**第一张拍全貌，第二张拍细节。** 找个光线好的地方，把商品完整拍进画面。再补一张侧面、纹理、商标或最让你骄傲的细节。只有一张也能开始。

装好后，把照片和下面这句话一起发给 Codex 或 Claude。

```text
请用 zm-solo-ad 给这件商品做一条广告。我想让人看完就想试试。先告诉我最值得拍的一幕，等我说开拍再做。
```

| 你想怎么参与 | 可以直接说 |
| --- | --- |
| 1　直接收片 | 你来挑最好的点子，给我一条带声音的成片。 |
| 2　先听点子，第一次推荐 | 先让我听懂这个创意，喜欢我就说开拍。 |
| 3　一起当导演 | 创意、分镜、关键画面和动态小样，每一步都先给我看。 |

只想改文案，也可以说「帮我看看这支广告最后一句有没有必要。只给一个建议，先别改视频。」

你可以随时说「开头我就想划走」「挺好玩，可我不想买」或「就保留第 4 秒那一下」。想改现有广告，直接发原片和感受就够了。

**想少操心一点**，可以加一句「拍法也由你决定，不用再问我」。否则，导演建议实拍、沿用现有镜头、混合制作或其他非 Blender 拍法时，会先说清为什么、还要原创哪一幕，等你选择。安装软件、付费和把私人素材发送给其他服务都需要另行授权。

## 看看它怎么想创意

| 片子 | 最值得留意的一幕 |
| --- | --- |
| [耳机 · 再听五分钟。](skills/zm-solo-ad/assets/five-more.mp4)　13.00 秒 | 铃铛还是那个铃铛，为什么第二声变了？[看逐镜复盘](skills/zm-solo-ad/references/case-050.md) |
| [香水 · 巴黎，随身。](skills/zm-solo-ad/assets/perfume.mp4)　12.43 秒 | 车灯沿着巴黎街角转弯。镜头一拉远，街角成了香水瓶盖的切面。 |
| [老干妈 · 妈，再来一碗。](skills/zm-solo-ad/assets/sauce.mp4)　11.60 秒 | 碗里只剩一粒豆豉。筷子放下了，又伸了回来。接着上桌的是什么？ |
| [橡皮擦 · 一卷雪](skills/zm-solo-ad/assets/snow.mp4)　7.07 秒 | 小人一滑而过。把他送下山的雪道，是橡皮擦出来的。 |
| [奥利奥 · 连牛奶都馋。](skills/zm-solo-ad/assets/cookie.mp4)　8.27 秒 | 牛奶第一次扑空，第二次才咬走一角。少了第一次，还能看懂是谁馋了吗？ |

解压后双击 `skills/zm-solo-ad/assets/screening.html`，在本地切换五支影片、展开导演笔记。也可以直接读[五支广告的创意拆解](skills/zm-solo-ad/references/library.md)。每次先围绕新商品独立构思，再用案例检查候选方案，避免换个商品重复同一个梗。

五支影片均为独立概念创作，未经品牌委托，不代表产品实测或销量承诺。

## 常见问题

**我需要准备 API 密钥、音乐或剪辑软件吗？**

先聊创意就可以。默认本地制片流程无需你另交 API 密钥，AI 会为影片安排配乐和拟音。AI 客户端及其订阅、使用额度由你选择。指定歌曲时请准备有权使用的版本。

**我的电脑能做成片吗？**

本地出片会检查 Python 3.9+、FFmpeg 和 ffprobe。三维镜头按需检查 Blender，字幕和分轨混音另按需检查。只给照片又要做真实接触、形变等镜头时，优先用 Blender 试拍最难的一刻。画质和时间受参考图、镜头难度与硬件影响。只有聊天、无法执行本机命令的环境可以先做创意和分镜。详见[新电脑检查](skills/zm-solo-ad/references/setup.md)。

**我的照片和创作记录会放在哪里？**

发进对话的内容由你选择的 AI 客户端处理。本地项目会保留素材和制作文件。若本机已有可写的个人创作记录库，助手可参考偏好，交片后记录作品和反馈。只聊点子时不写入作品库。想独立试用，可以说「这次按全新用户来，不读写个人创作记录」。素材、工程和个人记录都请放在技能文件夹外。

**装完没看到，或想更新怎么办？**

重开对话，必要时重启客户端。让 AI「只检查 zm-solo-ad 的实际安装位置和版本，别改文件」。对照 [VERSION](VERSION) 后，用原安装方式更新。先备份自定义改动，确认安装目录没有放照片、工程或个人记录。插件用户可在插件管理页更新市场和插件。想收更新提醒，可在 GitHub 用 Watch 关注 Releases。

**能不能给客户做商业广告？**

可以用它做自己的视频，也可以接单收制作费。公开源码，免费使用，保留版权。分享请发仓库链接。未经书面许可，不得转售、再分发、打包进课程或产品、公开发布修改版，或用来训练和微调模型。示范片仅供观摩，素材和品牌权利另计。详见[逐梦版权与使用条款](LICENSE.md)。

## 关于作者

我是逐梦，在研究怎么让一个人也能把想法拍出来。抖音、小红书、公众号搜 **逐梦带你玩AI**，也可以在 [X](https://x.com/AmbitiousXU) 找我。

安装卡住、某个镜头看不懂，欢迎[提 Issue](https://github.com/zmskill/zm-solo-ad/issues)。说一下用的电脑、AI 客户端、卡在哪一步。公开反馈请先遮住密钥、私人照片、客户信息和本机路径。授权请用[条款中的联系邮箱](LICENSE.md)。

想给软件做宣传片或给口播配画面，可以看我的另一个项目 [zmcutskill](https://github.com/zmskill/zmcutskill)。两个项目可以单独安装。
