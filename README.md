# DardaTech platform

This repository owns the native conventions, installed version reporting, bounded child process, Codex profile projection, event validation, catalog and conformance tools. The Codex and version code was extracted from sigbrk/docsrc at 9cc522f. dardatech/ui owns controls and assets. Consumers own everything that decides what may run or persist.

Verify with `uv run --locked pytest && uv build`. In each consumer pin the published full Git SHA in pyproject.toml, run `uv lock && uv sync --locked`, then follow [the sync instructions](conventions/common.md). Run `uv run --locked python -m dardatech_platform.conformance` alongside application integration tests. Provide platform.json with cli, distribution, command_first (installation after verb) and commands mapping init, serve, start, stop, logs, status and doctor to verbs or null for host management. Status and doctor are required.

## Scheduler follow-up

Leave sigbrk/docsrc src/docsrc/connectors/scheduler.py in place. With a concrete second caller and an explicit quota owner, consider extracting fair scheduling, provider/account/endpoint budgets, Retry-After, cooldowns, jitter and backoff with fake clocks. Keep installation-wide gates including Twitter 429, source policy, durable leases, storage and writer ownership local. A library cannot coordinate quotas across processes.
