#!/usr/bin/env bash
# Run in the Susi guest. Arguments pair each FTDI programmer with its own UART.
set -euo pipefail
cd "$(dirname "$0")"
device_a=${1:?target d:BBB/DDD}
uart_a=${2:?target UART}
device_b=${3:?peer d:BBB/DDD}
uart_b=${4:?peer UART}
[[ $device_a =~ ^d:[0-9]{3}/[0-9]{3}$ && $device_b =~ ^d:[0-9]{3}/[0-9]{3}$ ]]
[[ $device_a != "$device_b" && -c $uart_a && -c $uart_b && ! $uart_a -ef $uart_b ]]
for image in build/{target,peer}.bin; do
    [[ -s $image && $(stat -c %s "$image") -le 65536 ]]
done
backup=$(mktemp -d "$HOME/nano-pio-flash.XXXXXX")
echo "Flash backups: $backup" >&2
save() {
    iceprog -d "$1" -R 65536 "$2"
    [[ $(stat -c %s "$2") -eq 65536 ]]
    iceprog -d "$1" -c "$2"
}
save "$device_a" "$backup/A.bin"
save "$device_b" "$backup/B.bin"
restore() {
    local result=$?
    for board in A B; do
        if [[ $board == A ]]; then dev=$device_a; else dev=$device_b; fi
        if ! (iceprog -d "$dev" "$backup/$board.bin" && iceprog -d "$dev" -c "$backup/$board.bin"); then
            echo "Restore failed for $board ($backup/$board.bin)" >&2
            result=1
        fi
    done
    exit "$result"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
iceprog -d "$device_b" build/peer.bin
iceprog -d "$device_a" build/target.bin
python3 qualify.py "$uart_a" "$uart_b"
