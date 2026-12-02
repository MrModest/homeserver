# Nogon

Deploys [Nogon](https://nogon.eu/docs/docker) (formerly Hister), pinned to
`ghcr.io/asciimoo/nogon:v0.22.0`.

The container runs as the shared application UID/GID instead of the image's
default `65532:65532`, matching ownership created by `tasks/compose_up.yml`.
`XDG_CONFIG_HOME` points inside the data mount so this UID can save preferences.
It joins `nginxnetwork` without publishing host ports. Caddy routes
`nogon.{{ p_base_domain }}` to `nogon:4433` through `vars/apps.yml`.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `ngon_app_version` | `v0.22.0` | Container image tag |
| `ngon_app_host` | `nogon.{{ p_base_domain }}` | Hostname for the HTTPS base URL |
| `ngon_access_token` | Empty; required | Shared login and API token |

Add a strong random `v_nogon.access_token` to `vars/vault.yml` using
`ansible-vault edit vars/vault.yml`. The main playbook passes it to the role.
The generated `.env` is readable only by the application user (`0600`).
The web UI prompts for this token; configure the same token in the browser
extension. Multiple-user and proxy authentication remain disabled.

## Persistent data

The role creates the `{{ p_dirs.apps_data_ds }}/nogon` ZFS dataset and mounts
`{{ p_dirs.apps_data }}/nogon/data` at `/nogon/data`. The working directory and
`NOGON_DATA_DIR` both point there, keeping indexes, settings and other runtime
data across container updates. This is a new installation; it does not migrate
an existing Hister dataset.

## Deployment

With the existing Docker network and Caddy installation in place:

```sh
ansible-playbook main.yml --tags nogon,update_caddyfile
```

The `nogon` tag deploys only this application; `update_caddyfile` registers the
new route and restarts Caddy if its configuration changed.
