# ADR 0004：公告索引按时间分片与 SQLite 迁至 GitHub Release

状态：已采纳  
日期：2026-12-26

## 背景

1. `docs/data/news-index.json` 已达 **5.69 MB**（13,657 条公告），首屏并行拉取浪费流量并拖慢移动端打开速度。
2. `update.yml` 每日在 `main` 分支提交 13.12 MB 的 `data/gamepulse.db`，长期导致 Git 历史膨胀；且 `00:15 UTC` 单槽定时任务在 GitHub Actions 队列下曾延迟超过 5 小时、缺少失败/逾期告警。
3. 关键词规则分类存在误判风险，用户需要直接看到命中来源（标题 / 正文前 300 字）与具体命中词。
4. 现阶段不引入 Cloudflare 等需要新账号与额外密钥的外部服务，全部闭环在 GitHub 内完成。

## 决策

1. **公告索引时间分片**：移除单一 `news-index.json`，改为 `docs/data/news-shards/manifest.json` + `recent.json`（近 90 天，首屏加载）+ `<year>.json`（按年懒加载，切换到 12 个月 / 全部或关键词检索时自动补齐）。每条公告增加 `matched_source` 与 `matched_term`。
2. **双槽防漏跑与内置 Token 告警**：`update.yml` 配置 `00:15 UTC` 主槽与 `06:15 UTC` 兜底槽（当天 24 款快照已齐时自动跳过）；启用 `git pull --rebase`；增加 `issues: write` 权限，在失败或最新快照超过 26 小时时使用内置 `GITHUB_TOKEN` 自动开/评论单条告警 Issue。
3. **DB 滚动资产外置（含切流门禁）**：将 `data/gamepulse.db` 压缩为 `gamepulse.db.gz` + SHA256，发布至 GitHub Release 固定 tag `data-latest`；`update.yml` 与 `verify.yml` 优先从 `data-latest` 下载并校验 SHA256，缺失时回退仓库跟踪的 bootstrap DB。**切流门禁**：首次 Release 上传与 SHA256 校验通过后，再在 `main` 执行 `git rm --cached data/gamepulse.db` 并将其加入 `.gitignore`（不强推改写 Git 历史）。
4. **保持 ADR 0001**：每日仍只采集 1 次固定 UTC 快照，观察期满 14 天前不绘制跨时刻折线。

## 后果

- 首屏公告索引载荷从 5.69 MB 降至百 KB 级。
- 零新账号、零外部 Secret，每日定时任务可靠性与可观测性显著提升。
- 历史 `main` 仓库体积在首次 Release 切流后不再随每日刷新继续膨胀。
- **切流执行记录（2026-12-26）**：已发布 Release `data-latest`（2026-12-26 快照，gzip 3,410,740 字节，SHA256 `5f5492f3e9273b18023937068e91742f645c1242bbc2148adedac351ca3927df` 已远程核对），并从 `main` 执行 `git rm --cached data/gamepulse.db` + `.gitignore`。
