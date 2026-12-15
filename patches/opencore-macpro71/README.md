# opencore-macpro71

The macpro71 model's part of the image's OpenCore (pack `macpro71`): an **Intel PC started as a MacPro7,1** (first proof: MSI B460M PRO,
Core i5-10400, Radeon RX 580). Tahoe supports MacPro7,1 and Polaris natively, so it needs no GPU or model kexts and no OCLP patch
sets. **It is not for Mac hardware:** its VirtualSMC conflicts with a real Mac's SMC. A Mac uses its own model pack
(MacBookPro9,2: `mbp92`). The PC's own devices are carried: Realtek 8168 Ethernet (RealtekRTL8111), Intel AX210 Wi-Fi (AirportItlwm, native AirPort) and Bluetooth (IntelBluetoothFirmware, IntelBTPatcher, BlueToolFixup; the owner's forks), NVMe power management (NVMeFix), MacPro7,1 notices (RestrictEvents) and Realtek ALC892 audio (AppleALC, layout-id 1 on PCI 00:1f.3) and the 9-port USB map (UTBMap.kext applied by USBToolBox), both taken from the PC's own working EFI.

## How it works

`apply.sh` runs `src/macpro71.py` on the EFI partition that `pipeline/stages/build-efi.py` made for the macpro71 target,
right before [macos27tool-opencore](../macos27tool-opencore/README.md). From the row `qemu_reference_efi` (the OpenCore tree tested on
OVMF, the base of `tools/kernel-foundation vm_esp.py`) it takes:

| Setting | Why |
|---|---|
| SMBIOS MacPro7,1, created (`UpdateSMBIOSMode` Create) | Non-Apple firmware has no Mac SMBIOS. MacPro7,1 is an Intel model Tahoe supports natively, so the Tahoe donors and OCLP's base config fit it and OCLP adds no model patches. |
| Serial, MLB, system UUID, ROM: generated per image | Made the first time the recipe runs, kept after. Random, not Apple-issued: Apple services that check them (iMessage, FaceTime) need the user's own valid values. |
| VirtualSMC.kext (Acidanthera 1.3.8), right after Lilu | macOS needs an SMC; non-Apple firmware has none. Byte-identical to the release (macos27tool-opencore `src/kext-provenance.json`). |
| Lilu.kext from OCLP's 1.7.2 RELEASE payload | Keeps the ESP's Lilu equal to macos27tool-opencore's provenance pin whatever the base ESP carries. VirtualSMC from the reference equals its pin (Acidanthera 1.3.8). |
| Kexts from public releases, loaded after Lilu, VirtualSMC and CryptexFixup | RestrictEvents 1.1.6 and NVMeFix 1.1.3 (acidanthera), AppleALC, RealtekRTL8111, AirportItlwm 2.7.115-alpha (minhnhan-tran/AirportItlwm), IntelBluetoothFirmware and IntelBTPatcher 2.6.4 (minhnhan-tran/IntelBluetoothFirmware v2.6.4), BlueToolFixup 2.7.7 (minhnhan-tran/BlueToolFixup-FixA2DP-BLE), WhateverGreen, USBToolBox and UTBMap: one download row each (`HARDWARE` in src/macpro71.py). Upstream IntelBTPatcher 2.4.0 panicked bluetoothd on m27pc (r9); the stick's copies of these kexts are harvested and cannot ship. |
| `-ibtcompatbeta -btlfxadvsets -itlawdl -itlawdlmmc -itlawdlnan -itlawdldata -itlllw` in boot-args | The forks' feature switches, as the stick EFI sets them: IntelBTPatcher on macOS 27, BlueToolFixup's A2DP/BLE advertising sets, AirportItlwm's AWDL (AirDrop, Continuity) and low-latency Wi-Fi. The stick's debug and diagnostic args (`-v`, `debug=0x100`, `-ibtcompatdbg`, `m27_*`, `ipc_control_port_options=0`) and its Wi-Fi country `itlwm_cc=VN` are not shipped. |
| `-crypt_force_avx` in boot-args | CryptexFixup does nothing on a CPU with AVX2 (Haswell and newer, AMD Ryzen) unless it is set (CryptexFixup's README; 1.0.5's code at 0x187d-0x1973), and most VMs and PCs this pack is for have AVX2; without CryptexFixup's patch the OS cryptex does not graft. A CPU without AVX2 never reads it. macpro71 image only: the 9,2's boot-args are unchanged. |
| CryptexFixup.kext (Acidanthera 1.0.5), right after Lilu | Without it APFS requires the root hash of the image's modified OS cryptex, the graft fails (graftdmg 80) and the boot stops before userspace (QEMU, 2026-11-17: the 9,2 config without it failed there, with it passed). Taken from OCLP's RELEASE payload in the row `oclp_source`, byte-identical to macos27tool-opencore's pinned copy. |
| The reference's Booter, Kernel and UEFI quirks | What non-Apple firmware needs: runtime-services memory map, KASLR slide, write protection, Apple EFI image loading, CFG Lock, VT-d tables, power-state timeouts, CPU info on a hypervisor. Each one's reason is in macos27tool-opencore's `src/config-reasons.json`, marked "macpro71 image only". |

No GPU, Wi-Fi or model kexts are added. macos27tool-opencore then adds the Darwin 27 kernel repairs, IntelCommpage, M27Exec
and the boot-args. Its reasons check refuses any element without a reason, and any "macpro71 image only" element in
a config that isn't this one (SMBIOS MacPro7,1, created).

## Verify

- `python3.14 -I -B -m unittest discover -s patches/opencore-macpro71/tests` (with the store, the real reference's
  quirks: every element it adds has a reason).
- Build log: `opencore-macpro71: SMBIOS MacPro7,1 (new identity), VirtualSMC and CryptexFixup after Lilu, -crypt_force_avx -ibtcompatbeta ..., kexts RestrictEvents.kext, NVMeFix.kext, ..., quirks set: ...`.
- Boot on the PC (or the builder's QEMU GEN2): the desktop; `sysctl hw.model` is MacPro7,1;
  `kextstat | grep -i smc` shows VirtualSMC.

## Validation

Validated r11 on m27pc (MSI B460M, i5-10400, AX210, WD Blue SN550 NVMe WDS500G2B0C; 2026-12-15): the ESP of golden run
`golden-26B131-20261215-132050-6fab50` (image `macpro71g-20261215`), with only m27pc's own serial/MLB/UUID/ROM put back,
copied onto its SSD ESP (r10 moved aside to `EFI.r10-20261215`) and booted on its installed 27.2.1. It came up MacPro7,1
with r11's boot-args and AirportItlwm 2.7.115, IntelBluetoothFirmware/IntelBTPatcher 2.6.4, BlueToolFixup 2.7.7,
NVMeFix 1.1.3 and RestrictEvents 1.1.6 loaded. Wi-Fi joined natively (en1, 5 GHz 80 MHz 11ac, WPA2, -50 dBm). Bluetooth
is on (firmware v13719) with its paired devices listed, and bluetoothd stayed up with no new crash report and no
"IOGMD: not wired" (r9's panic loop). The NVMe SSD runs at x4 8 GT/s with TRIM (APST state not read). No MacPro7,1 memory or
expansion-slot notice appeared. Not checked from the shell: pairing a new device, audio over A2DP, AirDrop/Continuity.

Before the boot, on the build Mac (2026-12-15): r11 run on a copy of
r9's assembled ESP gives the stick EFI's 17 kexts, and every file but `config.plist` and these six kexts matches the
stick. Kernel.Add has the same entries and the same Lilu-first order; the plug-ins after Lilu are ordered differently
(the stick loads RestrictEvents and NVMeFix before CryptexFixup and VirtualSMC; IntelCommpage and M27Exec, from
macos27tool-opencore, come last in both). The six are release
builds the stick does not carry: AirportItlwm (same version, other build), IntelBluetoothFirmware 2.6.4 (stick 2.5.0),
IntelBTPatcher 2.6.4 RELEASE (stick DEBUG), BlueToolFixup (same code), NVMeFix 1.1.3 (stick 1.1.4) and RestrictEvents 1.1.6
(stick 1.1.7). `config.plist` differs from the stick only where this image keeps r9's release values: no debug/serial
logging, DmgLoading Signed, csr-active-config 0x803, Timeout 15, no BlessOverride, boot-args without the stick's
debug args, and without the stick's Tahoe-only progress-bar Kernel.Patch (MinKernel 25). The boot to check: Wi-Fi joins, Bluetooth pairs without a bluetoothd panic, the NVMe SSD, and no MacPro7,1
memory notice.

r10 history: validated r10 on 2026-12-12 on m27pc (MSI B460M, macOS 27.2.1 26B131). Golden kit `golden-26B131-20261212-221037-cfbb94`, built from commit 9fddf56c. Its `boot-efi` was copied to the SSD ESP (disk0s1, WDS500G2B0C) and booted without the stick. Checks: OpenCore boot-path on disk0s1; MacPro7,1; Lilu, VirtualSMC, AirportItlwm, IntelBTPatcher, IntelBluetoothFirmware and BlueToolFixup loaded; `prev-lang:kbd` = `en-US:0`; no new panic report or bluetoothd crash; Bluetooth on, with firmware v13719 loaded. The owner confirmed that `prev-lang:kbd` fixes the Language pane (#20). Bluetooth pairing was not retested.

## Revisions
- r11 2026-12-15 assembles again from pinned download rows (r10's `macpro71_stick_efi` is harvested, which a release
  cannot ship), with the stick EFI's kext set: AirportItlwm instead of itlwm, NVMeFix and RestrictEvents added, and
  the owner's IntelBluetoothFirmware/IntelBTPatcher and BlueToolFixup fork releases instead of upstream. Its boot-args
  add the forks' feature switches. Debug settings and the stick's Misc/security values are not taken.
- r10 2026-12-12 installs the stick's EFI that boots m27pc verbatim (pinned row `macpro71_stick_efi`, class harvested) and gives it this image's own SystemSerialNumber/MLB/SystemUUID/ROM. r9's assembled EFI boot-looped on m27pc: bluetoothd panicked with "IOGMD: not wired for the IODMACommand" from IntelBTPatcher 2.4.0, the newest release. The stick carries 2.6.4, IntelBluetoothFirmware 2.5.0 and BlueToolFixup 2.7.7, built from the owner's forks, which have no releases. It also has AirportItlwm, NVMeFix, RestrictEvents, the netrec progress-bar patch, csr-active-config 0x827 and DmgLoading Any; their reasons and the kexts' file hashes are recorded in `pipeline/targets/macpro71.json`. The r9 assembly code remains in `src/macpro71.py`, unused.
- r9 2026-12-12 `prev-lang:kbd` = `en-US:0` in NVRAM Add and Delete (7C436110): the fix for Setup Assistant's first-boot Language pane (#20). It was only in the stick's hand-edited EFI of 2026-12-08, which the owner confirmed on the 2026-12-12 fresh install. In Delete too, so it is reset every boot: OpenCore Add never overwrites the installer's value (`en:252` on m27pc). This means the variable is `en-US:0` on every boot, whatever language is picked later.
- r8 2026-12-07 Bluetooth NVRAM: the second BlueToolFixup key is `bluetoothInternalControllerInfo` (r6 wrote `bluetoothinternalControllerinfo`, which nothing reads; now deleted). Both keys are in NVRAM Delete as well as Add. OpenCore Add never overwrites an existing variable, so after one failed controller start bluetoothd's `bluetoothExternalDongleFailed=01` stayed set and Bluetooth stayed off on every later boot. On the PC after a reinstall, bluetoothd retried the Intel controller `8087:0032` for 15 s, then exited, every 17 s; NVRAM held `bluetoothExternalDongleFailed=01`. The stick EFI of 2026-12-05, where Bluetooth worked, used the correct key name.
- r7 2026-12-03 Remove `memtab,pci` from `RestrictEvents` `revpatch` (`sbvmm,cpuname`): `memtab`/`pci` hook `cs_validate_page` to rewrite `MacPro7,1` → `HacPro7,1` in `System Information.app`'s page cache, causing `m27`'s userspace CodeDirectory SHA-256 verification to reject `System Information.app` (`System Report` from Settings) with exit 126.
- r6 2026-12-03 Sync live PC OpenCore 1.0.8 EFI changes: `HideVerbose: false` on `UEFI.Drivers`, `ResetNvramEntry.efi` when staged by `build-efi.py`, `RestrictEvents` `revpatch=sbvmm,memtab,pci,cpuname` (`4D1FDA02-...`), and `BlueToolFixup` NVRAM keys (`bluetoothExternalDongleFailed`, `bluetoothinternalControllerinfo`).
- r5 2026-11-24 Booter ResizeAppleGpuBars = 0 (the PC's RX 580 reports an 8 GB BAR0 when Re-Size BAR is on in the BIOS; IOPCIFamily then misreads it and AMDFramebuffer never attaches, so the Recovery shows no GUI) and the OCLP Ivy Bridge AppleIntelCPUPowerManagement and AppleIntelCPUPowerManagementClient kexts are removed (Comet Lake uses XCPM). Not tested on the PC.
- r4.1 2026-12-05 USB map checked on the PC (m27pc, macOS 27.2.1 26B131), no change needed: XHCI-unsupported's `400` personality binds AppleUSBXHCISPT to the B460 PCH controller 8086:a3af (XHC@14), USBToolBox 1.2.0 loads and merges UTBMap's 9 ports with the same connector types and port numbers (HS01-HS07, SS01 17, SS02 21; port-count 21), so the Tahoe map is valid on 27. Keyboard, mouse, Bluetooth, MYSTIC LIGHT and the hub enumerate; a USB 3 stick on SS02 runs at SuperSpeed; boot log has no XHCI/port errors (kernelmanager_helper's 'Did not find identifier' is logged for every OpenCore-injected kext and is harmless). UTBMap's one personality (`XHC`: IOClass USBToolBox, IONameMatch XHC, IOProviderClass IOPCIDevice) has no `model` key, so the map does not depend on the SMBIOS; config.plist's MacPro7,1 (board-id Mac-27AD2F918AE68F61) is in macOS 27's PlatformSupport.plist (SupportedBoardIds and SupportedModelProperties), and AppleUSBHostPlatformProperties has no MacPro7,1 entry (its entries match XHC1), so no Apple per-model port data competes with the map. XhciPortLimit stays off (9 ports, under 15). Not checked: every physical port with a device in it, and sleep/wake.
- r4 2026-11-22 The board settings of the PC's own working EFI: Booter/Kernel/UEFI/ACPI quirks for Comet Lake on a real UEFI, its seven SSDTs, the XHCI-unsupported injector, WhateverGreen 1.7.1 (row whatevergreen_release) with the UHD 630 platform-id 0300c89b. Not tested on the PC.
- r3 2026-11-22 Added the audio layout-id (AppleALC layout 1 on 00:1f.3) and the PC's 9-port USB map (UTBMap.kext, applied by USBToolBox 1.2.0 from the pinned row usbtoolbox_release). Not tested on the PC.
- r2 2026-11-22 Added the PC's kexts from five pinned rows (appleac_release, rtl8111_release, itlwm_release, intelbt_release, bluetoolfixup_release): AppleALC 1.9.8, RealtekRTL8111 3.0.0, itlwm 2.3.0, IntelBluetoothFirmware 2.4.0, BlueToolFixup (BrcmPatchRAM 2.7.2); each with provenance and a reason in the target's platform_data. Not tested on the PC.
- r1 2026-11-22 New: the macpro71 model's OpenCore: SMBIOS MacPro7,1 with a per-image identity (the board id Mac-27AD2F918AE68F61), VirtualSMC, CryptexFixup and Lilu from OCLP's pinned payload, and the QEMU reference's firmware quirks, for an Intel PC with a Polaris GPU (first proof: MSI B460M PRO, i5-10400, RX 580). Not carried yet: the PC's Realtek Ethernet, AX210 Wi-Fi/Bluetooth and ALC892 audio kexts.
