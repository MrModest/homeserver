# Mail relay

This role runs one SMTP-to-Telegram gateway. Apps will send notifications to
`mail-relay:2525` on `nginxnetwork`, using plain SMTP without authentication.
The gateway forwards them only to the configured Telegram chat. Envelope sender
and recipient addresses are message metadata: nothing is delivered to email
recipients, no external MX is contacted, and no email bounces are generated.
The gateway is deployed; app SMTP settings are managed by their own roles.

## Container and delivery

The image is built locally as `homeserver/mail-relay:telegram-html` from
`KostyaEsmukov/smtp_to_telegram` commit
`94c1c3831ac26485966a97a9f370ba85aaa9e5a5`, with the formatting extension in
`files/formatter/`. The build runs the upstream tests and formatting tests.
It joins the existing `nginxnetwork` and has no Caddy route. Any container on
that network can submit notifications. Port 2525 is also published on the LAN
address for the Proxmox host and PBS; see [Hosts outside Docker](#hosts-outside-docker). Outbound
HTTPS to Telegram is required; no email account or DNS records are needed.

Postfix was removed because email delivery is no longer wanted. Gmail rejected
our earlier direct-MX test with `550 5.7.1` (IP not authorized for direct sending).
There is no persistent queue: Telegram or attachment-upload errors return SMTP
`421`, so sending apps must retry. Apps that do not retry can lose notifications
while Telegram is unavailable. Retrying after partial success can duplicate
messages or attachments. SMTP success means Telegram accepted the notification,
not that someone read it.

Telegram receives the envelope sender and recipients, subject and body. When
mail has an HTML part, the relay prefers it and sends Telegram HTML formatting:
bold headings and subject, bold/italic/underlined/struck text, named links,
paragraph breaks and bullet lists. Email layout tables become text rows; CSS,
scripts and page metadata are removed. Only HTTP, HTTPS and mailto links are
preserved. Addresses, subject and attachment details are escaped as text.
Plain-text mail stays literal, so its punctuation cannot become formatting.

If the formatted payload exceeds 4095 UTF-16 units, including markup, the relay
uses its existing plain-text message instead. Long plain-text messages get a
shortened preview plus the full text as a file. This conservative limit avoids
cutting HTML tags or exceeding Telegram's message limit. Attachments are uploaded as files or photos, up to
50 MiB per file (photos use the gateway's 10 MiB default); complete SMTP messages
are limited to the gateway's 50 MiB default, including MIME encoding. This is a
rendered notification, not an archive of the original MIME message. Bot chats
are not end-to-end encrypted, so reset links and documents also go there.

## Setup and deployment

Create a dedicated bot with BotFather's `/newbot`, open the new bot and send
`/start`. Obtain the destination chat ID from the bot's `getUpdates` response.
Add these values to the encrypted vault yourself:

```yaml
v_mail_relay:
  telegram_bot_token: '123456789:replace-with-the-bot-token'
  telegram_chat_id: '123456789'
```

`main.yml` passes these as `mlr_telegram_bot_token` and `mlr_telegram_chat_id`.
The shared `tasks/compose_up.yml` flow renders Compose and `.env` with mode `0600`
for this role only. It creates the usual role dataset, but the gateway stores no
persistent data and mounts no volumes. Ansible copies the formatter build context
before starting Compose and rebuilds it on deployment. The first build needs
access to GitHub, the Go module proxy and the base image registry.

After approval, deploy only this role:

```sh
ansible-playbook main.yml --tags mail_relay
```

For the first test, submit one plain-text message from a container on
`nginxnetwork` to `mail-relay:2525`, using `notify@telegram.invalid` as the
recipient, then check the SMTP response, container logs and Telegram chat. Follow
with an HTML message containing bold text and a named link, then a small
attachment. Confirm that formatting renders without visible tags and a Telegram outage
returns an SMTP error before enabling more notifications.

## Sending apps

These apps use `mail-relay:2525` on the shared `nginxnetwork`, without SMTP
credentials. Each sends as `<app>@modestlab.dev`; the relay treats recipients as
metadata and sends everything to Telegram.

| App | Plain SMTP setting | Authentication |
| --- | --- | --- |
| Grafana | `GF_SMTP_STARTTLS_POLICY=NoStartTLS` | Empty user/password |
| Forgejo | `FORGEJO__mailer__PROTOCOL=smtp` | Empty mailer user/password |
| Authentik server and worker | `AUTHENTIK_EMAIL__USE_TLS=false`, `USE_SSL=false` | Empty username/password |
| Paperless | `PAPERLESS_EMAIL_USE_TLS=false`, `USE_SSL=false` | Empty host user/password |
| n8n user management | `N8N_SMTP_SSL=false`, `N8N_SMTP_STARTTLS=false` | Empty SMTP user/password |
| Mealie | `SMTP_AUTH_STRATEGY=NONE` | Empty user/password |
| Planka | `SMTP_SECURE=false` | Empty user/password |
| OpenCloud | `NOTIFICATIONS_SMTP_ENCRYPTION=none` | `NOTIFICATIONS_SMTP_AUTHENTICATION=none`, empty credentials |
| Linkwarden | `EMAIL_SERVER=smtp://mail-relay:2525/?ignoreTLS=true` | No URL credentials |

Planka does not expose a separate STARTTLS-disable setting in this version.
With implicit TLS off, its mail client stays in plaintext because
the gateway does not advertise STARTTLS. WUD has no notification triggers; it
only supplies container versions to glance-ext. OpenCloud's notifications service is
enabled. The n8n settings cover account emails only; workflow email nodes still
need an SMTP credential configured in n8n.

Public email links use the apps' HTTPS domains from `g_services`. n8n sets
`N8N_EDITOR_BASE_URL` and `WEBHOOK_URL` on server and worker; Grafana sets
`GF_SERVER_ROOT_URL`. Linkwarden sets `BASE_URL` to its public origin and
`NEXTAUTH_URL` to that origin plus `/api/v1/auth`, as required by v2.12.2.

Paperless uses `paperless-app` as its internal hostname so Python sends a valid
SMTP EHLO name; its `paperless_app` container name and proxy address are unchanged.

For apps managed through their UI/database (Immich, Wallos, Sonarr, Prowlarr,
changedetection, Readeck and Backrest), enter `mail-relay` as host, port `2525`,
TLS/SSL/STARTTLS off, and no username/password. Use `<app>@modestlab.dev` as sender
and `notify@modestlab.dev` as recipient where a recipient is required.
Backrest uses a Shoutrrr email hook; disable encryption and authentication there.
Tududi is disabled and has not been changed. Grist's SMTP notifications are
edition-dependent and were not changed.

## Hosts outside Docker

The relay also listens on `192.168.178.34:2525` (`mlr_smtp_listen_address`), for
machines that cannot join `nginxnetwork`. The relay has no SMTP authentication,
and the homeserver has no host firewall, so a Docker-published port would accept
mail from any LAN or Tailscale client. The port is bound to the LAN address only,
and the `mail-relay-firewall` systemd unit accepts it only from the hosts in
`mlr_smtp_allowed_sources`:

| Host | Address |
| --- | --- |
| Proxmox host (hp-elitedesk) | `192.168.178.115` |
| Proxmox Backup Server VM | `192.168.178.117` |

The unit runs `/usr/local/sbin/mail-relay-firewall` before `docker.service`, so
Docker never publishes the port without the filter. The script fills a
`MAIL-RELAY` chain with one `RETURN` rule per allowed source and a final `DROP`,
then jumps to it from `DOCKER-USER`. Docker rewrites the destination of published
ports before `DOCKER-USER`, so the jump matches the original address and port
with `conntrack --ctdir ORIGINAL`. Replies and traffic between containers are not
affected. Changing the allowed hosts reruns the script through the
`Apply mail relay firewall` handler.

Check the rules on the homeserver:

```sh
sudo iptables -S MAIL-RELAY
sudo iptables -S DOCKER-USER
```

In Proxmox VE and PBS, add an SMTP notification target with server
`192.168.178.34`, port `2525`, encryption off and no username or password.
