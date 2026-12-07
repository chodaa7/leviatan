#!/usr/bin/env bash
# Podesavanje osnovne slike gosta. Pokrece se JEDNOM, u gostu pokrenutom sa "gost uredi":
#   wget -qO- 10.0.2.2:8808/p | sudo bash      (10.0.2.2 = tvoj racunar iz ugla gosta)
# Na kraju gasi gosta, da se promene sacuvaju u osnovnoj slici.
set -euo pipefail

if ! systemd-detect-virt -q; then
  echo "Ovo NIJE virtuelna masina (verovatno tvoj pravi racunar). Prekidam, nista nije promenjeno."
  exit 1
fi

# 1) Drugi ekran ukljucen vec pri podizanju kernela (inace QEMU do GNOME-a pise
#    "Display output is not active." na drugom monitoru)
if ! grep -q "video=Virtual-2" /etc/default/grub; then
  sed -i 's/^GRUB_CMDLINE_LINUX_DEFAULT="/&video=Virtual-2:1920x1080e /' /etc/default/grub
  update-grub
fi

# 2) Bez Power Off / Restart / Suspend u meniju: logind kaze "ne moze", pa ih GNOME sakrije.
#    root (npr. "sudo poweroff" iz terminala) i dalje moze.
cat > /etc/polkit-1/rules.d/50-leviatan-gost.rules <<'EOF'
polkit.addRule(function (action, subject) {
  if (subject.user !== "root" &&
      /^org\.freedesktop\.login1\.(power-off|reboot|suspend|hibernate|halt)/.test(action.id)) {
    return polkit.Result.NO;
  }
});
EOF

# 3) Bez Log Out / promene korisnika, i bez zakljucavanja ekrana (gost nema lozinku za otkljucavanje)
mkdir -p /etc/dconf/profile /etc/dconf/db/local.d/locks
[ -f /etc/dconf/profile/user ] || printf 'user-db:user\n' > /etc/dconf/profile/user
grep -q '^system-db:local' /etc/dconf/profile/user || echo 'system-db:local' >> /etc/dconf/profile/user
cat > /etc/dconf/db/local.d/00-leviatan <<'EOF'
[org/gnome/desktop/lockdown]
disable-log-out=true
disable-user-switching=true
disable-lock-screen=true

[org/gnome/desktop/screensaver]
lock-enabled=false
EOF
cat > /etc/dconf/db/local.d/locks/leviatan <<'EOF'
/org/gnome/desktop/lockdown/disable-log-out
/org/gnome/desktop/lockdown/disable-user-switching
/org/gnome/desktop/lockdown/disable-lock-screen
/org/gnome/desktop/screensaver/lock-enabled
EOF
dconf update

echo "Gotovo. Gasim gosta za 5 s da se sacuva..."
sleep 5
systemctl poweroff
