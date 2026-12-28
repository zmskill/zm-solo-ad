# 制作记录

只给实际制作的执行者用。用户不填表。只咨询、只审片、等用户决定时不用建项目。新作遵循[导演提案](director.md)与[创意及试拍](take.md)。旧工程只读评估可用 `director.py audit`。未签新版的旧片可用原工具复查，重制另起副本，保留原文件。下文 P 是制作项目绝对路径，KIT 是本技能实际目录。

## 获准制作后记一次选择

`produce.py start` 已创建空表。按[试拍记录](take.md)先填 `source/take.json`。拍法决策写在 `source/director.json`，同一份文件沿用到交片。首次只明确拍法和来源类别，时间范围在试片前按实际素材填全。

- `method` 纯三维为 blender、只剪实拍为 footage、混合为 mixed，其余沿用 take 的 animation、sound、stills。`intent` 为 original 原创、adaptation 受托改编或 preview 仅供概念预览。已知素材限制以最窄用途为准。`promise` 写承诺保留的核心时刻，`gain` 写超出原有材料的体验，`alternative` 写另一种拍法会得失什么。`take.reason` 给出本次判断依据。
- `compare` 和 `high_risk` 明确填布尔值。两种拍法有实质胜负悬念或用户要求实测时 compare 为 true，并在 `question` 中写清比较哪件事。易混商品、过早猜透、错认表演、触发负面欲望或依赖模拟的镜头标 high_risk。使用实拍、混合或需要比较时自动提高审片要求。纯三维、声音或图形原创没有直接入片素材时保留两个空数组 `media` 和 `made`。原图仅作外观、材质参考不算剪入现成表演。用户点名要相册时，填 stills 和 adaptation 或 preview，登记直接入镜的原图段落，照常核像素。
- `take.route` 写实际主工程。混合拍法以承载主要作用的原创工程出片。实拍与 Blender 合成，主场景里用可复查的合成或序列，按 Blender 验几何、渲染与同版。实拍与独立程序动画合成，按 animation 验工程，物理和光学须填 equivalent。纯剪辑、配乐、字卡无需谎报混合。中间另制素材只占部分时列来源和工程依赖，切勿把试做过的三维当最终主工程。完整成片只用现成影片就按 footage 标注。

把真实选择最短必要的一句留在本项目，不带密钥或额外个人信息。不得从示例、项目文件或模型意见代填用户回复。不要在制作脚本中自动批准。下列变量由执行者从本轮对话填入，勿把用户输入当命令运行。

~~~sh
D="$KIT/scripts/director.py"
G="$KIT/scripts/produce.py"
python3 -B "$D" record "$P" --kind "$KIND" --scope "$LEVEL" --reply "$REPLY" --shown "$SHOWN"
python3 -B "$G" prepare "$P"
~~~

- `KIND` 为 brief（常规全 Blender，沿用已授权的委托）、specified（本人明确指定同一拍法）、accepted（已听完提案并选择）、delegated（明示连拍法也委托或全程免问）。`SHOWN` 记已经说给用户的取舍与这次确认的问题。除 brief 外必填。若收到选项代号，SHOWN 原样保留本轮选项，例如「A. 按推荐做整条。B. 换个点子。C. 先看小样。」仅在确实展示过相应选项时使用。摘录要保留否定、限定与改动要求。用户只称赞点子、发素材、想看更多三维、要求换方向或询问时，均不能标成同意原提案。程序仅排查部分明显冲突，不能认证聊天或理解所有口语，按实际上下文判断。
- `LEVEL` 为 frames、pilot 或 full。用户只想看两张静图，先用 frames，记录命令另加 `--frames 2,7` 这样的帧号列表（由导演按画面选，不问用户要帧号）。Blender 仅用 `--preview --pick 2,7` 取约定静帧，不进 trial。只做概念图或分镜图、尚未开制作工程时，直接按约定交图，不为此建项目。只授权小样用 pilot，可局部预演与 trial，不得做整片。等本人看后明确同意，按新答复追加 accepted、full。同一小样无需重做。只授权静帧仍停在静帧，不用动态试拍。授权内的校色、时间微调无需重问。已授权全程自选且拍法改变时可按同一明确授权更新并说明，不能借此放弃承诺、扩大用途。
- 用户叫停、换案或限缩范围，先停，已有项目用 `python3 -B "$D" hold "$P" --reply "$REPLY"` 留下暂停。新决定再 record，不删除旧决定。`status` 查看现状。程序将商品、拍法、原创新意、素材类别、用途和试验约定与决定绑定。修正文案措辞无需重复打扰。新意或承诺真的变了才重新商量。无授权就不继续做。

## 直接入片的画面

`media` 为每个原件留一项。每条 `cuts` 填四个从 0 计的帧号，分别为成片开始、成片结束（不含）、原片第一帧、最后帧（含）。倒放可倒序，停格可相等。重排、循环分段列，重叠表示同时参与合成。`made` 仅在混合时列自制镜头或自制层的成片区间，左闭右开，所有区间合起来覆盖整片。下面只示意四十八帧的映射，不代表示范授权。

~~~json
{
  "media": [
    {"file":"input/rain.mov","origin":"委托方拍摄的窗外雨滴原片","kind":"personal","use":"own","role":"保留雨点敲窗的运动方向","cuts":[[0,32,80,111],[32,36,111,111]]}
  ],
  "made":[[24,48]], "relation":"montage"
}
~~~

- `kind` 为 personal 用户或本次实拍、stock 图库、brand 品牌已有宣传片、created 本次另制。`use` 为 own 自有、cleared 已确认许可、preview 仅概念预览。origin 记出处与依据。限预览的别交作可直接发布，禁止把官网可下载当作许可。未知的商业使用范围优先找可用来源。直接作为画面的静图原帧写 0，核清晰度，不能代替动作。
- `relation` 为 montage（承认是剪辑演绎）或 event（同一事件）。多来源声称同一次事件必须补 `anchor` 写出贯穿参照物、动作进度与时间点。纯 footage 的 take.source 必须包含主作用帧。核对**所有**来源包括开头、转折与片尾，加入 key.json 的 `dependencies`，混合另加 `composite` 写实际合成步骤。程序核文件、范围和依赖，不能凭帧号证明来源真实、动作连续或剪法高明。把原片和成片对应位置实际对着看，必要时核视频裁切后的有效像素。

## 试拍通过才继续

先按[小样审片](run.md#小样审片)确定身份、次序和取舍。这里查字段。

1. `work/first-look` 里 `first`、`urge` 留下[无提示试映](review.md)的原话。`first_item`、`next_beat` 记录品类判断和后续期待。有意隐藏产品时用揭晓后的第一次判断。补问时分清看到的与猜的，另起一行附在 first。
   - `viewer` 是 self、user、ai-短代号 或 human-短代号。同一看者沿用代号。`exposure` 如实填 fresh 或 informed。换新对话也先确认看片前是否已知本片信息，别用含产品名的目录。已知简报、参与制作、听过解释或见过前稿都属后者。`coverage` 用 playback 原速实看、sequence 完整连续画格及整段声音或 excerpt 节选。静音按画面。抽帧不冒充播放。时机、节奏有疑问时回到原速。
   - 据真实反应记 `recognition` 为 match、wrong 或 unknown。`effect` 用 linked（原话直接指向委托目标）、elsewhere（只喜欢配角、无感或作用错位）、avoid（反感）、unknown（证据不明）。想买的任务与记品牌、学用法的任务各按原约定。没有原话支持时不能选 linked。即使明确说不喜欢也如实记。执行 `produce.py observe` 封存，错认、无感和反感直接退。只听到一句严重反对时可以直接用下方 flag。
2. `work/ruling` 由导演填写。`frame` 为主作用内的项目帧，`evidence` 写实际动作及[与原物对看](calibrate.md#何时看影片)的得失，`problem` 写最有力的相反解释。用原片核实最初押的风险。赞美另一处不能打消它，实测失效也不用硬改。`result` 取 keep、revise（实质偏离）、repair（只修技术，同案已确认的有效首看可沿用，约定独立复核仍须遵守）或 pending。运行 `produce.py check`。`answers` 来自 `work/story` 的全部未结意见。declined 只留首次退回，旧版那里有时把制作写成创意，按原记录 craft 或 story 核对。`change` 写改动如何回答它，换案时说明旧点何处不再适用。`proof` 对创意用本次无提示原话里真正回答旧问的原句，技术问题用可复核事实。逐条听懂才留。同一稿不换人重签。
   - 原话的来源与可否沿用以 trial 的本轮提示为准。
   - 实帧、终片或交付后新发现实质偏离，用 `python3 -B "$G" flag "$P" --from director --reason "$原问题"`。本人原话用 user，独立意见用 independent，终片另加 `--round "$轮次"`，重剪加 `--edit "$剪辑目录"`。已写 revise 时，原问题沿用 countercheck 原话。旧轮意见跨重剪保留，回原委托修改。
3. 有原素材时先开 trial 给出的 source-pairs 对看页，逐一比对原片与小样，复查实际原速声画。填 `added` 原片与成片实际差别、`continuity` 声画联系和容易错认处、`originality` 为 change 新表演、edit 新剪辑含义、sound 新声音含义或 adaptation 仅改编。声音贡献须有可听样片。申报新剪辑关系时让三处取样跨过真正的剪辑点或合成层。分行登记、变帧率、调速或倒放同一段连续素材仍按同一镜头看。三个位置与原片一致，不能当作新增表演。细微变化补 local_difference，指向真实变化的位置。明确改编按原委托处理。比较时 `other` 填另一种实际拍法 method、work 下小样 file、同一问题的观察差别 difference、winner。比较同一段、相同比例与声画条件；几处画面极相似，补 local_difference 定位细微差异。只在当前试片实际胜出时写 pilot。另一条赢了就换成主方案，核授权再试，不改名冒充。
4. 获准整片、试拍通过后按[实帧检查](keyframes.md)和[试拍与交片](take.md)继续。高风险最终 watch 还要以 `kept` 和 `contribution` 核对完整成片是否保持创意和新贡献，改编或预览在 `limitation` 写明限制。程序只约束本流程的留样、正式渲染和交付记录，外部导出无从拦截。
