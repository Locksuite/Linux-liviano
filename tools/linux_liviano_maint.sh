#!/usr/bin/env bash
# Utilidades administrativas bajo demanda invocadas con pkexec (siempre pide clave root).

set -euo pipefail

if [[ "${EUID:-$(id -u)}" -ne 0 ]]; then
    echo "Error: debe ejecutarse como root (vía pkexec)." >&2
    exit 1
fi

run_health_json() {
    local mode="${1:-health-full}"
    python3 - "$mode" <<'PYEOF'
import datetime
import json
import re
import shutil
import subprocess
import sys

mode = sys.argv[1]
VALID_DEV_RE = re.compile(r"^/dev/(sd[a-z]+|nvme[0-9]+n[0-9]+|hd[a-z]+|vd[a-z]+|mmcblk[0-9]+)$")


def list_physical_disks():
    disks = []
    if not shutil.which("lsblk"):
        return disks
    try:
        proc = subprocess.run(
            ["lsblk", "-dn", "-o", "NAME,TYPE"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        for line in proc.stdout.splitlines():
            parts = line.split()
            if len(parts) < 2 or parts[1] != "disk":
                continue
            name = parts[0]
            if re.match(r"^(zram|loop|sr|fd|ram)", name):
                continue
            dev = f"/dev/{name}"
            if VALID_DEV_RE.match(dev):
                disks.append(dev)
    except (OSError, subprocess.SubprocessError):
        pass
    return disks


def _try_smartctl(args):
    try:
        proc = subprocess.run(
            ["smartctl", *args],
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=15,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        parsed = None
        if out.startswith("{"):
            try:
                parsed = json.loads(out)
            except json.JSONDecodeError:
                parsed = None
        return proc.returncode, parsed, out, err
    except (OSError, subprocess.SubprocessError) as exc:
        return -1, None, "", str(exc)


def collect_smart_disks():
    if not shutil.which("smartctl"):
        return [{"device": "", "error": "Falta instalar smartmontools."}]
    results = []
    for dev in list_physical_disks():
        base_args = ["--json=c", "-i", "-H", "-A", "-l", "error"]
        rc, data, raw_out, raw_err = _try_smartctl([*base_args, dev])
        used_mode = "auto"
        # smartctl uses a bitmask exit code; bit 1 (0x02) means device open/identify failed.
        has_device_info = isinstance(data, dict) and bool(
            data.get("model_name")
            or data.get("ata_smart_attributes")
            or data.get("nvme_smart_health_information_log")
            or data.get("smart_status")
        )
        if not has_device_info and not dev.startswith("/dev/nvme"):
            rc2, data2, raw_out2, raw_err2 = _try_smartctl([*base_args, "-d", "sat", dev])
            has_info2 = isinstance(data2, dict) and bool(
                data2.get("model_name")
                or data2.get("ata_smart_attributes")
                or data2.get("smart_status")
            )
            if has_info2:
                rc, data, raw_out, raw_err = rc2, data2, raw_out2, raw_err2
                used_mode = "sat"
        entry = {
            "device": dev,
            "mode": used_mode,
            "exit_status": rc,
            "smart": data,
        }
        if data is None:
            entry["raw_text"] = (raw_out or raw_err or "Sin salida de smartctl")[:6000]
        results.append(entry)
    return results


def collect_hw_errors():
    lines = []
    source = ""
    if shutil.which("journalctl"):
        try:
            proc = subprocess.run(
                ["journalctl", "-b", "-p", "err..emerg", "--no-pager", "-n", "80"],
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=8,
            )
            if proc.returncode == 0:
                lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip() and not ln.startswith("-- ")]
                source = "journalctl"
        except (OSError, subprocess.SubprocessError):
            pass
    if not lines and shutil.which("dmesg"):
        try:
            proc = subprocess.run(
                ["dmesg", "--level=err,crit,alert,emerg"],
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=5,
            )
            if proc.returncode == 0:
                lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()][-80:]
                source = "dmesg"
        except (OSError, subprocess.SubprocessError):
            pass
    return {"source": source or "none", "lines": lines[-80:]}


if mode == "smart-full":
    print(json.dumps({"disks": collect_smart_disks()}, ensure_ascii=False))
elif mode == "hw-errors":
    print(json.dumps(collect_hw_errors(), ensure_ascii=False))
else:
    print(
        json.dumps(
            {
                "generated_at": datetime.datetime.now().isoformat(timespec="seconds"),
                "disks": collect_smart_disks(),
                "hw_errors": collect_hw_errors(),
            },
            ensure_ascii=False,
        )
    )
PYEOF
}

subcmd="${1:-}"
case "$subcmd" in
    smart)
        if ! command -v smartctl >/dev/null 2>&1; then
            echo "Falta instalar smartmontools."
            exit 1
        fi
        mapfile -t DISKS < <(lsblk -dn -o NAME,TYPE 2>/dev/null | awk '$2 == "disk" && $1 !~ /^zram/ {print "/dev/" $1}')
        if [[ "${#DISKS[@]}" -eq 0 ]]; then
            echo "No se detectaron discos físicos."
            exit 0
        fi
        for d in "${DISKS[@]}"; do
            echo "=== ${d} ==="
            if ! smartctl -H "$d" 2>/dev/null; then
                smartctl -H -d sat "$d" 2>/dev/null || echo "S.M.A.R.T. no soportado o disco virtual (${d})."
            fi
        done
        ;;
    smart-full|hw-errors|health-full)
        run_health_json "$subcmd"
        ;;
    clean-apt)
        apt-get clean
        if command -v journalctl >/dev/null 2>&1; then
            journalctl --vacuum-size=30M >/dev/null 2>&1 || true
        fi
        echo "Caché APT y logs antiguos limpiados correctamente."
        ;;
    *)
        echo "Uso: linux-liviano-maint <smart|smart-full|hw-errors|health-full|clean-apt>" >&2
        exit 1
        ;;
esac
