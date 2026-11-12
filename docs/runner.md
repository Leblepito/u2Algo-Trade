# Paper runner

`python -m u2algo.runner` replays the champion recipe on live Binance closed klines at each entry-TF close + 15 s
(UTC-aligned), keeps virtual positions in `state/paper.sqlite` and sends each new event (`ARMED`, `FILLED`, `TP1`,
`CLOSED`, `CANCELLED`) to Telegram. It holds no exchange keys and places no orders, unless `--exec testnet` (Binance
USD-M testnet orders: `docs/deploy-vps.md`, Phase 2; the default is `--exec off`). Design: spec §3
(`docs/superpowers/specs/2026-11-09-u2algo-trade-design.md`); details: the docstrings of `u2algo/runner/*.py`.

Run every command from the repository root with the repo venv (`.venv\Scripts\python` on Windows, `.venv/bin/python`
elsewhere). The state (`state/paper.sqlite`) and the kline cache (`data/cache`, or `U2ALGO_CACHE`) are relative to the
working directory.

```bat
REM one wake, then exit
.venv\Scripts\python -m u2algo.runner --recipe recipes\wick_4h.yaml --tf 15m --once
REM the loop; Ctrl+C stops it
.venv\Scripts\python -m u2algo.runner --recipe recipes\wick_4h.yaml --tf 15m
```

`--symbols CSV` limits the coins (default: the 10 research coins). The first wake is a silent baseline: it records
the last 30 days as history and notifies nothing, so a new runner does not send a month of old messages.

## Telegram

The runner reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` from its process environment. When either one is unset,
events are only logged. It does not read `.env` itself; `.env.example` only lists the names. Never commit a token
(`.env` is gitignored).

- Windows: `setx TELEGRAM_BOT_TOKEN "<token>"` and `setx TELEGRAM_CHAT_ID "<chat id>"` store them in the user
  environment. Only processes started afterwards see them, so log off and on before the scheduled task uses them.
- systemd: put both lines in `/opt/u2Algo-Trade/.env` (`chmod 600`), read through `EnvironmentFile=` (below).

## Run continuously

### Windows: Task Scheduler at logon

In PowerShell, once, as the user who logs on (replace the path, recipe and TF):

```powershell
$repo = "C:\path\to\u2Algo-Trade"
New-Item -ItemType Directory -Force "$repo\state" | Out-Null
$cmd = ".venv\Scripts\python.exe -m u2algo.runner --recipe recipes\wick_4h.yaml --tf 15m >> state\runner.log 2>&1"
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c $cmd" -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName "u2algo-paper" -Action $action -Trigger $trigger -Settings $settings
Start-ScheduledTask -TaskName "u2algo-paper"            # start now, without logging off
```

- `-ExecutionTimeLimit ([TimeSpan]::Zero)` removes the time limit. With the default limit (72 h) Task Scheduler would
  stop the runner after three days.
- The task runs in your session, in a console window. Closing the window stops the runner.
- The log is `state\runner.log`. To follow it: `Get-Content state\runner.log -Wait -Tail 20`.
- Stop: `Stop-ScheduledTask -TaskName u2algo-paper`. Remove: `Unregister-ScheduledTask -TaskName u2algo-paper
  -Confirm:$false`. To check that no runner process is left:
  `Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object CommandLine -like '*u2algo.runner*'`.
- A failed wake (network down, Binance error) is logged and retried at the next wake; the process keeps running.
- A sleeping or hibernating PC misses wakes. After it resumes, the next wake catches up, but late: the events after
  the last replayed bar are emitted then, up to 30 days back. For an always-on runner, turn off sleep on AC power
  (`powercfg /change standby-timeout-ac 0`) or use a VPS.

### VPS: systemd unit

After `git clone`, `python3 -m venv .venv` and `.venv/bin/python -m pip install -e .`:

```ini
# /etc/systemd/system/u2algo-paper.service
[Unit]
Description=u2Algo Trade paper runner
Wants=network-online.target
After=network-online.target

[Service]
User=u2algo
WorkingDirectory=/opt/u2Algo-Trade
EnvironmentFile=/opt/u2Algo-Trade/.env
ExecStart=/opt/u2Algo-Trade/.venv/bin/python -m u2algo.runner --recipe recipes/wick_4h.yaml --tf 15m
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

```sh
sudo systemctl daemon-reload && sudo systemctl enable --now u2algo-paper
journalctl -u u2algo-paper -f                           # the runner logs to stderr, i.e. the journal
```

## Reports

```bat
REM the current UTC day so far, then a finished UTC day
.venv\Scripts\python -m u2algo.runner report --daily
.venv\Scripts\python -m u2algo.runner report --daily --date 2026-11-09
REM the last 7 days of paper state against a backtest replay
.venv\Scripts\python -m u2algo.runner report --drift --days 7 --recipe recipes\wick_4h.yaml --tf 15m
```

Both reports only read `state/paper.sqlite`, so they can run while the runner is running.

- **Daily:** the paper trades closed on the UTC day. It prints n, wins (r > 0.05), avg R and net R under the `fills`
  cost model, then one line per trade. A trade counts on the day of its exit bar. The exits of a day's last bar are
  emitted by the 00:00:15 UTC wake of the next day, so report a finished day after that time. On the runner's first
  day the summary also counts that day's trades replayed by the baseline wake.
- **Drift:** compares, per symbol, the paper positions opened in the last `--days` days (default 7) with a backtest
  replay of the same days. The window ends at the symbol's last paper bar, so a stopped runner shows an old window.
  The backtest replays the continuous history from the research backtests' first day (2022-10-01) with the gate
  model, as `python -m u2algo backtest` does. The first run downloads that history unless `data/cache` already holds
  it. Positions are matched by symbol and `open_t`, and each mismatch is listed:
  - `paper only` or `backtest only`: one side has a position the other lacks;
  - `differs`: the fields that differ, shown as paper / backtest.

  Zero mismatches is the expected result. The runner replays a sliding 30-day window plus warm-up, so state older than
  that window (TP pools, structure) can make it diverge from the backtest. A paper position left `open` whose
  backtest twin closed shows as `differs` on `status`. `--recipe` and `--tf` must be the ones the runner runs: the
  state does not record them. The exit code is 1 when a symbol's replay failed (the other symbols are still
  reported), else 0.

To schedule the reports on a VPS whose clock is UTC (crontab; `%` must be escaped there):

```sh
5 0 * * * cd /opt/u2Algo-Trade && .venv/bin/python -m u2algo.runner report --daily --date $(date -u -d yesterday +\%F) >> state/daily.log 2>&1
15 0 * * 1 cd /opt/u2Algo-Trade && .venv/bin/python -m u2algo.runner report --drift --days 7 --recipe recipes/wick_4h.yaml --tf 15m >> state/drift.log 2>&1
```

## Switch champion

The state is not tied to a recipe or TF. A new champion on the old state would mix its events, positions and marks
with the old ones (it would also skip its own baseline). So each champion gets a fresh state:

1. Choose the recipe and entry TF. `research/champions.json` lists the champion per track
   (`{track: {recipe, hash, run}}`; a track is an entry TF, `3m` / `5m` / `15m`, or from epoch 2 on `<tf>-kronos` for
   a Kronos recipe: `docs/research/RUNBOOK.md`, "Kronos recipes"). The runner takes the champion's `recipe` and its
   entry TF as `--tf` (`15m` for `15m-kronos`), never the track name. The paper champion is the selected track's
   champion (spec §0, §2.7; RUNBOOK S1 prints its `--recipe` / `--tf`), and the operator decides.
2. Run the old champion's final reports (`--daily`, and `--drift` with the old `--recipe` / `--tf`). The reports read
   only `state/paper.sqlite`.
3. Stop the runner (`Stop-ScheduledTask -TaskName u2algo-paper` / `sudo systemctl stop u2algo-paper`) and check that
   no runner process is left. Two runners must never share a state file.
4. Archive the state. The old champion's open paper positions stay open in the archive.
   - Windows: `New-Item -ItemType Directory -Force state\archive; Move-Item state\paper.sqlite state\archive\wick_4h-15m-2026-11-10.sqlite`
   - Linux: `mkdir -p state/archive && mv state/paper.sqlite state/archive/wick_4h-15m-$(date -u +%F).sqlite`
5. Point the runner at the new champion:
   - Windows: unregister the task (`Unregister-ScheduledTask -TaskName u2algo-paper -Confirm:$false`), then run the
     registration block above again with the new `--recipe` / `--tf`.
   - systemd: edit `ExecStart`, then `sudo systemctl daemon-reload`.
6. Start the runner again. Its first wake is a silent baseline for the new champion: it records the champion's last
   30 days and notifies nothing. Messages start with the first new event.

## Limits

- A downtime longer than 30 days loses the events in between: the window is 30 days.
- The paper events equal a full replay on the test fixtures, but the sliding window can drift on live data. The drift
  report measures this; nothing reconciles it automatically.
- A Kronos recipe would call Kronos at every wake, and over the whole history in the drift replay (the research loop
  runs Kronos recipes in their own champion tracks: `docs/research/RUNBOOK.md`, "Kronos recipes").
