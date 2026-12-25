# GamePulse

GamePulse 监测 Steam 游戏的公开时间点在线、周榜与公告，并判断现有数据是否已经足够支持运营结论。

## Language

**Snapshot**:
某款游戏在指定采集日期和时刻记录的一条官方信号，不是整日的活跃用户汇总。
_Avoid_: 日报、DAU

**Current Players**:
Valve API 在采集时刻返回的同时在线人数，是一个时间点观测。
_Avoid_: 活跃用户、DAU

**DAU**:
自然日内去重活跃用户数；GamePulse 数据无法计算这个指标。
_Avoid_: 当前在线

**Observation Window**:
每款游戏累计前 14 个有效 **Snapshot** 的阶段；期间只记录数据，不输出趋势、异常或事件结论。
_Avoid_: 预热期、试运行期

**Baseline**:
剔除最近 7 个 **Snapshot** 后，此前最多 28 个快照构成的比较基准。
_Avoid_: 历史均值（未说明窗口时）

**Freshness**:
最新有效 **Snapshot** 距当前日期的间隔，用来判断监测是否仍在正常更新。
_Avoid_: 数据延迟

**News Signal**:
从公告标题与正文得到的版本、活动、赛事、补偿、维护或反作弊主题分类。
_Avoid_: 事件效应、公告效果

**Event Screen**:
在数据达到观察门槛后，比较公告前后各 3 个自然日快照均值的初步复查线索；它不是因果估计。
_Avoid_: 事件研究结论、公告提升

**Official Weekly Ranking**:
Valve `GetMostPlayedGames` 返回的官方周榜及名次；未上榜不等于游戏热度低。
_Avoid_: 全 Steam 排名

**Anomaly Flag**:
7 日均值相对 **Baseline** 的 z-score 绝对值达到 2 时产生的复查标记，不自动解释原因。
_Avoid_: 异常原因、确定下跌

**Monitor Bench**:
把 6 款游戏的采集状态、观察期进度、采集轨迹、公告信号与数据新鲜度放在同一页的监测界面；观察期内只记录，不输出趋势结论。
_Avoid_: 游戏排行榜、实时 DAU 面板

**Game Dossier**:
单款游戏的时间点在线、官方周榜、SteamCharts 月度背景、观察期与公告分类档案；用于查背景，不等于预测模型。
_Avoid_: 热度评分、游戏能力排名

**Announcement Feed**:
按游戏、公告分类与关键词筛选的官方公告列表；分类是关键词规则，不是公告效果估计。
_Avoid_: 事件因果、运营效果
