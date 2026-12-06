# PyInstaller: python -m PyInstaller ECU_Logger.spec
a = Analysis(
    ["run_gui.py"],
    datas=[("ecu_logger/profiles/*.json", "ecu_logger/profiles"), ("ecu_logger/vendor/vwflash/LICENSE", "ecu_logger/vendor/vwflash"),
           ("LICENSE", "."), ("THIRD_PARTY_NOTICES.md", ".")],
    hiddenimports=["ecu_logger.vendor.vwflash.j2534_connection", "ecu_logger.vendor.vwflash.usb_isotp_connection", "serial.tools.list_ports"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, name="ECU_Logger", console=False, upx=False)
