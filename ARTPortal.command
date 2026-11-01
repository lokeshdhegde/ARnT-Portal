
#!/bin/bash

# ARTPortal - macOS Unified Launcher
# Run: ./ARTPortal.command [start|stop|restart|status]

cd "$(dirname "$0")" || exit 1

ROOT_DIR="$(pwd)"
RUN_DIR="$ROOT_DIR/.run/launcher"
PID_DIR="$RUN_DIR"
LOG_DIR="$RUN_DIR"

mkdir -p "$RUN_DIR"

API_PORT=5001
WEB_PORT=3000

API_PID="$PID_DIR/api.pid"
WEB_PID="$PID_DIR/web.pid"
MONGO_PID="$PID_DIR/mongo.pid"

log() {
    echo "[ARTPortal] $1"
}

port_pid() {
    lsof -ti tcp:"$1" -sTCP:LISTEN 2>/dev/null | head -n 1
}

stop_process() {
    local pidfile="$1"
    local name="$2"

    if [[ -f "$pidfile" ]]; then
        local pid
        pid=$(cat "$pidfile")

        if kill -0 "$pid" 2>/dev/null; then
            log "Stopping $name..."
            kill "$pid" 2>/dev/null
            for i in {1..10}; do
                kill -0 "$pid" 2>/dev/null || break
                sleep 1
            done
            kill -9 "$pid" 2>/dev/null || true
        fi

        rm -f "$pidfile"
    fi
}

stop_services() {
    log "Stopping ARTPortal..."

    stop_process "$WEB_PID" "Frontend"
    stop_process "$API_PID" "Backend"
    stop_process "$MONGO_PID" "Project database"

    log "Services stopped."
}

start_services() {
    if [[ -n "$(port_pid "$WEB_PORT")" || -n "$(port_pid "$API_PORT")" ]]; then
        log "A project service is already running. Use Restart or Status."
        return 1
    fi
    log "Starting ARTPortal..."
    if ! nc -z 127.0.0.1 27017 >/dev/null 2>&1; then
        local mongod
        mongod=$(command -v mongod || echo "$ROOT_DIR/.tools/mongodb-8.0.4/bin/mongod")
        [[ -x "$mongod" ]] || { log "MongoDB missing. Run ./setup.sh."; return 1; }
        mkdir -p "$ROOT_DIR/.run/mongodb"
        "$mongod" --dbpath "$ROOT_DIR/.run/mongodb" --bind_ip 127.0.0.1 --port 27017 \
            --logpath "$LOG_DIR/mongo.log" --pidfilepath "$MONGO_PID" --fork || return 1
    fi

    if [[ -d "apps/web" ]]; then
        cd "$ROOT_DIR/apps/web" || exit 1

        if [[ ! -d node_modules ]]; then
            log "Installing frontend dependencies..."
            npm install || exit 1
        fi

        local rebuild=0
        [[ -f .next/BUILD_ID ]] || rebuild=1
        if [[ "$rebuild" == 0 ]] && [[ -n "$(find src public -type f -newer .next/BUILD_ID -print -quit 2>/dev/null)" ]]; then
            rebuild=1
        fi
        for input in package.json package-lock.json tsconfig.json .env.local .env next.config.js next.config.mjs next.config.ts postcss.config.mjs; do
            [[ -f "$input" && "$input" -nt .next/BUILD_ID ]] && rebuild=1
        done
        if [[ "$rebuild" == 1 ]]; then
            log "Building production frontend..."
            npm run build || { stop_services; return 1; }
        else
            log "Using existing production build."
        fi

        npm run start > "$LOG_DIR/web.log" 2>&1 &
        echo $! > "$WEB_PID"

        cd "$ROOT_DIR" || exit 1
    else
        log "Frontend folder missing."
        exit 1
    fi

    if [[ -x "apps/api/.venv/bin/python" ]]; then
        PYTHON="apps/api/.venv/bin/python"
    elif [[ -x "apps/api/venv/bin/python" ]]; then
        PYTHON="apps/api/venv/bin/python"
    else
        log "Python virtual environment not found. Run ./setup.sh first."
        stop_services
        exit 1
    fi

    cd "$ROOT_DIR/apps/api" || exit 1

    "$ROOT_DIR/$PYTHON" -m uvicorn main:app \
        --host 0.0.0.0 \
        --port "$API_PORT" \
        > "$LOG_DIR/api.log" 2>&1 &

    echo $! > "$API_PID"

    cd "$ROOT_DIR" || exit 1

    local healthy=0
    for i in {1..30}; do
        if curl -fsS "http://127.0.0.1:$API_PORT/health" >/dev/null 2>&1 && \
           curl -fsS "http://127.0.0.1:$WEB_PORT/login" >/dev/null 2>&1; then
            healthy=1
            break
        fi
        sleep 1
    done
    if [[ "$healthy" != 1 ]]; then
        log "Startup failed. See $LOG_DIR/api.log and web.log."
        stop_services
        return 1
    fi
    log "ARTPortal started."
    log "Frontend: http://localhost:$WEB_PORT"
    log "Backend:  http://localhost:$API_PORT"

    if [[ "$NO_OPEN" != "1" ]]; then
        open "http://localhost:$WEB_PORT"
    fi
}

status_services() {
    echo "-------- ARTPortal Status --------"

    for port in "$WEB_PORT" "$API_PORT"; do
        pid=$(port_pid "$port")
        if [[ -n "$pid" ]]; then
            echo "Port $port: RUNNING (PID $pid)"
        else
            echo "Port $port: STOPPED"
        fi
    done
}

NO_OPEN=0

if [[ "$1" == "--no-open" ]]; then
    NO_OPEN=1
    shift
fi

case "${1:-menu}" in
    start)
        start_services
        ;;
    stop)
        stop_services
        ;;
    restart)
        stop_services
        sleep 2
        start_services
        ;;
    status)
        status_services
        ;;
    menu)
        while true; do
            echo ""
            echo "====== ARTPortal Launcher ======"
            echo "1. Start"
            echo "2. Stop"
            echo "3. Restart"
            echo "4. Status"
            echo "5. Exit"
            read -r -p "Choose option: " choice

            case "$choice" in
                1) start_services ;;
                2) stop_services ;;
                3) stop_services; sleep 2; start_services ;;
                4) status_services ;;
                5) exit 0 ;;
                *) echo "Invalid option." ;;
            esac
        done
        ;;
    *)
        echo "Usage: ./ARTPortal.command [start|stop|restart|status] [--no-open]"
        exit 1
        ;;
esac
