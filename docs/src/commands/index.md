---
title: sot
description: Without a subcommand, sot opens the live dashboard. Subcommands open their own view, or print and exit when given flags or when not run in a terminal.
cmds: [sot]
---

## Commands

| Command | Opens | Without the TUI |
| --- | --- | --- |
| `sot` | Overview (`1`) | `--json` prints the metrics |
| [`sot ps`](/commands/ps/) | Processes (`2`) | |
| [`sot disk`](/commands/disk/) | Disks (`3`) | `--list` prints a table |
| [`sot info`](/commands/info/) | | Always prints; the System view is `4` |
| [`sot bench`](/commands/bench/) | Bench (`5`) | `--disk` or `--output` run it without the TUI |
| [`sot clean`](/commands/clean/) | Clean (`6`) | `--dry-run`, `--daemon` and `--scheduled` print |
| [`sot update`](/commands/update/), `sot upgrade` | | Always prints |

Everything that opens a screen opens the same app, so the number keys move between views from any of them.

## Options

| Flag | What it does |
| --- | --- |
| `--theme`, `-T` | Colour theme: `classic` (follows your terminal) or `cyberpunk` (neon) |
| `--net`, `-N` | Network interface for the overview, e.g. `sot -N en0` (default: auto-detect) |
| `--disk`, `-D` | Volume for the overview, e.g. `sot -D /Volumes/External`; with no value, pick one in sot |
| `--json` | Print current metrics as [JSON](#json-output) and exit |
| `--log`, `-L` | Write a debug log to this file |
| `--keys` | List every key binding and its id, for the [`[keymap]`](/keys/#remap-a-key) config table |
| `--config-path` | Show where the [config file](/configuration/) lives, with a commented template |
| `--version`, `-V` | Show the version |
| `--help`, `-H` | Show help (`sot <command> -h` for a command's flags) |

## JSON output

`sot --json` prints what the overview shows as one JSON document and exits, for scripts, cron and CI. It takes about two seconds, because CPU load and transfer rates are measured over one second.

```sh
sot --json | jq .cpu.percent                                    # one number
sot --json | jq -r '.disks[] | select(.percent > 90) | .name'   # disks that are almost full
sot --json | jq -c . >> metrics.jsonl                           # one line per run, from cron
sot --json --net en0 --disk /                                   # only that interface and disk
```

| Field | What's in it |
| --- | --- |
| `schema_version`, `sot_version`, `timestamp` | Version of this format, version of sot, and the time in UTC |
| `host` | `hostname`, `os`, `kernel`, `architecture`, `uptime_seconds` |
| `cpu` | `model`, `cores`, `threads`, `percent`, `percent_per_thread`, `load_average` (1, 5 and 15 minutes), `frequency_mhz`, `temperature_c`, `fan_rpm` |
| `memory` | Total, available, used, free and cached bytes, `percent`, and the same for `swap` |
| `gpus` | A list, empty without a readable GPU: `name`, `cores`, `percent`, memory, `temperature_c`, `power_watts`. Only the first GPU for now |
| `disks` | Each disk's total, used and free bytes and `percent`, with its `partitions` |
| `disk_io` | Bytes read and written since boot and per second, for all disks together |
| `network` | `primary` (the interface the overview picks) and `interfaces`, each with its addresses, bytes received and sent, and rates |
| `connections` | `total`, `by_status`, and `all_users`: `false` when only your own processes' sockets could be read, as on macOS without `sudo` |
| `processes` | `total`, and the ten highest by CPU (`top_cpu`) and memory (`top_memory`). `cpu_percent` is per core, so it can pass 100 |
| `battery` | `percent` and `plugged_in`, or `null` without a battery |

On macOS, read `percent` from the disk, not from the `/` partition: `/` holds only the system, and your files are on another volume of the same disk.

- Sizes are in bytes, rates in bytes per second, and anything your machine doesn't report is `null`
- Process command lines are left out, since they can hold passwords. Hostname, IP addresses and user names are included, so check before you share the output
- Errors go to stderr with a non-zero exit code, so stdout is either JSON or empty
- `schema_version` goes up when a field is renamed, removed or changes meaning; new fields can appear at any time

## Theme

Switch theme while running with `Ctrl+P` → Theme; graphs and selections are kept and the choice is remembered. `SOT_THEME=cyberpunk` sets the default. Flags win over `SOT_THEME`, which wins over the config file.

```sh
SOT_THEME=cyberpunk sot
sot --theme classic
```
