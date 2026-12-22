# Ansible playbook to configure a home server

> [!WARNING]
> Still In Progress

## Requirements

- Ubuntu Server 22.04 LTS
- First installation should be finished before this playbook to run

## Run from a control machine

Install ansible-core 2.21 or newer, SOPS 3.13.3 or newer, and the Ansible
collections from `requirements.yml`. Keep a local `inventory.yml` and make
sure Ansible can reach the hosts over SSH.

The playbooks decrypt `vars/vault.sops.yml` with an age private key. SOPS looks
for `sops/age/keys.txt` under `$XDG_CONFIG_HOME` when set. The default directory
is `~/.config` on Linux and `~/Library/Application Support` on macOS. Set
`SOPS_AGE_KEY_FILE` if your key lives elsewhere. Keep the private key outside Git.

To give another control machine access, use `age-keygen` from age 1.4 or newer
to generate a separate post-quantum key there. Add only its `age1pq1…` public
recipient to `.sops.yaml`. From a machine that already has
access, run `sops updatekeys vars/vault.sops.yml` and commit the updated files.
Each enrolled machine can read the entire vault.

Check decryption with `sops decrypt vars/vault.sops.yml >/dev/null`. Edit
secrets with `sops edit vars/vault.sops.yml`.

## Application state and restores

Ansible provisions Grafana datasources. Restore Grafana dashboards from the
Grafana data backup.

Ansible seeds the Hatchdoor vault registry on first deployment. Hatchdoor owns
the registry after that. Recover the live registry from its state backup.

Ansible installs Cronicle and the PostgreSQL dump helper. Cronicle manages the
live job schedules. Restore those definitions from Cronicle state.

## Current hardware

- Home server CPU: Intel Xeon E3-1245 v5, 4 cores / 8 threads, 3.5 GHz base and up to 3.9 GHz turbo.
- Supported instruction extensions include SSE4.1, SSE4.2, and AVX2 ([Intel specifications](https://www.intel.com/content/www/us/en/products/sku/88173/intel-xeon-processor-e31245-v5-8m-cache-3-50-ghz/specifications.html)).

## Recommended configurations
- Boot system and root in a dedicated SSD drive with the default ext4 partitioning and stores nothing but OS
- All other drives are formatted into ZFS pools
  - a "fast" pool with 2 SSD in a mirror mode (~256Gb each)
    - to store applications data, caches and other I/O demanded files
  - a "slow" pool with 2 HDD in a mirror mode (~2Tb each)
    - to store media files or other big amoung of applications data (like photos or documents)
  - a "very big and slow" pool with 1 HDD in a stripe mode (~8Tb)
    - to store big files that doesn't need to be redundant or backed up (for example, something that easily retractable from the internet)

## Remarks
- Users
  - `apps` to run all non-priviliged contaners
  - `homessh` to connect via ssh
  - `sambashare` to connect to SMB share via clients
- Variables
  - with prefix `g_`
    - described in `group_vars/all.yml`
    - meant to be "global" across the whole homeserver
    - to store all global values except passwords/secrets
  - with prefix `v_`
    - stored in `vars/vault.sops.yml` with SOPS-encrypted values
  - with prefix `p_`
    - described in `main.yaml` (the entrypoint-playbook) in `vars` section
    - meant to be playbook-run scoped variables
  - another prefixes like `bkrs_`
    - described in a dedicated role's `defaults` directory
    - meant to be a role-scoped variables aka "role's input parameters"
- Permissions
  - `0644` - More relevant for files
    - Owner can read & write.
    - Group and Other can only read
  - `0754` - More relevant for directories
    - Owner can everything
    - Group can read and "open" directory (see what inside), but can't write
    - Other can only see the directory, but can't "go inside" nor write.
- Directory structure
  - `/` only for OS
  - `/mnt/pools` to mount ZFS pools
  - `/mnt/pools/<fast|slow>/apps-data/<app's name>` stores all stuff dedicated to the given app directly
  - `/mnt/pools/fast/docker/data-root` is dedicated to store all docker related stuff instead of `/var/lib/docker`
- [Files Structure](docs/Files%20Structure.md)

## Docker daemon configuration

```jsonc
{
  "data-root": "/mnt/pools/fast/docker/data-root",
  "storage-driver": "overlay2", // no needs to use zfs-driver since zfs 2.0
  "log-driver": "json-file", // Alloy collects these logs for Loki
  "log-opts": {
    "max-size": "1m",
    "max-file": "1"
  },
  "metrics-addr" : "0.0.0.0:9323", // for 'prometheus'
  "experimental" : true
}
```

---


# ToDo

### Server
- [ ] Configure observability
  - [x] Configure Docker containers observability with Loki/Prometheus/Grafana
  - [x] Configure internal bridges between Prometheus and apps that pushes metrics
    - [x] Fix docker metrics providing
    - [x] Fix immich metrics providing
  - [ ] Configure host logs and metrics
    - [x] Collect `/var/log/*` with Alloy and send it to Loki
    - [x] Push Storage/RAM/CPU of host machine to Prometheus
    - [ ] Collect ZFS related metrics
      - [ ] Error rate
      - [ ] Datasets
      - [ ] Snapshots
- [x] Configure Samba
  - [ ] Configure MacOS TimeMachine backup
- [x] Configure reverse-proxy
- [x] Configure HTTPS
- [ ] Configure backups
  - [x] Install [backrest](https://github.com/garethgeorge/backrest)
  - [x] Schedule local backups
  - [ ] Shedule remote backups
    - [x] WebDAV MailRu Cloud
    - [x] Google Drive
    - [ ] Yandex.Disk
    - [ ] Mega
    - [x] Backblaze B2
  - [x] Configure DB dumps
  - [ ] Configure auto snapshoting
  - [ ] Configure backuping from snapshots
  - [ ] Create off-site backup
- [x] Configure remote access without public exposure (Tailscale)
- [x] Configure SSO
  - [x] Deploy [authentik](https://docs.goauthentik.io/docs/install-config/configuration/)
  - [x] Configure [OAuth2](https://docs.goauthentik.io/docs/add-secure-apps/providers/oauth2/create-oauth2-provider)
    - [ ] [twik](https://docs.goauthentik.io/docs/install-config/reverse-proxy) for reverse-proxy support
  - [ ] Configure [LDAP](https://docs.goauthentik.io/docs/add-secure-apps/providers/ldap/)
  - [x] Configure SSO for Immich as a first app ([doc](https://docs.goauthentik.io/integrations/services/immich/))
- [x] Configure local DNS
  - [x] Deploy Pi-hole on the Raspberry Pi with `pi_main.yml`

### Docker Applications
- [x] [Immich](https://github.com/immich-app/immich)
- [ ] ~~[Dockge](https://github.com/louislam/dockge)~~
- [x] [Paperless](https://github.com/paperless-ngx/paperless-ngx)
- [x] [OpenCloud](https://github.com/opencloud-eu/opencloud)
- [x] [glance](https://github.com/glanceapp/glance)
- [x] [Karakeep](https://github.com/karakeep-app/karakeep)
- [X] [Wallos](https://github.com/ellite/Wallos)
- [x] [Cronicle](https://github.com/jhuckaby/Cronicle)
  - [ ] Move to docker container
- [x] [AriaNg](https://hub.docker.com/r/hurlenko/aria2-ariang)
- [ ] [metube](https://github.com/alexta69/metube)
- [x] [Jellyfin](https://jellyfin.org/docs/general/installation/container)
- [x] [Grist](https://github.com/gristlabs/grist-core)
- [x] [SilverBullet](https://github.com/silverbulletmd/silverbullet)
- [x] [Planka](https://github.com/plankanban/planka)
- [x] [n8n](https://docs.n8n.io/hosting/installation/docker/)
- [ ] [NoteCalc](https://github.com/bbodi/notecalc3)
- [ ] [Open Speed Test](https://hub.docker.com/r/openspeedtest/latest)
- [x] [changedetection.io](https://github.com/dgtlmoon/changedetection.io)
- [x] [Homelable](https://github.com/Pouzor/homelable)
- [ ] Syncthings
  - [ ] Configure sync Paperless folders to OpenCloud

### "Bare metal" Applications
  - [ ] ~~[Cockpit](https://cockpit-project.org/)~~
  - [ ] [Kasm](https://www.kasmweb.com/docs/latest/install/single_server_install.html)
