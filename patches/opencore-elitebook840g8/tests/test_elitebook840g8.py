"""src/elitebook840g8.py on a fixture ESP and the real rows when the store has them."""
from pathlib import Path
import hashlib
import io
import json
import plistlib
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

PATCH = Path(__file__).resolve().parents[1]
TOP = PATCH.parents[1]
G = runpy.run_path(str(PATCH/'src/elitebook840g8.py'))
CR = runpy.run_path(str(TOP/'patches/macos27tool-opencore/src/config_reasons.py'))
TARGET = TOP/'pipeline/targets/elitebook840g8.json'
OCLP_TAR = TOP/'store/artifacts/oclp-source-fd83bda09-9d111ed9/oclp-source.tar'
APPLEAC_ZIP = TOP/'store/inputs/applealc-1.9.8/AppleALC-1.9.8-RELEASE.zip'
OC108_ZIP = TOP/'store/inputs/opencore-release-1.0.8/OpenCore-1.0.8-RELEASE.zip'
HARDWARE_ORDER = (
    'RTCMemoryFixup.kext', 'SMCProcessor.kext', 'SMCLightSensor.kext', 'USBMap.kext', 'AMFIPass.kext',
    'AppleALC.kext', 'TGLDmic.kext', 'BrightnessKeys.kext', 'CpuTscSync.kext', 'ECEnabler.kext',
    'VoodooI2C.kext', 'VoodooI2C.kext/Contents/PlugIns/VoodooInput.kext',
    'VoodooI2C.kext/Contents/PlugIns/VoodooI2CServices.kext',
    'VoodooI2C.kext/Contents/PlugIns/VoodooGPIO.kext', 'VoodooI2CHID.kext', 'VoodooI2CSynaptics.kext',
    'SMCBatteryManager.kext', 'VoodooPS2Controller.kext',
    'VoodooPS2Controller.kext/Contents/PlugIns/VoodooPS2Keyboard.kext', 'AirportItlwm-Tahoe.kext',
    'IntelBTUnified.kext', 'WhateverXe.kext', 'S0ixStandby.kext',
)


def reference(root):
    """A reference tree like the row: config with quirks and a VirtualSMC entry, and the kext."""
    (root/'EFI/OC/Kexts/VirtualSMC.kext/Contents/MacOS').mkdir(parents=True)
    (root/'EFI/OC/Kexts/VirtualSMC.kext/Contents/Info.plist').write_bytes(
        plistlib.dumps({'CFBundleExecutable': 'VirtualSMC'}))
    (root/'EFI/OC/Kexts/VirtualSMC.kext/Contents/MacOS/VirtualSMC').write_bytes(b'smc')
    (root/'EFI/OC/config.plist').write_bytes(plistlib.dumps({
        'ACPI': {'Add': [], 'Quirks': {'ResetLogoStatus': False}},
        'Booter': {'Quirks': {'SetupVirtualMap': True, 'ProvideMaxSlide': 0, 'OnlyInReference': True,
                              'DevirtualiseMmio': False, 'ProtectUefiServices': False, 'RebuildAppleMemoryMap': False,
                              'SyncRuntimePermissions': False, 'EnableWriteUnprotector': True,
                              'ResizeAppleGpuBars': -1}},
        'Kernel': {'Add': [{'BundlePath': 'VirtualSMC.kext', 'Enabled': True, 'Arch': 'x86_64',
                            'ExecutablePath': 'Contents/MacOS/VirtualSMC', 'PlistPath': 'Contents/Info.plist'}],
                   'Quirks': {'DisableIoMapper': True, 'SetApfsTrimTimeout': -1, 'ProvideCurrentCpuInfo': True,
                              'AppleCpuPmCfgLock': True}},
        'UEFI': {'Quirks': {'RequestBootVarRouting': True, 'ReleaseUsbOwnership': False}}}))
    return root


def hardware_inputs(folder, appleac=None):
    """The staged inputs: the appleac_release row (a fake RELEASE zip with the real layout, or the real zip)."""
    folder.mkdir(exist_ok=True)
    if appleac is not None:
        shutil.copyfile(appleac, folder/'appleac_release')
        return folder
    with zipfile.ZipFile(folder/'appleac_release', 'w') as z:
        z.writestr('AppleALC.kext/Contents/Info.plist', plistlib.dumps({'CFBundleExecutable': 'AppleALC'}))
        z.writestr('AppleALC.kext/Contents/MacOS/AppleALC', b'applealc')
        z.writestr('AppleALC.kext.dSYM/Contents/Info.plist', b'dsym')
        z.writestr('Debug/AppleALC.kext/Contents/MacOS/AppleALC', b'debug')
    return folder


def oclp_tar(path):
    """An OCLP source tar holding the CryptexFixup, Lilu and AMFIPass RELEASE zips (fake kexts)."""
    with tarfile.open(path, 'w') as tar:
        for zip_path, name, body in ((G['CRYPTEXFIXUP_ZIP'], 'CryptexFixup', b'fixup'),
                                     (G['LILU_ZIP'], 'Lilu', b'oclp-lilu'),
                                     (G['OCLP_ZIPS']['AMFIPass.kext'], 'AMFIPass', b'oclp-amfipass')):
            z = io.BytesIO()
            with zipfile.ZipFile(z, 'w') as zf:
                zf.writestr(f'{name}.kext/Contents/Info.plist', plistlib.dumps({'CFBundleExecutable': name}))
                zf.writestr(f'{name}.kext/Contents/MacOS/{name}', body)
                zf.writestr(f'{name}.kext.dSYM/Contents/Info.plist', b'dsym')
            info = tarfile.TarInfo(zip_path); info.size = len(z.getvalue())
            tar.addfile(info, io.BytesIO(z.getvalue()))
    return path


def esp(root, lilu=True):
    (root/'EFI/OC/Kexts').mkdir(parents=True)
    add = [{'BundlePath': 'Lilu.kext', 'Enabled': True}] if lilu else []
    for k in ('AppleIntelCPUPowerManagement.kext', 'AppleIntelCPUPowerManagementClient.kext'):
        (root/'EFI/OC/Kexts'/k/'Contents').mkdir(parents=True)
        add.append({'BundlePath': k, 'Enabled': True})
    add.append({'BundlePath': 'RestrictEvents.kext', 'Enabled': True})
    quirks = {s: {k: False for k in G['BOARD_QUIRKS'][s]} for s in G['BOARD_QUIRKS']}
    quirks['Booter'].update(EnableWriteUnprotector=True, SetupVirtualMap=True)
    quirks['Kernel'].update(DisableIoMapper=True, ProvideCurrentCpuInfo=True, AppleCpuPmCfgLock=True,
                            SetApfsTrimTimeout=-1)
    quirks['UEFI'].update(RequestBootVarRouting=True)
    (root/'EFI/OC/config.plist').write_bytes(plistlib.dumps({
        'ACPI': {'Add': [], 'Quirks': quirks['ACPI']},
        'Booter': {'Quirks': quirks['Booter']},
        'Kernel': {'Add': add, 'Quirks': quirks['Kernel'],
                   'Emulate': {'Cpuid1Data': b'', 'Cpuid1Mask': b'', 'DummyPowerManagement': False}},
        'UEFI': {'Quirks': quirks['UEFI'],
                 'Audio': {'AudioCodec': 0, 'AudioDevice': 'PciRoot(0x0)/Pci(0x1b,0x0)', 'AudioOutMask': 1,
                           'AudioSupport': False, 'PlayChime': 'Auto'},
                 'Output': {'ConsoleMode': '', 'Resolution': '1280x800@32', 'UIScale': 0,
                            'TextRenderer': 'BuiltinGraphics', 'ProvideConsoleGop': True,
                            'GopPassThrough': 'Disabled'},
                 'APFS': {'HideVerbose': False},
                 'ProtocolOverrides': {'FirmwareVolume': True},
                 'Drivers': [{'Path': 'OpenRuntime.efi', 'Enabled': True, 'LoadEarly': False}]},
        'Misc': {'Security': {}},
        'NVRAM': {'WriteFlash': True,
                  'Add': {G['APPLE_NVRAM']: {'boot-args': '-v', 'csr-active-config': b'\x03\x08\x00\x00',
                                             'run-efi-updater': 'No'},
                          G['BOOT_NVRAM']: {'DefaultBackgroundColor': b'\x00\x00\x00\x00'}},
                  'Delete': {G['APPLE_NVRAM']: ['boot-args', 'csr-active-config', 'run-efi-updater']}},
        'PlatformInfo': {'Generic': {'SystemProductName': 'MacBookPro9,2'}}}))
    return root


class Generic(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp)
        reference(self.tmp/'ref'); esp(self.tmp/'esp'); self.oclp = oclp_tar(self.tmp/'oclp.tar')

    def run_it(self, inputs=None):
        G['main'](['elitebook840g8.py', str(self.tmp/'esp'), str(self.tmp/'ref'), str(self.oclp),
                   str(inputs or hardware_inputs(self.tmp/'inputs'))])
        return plistlib.loads((self.tmp/'esp/EFI/OC/config.plist').read_bytes())

    def test_the_boards_kexts_load_after_lilu_in_the_working_order(self):
        c = self.run_it()
        names = [k['BundlePath'] for k in c['Kernel']['Add']]
        self.assertEqual(names, ['Lilu.kext', 'CryptexFixup.kext', 'VirtualSMC.kext', 'RestrictEvents.kext']
                         + list(HARDWARE_ORDER))
        for bundle in HARDWARE_ORDER:
            if '/Contents/PlugIns/' in bundle:
                parent, rel = bundle.split('/Contents/PlugIns/', 1)
                self.assertTrue((self.tmp/'esp/EFI/OC/Kexts'/parent/'Contents/PlugIns'/rel/'Contents/Info.plist').is_file(),
                                bundle)
            else:
                self.assertTrue((self.tmp/'esp/EFI/OC/Kexts'/bundle/'Contents/Info.plist').is_file(), bundle)
        # the Release build, not the Debug one
        self.assertEqual((self.tmp/'esp/EFI/OC/Kexts/AppleALC.kext/Contents/MacOS/AppleALC').read_bytes(), b'applealc')
        self.assertEqual((self.tmp/'esp/EFI/OC/Kexts/Lilu.kext/Contents/MacOS/Lilu').read_bytes(), b'oclp-lilu')
        self.assertEqual((self.tmp/'esp/EFI/OC/Kexts/CryptexFixup.kext/Contents/MacOS/CryptexFixup').read_bytes(), b'fixup')
        self.assertEqual((self.tmp/'esp/EFI/OC/Kexts/AMFIPass.kext/Contents/MacOS/AMFIPass').read_bytes(), b'oclp-amfipass')
        self.assertTrue((self.tmp/'esp/EFI/OC/Kexts/VirtualSMC.kext/Contents/MacOS/VirtualSMC').is_file())
        # the vendored bundles are byte-for-byte the working EFI's copies
        for source, bundle in G['HARDWARE']:
            if source != 'vendor':
                continue
            src, dest = G['KEXTS_DIR']/bundle, self.tmp/'esp/EFI/OC/Kexts'/bundle
            self.assertEqual({p.relative_to(src): p.read_bytes() for p in src.rglob('*') if p.is_file()},
                             {p.relative_to(dest): p.read_bytes() for p in dest.rglob('*') if p.is_file()}, bundle)
        entries = {k['BundlePath']: k for k in c['Kernel']['Add']}
        self.assertEqual(entries['USBMap.kext']['ExecutablePath'], '')
        for bundle in HARDWARE_ORDER:
            if '/Contents/PlugIns/' in bundle:
                continue
            entry = entries[bundle]
            self.assertEqual((entry['Arch'], entry['Enabled'], entry['MaxKernel'], entry['PlistPath']),
                             ('x86_64', True, '', 'Contents/Info.plist'), bundle)
            self.assertEqual(entry['MinKernel'], '25.0.0' if bundle == 'AirportItlwm-Tahoe.kext' else '20.0.0', bundle)
        self.assertEqual(entries['AirportItlwm-Tahoe.kext']['ExecutablePath'], 'Contents/MacOS/AirportItlwm')

    def test_board_quirks_ssdts_dsdt_cpuid_and_devices(self):
        c = self.run_it()
        self.assertEqual({k: c['Booter']['Quirks'][k] for k in (
            'AvoidRuntimeDefrag', 'DevirtualiseMmio', 'EnableSafeModeSlide', 'EnableWriteUnprotector',
            'ProtectUefiServices', 'ProvideCustomSlide', 'ProvideMaxSlide', 'RebuildAppleMemoryMap',
            'ResizeAppleGpuBars', 'SetupVirtualMap', 'SyncRuntimePermissions')},
            {'AvoidRuntimeDefrag': True, 'DevirtualiseMmio': False, 'EnableSafeModeSlide': True,
             'EnableWriteUnprotector': False, 'ProtectUefiServices': False, 'ProvideCustomSlide': True,
             'ProvideMaxSlide': 0, 'RebuildAppleMemoryMap': True, 'ResizeAppleGpuBars': -1,
             'SetupVirtualMap': False, 'SyncRuntimePermissions': True})
        self.assertEqual({k: c['Kernel']['Quirks'][k] for k in (
            'AppleCpuPmCfgLock', 'AppleXcpmCfgLock', 'AppleXcpmExtraMsrs', 'DisableIoMapper', 'DisableLinkeditJettison',
            'DisableRtcChecksum', 'LapicKernelPanic', 'PanicNoKextDump', 'PowerTimeoutKernelPanic',
            'ProvideCurrentCpuInfo', 'SetApfsTrimTimeout', 'XhciPortLimit')},
            {'AppleCpuPmCfgLock': False, 'AppleXcpmCfgLock': True, 'AppleXcpmExtraMsrs': True, 'DisableIoMapper': False,
             'DisableLinkeditJettison': True, 'DisableRtcChecksum': True, 'LapicKernelPanic': True,
             'PanicNoKextDump': True, 'PowerTimeoutKernelPanic': True, 'ProvideCurrentCpuInfo': False,
             'SetApfsTrimTimeout': -1, 'XhciPortLimit': False})
        self.assertEqual({k: c['UEFI']['Quirks'][k] for k in (
            'EnableVectorAcceleration', 'IgnoreInvalidFlexRatio', 'ReleaseUsbOwnership', 'RequestBootVarRouting',
            'ResizeGpuBars', 'UnblockFsConnect')},
            {'EnableVectorAcceleration': True, 'IgnoreInvalidFlexRatio': True, 'ReleaseUsbOwnership': True,
             'RequestBootVarRouting': True, 'ResizeGpuBars': -1, 'UnblockFsConnect': True})
        self.assertEqual({k: c['ACPI']['Quirks'][k] for k in ('FadtEnableReset', 'RebaseRegions', 'ResetLogoStatus')},
                         {'FadtEnableReset': True, 'RebaseRegions': True, 'ResetLogoStatus': True})
        self.assertNotIn('OnlyInReference', c['Booter']['Quirks'])
        paths = [a['Path'] for a in c['ACPI']['Add']]
        self.assertEqual(sorted(paths), sorted(p.name for p in G['ACPI_DIR'].glob('*.aml')))
        self.assertEqual(len(paths), 18)
        for path in paths:                                  # a valid ACPI table: length and checksum
            raw = (self.tmp/'esp/EFI/OC/ACPI'/path).read_bytes()
            self.assertEqual((raw[:4], len(raw), sum(raw) % 256), (b'SSDT', int.from_bytes(raw[4:8], 'little'), 0), path)
        patches = c['ACPI']['Patch']
        self.assertEqual(len(patches), 10)
        self.assertTrue(all(p['Enabled'] and p['TableSignature'] == b'DSDT' for p in patches))
        s3, = [p for p in patches if p['Find'] == bytes.fromhex('5f53335f1207040a05')]
        self.assertEqual((s3['Replace'], s3['Count']), (bytes.fromhex('5f53335f1207040a07'), 1))
        osi, = [p for p in patches if p['Find'] == b'_OSI']
        self.assertEqual(osi['Replace'], b'XOSI')
        pnlf, = [p for p in patches if p['Find'] == bytes.fromhex('504e4c46')]
        self.assertEqual((pnlf['Replace'], pnlf['OemTableId']), (bytes.fromhex('584e4c46'), bytes(8)))
        self.assertEqual((c['Kernel']['Emulate']['Cpuid1Data'], c['Kernel']['Emulate']['Cpuid1Mask']),
                         (bytes.fromhex(G['CPUID1_DATA']), bytes.fromhex(G['CPUID1_MASK'])))
        self.assertFalse(c['Kernel']['Emulate']['DummyPowerManagement'])
        props = c['DeviceProperties']['Add']
        self.assertEqual(props[G['AUDIO_PATH']], {
            'AAPL,slot-name': 'Internal@0,31,3', 'device-id': bytes.fromhex('c8340000'), 'device_type': 'Audio device',
            'layout-id': 11, 'model': 'Tiger Lake-LP Smart Sound Technology Audio Controller'})
        self.assertEqual(props[G['IGPU_PATH']], {'framebuffer-patch-enable': bytes.fromhex('01000000'),
                                                 'framebuffer-stolenmem': bytes.fromhex('0000c003')})
        for path in G['TBT_PATHS']:
            self.assertEqual(props[path], {'RMVP': bytes.fromhex('01000000'), 'built-in': bytes.fromhex('00')})
        self.assertEqual(c['UEFI']['Audio']['AudioCodec'], 100)
        self.assertEqual(c['UEFI']['Audio']['AudioDevice'], G['AUDIO_PATH'])
        self.assertEqual((c['UEFI']['Audio']['AudioOutMask'], c['UEFI']['Audio']['AudioSupport'],
                          c['UEFI']['Audio']['PlayChime']), (-1, True, 'Disabled'))
        self.assertEqual((c['UEFI']['Output']['ConsoleMode'], c['UEFI']['Output']['Resolution'],
                          c['UEFI']['Output']['UIScale'], c['UEFI']['Output']['TextRenderer'],
                          c['UEFI']['Output']['ProvideConsoleGop'], c['UEFI']['Output']['GopPassThrough']),
                         ('Max', 'Max', -1, 'BuiltinGraphics', True, 'Disabled'))
        self.assertTrue(c['UEFI']['APFS']['HideVerbose'])
        self.assertFalse(c['UEFI']['ProtocolOverrides']['FirmwareVolume'])
        self.assertEqual((c['Misc']['Security']['AllowNvramReset'], c['Misc']['Security']['AllowToggleSip']),
                         (False, False))

    def test_smbios_identity_is_generated_once_and_never_the_reference_authors(self):
        c = self.run_it()
        g = c['PlatformInfo']['Generic']
        self.assertEqual((g['SystemProductName'], c['PlatformInfo']['UpdateSMBIOSMode']), ('MacBookPro16,2', 'Create'))
        self.assertEqual({k: c['PlatformInfo'][k] for k in ('Automatic', 'CustomMemory', 'UpdateDataHub', 'UpdateNVRAM',
                                                            'UpdateSMBIOS', 'UseRawUuidEncoding')},
                         {'Automatic': True, 'CustomMemory': False, 'UpdateDataHub': True, 'UpdateNVRAM': True,
                          'UpdateSMBIOS': True, 'UseRawUuidEncoding': True})
        self.assertEqual({k: g[k] for k in ('SpoofVendor', 'AdviseFeatures', 'MaxBIOSVersion', 'ProcessorType',
                                            'SystemMemoryStatus')},
                         {'SpoofVendor': True, 'AdviseFeatures': True, 'MaxBIOSVersion': False, 'ProcessorType': 1547,
                          'SystemMemoryStatus': 'Upgradable'})
        self.assertEqual((len(g['SystemSerialNumber']), len(g['MLB']), len(g['SystemUUID']), len(g['ROM'])),
                         (12, 17, 36, 6))
        self.assertTrue(set(g['SystemSerialNumber']) <= set(G['ALNUM']))
        self.assertTrue(set(g['MLB']) <= set(G['ALNUM']))
        self.assertEqual(g['SystemUUID'], g['SystemUUID'].upper())
        self.assertTrue(CR['is_generic'](c, json.loads(TARGET.read_text())['platform_data']))
        # never the reference author's identity (labrouss/EliteBook840G8)
        self.assertNotEqual(g['SystemSerialNumber'], 'C02DQ8ZDML7H')
        self.assertNotEqual(g['MLB'], 'C02047306GUP8PG1H')
        self.assertNotEqual(g['SystemUUID'], '91D76D34-34DA-4132-A766-0BF2248DF382')
        self.assertNotEqual(g['ROM'], bytes.fromhex('45c1f3a33221'))
        again = self.run_it()['PlatformInfo']['Generic']
        self.assertEqual(g, again)
        other = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, other)
        esp(other/'esp')
        G['main'](['elitebook840g8.py', str(other/'esp'), str(self.tmp/'ref'), str(self.oclp),
                   str(hardware_inputs(self.tmp/'inputs'))])
        third = plistlib.loads((other/'esp/EFI/OC/config.plist').read_bytes())['PlatformInfo']['Generic']
        self.assertNotEqual(g['SystemSerialNumber'], third['SystemSerialNumber'])   # one per image

    def test_boot_args_and_force_avx_survive_m27_opencore(self):
        c = self.run_it()
        args = c['NVRAM']['Add'][G['APPLE_NVRAM']]['boot-args'].split()
        self.assertEqual(args, list(G['BOOT_ARGS']) + [G['FORCE_AVX']])
        self.assertEqual(args.count('-crypt_force_avx'), 1)
        self.assertEqual(self.run_it()['NVRAM']['Add'][G['APPLE_NVRAM']]['boot-args'].split().count('-crypt_force_avx'), 1)
        for a in ('-v', 'debug=0x100', '-no_compat_check', '-llilubetaall', '-lilubetaall'):
            self.assertNotIn(a, args)
        # the base config's security settings stay
        self.assertEqual(c['NVRAM']['Add'][G['APPLE_NVRAM']]['csr-active-config'], b'\x03\x08\x00\x00')
        self.assertEqual(c['NVRAM']['Add'][G['APPLE_NVRAM']]['run-efi-updater'], 'No')
        self.assertTrue(c['NVRAM']['WriteFlash'])
        script = (TOP/'patches/macos27tool-opencore/apply.sh').read_text().split("<<'PYCONFIG'\n", 1)[1].split('\nPYCONFIG', 1)[0]
        cfg = self.tmp/'esp/EFI/OC/config.plist'
        c.setdefault('Misc', {}).setdefault('Debug', {})
        cfg.write_bytes(plistlib.dumps(c))
        subprocess.run([sys.executable, '-c', script, str(cfg)], check=True)
        after = plistlib.loads(cfg.read_bytes())['NVRAM']['Add'][G['APPLE_NVRAM']]['boot-args'].split()
        self.assertIn('-crypt_force_avx', after)
        for a in G['BOOT_ARGS']:
            self.assertIn(a, after)
        for a in ('-lilubetaall', 'amfi_get_out_of_my_way=1', 'amfi_force_policy=8', 'auxKCAtBoot=false'):
            self.assertIn(a, after)

    def test_nvram_drivers_and_security(self):
        (self.tmp/'esp/EFI/OC/Drivers').mkdir(parents=True, exist_ok=True)
        (self.tmp/'esp/EFI/OC/Drivers/ResetNvramEntry.efi').write_bytes(b'reset-nvram')
        c = self.run_it()
        add = c['NVRAM']['Add']
        self.assertEqual(add[G['BOOT_NVRAM']]['UIScale'], b'\x02')
        self.assertEqual(add[G['BOOT_NVRAM']]['DefaultBackgroundColor'], b'\x00\x00\x00\x00')
        self.assertEqual(add[G['OC_NVRAM_GUID']]['rtc-blacklist'], b'')
        apple = add[G['APPLE_NVRAM']]
        self.assertEqual(apple['SystemAudioVolume'], b'\x46')
        self.assertEqual(apple['bluetoothExternalDongleFailed'], b'\x00')
        self.assertEqual(apple['bluetoothInternalControllerInfo'], b'\x00' * 14)
        self.assertEqual(apple['prev-lang:kbd'], 'en-US:0')
        self.assertLessEqual({'bluetoothExternalDongleFailed', 'bluetoothInternalControllerInfo', 'prev-lang:kbd'},
                             set(c['NVRAM']['Delete'][G['APPLE_NVRAM']]))
        drivers = c['UEFI']['Drivers']
        self.assertTrue(all(d.get('HideVerbose') is False for d in drivers))
        reset, = [d for d in drivers if d['Path'] == 'ResetNvramEntry.efi']
        self.assertEqual((reset['Enabled'], reset['LoadEarly'], reset['Arguments'], reset['Comment']),
                         (True, False, '', ''))
        self.assertEqual((c['Misc']['Security']['AllowNvramReset'], c['Misc']['Security']['AllowToggleSip']),
                         (False, False))

    def test_refuses_without_lilu(self):
        shutil.rmtree(self.tmp/'esp'); esp(self.tmp/'esp', lilu=False)
        with self.assertRaises(SystemExit):
            self.run_it()

    def test_every_element_it_adds_has_a_generic_reason(self):
        before = set(CR['elements'](plistlib.loads((self.tmp/'esp/EFI/OC/config.plist').read_bytes())))
        data = json.loads(TARGET.read_text())['platform_data']
        reasons = CR['load_reasons'](data=data)
        rows = runpy.run_path(str(TOP/'pipeline/lock.py'))['rows'](str(TOP/'pipeline/inputs/25G342'))
        real = Path(rows['qemu_reference_efi'][1])
        if real.is_dir():                                                    # the row's real quirk set
            shutil.rmtree(self.tmp/'ref'); shutil.copytree(real, self.tmp/'ref')
            ref = plistlib.loads((real/'EFI/OC/config.plist').read_bytes())
            config = plistlib.loads((self.tmp/'esp/EFI/OC/config.plist').read_bytes())
            for s in G['SECTIONS']:
                config[s]['Quirks'] = {k: (False if isinstance(v, bool) else v) for k, v in ref[s]['Quirks'].items()}
            (self.tmp/'esp/EFI/OC/config.plist').write_bytes(plistlib.dumps(config))
        config = self.run_it()
        added = set(CR['elements'](config)) - before
        self.assertIn('kext:VirtualSMC.kext', added)
        self.assertIn('kext:AppleALC.kext', added)
        self.assertIn('acpi:SSDT-BTEN.aml', added)
        self.assertIn('device:PciRoot(0x0)/Pci(0x1F,0x3)', added)
        for e in sorted(added):
            self.assertIn(e, reasons, e)
        self.assertEqual(CR['missing'](config, reasons, data), [])
        self.assertTrue(CR['is_generic'](config, data))

    def test_inputs_are_the_pinned_rows_and_none_is_harvested(self):
        patch = json.loads((PATCH/'patch.json').read_text())
        self.assertEqual((patch['pack'], patch['stage'], patch['status'], patch['validated']),
                         ('elitebook840g8', 'post', 'experiment', False))
        self.assertEqual(patch['inputs'], ['qemu_reference_efi', 'oclp_source', 'appleac_release'])
        self.assertEqual(patch['requires'], {'os': ['26B131'], 'donor': ['25G342'],
                                             'cpu': ['ssse3', 'sse4.1', 'sse4.2', 'popcnt'],
                                             'gpu': ['intel-tgl'], 'firmware': ['none']})
        self.assertIn('"$P/inputs/qemu_reference_efi" "$P/inputs/oclp_source" "$P/inputs"', (PATCH/'apply.sh').read_text())
        classes = json.loads((TOP/'pipeline/release-classes.json').read_text())['rows']
        self.assertEqual(classes['appleac_release']['class'], 'download')
        self.assertEqual(classes['qemu_reference_efi']['class'], 'made-on-mac')
        self.assertEqual(classes['oclp_source']['class'], 'ours')
        self.assertEqual({s for s, _ in G['HARDWARE']}, {'vendor', 'oclp', 'appleac_release'})
        self.assertEqual(set(G['OCLP_ZIPS']), {'AMFIPass.kext'})

    def test_apply_runs_right_before_m27_opencore(self):
        order = [l.split('#')[0].strip() for l in (TOP/'pipeline/order.txt').read_text().splitlines()]
        self.assertEqual(order.index('opencore-elitebook840g8') + 1, order.index('macos27tool-opencore'))

    def test_vendored_kexts_match_their_pinned_provenance(self):
        data = json.loads(TARGET.read_text())['platform_data']
        prov = data['kext_provenance']
        vendor = [b for s, b in G['HARDWARE'] if s == 'vendor']
        self.assertEqual(len(vendor), 17)
        for bundle in vendor:
            entry = prov[bundle]
            self.assertEqual(entry['kind'], 'user-supplied', bundle)
            folder = G['KEXTS_DIR']/bundle
            have = {f.relative_to(folder).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in sorted(folder.rglob('*')) if f.is_file()}
            self.assertEqual(have, entry['files'], bundle)
        apple = prov['AppleALC.kext']
        self.assertEqual(apple['kind'], 'upstream-release')
        self.assertEqual(set(apple['files']), {'Contents/Info.plist', 'Contents/MacOS/AppleALC'})
        self.assertIn('appleac_release', apple['source'])
        base = json.loads((TOP/'patches/macos27tool-opencore/src/kext-provenance.json').read_text())
        for name in ('Lilu.kext', 'CryptexFixup.kext', 'AMFIPass.kext', 'VirtualSMC.kext'):
            self.assertIn(name, base)

    @unittest.skipUnless(OCLP_TAR.is_file(), 'needs the OCLP source row')
    def test_real_oclp_kexts_are_the_pinned_payloads(self):
        self.oclp = OCLP_TAR
        self.run_it()
        provenance = json.loads((TOP/'patches/macos27tool-opencore/src/kext-provenance.json').read_text())
        for name in ('CryptexFixup.kext', 'Lilu.kext', 'AMFIPass.kext'):
            kext = self.tmp/'esp/EFI/OC/Kexts'/name
            have = {f.relative_to(kext).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                    for f in kext.rglob('*') if f.is_file()}
            self.assertEqual(have, provenance[name]['files'], name)

    @unittest.skipUnless(APPLEAC_ZIP.is_file(), 'needs the AppleALC release row')
    def test_real_applealc_is_the_pinned_release(self):
        inputs = hardware_inputs(self.tmp/'inputs-real', appleac=APPLEAC_ZIP)
        self.run_it(inputs)
        kext = self.tmp/'esp/EFI/OC/Kexts/AppleALC.kext'
        have = {f.relative_to(kext).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest()
                for f in kext.rglob('*') if f.is_file()}
        prov = json.loads(TARGET.read_text())['platform_data']['kext_provenance']['AppleALC.kext']
        self.assertEqual(have, prov['files'])

    @unittest.skipUnless(OC108_ZIP.is_file() and OCLP_TAR.is_file() and APPLEAC_ZIP.is_file(),
                         'needs OpenCore 1.0.8, OCLP source and AppleALC rows in store/')
    def test_ocvalidate_108_passes_on_real_reference(self):
        rows = runpy.run_path(str(TOP/'pipeline/lock.py'))['rows'](str(TOP/'pipeline/inputs/25G342'))
        real = Path(rows['qemu_reference_efi'][1])
        if not real.is_dir():
            self.skipTest('needs qemu_reference_efi row')
        shutil.rmtree(self.tmp/'ref'); shutil.copytree(real, self.tmp/'ref')
        (self.tmp/'esp/EFI/OC/config.plist').write_bytes((real/'EFI/OC/config.plist').read_bytes())
        (self.tmp/'esp/EFI/OC/Drivers').mkdir(parents=True, exist_ok=True)
        (self.tmp/'esp/EFI/OC/Drivers/ResetNvramEntry.efi').write_bytes(b'reset-nvram')
        self.oclp = OCLP_TAR
        self.run_it(hardware_inputs(self.tmp/'inputs-real', appleac=APPLEAC_ZIP))
        with zipfile.ZipFile(OC108_ZIP) as z:
            z.extract('Utilities/ocvalidate/ocvalidate', self.tmp)
        ocv = self.tmp/'Utilities/ocvalidate/ocvalidate'
        ocv.chmod(0o755)
        r = subprocess.run([str(ocv), str(self.tmp/'esp/EFI/OC/config.plist')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
