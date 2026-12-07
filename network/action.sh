#!/system/bin/sh
# Restore the original Android component state before disabling this module.
set -eu
module=/data/adb/modules/dada_stock_network_location
component=com.google.android.gms/com.google.android.location.network.NetworkLocationService
pm default-state --user 0 "$component"
for attempt in 1 2 3 4 5; do
    if dumpsys location | grep -F "target service=" | grep -Fq "$component"; then
        touch "$module/disable"
        echo "Google network location restored. Module disabled for next boot."
        exit 0
    fi
    sleep 1
done
echo "Google has not bound yet. Module remains available."
exit 1
