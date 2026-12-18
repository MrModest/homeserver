#!/usr/bin/env bash
set -eu

repo_dir=$(cd -- "$(dirname -- "$0")/.." && pwd)
work_dir=$(mktemp -d)
trap 'rm -rf -- "$work_dir"' EXIT

python3 - "$repo_dir" "$work_dir" <<'PY' > "$work_dir/aliases.sh"
import sys
from pathlib import Path

from jinja2 import Template

repo_dir, work_dir = sys.argv[1:]
template = Path(repo_dir, 'roles/init_setup/templates/aliases.sh.j2').read_text()
print(Template(template).render(
    p_dirs=dict(backups_root=work_dir, apps_data='/unused', compose_files='/unused'),
    p_apps_user=dict(user='apps', group='apps'),
))
PY
bash -n "$work_dir/aliases.sh"
source "$work_dir/aliases.sh"

sudo() {
    if [[ $1 != chown ]]; then
        "$@"
    fi
}

date() {
    case $1 in
        +%Y-*) echo 2026-12-18_01-00-00 ;;
        --date=yesterday) echo 2026-12-17 ;;
    esac
}

docker() {
    if [[ $dump_fails == yes ]]; then
        echo 'partial dump'
        echo 'simulated pg_dumpall error' >&2
        return 1
    fi
    [[ $* == 'exec authentik-postgres sh -c exec pg_dumpall -w -c -U "${POSTGRES_USER:-postgres}"' ]] || return 1
    echo 'complete dump'
}

gzip() {
    [[ $gzip_fails == no ]] || return 1
    command gzip "$@"
}

dump_dir=$work_dir/db_dumps/authentik
previous=$dump_dir/dump-authentik-postgres-2026-12-17_01-00-00.sql.gz
current=$dump_dir/dump-authentik-postgres-2026-12-18_01-00-00.sql.gz
mkdir -p -- "$dump_dir"
touch -- "$previous"

for failure in dump compression; do
    dump_fails=no gzip_fails=no
    if [[ $failure == dump ]]; then dump_fails=yes; else gzip_fails=yes; fi
    if output=$(d-db-dump authentik authentik-postgres 2>&1); then
        echo "Expected $failure failure to return nonzero" >&2
        exit 1
    fi
    [[ $output != *'Database dump saved'* ]]
    [[ $(ls -A -- "$dump_dir") == "${previous##*/}" ]]
done

dump_fails=no gzip_fails=no
mkdir -- "$current"
if output=$(d-db-dump authentik authentik-postgres 2>&1); then
    echo 'Expected publication failure to return nonzero' >&2
    exit 1
fi
[[ $output != *'Database dump saved'* ]]
rmdir -- "$current"
[[ $(ls -A -- "$dump_dir") == "${previous##*/}" ]]

d-db-dump authentik authentik-postgres
[[ $(gzip -dc -- "$current") == 'complete dump' ]]
[[ $(ls -A -- "$dump_dir") == "${current##*/}" ]]
echo 'PASS: dump, compression and publication failures propagate, and success publishes before retention'
