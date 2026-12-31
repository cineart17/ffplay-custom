#!/usr/bin/env bash
# Lets your user mount drives without a password, for systems where the player's file picker answers "not permitted"
# (Lord OS, for one: its session is not seen as an active desktop session).
#
#   ./scripts/allow-mounting.sh            add the rule (asks for your password once)
#   ./scripts/allow-mounting.sh --remove   take it away again
#
# The rule covers mounting only, for your user only. That includes internal partitions.
set -e

RULE=/etc/polkit-1/rules.d/50-ffplay-custom-mount.rules
ME=$(id -un)

if [ "$ME" = "root" ]; then
    echo "Run this as your normal user, without sudo."
    exit 1
fi

if [ "$1" = "--remove" ]; then
    sudo rm -f "$RULE"
    echo "Removed $RULE"
    exit 0
fi

sudo mkdir -p /etc/polkit-1/rules.d
sudo tee "$RULE" >/dev/null <<EOF
// Added by ffplay-custom (scripts/allow-mounting.sh)
polkit.addRule(function(action, subject) {
    if ((action.id == "org.freedesktop.udisks2.filesystem-mount" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-system" ||
         action.id == "org.freedesktop.udisks2.filesystem-mount-other-seat") &&
        subject.user == "$ME") {
        return polkit.Result.YES;
    }
});
EOF
sudo chmod 644 "$RULE"
echo "Added $RULE for $ME. Try mounting from the player again."
