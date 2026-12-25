# Monitor-first operations workbench

> 状态：已被 [ADR 0003](0003-announcement-first-competitor-workbench.md) 取代；在线采样改为游戏档案里的采样日志，不再作为首屏。

GamePulse opens as a monitoring bench for six Steam games. The default view combines acquisition freshness, observation progress, a selected game's latest snapshot and collection history, and recent announcement signals. Game dossiers and the announcement browser are separate views because they answer different operational questions.

During the 14-day observation window, the interface must show what was collected and what cannot yet be concluded. The selected game's chart is explicitly a collection trace, not a daily time series: early snapshots were captured at different times of day. Announcement filters are keyword classification, not event effects.

## Consequences

- The automatic refresh workflow must use this web template and continue copying `monitor.css` / `monitor.js` into `docs/assets`.
- Search is domain-specific (announcement filters and game selection); the global command palette and its search index are removed.
- Until all games cross the 14-day gate, the workbench keeps observation status visible and does not compute trend or event-study claims.
