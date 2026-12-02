### 0. Prepare USB access

Add your current user to the `plugdev` group, create a udev rule granting non-root read/write access to a specific NVIDIA USB device, reload and apply the udev rules immediately. After just reconnect usb. To check if its in APX mode: `lsusb`, must be `Bus 001 Device 006: ID 0955:7820 NVIDIA Corp. T20 [Tegra 2] recovery mode` in response.

```sh
sudo usermod -aG plugdev $USER
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="0955", ATTRS{idProduct}=="7820", MODE="0660", GROUP="plugdev"' | sudo tee /etc/udev/rules.d/99-nvidia-tegra.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

### 1. Boot in recovery

To boot in APX (Recovery Mode) hold Ctrl + Esc and press Power (hold 1 extra second after power light is on).

### 2. Run backup script

```sh
python3 ac100-make-bkp.py
```

> IMPORTANT: Extra: Save BCT.bin somewhere in abother very safe place.


## 99. Post Creating (Optional)

Just compress it with `zip -r /tmp/backup.zip backup-*` to save space, and store somewhere.


### Exclusions
The `deps` files are **excluded** from the License and are subject to separate terms.
