# 只试最有可能失败的一拍

使用范围是受托制作新广告或重新制作主镜头。只听点子、只看图、评旧片、单纯技术委托时不建下述档案。用户指定先看静帧，就做约定的静态测试，获准动起来以后再做连续试拍。下述记录由执行者写在作品目录，用户不填表。不要在源码里预签、自动生成好评或把审批混进渲染循环。

## 1　先选，再拍

先按[导演提案](director.md)判断是否要等拍法选择。收到真实委托后参考[制作记录](director-check.md)填写两份空表，记录本次已获授权的范围。未获选择不试制。同一委托重做仍用原工程，保留各版文件。旧版只读复核用对应工具。

选案沿用已做的取舍，需要重选再回[创作入口](../SKILL.md#构思新作时)。按[制片步骤](run.md)区分首次建项与原案返工。换创意也要带着原问题。

| 字段 | 由导演简记 |
|---|---|
| `scope` | `given` 记委托里的商品和约束。`claim` 写顾客看到成片后会认为本品具有什么特点。`origin` 选 ordinary 普通款也有、brief 用户明说、visible 原图直接可见、authorized 用户明确委托设计这种新款。`proof` 是具体出处或换普通款仍成立的原因。看不到内部的照片、没品牌、全权交办均不能证明特别款。 |
| `selection` | 保持初始路径。目标、失败信号、竞争方案和拿掉卖点的损失都在[选案](run.md)中填写，这里直接引用。 |
| `risk`、`stress` | 哪种错觉或技术问题最危险？stress 标记零起帧号，连续试片和实帧都要覆盖。 |
| `beats` | 按观众接收顺序记三处可验证的声画事实，和 `at` 对应，省略品名和宣传效果。一镜也可记三个瞬间，倒叙时按因果对照案例。 |
| `similar`、`borrowed`、`why_this` | 两个候选都成形后，按[对照表](calibrate.md)逐行比对。相似两环或主动借用时，交代相似处、本产品独立依据和比较结论。 |
| `basis`、`route`、`reason` | 主体验、实际主技术、为何这样做能兑现主体验。绝不能写没用过的技术。 |
| `at` | 和 plan 同一时间表的三个递增整数，0 起。先看清参照、关键转变、仍能辨认的后果。中间帧也是 `source/key.json` 的 hero。可以跨镜，但必须能核对改变的是同一个对象。 |
| `source`、`pilot`、`first` | 主工程或动作原片路径、work 下的连续小样 MP4 路径、片段第一帧对应计划的零起帧号。都用相对路径。小样要包含三帧，原速连续，可降采样和分辨率。 |

`basis` 选 physical（受力、使用、物质变化）、optical（光学或空间体验）、graphic（图形本身发生改变）、sound（听觉主导）或 requested-stills（用户明示相册）。以产品如何起作用为准。灯光移动、胶片颗粒、转场、蒸汽和配乐都不能单独把静态产品改报为以上任一种表演。

- `route=blender`。只有照片又要真实空间、受力、折射、流体或咬合时默认走这里。主作用发生在实际出帧的 .blend 中。产品和接触方有可验证的形体、变形、遮挡、材质与反馈。做过试验、最后未采用的工程不得列入成绩。
- `footage` 用有实际动作的实拍视频，主原片应覆盖主作用帧，所有直接入片的素材都列范围。混合时 director.method 写 mixed，route 仍填承担主效果的工程，三维合成用 blender。`animation` 接连续运动的独立动画项目或程序。承担物理或光学作用时另填 `equivalent`，交代实际自由度、如何测量，以及和三维或实拍相比保住了什么。承担图形表演时另填 `design`，说明不移动相机也可见的图形变化。独立移动一个贴纸、程序调亮一片颜色都不足以成立。声音主导可用 `sound`，留实际音源工程，必须带声试拍，按场景做有无关键声的对照。仅当用户明确指定照片合集时用 `stills`，另填 `request` 记下委托原意和可复验的源文件。
- **先验真动作。** 临时固定机位、遮住解释字和装饰层，对照一个稳定参照。商品和承受方之间谁在改变位置、形体、材质、选择或声响？若靠运动视差或反射本身取胜，就反过来锁住实物，核对真实遮挡、近远差或光路。纯声音、图形与用户指定形式按作品真正的语言验证。只有推拉、特效、字卡或光点时换拍法，得到切实许可才降低规格。做不成就诚实标明卡在何处，不能交伪成片。

## 2　先放一次小样

项目计划、接触表、设备和命令选项见[本机流程](production.md)和[实帧检查](keyframes.md)。以下示例取 32 到 65 帧，`first` 填 32。实际换成自己的范围。由试拍到正式渲染使用同一个工程。更改模型、动作、来源、帧表、试片或判断后，另存复验。预演目录与样片名用新名字。

保留原速，从能读懂起因的地方，看到后果出现、听完决定胜负的声音。三处帧号和预设风险都要在连续小样里，末帧若还有声画没交代完，就多留几拍。另有一处相隔很远的独立卖点或片尾约定，先核对同版分镜或小样，必要时只补那一小段，不把两段拼成连续动作。旧样只核未改的部分。改过声音、字位或遮挡，回到新版声画重新确认。

~~~sh
T="$KIT/scripts/studio.py"
G="$KIT/scripts/produce.py"
R="$KIT/scripts/render_blender.py"
# 先按 director-check.md 核对制作范围
python3 -B "$G" prepare "$P"
python3 -B "$T" plan "$P"
# 仅 Blender 主镜头，B 是本机确认过的 Blender 命令路径
"$B" -b --factory-startup --disable-autoexec "$P/source/hero.blend" --python-exit-code 2 -P "$R" -- "$P" work/probe --preview --pick 32-65 --scale 50
ffmpeg -v error -n -framerate 30 -start_number 32 -i "$P/work/probe/%04d.png" -vf "pad=ceil(iw/2)*2:ceil(ih/2)*2" -pix_fmt yuv420p "$P/work/beat.mp4"
# 所有路线。用 first 的实际值，先逐帧查小样局部死黑或过曝。关键声音先配上实际试声
python3 -B "$G" trial "$P"
# trial 同时检查曝光。如要单独复查旧片，可选以下只读命令
# python3 -B "$KIT/scripts/check_ad.py" "$P/work/beat.mp4" --first 32
~~~

按[小样审片](run.md#小样审片)完成导演判断、首看和取舍。获准整片且小样通过后再做正式关键帧。

看试片记录中的 `light`，特别是 `local_clipping`。`project_frame` 是明暗突变处的工程帧号。enter 表示进入、leave 表示恢复。核对前一帧、该帧、后一帧和中间各帧，分清本来就要出现的遮挡与局部失光。成片 qc 会自动查，并在审片页标位置。小面积、缓慢变化和第一帧就出错可能漏掉。动作提示 inspect 也不代表曝光合格。

先看原速小样。顾客原本就喜欢的东西和商品带来的新感受，各自怎么发生？只想追配角，先重看选案。真有想要的一刻却没演清楚，先修表演。只修穿帮不重投创意票。核对实帧以后才填 `work/keys/review.json` 及 `performance`。

- `stress` 沿用最危险帧，`worst_moment` 写发生了什么。`triggered` 标明风险是否出现，未核留空。只有确认无事才填 false。曝光提示不为空时加 `light_review` 说明核过哪几帧。若重新引发创意争议，按[制作记录](director-check.md#试拍通过才继续)留存并退回。
- `against` 记最值得怀疑的读法，`evidence` 记辨明依据。`from_state`、`to_state` 说明去掉装饰后的物件前后状态。不要在实帧表写消费者表态。
- `change` 按实物反馈选 contact、behavior 或 material。光学用 optics、material 或 behavior。图形用 drawn、material 或 behavior。声音用 heard。受托静态合集才用 by-request。暂时不明就留空。`plane_review` 见下。不要因为知道答案就填正向结论。
- Blender 用 `--check` 后的 `--approved` 复核。非 Blender 必须用 `review_keys.py collect`、看样和 `verify`，把 verify 的成功退出接在全片命令之前。补拍不同工程只覆盖非主效果且 hero 不同，才允许在 key.json 标 `"support":true`。它无法签主动作。主要作用跨多个工程时，用成片所用的本地合成工程按 animation 路径验整个动作，原 Blender 工程逐个查几何和对应实帧，保留关联与实际渲染记录。

## 3　交片按最终文件复核

按[试映](review.md)看听同版 MP4 与本轮报告。`motion-read.json` 只提示线索。`watch.json` 复查主动作、剪辑、声音、收尾是否保住小样证据。交给未获提示的新评审时先留原话，不能用后来的好评覆盖先前的负面意见。

- `item_read` 先从画面和声音写出观众以为在卖什么、能买到什么样的东西，随后与原委托和 `scope` 核对。真能兑现才填 `as_sold=true`。与委托冲突填 false，没看清留空。即使观众喜欢新变出来的商品，仍得回去修正。
- `who` 记这次复核的 self、independent 或 user。`evidence` 与 `frame` 记录原作用在最终文件的事实和零起帧号，落在主作用范围内。`countercheck` 写回看顾虑、技术提示和反对意见的结果。
- **“我想要，不过……”要听完。** 比较最心动的时刻和看完商品后的印象。安静收尾、笑点结束都可以。若新露出的材质、用法或声音让人觉得商品本身掉价，即使答得出品名、还想试，也先在 `countercheck` 记下哪一处削弱了愿望。用原来那一下对照，先试最小修正，修后再问同一问题。不把短暂的悬念和持续的顾虑混在一起。
- `action=seen` 表示主动作仍成立。只有交付版兑现原承诺且疑点已清才记 `verdict=ready`。纯技术问题修掉后换新轮重核。若创意偏离，填 revise，保留原话到 countercheck，在交片时退回或直接用 [flag](director-check.md#试拍通过才继续)。不要将解释写成新的首看。
- `trial` 与 `qc` 都会提示疑似整图运动。`check-plane`、`uncertain` 或 `manual` 时必须复看，写 `plane_review` 具体到哪个参照物、在哪一段、排除推拉的依据。没有独立证据就重拍。`inspect` 也要看全片。可选的 OpenCV 与 NumPy 只查相邻取样中可跟踪细节能否用同一种平移缩放旋转或固定层解释。字幕、移动实物、浅景深、特写、留白都可能误报，运动复杂同样不能证明拍得好。没装库直接看原片与对照小样，无需为此额外安装。

~~~sh
# 示例沿用生产时实际路径。静音片去掉 --master
python3 -B "$G" review "$P" work/film.mp4 --round cut1 --master audio/master.wav
# 实看听同版，填 work/review/cut1/ 下的 watch.json 和 listening.json 后逐条运行
python3 -B "$G" deliver "$P" --name "$TITLE" --round cut1
python3 -B "$G" verify "$P" --name "$TITLE" --round cut1
~~~

复看全片时，`review` 也会比对 Blender 同机位的已审原帧和出片序列。按提示连看前后帧，排除局部跳色。它只查抽样，不能代替观片。补拍用 `--pickups` 核对同名 `.cuts.json` 的实际选帧，另机位单独查实帧和穿模。保留旧版，带声音回看改动和前后衔接。

**重剪后重新看片。** 新版用 `recut` 时，`review`、`deliver` 和 `verify` 都指向原工程，追加同一个 `--edit`。影片、报告和新混音路径相对剪辑版。源工程检查帧与正式序列的路径仍相对原工程。

~~~sh
python3 -B "$G" review "$P" deliver/film.mp4 --round cut2 --edit work/剪辑版 --master audio/master.wav
# 这是重剪工具在工作区内生成的内部文件。看新版，核对重剪版 work/review/cut2 内的两张表
python3 -B "$G" deliver "$P" --name "$TITLE" --round cut2 --edit work/剪辑版
python3 -B "$G" verify "$P" --name "$TITLE" --round cut2 --edit work/剪辑版
~~~

`qc --edit` 从原计划取出主动作，将三个证据帧定位到剪后时间线。全片和主段都检查。追踪不足时逐帧看商品、接触物和背景的相对运动，写入 `plane_review`。直接在剪辑版目录做旧式技术检查，缺少原工程时不推断主段，须人工复核。高风险还要确认 `kept`、`contribution`，改编或预览写 `limitation`。主证据被剪掉就重新验证新动作。合成差异异常时对照同帧，确认是预定调色、字幕等产生且未遮挡关键动作，才在 watch.json 写明 `post_changes`、`post_confirmed=true`。主镜变化或严重不一致时重出最终合成留样。

`release.json` 仅供内部复验。以同版 `receipt.json` 和成功的 `verify` 为准，连同工程只留在项目内。核验文件与记录的一致性不等于验证审美，也无法阻止绕开程序在其他应用里导出视频。只做完技术项的文件仍是试片。永不把模型意见写成用户认可。
