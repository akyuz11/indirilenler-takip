# -*- coding: utf-8 -*-
"""İndirilenler Takip kurulumu: masaüstü + Başlat menüsü kısayolu ve Windows açılışı kaydı.

    python kur.py           kısayolları oluşturur
    python kur.py kaldir    kısayolları ve açılış kaydını kaldırır
"""
import os
import subprocess
import sys
from pathlib import Path

import takip as T

KLASOR = Path(__file__).resolve().parent
UYG = KLASOR / "uygulama.py"
ICO = KLASOR / "simge.ico"
PYW = Path(sys.executable).with_name("pythonw.exe")


def masaustu():
    return subprocess.check_output(["powershell", "-NoProfile", "-Command",
                                    "[Environment]::GetFolderPath('Desktop')"], text=True).strip()


def kisayollar():
    menu = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs"
    return [Path(masaustu()) / "İndirilenler Takip.lnk", menu / "İndirilenler Takip.lnk"]


def main():
    if not ICO.exists():
        import uygulama
        uygulama.simge_resmi(256).save(ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    if len(sys.argv) > 1 and sys.argv[1] == "kaldir":
        for lnk in kisayollar():
            if lnk.exists():
                lnk.unlink()
                print("Kaldırıldı:", lnk)
        print(T.baslangic_ayarla(False))
        return
    for lnk in kisayollar():
        T.kisayol_olustur(lnk, PYW, f'"{UYG}"', calisma=KLASOR, simge=ICO)
        print("Kısayol:", lnk)
    print(T.baslangic_ayarla(True, PYW, f'"{UYG}" --arka-plan'))


if __name__ == "__main__":
    main()
