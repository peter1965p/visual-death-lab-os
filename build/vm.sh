#!/bin/bash
# Bau-VM für die ISO (läuft ohne root auf dem Wirt, SSH nur auf 127.0.0.1)
set -e
ORT=${ITLAB_VM:-$HOME/Dev/vm/itlab-build}
PORT=2229
SSH=(ssh -i "$ORT/key" -p $PORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR arch@127.0.0.1)
case "$1" in
start)
  cd "$ORT"
  [ -f key ] || ssh-keygen -q -t ed25519 -N '' -f key
  if [ ! -f disk.qcow2 ]; then
    cp Arch.qcow2 disk.qcow2; qemu-img resize -q disk.qcow2 40G
  fi
  printf '#cloud-config\nusers:\n  - name: arch\n    sudo: ALL=(ALL) NOPASSWD:ALL\n    shell: /bin/bash\n    ssh_authorized_keys: ["%s"]\n' "$(cat key.pub)" > user-data
  printf 'instance-id: itlab-build\nlocal-hostname: itlab-build\n' > meta-data
  xorriso -as mkisofs -quiet -o seed.iso -V cidata -J -r user-data meta-data 2>/dev/null
  qemu-system-x86_64 -daemonize -pidfile pid -enable-kvm -cpu host -smp 3 -m ${MEM:-4096} -display none \
    -drive file=disk.qcow2,if=virtio -drive file=seed.iso,if=virtio,format=raw,readonly=on \
    -nic user,model=virtio-net-pci,hostfwd=tcp:127.0.0.1:$PORT-:22 -serial file:serial.log
  for i in $(seq 60); do "${SSH[@]}" -o ConnectTimeout=3 true 2>/dev/null && exit 0; timeout 3 tail -f /dev/null || true; done
  echo "VM antwortet nicht" >&2; exit 1;;
run) shift; "${SSH[@]}" "$@";;
stop) "${SSH[@]}" sudo poweroff || true;;
*) echo "start|run|stop" >&2; exit 2;;
esac
