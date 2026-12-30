# BAND NODE remote beta
- Personal server: localhost:5080, unchanged. Private project workspace: data/projects.
- Shared server: loopback localhost:5081, Waitress, separate data/band-projects (empty on installation). No original project/media is copied.
- HTTP Basic auth with generated random owner and node credentials. Only password digests are stored in the server configuration; one-time credentials are protected using Windows DPAPI under data. Share only the node account with invited members; owner can delete shared projects. All authenticated members can view/edit all shared projects. Do not upload sensitive/private media without permission.
- 100 MB upload limit, 5 min normal decode limit, queue limit and shared project count limit. Beta intended for trusted members, not general Internet signups.
- Reverse tunnel: Tailscale Funnel is HTTPS only and does not require a client on visitors' devices. Host allowlist must include only the verified Tailscale FQDN. Run the local server with --host <exact FQDN> before opening Funnel. No router/firewall port-forwarding is needed.
- Verify 401 without Basic auth or with incorrect login, 200 with member login, 404 for any private project ID, 403 for member DELETE and cross-origin mutations. Confirm the same behavior at the public HTTPS hostname before delivering it.
- Tests: tests/band_access_check.py and live localhost checks passed. Tailscale device link is active; exact host com-seockjun.tailbac92a.ts.net is allowlisted and returns 401 locally. The external HTTPS endpoint is not yet activated; waiting for Funnel feature approval.
- Tailscale Funnel docs: https://tailscale.com/docs/features/tailscale-funnel

- Windows Task Scheduler task NODE SCORE Band HTTPS is registered for current-user sign-in and now running. Local 5081 authorization check returned 401 from the scheduled instance. PC AC standby timeout is already disabled. Restart after login is configured but physical reboot has not been attempted.
