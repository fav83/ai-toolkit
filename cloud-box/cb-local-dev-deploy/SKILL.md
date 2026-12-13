---
name: cb-local-dev-deploy
description: Use for every local app deployment on dev-cloud-box, including publishing or updating a test website, deploying a new service, exposing a preview over Tailscale, cleaning up old local releases, or writing local deployment scripts. Applies to Shortbutgood, Fennec and future apps in any stack. Excludes production, one-off foreground debugging and standalone HTML reports.
---

# Local development deployments

Apply this policy when the task calls for a local deployment. Planning, reviewing or editing this skill alone does not authorize deploying anything. Keep production workflows, backups, remote environments and unrelated services unchanged.

## Identify the target

Confirm `hostname` is `dev-cloud-box` and `uname -m` is `x86_64`. Read project instructions and inspect the actual checkout, build inputs, running process or container, service definition, persistent paths, health endpoint, listeners, `tailscale serve status --json` and free disk space. Exclude unrelated unfinished changes. Use the app's local deploy command after checking it implements this policy. Keep enforcement in that command so direct runs behave consistently.

| App | Working directory and command | Loopback and private HTTPS |
| --- | --- | --- |
| Shortbutgood | `~/projects/nc-seo-niche-research/ai-series-dir` → `scripts/publish-local` | `127.0.0.1:5080` → https://dev-cloud-box.tail627c6e.ts.net/health/ready |
| Fennec | `~/projects/fennec` → `bash scripts/preview-deploy.sh` | `127.0.0.1:8000` → https://dev-cloud-box.tail627c6e.ts.net:8443/health |

For a new app, discover its stack and create or adapt a repeatable local command following the same lifecycle. Select unused ports. Bind to loopback, use a persistent user systemd service with lingering or a container restart policy, and publish privately via Tailscale Serve. Preserve existing routes including `/reports/`. Never reset Serve, enable Funnel, change access rules or alter the exe.dev proxy. For a new authorized route use `tailscale serve --bg --https=PORT http://127.0.0.1:LOCAL_PORT` and verify the mapping. Configure the correct application origin.

## Build, switch and verify

1. Serialize deployments per app. Stage privately in an app-owned temporary directory or candidate image. Target Linux x64 only. For .NET use `dotnet publish -c Release -r linux-x64 --self-contained false` with isolated intermediates. For containers target `linux/amd64` and include only runtime dependencies. Check for unwanted Windows, macOS and other architecture assets. Avoid deployment history, Git-based tags and commit logs.
2. Keep persistent data, config, secrets and user uploads outside replaceable output. Skip automatic local database backups. Preserve existing backups and manual backup commands. Run only necessary compatible migrations. Application rollback cannot undo schema changes.
3. Keep the working build available until the replacement passes bounded readiness checks. Confirm the intended process or image is serving the app. Check database readiness where applicable, loopback, the private HTTPS endpoint and a meaningful page. If VM DNS fails, use `curl --resolve HOST:PORT:ADDRESS` with the address from `tailscale ip -4` and normal certificate validation.
4. On failure, preserve or restore the previous working application, verify recovery and report the failure. Clean the failed candidate only when unused. If recovery is uncertain preserve recovery inputs and stop destructive cleanup.
5. After success retain only the active build. Remove superseded app releases, unused app images, temporary archives, staging and intermediate outputs. Bound or prune builder cache using an app-specific scope. Check live references and ownership before deletion. Avoid global Docker pruning, volume deletion, broad temp sweeps and following symlinks outside managed storage. Clean temporary outputs on failure as well.
6. Check the resulting release count, disk use and remaining files. When introducing or changing the workflow, validate consecutive deployments and exercise failure handling in isolation. Report the private link, health, storage change and any leftovers or verification gaps.
