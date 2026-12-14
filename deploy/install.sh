#!/usr/bin/env bash
#
# Install (or update) the PDF Letter Processor on an Ubuntu server.
#
#   curl -fsSL https://raw.githubusercontent.com/jsquyres/ps-pdf/main/deploy/install.sh | sudo bash
#
# This installs Docker, then runs the app behind Caddy, which gets and
# renews an HTTPS certificate from Let's Encrypt.  A daily systemd
# timer pulls and restarts the latest images.  The server needs a DNS
# name that points at it, and ports 80 and 443 open to the internet.
#
# The script prompts for its settings (on the terminal, even when the
# script itself is piped in).  Re-run it to change settings or to
# update immediately; the previous answers are the defaults.
#
# Where there is no terminal (e.g., cloud-init), give the settings as
# environment variables instead (through sudo: "sudo DOMAIN=... bash"):
#
#   DOMAIN                Required: the server's DNS name
#   ACME_EMAIL            Optional: email for Let's Encrypt notices
#   RECAPTCHA_SITE_KEY    Optional: reCAPTCHA v3 keys (both or
#   RECAPTCHA_SECRET_KEY            neither)
#
# For testing only: PS_PDF_TEST_LOCAL_CA=1 makes Caddy use a
# self-signed certificate instead of Let's Encrypt.

set -euo pipefail

INSTALL_DIR=/opt/ps-pdf
APP_IMAGE=ghcr.io/jsquyres/ps-pdf:latest
CADDY_IMAGE=caddy:2
# The images' org.opencontainers.image.source labels, used to clean
# up only this deployment's old images, and nothing else on the server
SOURCE_LABEL=org.opencontainers.image.source
IMAGE_SOURCES=(
    https://github.com/jsquyres/ps-pdf
    https://github.com/caddyserver/caddy-docker
)
UPDATE_UNIT=ps-pdf-update
# The app, Caddy and Docker need about 700 MB, so the server needs at
# least 1 GB of RAM.  The kernel keeps some for itself (a 1 GB
# DigitalOcean droplet reports 961 MiB), so the check allows for that.
MIN_MEMORY_MIB=850
# Google's page for loading a reCAPTCHA widget, which reports whether a
# site key may be used on a domain
RECAPTCHA_ANCHOR_URL=https://www.google.com/recaptcha/api2/anchor

SETTINGS=(DOMAIN ACME_EMAIL RECAPTCHA_SITE_KEY RECAPTCHA_SECRET_KEY)
# The settings given in the environment (even if empty)
declare -A FROM_ENV=()

info() { printf '\n==> %s\n' "$*"; }
warn() { printf 'WARNING: %s\n' "$*" >&2; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

#--------------------------------------------------------------------
# Preconditions
#--------------------------------------------------------------------

require_root() {
    if [[ $EUID -ne 0 ]]; then
        die 'Run this as root, e.g.: curl -fsSL <URL> | sudo bash'
    fi
}

check_os() {
    local id='' version_id=''
    if [[ -r /etc/os-release ]]; then
        # shellcheck disable=SC1091
        id=$(. /etc/os-release && echo "${ID:-}")
        # shellcheck disable=SC1091
        version_id=$(. /etc/os-release && echo "${VERSION_ID:-}")
    fi
    [[ $id == ubuntu ]] || die 'This script only supports Ubuntu.'
    if [[ $version_id != 26.04 ]]; then
        warn "This script was tested on Ubuntu 26.04, not $version_id."
    fi
}

check_memory() {
    local total_kib
    total_kib=$(awk '/^MemTotal:/ { print $2 }' /proc/meminfo)
    [[ $total_kib =~ ^[0-9]+$ ]] || die 'Cannot read /proc/meminfo.'
    if (( total_kib / 1024 < MIN_MEMORY_MIB )); then
        die "This server has $(( total_kib / 1024 )) MiB of RAM, but" \
            'the app needs at least 1 GB.'
    fi
}

#--------------------------------------------------------------------
# Settings
#--------------------------------------------------------------------

# Note which settings were given in the environment.  Even an empty
# value counts: e.g., RECAPTCHA_SITE_KEY= clears a previous key.
init_settings() {
    local var
    for var in "${SETTINGS[@]}"; do
        if [[ -v $var ]]; then
            FROM_ENV[$var]=1
        else
            printf -v "$var" '%s' ''
        fi
    done
    PS_PDF_TEST_LOCAL_CA=${PS_PDF_TEST_LOCAL_CA:-}
}

# True if we can prompt on the terminal
can_prompt() {
    (exec < /dev/tty) 2> /dev/null
}

# Use the settings from a previous run as defaults (settings given in
# the environment take precedence)
read_previous_settings() {
    local file=$INSTALL_DIR/.env key value
    [[ -f $file ]] || return 0
    while IFS='=' read -r key value; do
        case $key in
            DOMAIN|ACME_EMAIL|RECAPTCHA_SITE_KEY|RECAPTCHA_SECRET_KEY)
                if [[ -z ${FROM_ENV[$key]:-} ]]; then
                    printf -v "$key" '%s' "$value"
                fi
                ;;
        esac
    done < "$file"
}

# Prompt for a value; keep the current one if the answer is empty, or
# clear it if the answer is "-".  Usage: prompt VAR "Question" [secret]
prompt() {
    local var=$1 question=$2 secret=${3:-} current=${!1} answer
    if [[ -n $current && -n $secret ]]; then
        question+=" [currently set; Enter keeps it, '-' clears it]"
    elif [[ -n $current ]]; then
        question+=" [$current]"
    fi
    printf '%s: ' "$question" > /dev/tty
    if [[ -n $secret ]]; then
        IFS= read -r -s answer < /dev/tty
        printf '\n' > /dev/tty
    else
        IFS= read -r answer < /dev/tty
    fi
    case $answer in
        '') ;;
        -) printf -v "$var" '%s' '' ;;
        *) printf -v "$var" '%s' "$answer" ;;
    esac
}

prompt_for_settings() {
    {
        echo
        echo 'PDF Letter Processor settings.  Press Enter to accept the'
        echo 'value in [brackets]; for optional settings, enter "-" to'
        echo 'clear the current value.'
        echo
    } > /dev/tty
    prompt DOMAIN 'DNS name of this server (e.g., pdf.example.com)'
    prompt ACME_EMAIL "Email for Let's Encrypt notices (optional)"
    prompt RECAPTCHA_SITE_KEY 'reCAPTCHA v3 site key (optional)'
    prompt RECAPTCHA_SECRET_KEY 'reCAPTCHA v3 secret key (optional)' \
        secret
}

# Check the settings; print a message for each problem
settings_are_valid() {
    local ok=0 key
    local domain_re='^[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?'
    domain_re+='(\.[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?)+$'
    local email_re='^[^[:space:]@]+@[^[:space:]@]+\.[^[:space:]@]+$'

    if [[ ! $DOMAIN =~ $domain_re ]]; then
        warn "Invalid or missing DNS name: '$DOMAIN'"
        ok=1
    fi
    if [[ -n $ACME_EMAIL && ! $ACME_EMAIL =~ $email_re ]]; then
        warn "Invalid email address: '$ACME_EMAIL'"
        ok=1
    fi
    for key in RECAPTCHA_SITE_KEY RECAPTCHA_SECRET_KEY; do
        if [[ ! ${!key} =~ ^[A-Za-z0-9_-]*$ ]]; then
            warn "$key contains invalid characters"
            ok=1
        fi
    done
    if [[ -n $RECAPTCHA_SITE_KEY && -z $RECAPTCHA_SECRET_KEY ]] ||
       [[ -z $RECAPTCHA_SITE_KEY && -n $RECAPTCHA_SECRET_KEY ]]; then
        warn 'Give both reCAPTCHA keys, or neither'
        ok=1
    fi
    if [[ -n $RECAPTCHA_SITE_KEY &&
          $RECAPTCHA_SITE_KEY == "$RECAPTCHA_SECRET_KEY" ]]; then
        warn 'The reCAPTCHA site key and secret key must differ'
        ok=1
    fi
    return $ok
}

collect_settings() {
    read_previous_settings
    if ! can_prompt; then
        settings_are_valid ||
            die 'Invalid or missing settings (see above).'
        return
    fi
    prompt_for_settings
    until settings_are_valid; do
        echo 'Please try again.' > /dev/tty
        prompt_for_settings
    done
}

check_dns() {
    if ! getent ahosts "$DOMAIN" > /dev/null; then
        warn "$DOMAIN does not resolve yet.  HTTPS will not work" \
             "until its DNS points at this server."
    fi
}

#--------------------------------------------------------------------
# reCAPTCHA checks.  Google offers no way to check a secret key
# without a token from a browser, so these catch only some mistakes,
# and only warn.
#--------------------------------------------------------------------

# A key pair's site and secret keys are 40 characters long, and the
# first 13 are the same
check_recaptcha_key_pair() {
    local site=$RECAPTCHA_SITE_KEY secret=$RECAPTCHA_SECRET_KEY
    if (( ${#site} != 40 || ${#secret} != 40 )) ||
       [[ ${site:0:13} != "${secret:0:13}" ]]; then
        warn 'The reCAPTCHA keys do not look like the site key and' \
             'secret key of the same reCAPTCHA key.'
    fi
}

# Print Google's complaint about using the site key on $DOMAIN, if it
# has one.  Print nothing if Google cannot be reached.
recaptcha_site_key_error() {
    local origin page re='Invalid (domain for site key|site key)'
    origin=$(printf 'https://%s:443' "$DOMAIN" | base64 -w 0 |
             tr '+/' '-_' | tr -d '=')
    page=$(curl -fsS --max-time 10 -G "$RECAPTCHA_ANCHOR_URL" \
               --data-urlencode "k=$RECAPTCHA_SITE_KEY" \
               --data-urlencode "co=$origin" \
               --data-urlencode hl=en \
               --data-urlencode size=invisible 2> /dev/null) || return 0
    if [[ $page =~ $re ]]; then
        echo "${BASH_REMATCH[0]}"
    fi
}

check_recaptcha_domain() {
    case $(recaptcha_site_key_error) in
        'Invalid domain for site key')
            warn "The reCAPTCHA key does not allow $DOMAIN, so uploads" \
                 'will fail.  Add it to the key'"'"'s domains in the' \
                 'reCAPTCHA admin console.  (If you just did, it can' \
                 'take a few minutes to take effect.)' ;;
        'Invalid site key')
            warn 'Google does not recognize the reCAPTCHA site key.' ;;
    esac
}

check_recaptcha() {
    if [[ -z $RECAPTCHA_SITE_KEY ]]; then
        warn 'reCAPTCHA is not configured: the site will accept' \
             'uploads from bots.'
        return
    fi
    check_recaptcha_key_pair
    check_recaptcha_domain
}

#--------------------------------------------------------------------
# Installation
#--------------------------------------------------------------------

# Refuse Docker installs this script cannot manage
check_existing_docker() {
    if command -v snap > /dev/null &&
       snap list docker > /dev/null 2>&1; then
        die 'Docker is installed as a snap, which this script does' \
            'not support.  Remove it ("sudo snap remove docker"), or' \
            'use a fresh server.'
    fi
    if ! docker compose version > /dev/null 2>&1; then
        die 'Docker is installed, but without the Docker Compose' \
            'plugin.  Install it (docker-compose-plugin with' \
            "Docker's own packages, or docker-compose-v2 with" \
            "Ubuntu's), then re-run this script."
    fi
}

install_docker() {
    if command -v docker > /dev/null; then
        check_existing_docker
        info 'Docker and Docker Compose are already installed'
    else
        info 'Installing Docker'
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -q
        apt-get install -y -q docker.io docker-compose-v2
    fi
    systemctl enable --now docker
}

# Write stdin to a file with the given mode, replacing it atomically.
# Exits the script on any error.
write_file() {
    local path=$1 mode=$2 tmp
    tmp=$(mktemp "$path.XXXXXX") || die "Cannot write $path"
    if ! { cat > "$tmp" && chmod "$mode" "$tmp" &&
           mv -f "$tmp" "$path"; }; then
        rm -f "$tmp"
        die "Cannot write $path"
    fi
}

write_env_file() {
    write_file "$INSTALL_DIR/.env" 600 <<EOF
# Written by install.sh: re-run it to change these settings.
DOMAIN=$DOMAIN
ACME_EMAIL=$ACME_EMAIL
RECAPTCHA_SITE_KEY=$RECAPTCHA_SITE_KEY
RECAPTCHA_SECRET_KEY=$RECAPTCHA_SECRET_KEY
EOF
}

caddyfile_contents() {
    echo '# Written by install.sh: re-run it to change these settings.'
    if [[ -n $ACME_EMAIL ]]; then
        printf '{\n\temail %s\n}\n\n' "$ACME_EMAIL"
    fi
    printf '%s {\n' "$DOMAIN"
    if [[ -n $PS_PDF_TEST_LOCAL_CA ]]; then
        printf '\ttls internal\n'
    fi
    printf '\treverse_proxy app:5000\n}\n'
}

write_caddyfile() {
    mkdir -p "$INSTALL_DIR/caddy"
    caddyfile_contents | write_file "$INSTALL_DIR/caddy/Caddyfile" 644
}

write_compose_file() {
    write_file "$INSTALL_DIR/compose.yaml" 644 <<EOF
# Written by install.sh: re-run it rather than editing this file.
name: ps-pdf

services:
  app:
    image: $APP_IMAGE
    restart: unless-stopped
    environment:
      RECAPTCHA_SITE_KEY: \${RECAPTCHA_SITE_KEY}
      RECAPTCHA_SECRET_KEY: \${RECAPTCHA_SECRET_KEY}
      # Log client addresses from Caddy's X-Forwarded-For header
      TRUSTED_PROXY_COUNT: "1"
    volumes:
      - ./logs:/var/log/pdf-processor

  caddy:
    image: $CADDY_IMAGE
    restart: unless-stopped
    depends_on:
      - app
    ports:
      - "80:80"
      - "443:443"
      - "443:443/udp"
    volumes:
      - ./caddy:/etc/caddy:ro
      - caddy-data:/data
      - caddy-config:/config

volumes:
  caddy-data:
  caddy-config:
EOF
}

# The update service's commands to remove the old images it replaced
prune_exec_lines() {
    local source
    for source in "${IMAGE_SOURCES[@]}"; do
        printf 'ExecStart=/usr/bin/docker image prune -f --filter %s\n' \
            "label=$SOURCE_LABEL=$source"
    done
}

write_update_timer() {
    write_file "/etc/systemd/system/$UPDATE_UNIT.service" 644 \
        <<EOF
[Unit]
Description=Update the PDF Letter Processor to the latest images
Wants=network-online.target
After=network-online.target docker.service
Requires=docker.service

[Service]
Type=oneshot
WorkingDirectory=$INSTALL_DIR
ExecStart=/usr/bin/docker compose pull --quiet
ExecStart=/usr/bin/docker compose up -d --remove-orphans
$(prune_exec_lines)
EOF
    write_file "/etc/systemd/system/$UPDATE_UNIT.timer" 644 \
        <<EOF
[Unit]
Description=Daily update of the PDF Letter Processor

[Timer]
OnCalendar=*-*-* 03:00:00
RandomizedDelaySec=1h
Persistent=true

[Install]
WantedBy=timers.target
EOF
    systemctl daemon-reload
    systemctl enable --now "$UPDATE_UNIT.timer"
}

write_logrotate_config() {
    write_file /etc/logrotate.d/ps-pdf 644 <<EOF
$INSTALL_DIR/logs/*.log {
    weekly
    rotate 8
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
}
EOF
}

write_config_files() {
    info "Writing configuration to $INSTALL_DIR"
    mkdir -p "$INSTALL_DIR/logs"
    write_env_file
    write_caddyfile
    write_compose_file
    write_logrotate_config
    info 'Setting up the daily update timer'
    write_update_timer
}

start_services() {
    info 'Downloading the latest images and starting the services'
    cd "$INSTALL_DIR"
    docker compose up -d --pull always --remove-orphans
    reload_caddy
    prune_old_images
}

# Remove the old images that this deployment's updates replaced (and
# no other images on the server)
prune_old_images() {
    local source
    for source in "${IMAGE_SOURCES[@]}"; do
        docker image prune -f \
            --filter "label=$SOURCE_LABEL=$source" > /dev/null
    done
}

# A running Caddy does not notice a changed Caddyfile on its own, so
# always reload it (this does nothing if the configuration did not
# change).  Retry while a just-started Caddy is still starting up.
reload_caddy() {
    local output _
    for _ in $(seq 1 15); do
        if output=$(docker compose exec -T caddy caddy reload \
                        --config /etc/caddy/Caddyfile \
                        --adapter caddyfile 2>&1); then
            return 0
        fi
        sleep 2
    done
    printf '%s\n' "$output" >&2
    die 'Could not apply the Caddy configuration (see above).'
}

wait_until_serving() {
    local insecure=() _
    [[ -n $PS_PDF_TEST_LOCAL_CA ]] && insecure=(--insecure)
    info "Waiting for https://$DOMAIN/ to respond"
    for _ in $(seq 1 45); do
        if curl -fsS -o /dev/null --max-time 5 "${insecure[@]}" \
                --resolve "$DOMAIN:443:127.0.0.1" \
                "https://$DOMAIN/robots.txt" 2> /dev/null; then
            return 0
        fi
        sleep 2
    done
    return 1
}

print_summary() {
    cat <<EOF

The PDF Letter Processor is installed: https://$DOMAIN/

  Settings and files:   $INSTALL_DIR
  Change settings:      re-run this script
  Update now:           sudo systemctl start $UPDATE_UNIT
  Automatic updates:    daily, between 03:00 and 04:00 (server time)
  App logs:             $INSTALL_DIR/logs/
  Service logs:         cd $INSTALL_DIR && sudo docker compose logs
EOF
}

main() {
    require_root
    check_os
    check_memory
    init_settings
    collect_settings
    check_dns
    check_recaptcha
    install_docker
    write_config_files
    start_services
    if wait_until_serving; then
        print_summary
    else
        print_summary
        warn "https://$DOMAIN/ is not responding yet.  Check that its" \
             "DNS points at this server and that ports 80 and 443 are" \
             "open, then see: cd $INSTALL_DIR && sudo docker compose" \
             "logs caddy"
        exit 1
    fi
}

# Everything runs from here, so a partially downloaded script does
# nothing
main "$@"
