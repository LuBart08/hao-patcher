"""The elitebook840g8 model's part of an image's OpenCore: an HP EliteBook 840 G8 (Tiger Lake) started as a MacBookPro16,2.

  elitebook840g8.py ESP REFERENCE OCLP_SOURCE INPUTS

r1: new. The board's working OpenCore configuration is labrouss/EliteBook840G8 (EFI OpenCore 1.0.8, tested on
Ventura, Sonoma, Sequoia and Tahoe 26.x): its SSDTs, DSDT patches, quirks, DeviceProperties, NVRAM settings, boot-args
and Tiger Lake laptop kexts. The Apple identity is generated per image, never labrouss's. AppleALC 1.9.8 comes from
the pinned acidanthera release (row appleac_release); Lilu 1.7.2, CryptexFixup 1.0.5 and AMFIPass 1.4.1 from OCLP's
pinned payloads (row oclp_source); VirtualSMC 1.3.8 from the qemu_reference_efi row.

ESP is the image's EFI partition (EFI/OC/config.plist as pipeline/stages/build-efi.py made it for the elitebook840g8
target). REFERENCE is the row qemu_reference_efi: the OpenCore tree tested on OVMF (QEMU's UEFI), the base of
tools/kernel-foundation vm_esp.py. This sets, in place:

- PlatformInfo: SMBIOS MacBookPro16,2 (board id Mac-5F9802EFE386AA28; Tahoe supports it natively, so its donors and
  OCLP's base config fit it), created on firmware that has none (UpdateSMBIOSMode Create). Serial, board serial (MLB),
  system UUID and ROM are generated for this image the first time and kept after; they are random, not Apple-issued,
  so Apple services that check them (iMessage, FaceTime) need the user's own valid values. SpoofVendor is true.
- VirtualSMC.kext (Acidanthera 1.3.8, from the reference): non-Apple firmware has no SMC, and macOS needs one. It
  conflicts with a real Mac's SMC: this pack is never for Mac hardware.
- Lilu.kext replaced by OCLP's RELEASE payload (1.7.2, the pinned bytes), whatever Lilu the base ESP carries.
- CryptexFixup.kext (Acidanthera 1.0.5, OCLP's RELEASE payload from OCLP_SOURCE): without it APFS requires the image's
  modified OS cryptex's root hash and the boot stops at its graft (QEMU, bench 0726).
- The reference's Booter, Kernel and UEFI quirks, then the board's values from the working EFI: the non-Apple firmware
  quirks (Booter memory-map rebuild and runtime permissions; Kernel CFG Lock, extra MSRs, RTC checksum, LAPIC; UEFI
  USB ownership, flex ratio, FS connect) and the QEMU-only quirks turned off (ProvideCurrentCpuInfo, AppleCpuPmCfgLock,
  DisableIoMapper, EnableWriteUnprotector, SetupVirtualMap).
- The board's 18 ACPI tables (copied into EFI/OC/ACPI), its 10 DSDT patches and its ACPI quirks. DMAR.aml is not
  shipped (the OEM DMAR is kept); SSDT-BTRS.aml is not loaded; SSDT-RHUB-Reset.dsl is a source only.
- Kernel CPUID emulation for this CPU: Cpuid1Data e5060700000000000000000000000000, Cpuid1Mask
  ffffffff000000000000000000000000.
- The board's kexts for the laptop's devices, in the working EFI's load order after Lilu, CryptexFixup and
  VirtualSMC: Realtek ALC285 audio (AppleALC 1.9.8, layout-id 11, also alcid=11), internal DMIC (TGLDmic 0.4.11),
  brightness keys (BrightnessKeys 1.0.3), RTC memory fix (RTCMemoryFixup 1.0.7), CPU TSC sync (CpuTscSync 1.1.2),
  EC battery reading (ECEnabler 1.0.6, SMCBatteryManager 1.3.8), Synaptics touchpad over I2C (VoodooI2C 2.9.1 with
  VoodooInput, VoodooI2CServices and VoodooGPIO; VoodooI2CHID 1.0; VoodooI2CSynaptics 1.0), PS/2 keyboard
  (VoodooPS2Controller 2.3.7 and VoodooPS2Keyboard), Intel AX201 Wi-Fi (AirportItlwm-Tahoe 2.4.0, the Tahoe variant,
  loaded from Darwin 25 on), Intel Bluetooth (IntelBTUnified 1.0.0), Intel Iris Xe graphics (WhateverXe 0.8.6), S0ix
  standby (S0ixStandby 0.5.19), SMCProcessor and SMCLightSensor, the USB port map (USBMap 1.0, no executable), and
  AMFIPass 1.4.1 (OCLP payload). The vendored kexts are byte-for-byte the working EFI's, kept under src/kexts and
  pinned by sha256 in pipeline/targets/elitebook840g8.json; AppleALC, Lilu, CryptexFixup, AMFIPass and VirtualSMC come
  from their pinned payloads.
- boot-args: the working EFI's arguments, without its `-llilubetaall` typo (macos27tool-opencore adds -lilubetaall)
  and without the reference's debug switches (-v, debug=0x100, -no_compat_check), plus `-crypt_force_avx` (CryptexFixup
  is inert on AVX2 CPUs without it; Tiger Lake has AVX2).
- NVRAM: the working EFI's UIScale, rtc-blacklist, SystemAudioVolume (0x46, 'F') and Bluetooth keys,
  prev-lang:kbd en-US:0, csr-active-config 0x803, run-efi-updater No. bluetoothExternalDongleFailed,
  bluetoothInternalControllerInfo and prev-lang:kbd are in Delete too: OpenCore Add never overwrites an existing
  variable, and bluetoothd leaves bluetoothExternalDongleFailed=01 behind after one failed controller start.
- DeviceProperties for HDEF (audio layout-id 11, device-id c8340000, model), the iGPU framebuffer patch, and the two
  Thunderbolt root ports; UEFI Audio (codec 100 on HDEF, no chime), Output (max resolution), APFS HideVerbose; and
  Misc.Security AllowNvramReset/AllowToggleSip false.

macos27tool-opencore runs next: the Darwin 27 kernel repairs, IntelCommpage, M27Exec and boot-args, and the check that
every element of the finished config has a recorded reason (src/config-reasons.json there plus this target's
platform_data "opencore_reasons").
"""
import io
import plistlib
import secrets
import shutil
import sys
import tarfile
import tempfile
import uuid
import zipfile
from pathlib import Path

PRODUCT = 'MacBookPro16,2'
SECTIONS = ('Booter', 'Kernel', 'UEFI')
SMC = 'VirtualSMC.kext'
ALNUM = '0123456789ABCDEFGHJKLMNPQRSTUVWXYZ'      # serial characters (no I, no O)
HERE = Path(__file__).resolve().parent
ACPI_DIR = HERE/'ACPI'
KEXTS_DIR = HERE/'kexts'

# The working EFI's ACPI Add entries (DMAR.aml is disabled there and not shipped; SSDT-BTRS.aml is not in its Add).
ACPI_TABLES = (
    ('SSDT-PNLF.aml', ''),
    ('SSDT-ALS0.aml', ''),
    ('SSDT-EC.aml', ''),
    ('SSDT-HPET.aml', ''),
    ('SSDT-PLUG.aml', ''),
    ('SSDT-PMC.aml', ''),
    ('SSDT-RTCAWAC.aml', ''),
    ('SSDT-SBUS-MCHC.aml', ''),
    ('SSDT-USB-Reset.aml', ''),
    ('SSDT-USBX.aml', ''),
    ('SSDT-XOSI.aml', ''),
    ('SSDT-TBT4.aml', ''),
    ('SSDT-GPRW.aml', ''),
    ('SSDT-PTSWAK.aml', ''),
    ('SSDT-BKEY.aml', 'Brightness keys -> Notify DD1F'),
    ('SSDT-BTEN.aml', 'Power-cycle CNVi Bluetooth (\\_SB.PC00.SBTE 0/1) at boot: clears firmware left by Linux/Windows'),
    ('SSDT-DEEPIDLE.aml', ''),
    ('SSDT-BATFULL.aml', ''),
)
# The working EFI's 10 enabled DSDT patches: (comment, find, replace, count, OemTableId; empty = all).
ACPI_PATCHES = (
    ('Rename OEM field PNLF to XNLF (frees the name for SSDT-PNLF)',
     '504e4c46', '584e4c46', 0, '0000000000000000'),
    ('S3 -> S5: _S3 SLP_TYP 5 -> 7. S3 resume hangs in HP firmware, so macOS sleep = clean power-off. Disable to get real (hanging) S3 back.',
     '5f53335f1207040a05', '5f53335f1207040a07', 1, '0000000000000000'),
    ('Fix RTC _STA bug', 'a00a935354415301', 'a00a910aff0bffff', 0, ''),
    ('Rename _OSI to XOSI (OS)', '5f4f5349', '584f5349', 0, ''),
    ('Change GPRW to XPRW', '47505257', '58505257', 0, ''),
    ('Change _PTS to ZPTS', '5f505453', '5a505453', 0, ''),
    ('Change _WAK to ZWAK', '5f57414b', '5a57414b', 0, ''),
    ('Brightness up _Q86 to XQ86 (SSDT-BKEY)', '5f513836', '58513836', 1, '0000000000000000'),
    ('Brightness down _Q87 to XQ87 (SSDT-BKEY)', '5f513837', '58513837', 1, '0000000000000000'),
    ('BAT0 _BST to XBST (SSDT-BATFULL)', '140c5f42535400a44254535400', '140c5842535400a44254535400', 1, ''),
)

# What the working EFI sets for this board and the QEMU reference EFI (the base) cannot know: the reference's quirks
# are QEMU's (ProvideCurrentCpuInfo on, AppleCpuPmCfgLock on, DisableIoMapper on, no memory-map rebuild, virtual map).
# Tiger Lake on HP T37 firmware wants these. The QEMU-only quirk FixupAppleEfiImages stays on from the reference.
BOARD_QUIRKS = {
    'ACPI': {'FadtEnableReset': True, 'RebaseRegions': True, 'ResetLogoStatus': True},
    'Booter': {'AvoidRuntimeDefrag': True, 'DevirtualiseMmio': False, 'EnableSafeModeSlide': True,
               'EnableWriteUnprotector': False, 'ProtectUefiServices': False, 'ProvideCustomSlide': True,
               'ProvideMaxSlide': 0, 'RebuildAppleMemoryMap': True, 'ResizeAppleGpuBars': -1,
               'SetupVirtualMap': False, 'SyncRuntimePermissions': True},
    'Kernel': {'AppleCpuPmCfgLock': False, 'AppleXcpmCfgLock': True, 'AppleXcpmExtraMsrs': True,
               'AppleXcpmForceBoost': False, 'CustomSMBIOSGuid': False, 'DisableIoMapper': False,
               'DisableLinkeditJettison': True, 'DisableRtcChecksum': True, 'ExtendBTFeatureFlags': False,
               'ExternalDiskIcons': False, 'IncreasePciBarSize': False, 'LapicKernelPanic': True,
               'PanicNoKextDump': True, 'PowerTimeoutKernelPanic': True, 'ProvideCurrentCpuInfo': False,
               'SetApfsTrimTimeout': -1, 'ThirdPartyDrives': False, 'XhciPortLimit': False},
    'UEFI': {'EnableVectorAcceleration': True, 'IgnoreInvalidFlexRatio': True, 'ReleaseUsbOwnership': True,
             'RequestBootVarRouting': True, 'ResizeGpuBars': -1, 'UnblockFsConnect': True},
}
CPUID1_DATA = 'e5060700000000000000000000000000'
CPUID1_MASK = 'ffffffff000000000000000000000000'
# OCLP's MacBookPro9,2 base EFI injects Ivy Bridge CPU power management kexts; Tiger Lake uses native XCPM.
DROP_KEXTS = ('AppleIntelCPUPowerManagement.kext', 'AppleIntelCPUPowerManagementClient.kext')

# The working EFI's DeviceProperties: Realtek ALC285 on HDEF (PCI 00:1f.3), the Iris Xe iGPU (00:02.0) and the two
# Thunderbolt root ports (00:07.0 and 00:07.1, RMVP + built-in).
AUDIO_PATH = 'PciRoot(0x0)/Pci(0x1F,0x3)'
IGPU_PATH = 'PciRoot(0x0)/Pci(0x2,0x0)'
TBT_PATHS = ('PciRoot(0x0)/Pci(0x7,0x0)', 'PciRoot(0x0)/Pci(0x7,0x1)')
AUDIO_LAYOUT = 11
DEVICE_PROPERTIES = {
    AUDIO_PATH: {
        'AAPL,slot-name': 'Internal@0,31,3',
        'device-id': bytes.fromhex('c8340000'),
        'device_type': 'Audio device',
        'layout-id': AUDIO_LAYOUT,
        'model': 'Tiger Lake-LP Smart Sound Technology Audio Controller',
    },
    IGPU_PATH: {
        'framebuffer-patch-enable': bytes.fromhex('01000000'),
        'framebuffer-stolenmem': bytes.fromhex('0000c003'),
    },
    TBT_PATHS[0]: {'RMVP': bytes.fromhex('01000000'), 'built-in': bytes.fromhex('00')},
    TBT_PATHS[1]: {'RMVP': bytes.fromhex('01000000'), 'built-in': bytes.fromhex('00')},
}
UEFI_SETTINGS = {
    'APFS': {'HideVerbose': True},
    'Audio': {'AudioCodec': 100, 'AudioDevice': AUDIO_PATH, 'AudioOutMask': -1, 'AudioSupport': True,
              'PlayChime': 'Disabled'},
    'Output': {'ConsoleMode': 'Max', 'Resolution': 'Max', 'UIScale': -1, 'TextRenderer': 'BuiltinGraphics',
               'ProvideConsoleGop': True, 'GopPassThrough': 'Disabled'},
    'ProtocolOverrides': {'FirmwareVolume': False},
}


def on(value):
    return value is True or (isinstance(value, int) and not isinstance(value, bool) and value > 0)


def quirks(config, reference):
    """{section: [quirk, ...]} set from the reference: every quirk it turns on that this config also has."""
    changed = {}
    for section in SECTIONS:
        have, ref = config[section]['Quirks'], reference[section]['Quirks']
        for name, value in sorted(ref.items()):
            if on(value) and name in have and have[name] != value:
                have[name] = value
                changed.setdefault(section, []).append(name)
    return changed


def add_smc(config, esp, reference_root):
    """Copy VirtualSMC.kext from the reference into the ESP and load it right after Lilu."""
    add = config['Kernel']['Add']
    names = [k['BundlePath'] for k in add]
    if 'Lilu.kext' not in names:
        raise SystemExit('opencore-elitebook840g8: the config loads no Lilu.kext; VirtualSMC needs it')
    entry, = [k for k in plistlib.loads((reference_root/'EFI/OC/config.plist').read_bytes())['Kernel']['Add']
              if k['BundlePath'] == SMC]
    dest = esp/'EFI/OC/Kexts'/SMC
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(reference_root/'EFI/OC/Kexts'/SMC, dest)
    add[:] = [k for k in add if k['BundlePath'] != SMC]
    add.insert([k['BundlePath'] for k in add].index('Lilu.kext') + 1, dict(entry, Enabled=True))


CRYPTEXFIXUP_ZIP = 'payloads/Kexts/Acidanthera/CryptexFixup-v1.0.5-RELEASE.zip'
CRYPTEXFIXUP_ENTRY = dict(Arch='x86_64', BundlePath='CryptexFixup.kext', Comment='CryptexFixup', Enabled=True,
                          ExecutablePath='Contents/MacOS/CryptexFixup', MaxKernel='', MinKernel='20.0.0',
                          PlistPath='Contents/Info.plist')            # OCLP's own entry
LILU_ZIP = 'payloads/Kexts/Acidanthera/Lilu-v1.7.2-RELEASE.zip'
OCLP_ZIPS = {
    'AMFIPass.kext': 'payloads/Kexts/Acidanthera/AMFIPass-v1.4.1-RELEASE.zip',
}


def oclp_kext(esp, oclp_tar, zip_path, bundle):
    """Put BUNDLE from OCLP's RELEASE payload ZIP_PATH (in the pinned OCLP source) into EFI/OC/Kexts, replacing any
    copy there: both images then carry the same bytes, the ones kext-provenance pins."""
    with tarfile.open(oclp_tar) as tar:
        member = tar.extractfile(zip_path)
        if member is None:
            raise SystemExit('opencore-elitebook840g8: %s is not in the OCLP source' % zip_path)
        data = member.read()
    dest = esp/'EFI/OC/Kexts'/bundle
    if dest.exists():
        shutil.rmtree(dest)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(tmp)
        found = [p for p in Path(tmp).rglob(bundle) if p.is_dir() and 'dSYM' not in str(p)]
        if len(found) != 1:
            raise SystemExit('opencore-elitebook840g8: expected one %s in the payload, found %d' % (bundle, len(found)))
        shutil.copytree(found[0], dest)


def add_cryptexfixup(config, esp, oclp_tar):
    """CryptexFixup.kext from OCLP's RELEASE payload in the pinned OCLP source, loaded right after Lilu."""
    oclp_kext(esp, oclp_tar, CRYPTEXFIXUP_ZIP, 'CryptexFixup.kext')
    add = config['Kernel']['Add']
    add[:] = [k for k in add if k['BundlePath'] != 'CryptexFixup.kext']
    add.insert([k['BundlePath'] for k in add].index('Lilu.kext') + 1, dict(CRYPTEXFIXUP_ENTRY))


# The EliteBook 840 G8's kexts, in the working EFI's load order after Lilu, CryptexFixup and VirtualSMC:
# ('vendor', bundle): byte-for-byte copy of src/kexts/bundle (the labrouss/EliteBook840G8 working EFI);
# ('oclp', bundle): OCLP's pinned RELEASE payload in the row oclp_source;
# ('appleac_release', bundle): from the pinned acidanthera release zip, the row appleac_release.
HARDWARE = (
    ('vendor', 'RTCMemoryFixup.kext'),
    ('vendor', 'SMCProcessor.kext'),
    ('vendor', 'SMCLightSensor.kext'),
    ('vendor', 'USBMap.kext'),
    ('oclp', 'AMFIPass.kext'),
    ('appleac_release', 'AppleALC.kext'),
    ('vendor', 'TGLDmic.kext'),
    ('vendor', 'BrightnessKeys.kext'),
    ('vendor', 'CpuTscSync.kext'),
    ('vendor', 'ECEnabler.kext'),
    ('vendor', 'VoodooI2C.kext'),
    ('vendor', 'VoodooI2CHID.kext'),
    ('vendor', 'VoodooI2CSynaptics.kext'),
    ('vendor', 'SMCBatteryManager.kext'),
    ('vendor', 'VoodooPS2Controller.kext'),
    ('vendor', 'AirportItlwm-Tahoe.kext'),
    ('vendor', 'IntelBTUnified.kext'),
    ('vendor', 'WhateverXe.kext'),
    ('vendor', 'S0ixStandby.kext'),
)
# Plug-ins loaded from inside a vendored parent bundle: BundlePath = parent/Contents/PlugIns/plugin.
PLUGINS = {
    'VoodooI2C.kext': ('VoodooInput.kext', 'VoodooI2CServices.kext', 'VoodooGPIO.kext'),
    'VoodooPS2Controller.kext': ('VoodooPS2Keyboard.kext',),
}
# AirportItlwm-Tahoe 2.4.0 is the Tahoe driver: Darwin 25.0.0 and later (this image's 26B131 is Darwin 27.2.1).
MIN_KERNELS = {'AirportItlwm-Tahoe.kext': '25.0.0'}


def kext_entry(dest, bundle, min_kernel='20.0.0'):
    """The Kernel.Add entry of the bundle at DEST (BUNDLE is its BundlePath, possibly nested)."""
    info = plistlib.loads((dest/'Contents/Info.plist').read_bytes())
    exe = info.get('CFBundleExecutable')
    return dict(Arch='x86_64', BundlePath=bundle, Comment=bundle.rsplit('/', 1)[-1][:-5], Enabled=True,
                ExecutablePath='Contents/MacOS/%s' % exe if exe else '', MaxKernel='', MinKernel=min_kernel,
                PlistPath='Contents/Info.plist')


def vendor_kext(esp, bundle):
    """Copy the vendored bundle BUNDLE from src/kexts into EFI/OC/Kexts; its Kernel.Add entry."""
    src = KEXTS_DIR/bundle
    if not (src/'Contents/Info.plist').is_file():
        raise SystemExit('opencore-elitebook840g8: missing vendored kext %s' % src)
    dest = esp/'EFI/OC/Kexts'/bundle
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    return kext_entry(dest, bundle, MIN_KERNELS.get(bundle, '20.0.0'))


def zip_kext(esp, zip_path, bundle):
    """Put BUNDLE (found anywhere in the RELEASE zip, outside dSYM and PlugIns) into EFI/OC/Kexts; its Kernel.Add entry."""
    dest = esp/'EFI/OC/Kexts'/bundle
    if dest.exists():
        shutil.rmtree(dest)
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(zip_path) as z:
        z.extractall(tmp)
        found = [p for p in Path(tmp).rglob(bundle) if p.is_dir() and 'dSYM' not in str(p) and 'PlugIns' not in p.parts
                 and 'Debug' not in p.parts and '__MACOSX' not in p.parts]       # skip Debug/ builds
        if len(found) != 1:
            raise SystemExit('opencore-elitebook840g8: expected one %s in %s, found %d' % (bundle, Path(zip_path).name, len(found)))
        shutil.copytree(found[0], dest)
    return kext_entry(dest, bundle, MIN_KERNELS.get(bundle, '20.0.0'))


def add_hardware(config, esp, oclp_tar, inputs):
    """The EliteBook 840 G8's kexts (HARDWARE order), with each parent bundle's loaded plug-ins right after it."""
    add = config['Kernel']['Add']
    if 'Lilu.kext' not in [k['BundlePath'] for k in add]:
        raise SystemExit('opencore-elitebook840g8: the config loads no Lilu.kext; the hardware kexts need it')
    loaded = []

    def append(entry):
        add[:] = [k for k in add if k['BundlePath'] != entry['BundlePath']]
        add.append(entry)
        loaded.append(entry['BundlePath'])

    for source, bundle in HARDWARE:
        if source == 'vendor':
            entry = vendor_kext(esp, bundle)
        elif source == 'oclp':
            oclp_kext(esp, oclp_tar, OCLP_ZIPS[bundle], bundle)
            entry = kext_entry(esp/'EFI/OC/Kexts'/bundle, bundle, MIN_KERNELS.get(bundle, '20.0.0'))
        elif source == 'appleac_release':
            entry = zip_kext(esp, inputs/source, bundle)
        else:
            raise SystemExit('opencore-elitebook840g8: unknown kext source %s' % source)
        append(entry)
        for plugin in PLUGINS.get(bundle, ()):
            rel = 'Contents/PlugIns/%s' % plugin
            nested = bundle + '/' + rel
            dest = esp/'EFI/OC/Kexts'/bundle/rel
            if not (dest/'Contents/Info.plist').is_file():
                raise SystemExit('opencore-elitebook840g8: %s has no %s' % (bundle, rel))
            append(kext_entry(dest, nested))
    return loaded


def acpi_patch(comment, find, replace, count, oem_table_id):
    return dict(Base='', BaseSkip=0, Comment=comment, Count=count, Enabled=True, Find=bytes.fromhex(find), Limit=0,
                Mask=b'', OemTableId=bytes.fromhex(oem_table_id), Replace=bytes.fromhex(replace), ReplaceMask=b'',
                Skip=0, TableLength=0, TableSignature=b'DSDT')


def board(config, esp):
    """The board's quirks, CPUID, SSDTs, DSDT patches, DeviceProperties and UEFI settings; what changed."""
    done = []
    for section, items in BOARD_QUIRKS.items():
        quirks_ = config.get(section, {}).get('Quirks')
        if quirks_ is None:
            raise SystemExit('opencore-elitebook840g8: the config has no %s Quirks' % section)
        for name, value in items.items():
            if name not in quirks_:
                raise SystemExit('opencore-elitebook840g8: this OpenCore has no %s Quirks %s' % (section, name))
            quirks_[name] = value
        done.append(section)
    emulate = config['Kernel'].get('Emulate')
    if emulate is None:
        raise SystemExit('opencore-elitebook840g8: the config has no Kernel Emulate')
    emulate['Cpuid1Data'] = bytes.fromhex(CPUID1_DATA)
    emulate['Cpuid1Mask'] = bytes.fromhex(CPUID1_MASK)
    acpi = esp/'EFI/OC/ACPI'
    acpi.mkdir(parents=True, exist_ok=True)
    add = config['ACPI'].setdefault('Add', [])
    for name, comment in ACPI_TABLES:
        aml = ACPI_DIR/name
        if not aml.is_file():
            raise SystemExit('opencore-elitebook840g8: missing ACPI table %s' % aml)
        shutil.copy2(aml, acpi/name)
        add[:] = [a for a in add if a['Path'] != name]
        add.append(dict(Comment=comment or aml.stem, Enabled=True, Path=name))
    config['ACPI']['Patch'] = [acpi_patch(*p) for p in ACPI_PATCHES]
    kexts = config['Kernel']['Add']
    for drop in DROP_KEXTS:
        kext_dir = esp/'EFI/OC/Kexts'/drop
        if kext_dir.exists():
            shutil.rmtree(kext_dir)
    drop_set = set(DROP_KEXTS)
    kexts[:] = [k for k in kexts if k['BundlePath'] not in drop_set]
    props = config.setdefault('DeviceProperties', {}).setdefault('Add', {})
    for path, values in DEVICE_PROPERTIES.items():
        props[path] = dict(values)
    for section, items in UEFI_SETTINGS.items():
        block = config['UEFI'].get(section)
        if not isinstance(block, dict):
            raise SystemExit('opencore-elitebook840g8: the config has no UEFI %s' % section)
        for name, value in items.items():
            if name not in block:
                raise SystemExit('opencore-elitebook840g8: this OpenCore has no UEFI %s %s' % (section, name))
            block[name] = value
    security = config['Misc'].setdefault('Security', {})
    security['AllowNvramReset'] = False
    security['AllowToggleSip'] = False
    return done


APPLE_NVRAM = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
BOOT_NVRAM = '4D1EDE05-38C7-4A6A-9CC6-4BCCA8B38C14'
OC_NVRAM_GUID = '4D1FDA02-38C7-4A6A-9CC6-4BCCA8B30102'
FORCE_AVX = '-crypt_force_avx'
# The working EFI's boot-args, without its `-llilubetaall` typo (which was next to -lilubetaall? no: it was the only
# spelling there and Lilu never read it; macos27tool-opencore adds -lilubetaall) and without debug switches:
# alcid=11/alc-delay=1000 AppleALC layout 11; -allow3d, -disablegfxfirmware, -igfxdvmt, -wegnoegpu WhateverXe;
# watchdog=0; -vi2c-force-polling VoodooI2C polling; -tb2pciout Thunderbolt; msgbuf/keepsyms; -tgldmic TGLDmic;
# rtcfx_exclude=80-AB RTCMemoryFixup (HP T37 CMOS); -s0ixdbg, -s0ixwifipm, s0ixtrace=0xC0, -wex-tgl-s0-csb-resync,
# -nodisplaysleepDC6 S0ixStandby/WhateverXe; -crypt_force_avx CryptexFixup.
BOOT_ARGS = ('alcid=11', 'alc-delay=1000', '-allow3d', '-disablegfxfirmware', 'watchdog=0',
             '-vi2c-force-polling', '-wegnoegpu', '-tb2pciout', 'msgbuf=1048576', 'keepsyms=1',
             '-igfxdvmt', '-tgldmic', 'rtcfx_exclude=80-AB', '-s0ixdbg', '-s0ixwifipm', 's0ixtrace=0xC0',
             '-wex-tgl-s0-csb-resync', '-nodisplaysleepDC6')
BT_FAILED = b'\x00'
BT_INFO = b'\x00' * 14
PREV_LANG = 'en-US:0'
# Setup Assistant's Language pane (#20): en-US:0 (language en-US, keyboard layout 0 = U.S.), as in macpro71.
SYSTEM_AUDIO_VOLUME = b'\x46'       # the working EFI's value 'F' (0x46)


def force_avx(config):
    """Set boot-args to the working EFI's arguments plus -crypt_force_avx (once): CryptexFixup is inert on AVX2 CPUs
    without it, and the reference's debug switches (-v, debug=0x100, -no_compat_check) are dropped."""
    nvram = config.setdefault('NVRAM', {}).setdefault('Add', {}).setdefault(APPLE_NVRAM, {})
    args = list(BOOT_ARGS)
    if FORCE_AVX not in args:
        args.append(FORCE_AVX)
    nvram['boot-args'] = ' '.join(args)


def nvram_settings(config):
    """The working EFI's NVRAM defaults, with prev-lang:kbd en-US:0 and the Bluetooth/language keys reset every boot."""
    nvram = config.setdefault('NVRAM', {})
    add = nvram.setdefault('Add', {})
    boot_ui = add.setdefault(BOOT_NVRAM, {})
    boot_ui['DefaultBackgroundColor'] = b'\x00\x00\x00\x00'
    boot_ui['UIScale'] = b'\x02'
    oc = add.setdefault(OC_NVRAM_GUID, {})
    oc['rtc-blacklist'] = b''
    apple = add.setdefault(APPLE_NVRAM, {})
    apple['SystemAudioVolume'] = SYSTEM_AUDIO_VOLUME
    apple['bluetoothExternalDongleFailed'] = BT_FAILED
    apple['bluetoothInternalControllerInfo'] = BT_INFO
    apple['prev-lang:kbd'] = PREV_LANG
    apple_delete = nvram.setdefault('Delete', {}).setdefault(APPLE_NVRAM, [])
    for key in ('bluetoothExternalDongleFailed', 'bluetoothInternalControllerInfo', 'prev-lang:kbd'):
        if key not in apple_delete:
            apple_delete.append(key)


def drivers(config, esp):
    """Ensure OC 1.0.8 Driver schema (HideVerbose) and enable ResetNvramEntry.efi when staged in Drivers/."""
    entries = config.setdefault('UEFI', {}).setdefault('Drivers', [])
    for entry in entries:
        entry.setdefault('HideVerbose', False)
    if (esp/'EFI/OC/Drivers/ResetNvramEntry.efi').is_file() and not any(
            e.get('Path') == 'ResetNvramEntry.efi' for e in entries):
        entries.append({
            'Arguments': '',
            'Comment': '',
            'Enabled': True,
            'HideVerbose': False,
            'LoadEarly': False,
            'Path': 'ResetNvramEntry.efi',
        })


def serial(length):
    return ''.join(secrets.choice(ALNUM) for _ in range(length))


def platform(config):
    """SMBIOS MacBookPro16,2, created; identity values generated once per image and kept after."""
    info = config.setdefault('PlatformInfo', {})
    generic = info.setdefault('Generic', {})
    fresh = generic.get('SystemProductName') != PRODUCT or not generic.get('SystemSerialNumber')
    info.update(Automatic=True, CustomMemory=False, UpdateDataHub=True, UpdateNVRAM=True, UpdateSMBIOS=True,
                UpdateSMBIOSMode='Create', UseRawUuidEncoding=True)
    generic.update(SystemProductName=PRODUCT, SpoofVendor=True, AdviseFeatures=True, MaxBIOSVersion=False,
                   ProcessorType=1547, SystemMemoryStatus='Upgradable')
    if fresh:
        generic.update(SystemSerialNumber=serial(12), MLB=serial(17),
                       SystemUUID=str(uuid.uuid4()).upper(), ROM=secrets.token_bytes(6))
    return fresh


def main(argv):
    if len(argv) != 5:
        raise SystemExit('usage: elitebook840g8.py ESP QEMU_REFERENCE_ROOT OCLP_SOURCE_TAR INPUTS')
    esp, reference_root, oclp_tar, inputs = Path(argv[1]), Path(argv[2]), Path(argv[3]), Path(argv[4])
    path = esp/'EFI/OC/config.plist'
    config = plistlib.loads(path.read_bytes())
    reference = plistlib.loads((reference_root/'EFI/OC/config.plist').read_bytes())
    changed = quirks(config, reference)
    add_smc(config, esp, reference_root)
    oclp_kext(esp, oclp_tar, LILU_ZIP, 'Lilu.kext')     # the pinned Lilu, whatever the base ESP carries
    add_cryptexfixup(config, esp, oclp_tar)
    hardware = add_hardware(config, esp, oclp_tar, inputs)
    board(config, esp)
    force_avx(config)
    nvram_settings(config)
    drivers(config, esp)
    fresh = platform(config)
    path.write_bytes(plistlib.dumps(config))
    print('opencore-elitebook840g8: SMBIOS %s (%s), VirtualSMC, CryptexFixup and AMFIPass after Lilu, %d SSDTs, %d '
          'ACPI patches, kexts %s, quirks set: %s' % (
              PRODUCT, 'new identity' if fresh else 'identity kept', len(ACPI_TABLES), len(ACPI_PATCHES),
              ', '.join(hardware),
              '; '.join('%s %s' % (s, ', '.join(n)) for s, n in changed.items()) or 'none needed'))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
