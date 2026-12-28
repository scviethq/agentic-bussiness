#!/bin/sh
# Coolify thử trên máy này.
#   lab.sh up       dựng, tạo tài khoản và token chỉ dùng trong lab
#   lab.sh images   đẩy các image test, next, next-broken đang có trên máy vào kho của lab
#   lab.sh down     xóa hết
# Xong thì: . .runtime/coolify-lab/env.sh && uv run pytest -m coolify -n 3 --dist loadgroup
set -eu
cd "$(dirname "$0")"
STATE="$(cd ../.. && pwd)/.runtime/coolify-lab"
export STATE
compose() { docker compose --env-file "$STATE/coolify.env" "$@"; }

prepare() {
    umask 077
    mkdir -p "$STATE"
    [ -f "$STATE/key" ] || ssh-keygen -q -t ed25519 -N '' -C coolify-lab -f "$STATE/key"
    if [ ! -f "$STATE/coolify.env" ]; then
        {
            printf 'APP_NAME=Coolify\nAPP_ENV=production\nAUTOUPDATE=false\nREGISTRY_URL=docker.io\nPUSHER_BACKEND_PORT=6001\nDB_USERNAME=coolify\n'
            echo "APP_ID=$(openssl rand -hex 16)"
            echo "APP_KEY=base64:$(openssl rand -base64 32)"
            for k in DB_PASSWORD REDIS_PASSWORD PUSHER_APP_ID PUSHER_APP_KEY PUSHER_APP_SECRET; do echo "$k=$(openssl rand -hex 24)"; done
        } > "$STATE/coolify.env"
        chmod 644 "$STATE/coolify.env"
    fi
    if [ ! -f "$STATE/web.pem" ]; then
        cd "$STATE"
        openssl req -x509 -newkey rsa:2048 -nodes -days 365 -keyout ca.key -out ca.pem -subj "/CN=coolify lab" 2>/dev/null
        openssl req -newkey rsa:2048 -nodes -keyout web.key -out web.csr -subj "/CN=lab.test" 2>/dev/null
        printf 'subjectAltName=DNS:*.lab.test\nbasicConstraints=CA:FALSE\n' > ext
        openssl x509 -req -in web.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 365 -extfile ext -out web.pem 2>/dev/null
        printf 'tls: {stores: {default: {defaultCertificate: {certFile: /state/web.pem, keyFile: /state/web.key}}}}\n' > tls.yaml
        cd - >/dev/null
    fi
}

case "${1:-}" in
    up)
        prepare
        # Traefik lên trước Coolify, như trên server thật: thấy cổng 80 đã có chủ thì Coolify không dựng proxy của nó.
        compose up -d --build host
        until compose exec -T host docker info >/dev/null 2>&1; do sleep 1; done
        compose exec -T host sh -c 'docker network inspect traefik_web >/dev/null 2>&1 || docker network create traefik_web
            docker inspect traefik >/dev/null 2>&1 || docker run -d --name traefik --restart unless-stopped \
                --network traefik_web -p 80:80 -p 443:443 -v /state:/state:ro -v /var/run/docker.sock:/var/run/docker.sock \
                traefik:v3.6.7 --providers.docker=true --providers.docker.exposedbydefault=false \
                --providers.file.filename=/state/tls.yaml --entrypoints.websecure.address=:443'
        compose up -d
        until curl -sf -m 3 http://127.0.0.1:18000/api/health >/dev/null; do sleep 2; done
        sleep 5
        {
            compose exec -T coolify sh -c 'cat > /tmp/setup.php; php artisan tinker --execute="$(cat /tmp/setup.php)"' < setup.php | grep '^export '
            echo "export COOLIFY_TEST_URL=http://127.0.0.1:18000 COOLIFY_TEST_DOMAIN=lab.test COOLIFY_TEST_IMAGE_PREFIX=lab-registry:5000"
            echo "export COOLIFY_TEST_PROXY_NETWORK=traefik_web COOLIFY_TEST_PROXY_ENTRYPOINT=websecure COOLIFY_TEST_PROXY_CERT_RESOLVER=le"
            echo "export HTTPS_PROXY=http://127.0.0.1:18081 NO_PROXY=127.0.0.1,localhost SSL_CERT_FILE='$STATE/ca.pem'"
        } > "$STATE/env.sh"
        ;;
    images)
        # Coolify chỉ kéo image còn thiếu, nên image cũ cùng số trên "server" phải xóa đi.
        compose exec -T host sh -c 'docker images -q "lab-registry:5000/*" | sort -u | xargs -r docker rmi -f' >/dev/null
        for tag in test next next-broken; do
            for name in api web backup; do
                docker tag "agentic/instance-$name:$tag" "127.0.0.1:15000/instance-$name:$tag"
                docker push -q "127.0.0.1:15000/instance-$name:$tag"
            done
        done
        ;;
    down)
        compose down -v
        rm -rf "${STATE:?}"
        ;;
    *)
        echo "Dùng: lab.sh up | images | down" >&2
        exit 2
        ;;
esac
