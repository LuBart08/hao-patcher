#!/bin/sh
# opencore-elitebook840g8 (post, right before macos27tool-opencore; pack elitebook840g8): the EliteBook 840 G8 model's
# part of OpenCore: SMBIOS MacBookPro16,2 with this image's own serials, VirtualSMC, the board's SSDTs, DSDT patches,
# quirks and Tiger Lake laptop kexts. macos27tool-opencore then adds the Darwin 27 parts and checks every element's
# reason.
set -eu
# The kit's Python for the Mac the assembly runs on (golden-image.py sets OCLP_PYTHON); the builder VM's share copy
# for the legacy runner.
PY=${OCLP_PYTHON:-/private/var/ssdshare/py/bin/python3.12}
# r1: assembled from the pinned rows qemu_reference_efi, oclp_source and appleac_release with the working EFI's
# vendored kexts (src/elitebook840g8.py; README r1)
"$PY" -I "$P/src/elitebook840g8.py" "$ESP" "$P/inputs/qemu_reference_efi" "$P/inputs/oclp_source" "$P/inputs"
plutil -lint "$ESP/EFI/OC/config.plist"
