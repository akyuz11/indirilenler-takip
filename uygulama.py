# -*- coding: utf-8 -*-
"""
İndirilenler Takip — Windows uygulaması (takip menüsü / kontrol paneli + sistem tepsisi)

    pythonw uygulama.py               paneli açar, izlemeyi başlatır
    pythonw uygulama.py --arka-plan   simge durumunda (yalnızca tepside) başlar — Windows açılışı için
"""
import csv
import ctypes
import datetime as dt
import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import takip as T

UYG_ADI = "İndirilenler Takip"
AYAR = T.PROG / "uygulama.json"
GOSTER_ISTEGI = T.PROG / "goster.istek"
DONEMLER = {"Bugün": 0, "Son 3 gün": 3, "Son 7 gün": 7, "Son 30 gün": 30, "Tümü": None}
# Hedef klasör grupları: (klasör öneki, görünen ad, zemin, yazı, şerit rengi)
GRUPLAR = [
    ("EBYS",             "EBYS",       "#dbeafe", "#1e3a8a", "#2563eb"),
    ("Claude_Artifacts", "Claude",     "#ede9fe", "#5b21b6", "#7c3aed"),
    ("Sunumlar",         "Sunum",      "#ffedd5", "#9a3412", "#ea580c"),
    ("Belgeler",         "Belge",      "#ccfbf1", "#115e59", "#0d9488"),
    ("Tablolar",         "Tablo",      "#dcfce7", "#166534", "#16a34a"),
    ("Resimler",         "Resim",      "#fce7f3", "#9d174d", "#db2777"),
    ("Videolar",         "Video",      "#fae8ff", "#86198f", "#c026d3"),
    ("Makaleler",        "Makale",     "#e0e7ff", "#3730a3", "#4f46e5"),
    ("Web_Sayfalari",    "Web",        "#cffafe", "#155e75", "#0891b2"),
    ("Arsivler",         "Arşiv",      "#f5f5f4", "#57534e", "#78716c"),
    ("Programlar",       "Program",    "#f5f5f4", "#57534e", "#78716c"),
    ("_Kopyalar",        "Kopya",      "#f3f4f6", "#6b7280", "#9ca3af"),
    ("Diger",            "Diğer",      "#fafafa", "#404040", "#a3a3a3"),
]
# Durum renkleri grup renginin önüne geçer
DURUM_RENK = {"Hata": ("#fecaca", "#7f1d1d"), "Bekliyor": ("#fef3c7", "#78350f"),
              "Bırakıldı": ("#f3f4f6", "#6b7280"), "İndi": ("#ffffff", "#334155"),
              "Geri alındı": ("#ffffff", "#9ca3af")}
KART_RENK = {"İnen": "#475569", "Taşınan": "#16a34a", "Bekleyen": "#d97706", "Bırakılan": "#6b7280", "Kopya": "#4f46e5"}
ANA_RENK = "#1d4ed8"


def grup_bul(rel):
    """'EBYS/EBYS-FBE' ya da 'Belgeler\\OBS' gibi göreli yoldan renk grubunu bulur."""
    ilk = (rel or "").replace("\\", "/").split("/")[0]
    for g in GRUPLAR:
        if ilk == g[0]:
            return g
    return None


def grup_etiketlerini_kur(tv):
    for onek, _, zemin, yazi, _ in GRUPLAR:
        tv.tag_configure("g_" + onek, background=zemin, foreground=yazi)
    for olay, (zemin, yazi) in DURUM_RENK.items():
        tv.tag_configure("d_" + olay, background=zemin, foreground=yazi)
    tv.tag_configure("soluk", foreground="#9ca3af")


def simge_resmi(boyut=64):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (boyut, boyut), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = boyut / 64
    d.rounded_rectangle([2 * s, 2 * s, 62 * s, 62 * s], radius=14 * s, fill=(37, 99, 235))
    b = (255, 255, 255)
    d.rectangle([29 * s, 10 * s, 35 * s, 27 * s], fill=b)
    d.polygon([(21 * s, 25 * s), (43 * s, 25 * s), (32 * s, 37 * s)], fill=b)
    d.rectangle([13 * s, 44 * s, 51 * s, 50 * s], fill=b)
    d.rectangle([13 * s, 34 * s, 19 * s, 50 * s], fill=b)
    d.rectangle([45 * s, 34 * s, 51 * s, 50 * s], fill=b)
    return img


def ayar_oku():
    try:
        return json.loads(AYAR.read_text(encoding="utf-8"))
    except Exception:
        return {"mod": "otomatik"}


def ayar_yaz(a):
    try:
        AYAR.write_text(json.dumps(a, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def baslangic_hedefi():
    return str(Path(sys.executable).with_name("pythonw.exe")), f'"{Path(__file__).resolve()}" --arka-plan'


def rel_goster(yol):
    """Tam yolu 'İndirilenler\\Klasör' biçiminde kısaltır."""
    if not yol:
        return ""
    p = Path(yol)
    if p.suffix:   # dosya yolu -> klasörü
        p = p.parent
    try:
        r = str(p.relative_to(T.KOK))
        return "İndirilenler" if r == "." else r
    except ValueError:
        return str(yol)


class Uygulama:
    def __init__(self, arka_plan=False):
        self.root = tk.Tk()
        self.root.title(UYG_ADI)
        self.root.geometry("1100x700+40+40")
        self.root.state("zoomed")   # ekran ölçeğinden bağımsız olarak ekranı tam kaplasın
        self.root.minsize(940, 560)
        ico = T.PAKET / "simge.ico"
        if ico.exists():
            self.root.iconbitmap(default=str(ico))
        self.q = queue.Queue()
        self.izleyici = T.Izleyici()
        self.izliyor = threading.Event()
        self.kapaniyor = False
        self.mesgul = False
        self.son_kontrol = None
        self.onay_bekleyen = {}      # ad -> karar (onaylı modda)
        self.onay_pencere = None
        self.kararlar = []
        self.satirlar = []           # panelde görünen kayıtlar (dışa aktarım için)
        self.tepsi = None
        self.gizleme_bildirildi = False
        self.ayar = ayar_oku()
        self.mod = tk.StringVar(value=self.ayar.get("mod", "otomatik"))
        self.mod_deger = self.mod.get()
        self.baslangic = tk.BooleanVar(value=T.baslangic_kayitli_mi())
        T.YAZ_DINLEYICILER.append(lambda m: self.q.put(("log", m)))

        self._stil()
        self._arayuz()
        self.root.protocol("WM_DELETE_WINDOW", self.gizle)
        self._tepsi_kur()
        self.izlemeyi_baslat()
        threading.Thread(target=self._isci, daemon=True).start()
        self.paneli_yenile()
        if arka_plan:
            self.root.withdraw()
        else:
            self.root.after(400, self.goster)
        if T.KURAL_HATASI:   # açılır pencere yok: uyarı panelin kırmızı şeridinde ve bildirimde
            self.root.after(2000, lambda: T.bildir(UYG_ADI, "Kurallar dosyasında hata var; panelin Kurallar sekmesine bakın."))
        self.root.after(150, self._kuyruk)
        self.root.after(1000, self._goster_istegi)
        self.root.after(5000, self._oto_yenile)

    # ================================================================ görünüm
    def _stil(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("vista")
        except tk.TclError:
            pass
        self.root.option_add("*Font", ("Segoe UI", 10))
        st.configure("Treeview", rowheight=26, font=("Segoe UI", 10))
        st.configure("Treeview.Heading", font=("Segoe UI Semibold", 10))
        st.configure("Baslik.TLabel", font=("Segoe UI Semibold", 13))
        st.configure("Soluk.TLabel", foreground="#666666")
        st.configure("Ana.TButton", font=("Segoe UI Semibold", 10))
        st.configure("KartSayi.TLabel", font=("Segoe UI Semibold", 20))
        st.configure("KartAd.TLabel", foreground="#555555")

    def _arayuz(self):
        # Renkli başlık şeridi
        ust = tk.Frame(self.root, background=ANA_RENK)
        ust.pack(fill="x")
        ic = tk.Frame(ust, background=ANA_RENK)
        ic.pack(fill="x", padx=16, pady=10)
        tk.Label(ic, text="⬇  " + UYG_ADI, background=ANA_RENK, foreground="white",
                 font=("Segoe UI Semibold", 15)).pack(side="left")
        self.durum_lbl = tk.Label(ic, text="", font=("Segoe UI Semibold", 10), padx=12, pady=3)
        self.durum_lbl.pack(side="left", padx=(18, 6))
        self.izle_btn = ttk.Button(ic, text="Duraklat", command=self.izleme_degistir, width=11)
        self.izle_btn.pack(side="left")
        self.kontrol_lbl = tk.Label(ic, text="", background=ANA_RENK, foreground="#bfdbfe", font=("Segoe UI", 10))
        self.kontrol_lbl.pack(side="left", padx=12)
        ttk.Button(ic, text="Kılavuz", command=self.kilavuz).pack(side="right", padx=3)
        ttk.Button(ic, text="İndirilenler'i aç", command=lambda: os.startfile(T.KOK)).pack(side="right", padx=3)

        ayar = ttk.Frame(self.root, padding=(14, 8, 14, 6))
        ayar.pack(fill="x")
        ttk.Label(ayar, text="Yeni dosya inince:").pack(side="left")
        ttk.Radiobutton(ayar, text="Sormadan taşı, bildirim göster", value="otomatik", variable=self.mod,
                        command=self.mod_degisti).pack(side="left", padx=(8, 4))
        ttk.Radiobutton(ayar, text="Her dosyada bana sor", value="onayli", variable=self.mod,
                        command=self.mod_degisti).pack(side="left", padx=4)
        self.bekleme_lbl = ttk.Label(ayar, text="", style="Soluk.TLabel")
        self.bekleme_lbl.pack(side="left", padx=12)
        ttk.Checkbutton(ayar, text="Windows açılışında başlat", variable=self.baslangic,
                        command=self.baslangic_degisti).pack(side="right")

        # İzleme kapalı / kural hatası uyarı şeridi
        self.uyari = tk.Frame(self.root, background="#fde8e8")
        self.uyari_lbl = tk.Label(self.uyari, background="#fde8e8", foreground="#991b1b",
                                  font=("Segoe UI Semibold", 10), anchor="w")
        self.uyari_lbl.pack(side="left", padx=12, pady=6)
        self.uyari_btn = ttk.Button(self.uyari, text="Başlat", command=self.izlemeyi_baslat)
        self.uyari_btn.pack(side="right", padx=12, pady=4)

        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=14, pady=(0, 6))
        self._sekme_panel()
        self._sekme_bekleyen()
        self._sekme_tarama()
        self._sekme_kurallar()
        self._sekme_gunluk()
        ttk.Label(self.root, text=f"İzlenen klasör: {T.KOK}    •    Kayıtlar: {T.PROG}", style="Soluk.TLabel",
                  padding=(14, 0, 14, 8)).pack(fill="x")

    def _tablo(self, ebeveyn, kolonlar, yukseklik=None):
        cerceve = ttk.Frame(ebeveyn)
        tv = ttk.Treeview(cerceve, columns=[k for k, _, _ in kolonlar], show="headings", selectmode="extended",
                          height=yukseklik or 10)
        for k, baslik, gen in kolonlar:
            tv.heading(k, text=baslik)
            tv.column(k, width=gen, stretch=gen > 150, anchor="w")
        ys = ttk.Scrollbar(cerceve, orient="vertical", command=tv.yview)
        xs = ttk.Scrollbar(cerceve, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        tv.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        cerceve.rowconfigure(0, weight=1)
        cerceve.columnconfigure(0, weight=1)
        return cerceve, tv

    # ---------------------------------------------------------------- Panel sekmesi
    def _sekme_panel(self):
        f = ttk.Frame(self.nb, padding=10)
        self.panel_sekmesi = f
        self.nb.add(f, text="  Panel  ")
        ust = ttk.Frame(f)
        ust.pack(fill="x")
        # 1) Özet kartları (son 3 gün)
        kartlar = ttk.LabelFrame(ust, text=" Son 3 gün ", padding=(8, 6))
        kartlar.pack(side="left", fill="y")
        self.kart = {}
        for ad in ("İnen", "Taşınan", "Bekleyen", "Bırakılan", "Kopya"):
            renk = KART_RENK[ad]
            c = tk.Frame(kartlar, background=renk, padx=14, pady=6)
            c.pack(side="left", padx=4, fill="y")
            self.kart[ad] = tk.Label(c, text="0", background=renk, foreground="white", font=("Segoe UI Semibold", 22))
            self.kart[ad].pack()
            tk.Label(c, text=ad, background=renk, foreground="white", font=("Segoe UI", 10)).pack()
        # 2) Günlük trafik
        trafik = ttk.LabelFrame(ust, text=" Günlük trafik: hangi klasöre kaç dosya ", padding=(6, 4))
        trafik.pack(side="left", fill="both", expand=True, padx=(10, 0))
        cer, self.trafik_tv = self._tablo(trafik, [("klasor", "Klasör", 220), ("bugun", "Bugün", 70),
                                                   ("dun", "Dün", 70), ("onceki", "Önceki gün", 90)], yukseklik=4)
        cer.pack(fill="both", expand=True)
        grup_etiketlerini_kur(self.trafik_tv)

        # 4) Filtreler
        filt = ttk.Frame(f, padding=(0, 10, 0, 6))
        filt.pack(fill="x")
        self.donem = tk.StringVar(value="Son 3 gün")
        self.f_hedef, self.f_kaynak, self.f_olay = tk.StringVar(value="Tümü"), tk.StringVar(value="Tümü"), tk.StringVar(value="Tümü")
        self.f_ara = tk.StringVar()
        for etiket, var, degerler, gen in (("Dönem", self.donem, list(DONEMLER), 11),
                                           ("Hedef", self.f_hedef, ["Tümü"], 18),
                                           ("Kaynak", self.f_kaynak, ["Tümü"], 16),
                                           ("Olay", self.f_olay, ["Tümü"] + T.OLAYLAR, 14)):
            ttk.Label(filt, text=etiket + ":").pack(side="left")
            cb = ttk.Combobox(filt, textvariable=var, values=degerler, state="readonly", width=gen)
            cb.pack(side="left", padx=(4, 10))
            cb.bind("<<ComboboxSelected>>", lambda e: self.paneli_yenile())
            if etiket == "Hedef":
                self.hedef_cb = cb
            elif etiket == "Kaynak":
                self.kaynak_cb = cb
        ttk.Label(filt, text="Ara:").pack(side="left")
        ara = ttk.Entry(filt, textvariable=self.f_ara, width=18)
        ara.pack(side="left", padx=(4, 10))
        ara.bind("<KeyRelease>", lambda e: self.paneli_yenile())
        ttk.Button(filt, text="Dışa aktar…", command=self.disa_aktar).pack(side="right")
        ttk.Button(filt, text="Excel'de aç", command=self.excelde_ac).pack(side="right", padx=4)

        # Renk lejantı: bir renge tıklayınca liste o gruba süzülür
        lej = ttk.Frame(f)
        lej.pack(fill="x", pady=(0, 8))
        ttk.Label(lej, text="Süz:", style="Soluk.TLabel").pack(side="left", padx=(0, 4))
        gorulen = {"Arşiv", "Program", "Diğer"}   # bunlar artık kökte kalıyor; lejantta yer kaplamasın
        for onek, ad, zemin, yazi, serit in GRUPLAR:
            if ad in gorulen:
                continue
            gorulen.add(ad)
            l = tk.Label(lej, text=f" {ad} ", background=zemin, foreground=yazi, font=("Segoe UI Semibold", 9),
                         padx=6, pady=2, cursor="hand2", highlightthickness=1, highlightbackground=serit)
            l.pack(side="left", padx=2)
            l.bind("<Button-1>", lambda e, o=onek: self._grup_suz(o))
        for olay in ("Bekliyor", "Hata"):
            z, y = DURUM_RENK[olay]
            l = tk.Label(lej, text=f" {olay} ", background=z, foreground=y, font=("Segoe UI Semibold", 9),
                         padx=6, pady=2, cursor="hand2")
            l.pack(side="left", padx=2)
            l.bind("<Button-1>", lambda e, o=olay: (self.f_olay.set(o), self.paneli_yenile()))
        tumu = tk.Label(lej, text=" Tümünü göster ", foreground=ANA_RENK, cursor="hand2", font=("Segoe UI", 9, "underline"))
        tumu.pack(side="left", padx=8)
        tumu.bind("<Button-1>", lambda e: self._grup_suz(None))

        arac = ttk.Frame(f)
        arac.pack(fill="x", pady=(0, 6))
        ttk.Button(arac, text="Seçilenleri geri al", command=self.secilenleri_geri_al).pack(side="left")
        ttk.Button(arac, text="Son oturumu geri al", command=self.son_oturumu_geri_al).pack(side="left", padx=6)
        ttk.Button(arac, text="Başka klasöre taşı…", command=self.secileni_baska_klasore).pack(side="left")
        self.ozet_lbl = ttk.Label(arac, text="", style="Soluk.TLabel")
        self.ozet_lbl.pack(side="left", padx=12)

        # 3) Hareket listesi
        cer, self.hareket_tv = self._tablo(f, [
            ("zaman", "Tarih", 140), ("grup", "Grup", 80), ("olay", "Olay", 120), ("dosya", "Dosya", 320),
            ("kaynak", "Kaynak", 135), ("yol", "Nereden → Nereye", 270), ("kural", "Kural", 240), ("durum", "Durum", 95)])
        cer.pack(fill="both", expand=True)
        grup_etiketlerini_kur(self.hareket_tv)
        self.hareket_tv.bind("<Double-1>", lambda e: self.satir_islem("ac"))
        self.hareket_tv.bind("<Button-3>", self._sag_tik)
        self.sag_menu = tk.Menu(self.root, tearoff=0)
        self.sag_menu.add_command(label="Dosyayı aç", command=lambda: self.satir_islem("ac"))
        self.sag_menu.add_command(label="Bulunduğu klasörü aç", command=lambda: self.satir_islem("klasor"))
        self.sag_menu.add_command(label="Başka klasöre taşı…", command=self.secileni_baska_klasore)
        self.sag_menu.add_separator()
        self.sag_menu.add_command(label="Bu işlemi geri al", command=self.secilenleri_geri_al)

    # ---------------------------------------------------------------- Bekleyenler
    def _sekme_bekleyen(self):
        f = ttk.Frame(self.nb, padding=10)
        self.bekleyen_sekmesi = f
        self.nb.add(f, text="  Bekleyenler  ")
        ttk.Label(f, text="İndirilenler'e yeni inen dosyalar, açıp kullanabilmeniz için bir süre kökte bekler, "
                         "sonra taşınır. Onaylı modda onayınızı bekleyenler de burada görünür.",
                  style="Soluk.TLabel", wraplength=1000, justify="left").pack(fill="x", pady=(0, 6))
        arac = ttk.Frame(f)
        arac.pack(fill="x", pady=(0, 6))
        ttk.Button(arac, text="Şimdi taşı", style="Ana.TButton", command=self.bekleyeni_simdi_tasi).pack(side="left")
        ttk.Button(arac, text="Bırak (bir daha sorma)", command=self.bekleyeni_birak).pack(side="left", padx=6)
        ttk.Button(arac, text="Onay penceresini aç", command=self.onay_penceresi).pack(side="left")
        cer, self.bekleyen_tv = self._tablo(f, [("dosya", "Dosya", 420), ("durum", "Durum", 230),
                                                ("hedef", "Gideceği yer", 300)], yukseklik=8)
        cer.pack(fill="both", expand=True)
        grup_etiketlerini_kur(self.bekleyen_tv)
        self.bekleyen_tv.tag_configure("bekle", background="#fffbeb", foreground="#92400e")
        ttk.Label(f, text="Bırakılan dosyalar (program bunlara dokunmaz):", padding=(0, 10, 0, 4)).pack(anchor="w")
        arac2 = ttk.Frame(f)
        arac2.pack(fill="x", pady=(0, 4))
        ttk.Button(arac2, text="Tekrar takibe al", command=self.yoksaydan_cikar).pack(side="left")
        cer2, self.yoksay_tv = self._tablo(f, [("dosya", "Dosya", 520), ("boyut", "Boyut", 120)], yukseklik=5)
        cer2.pack(fill="both", expand=True)

    # ---------------------------------------------------------------- Tarama
    def _sekme_tarama(self):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="  Tarama ve Düzenleme  ")
        arac = ttk.Frame(f)
        arac.pack(fill="x", pady=(0, 8))
        self.tara_btn = ttk.Button(arac, text="Tara", style="Ana.TButton", command=self.tara)
        self.tara_btn.pack(side="left")
        self.uygula_btn = ttk.Button(arac, text="Dahil olanları taşı", style="Ana.TButton",
                                     command=self.uygula, state="disabled")
        self.uygula_btn.pack(side="left", padx=6)
        ttk.Separator(arac, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Button(arac, text="Hedefi değiştir", command=self.hedef_degistir).pack(side="left", padx=2)
        ttk.Button(arac, text="Claude kopyası aç/kapat", command=self.claude_degistir).pack(side="left", padx=2)
        ttk.Button(arac, text="Konu adını değiştir", command=self.konu_degistir).pack(side="left", padx=2)
        ttk.Button(arac, text="Dahil et / çıkar", command=self.dahil_degistir).pack(side="left", padx=2)
        self.tarama_lbl = ttk.Label(f, text="", style="Soluk.TLabel")
        self.tarama_lbl.pack(fill="x", pady=(0, 6))
        cer, self.plan_tv = self._tablo(f, [
            ("dahil", "✓", 36), ("kaynak", "Nereden indi", 140), ("dosya", "Dosya", 300),
            ("hedef", "Hedef klasör", 190), ("claude", "Claude_Artifacts kopyası", 220), ("neden", "Neden", 380)])
        cer.pack(fill="both", expand=True)
        grup_etiketlerini_kur(self.plan_tv)
        self.plan_tv.bind("<Double-1>", lambda e: self.hedef_degistir())
        ttk.Label(f, text="Sarı satırlar 'Claude mu üretti?' kararı bekliyor (öneri uygulanmış). Kurulum dosyaları "
                         "ve arşivler kökte kalır. Hiçbir dosya silinmez.", style="Soluk.TLabel").pack(fill="x", pady=(6, 0))
        self._kok_ozeti()

    # ---------------------------------------------------------------- Kurallar
    def _sekme_kurallar(self):
        f = ttk.Frame(self.nb, padding=16)
        self.nb.add(f, text="  Kurallar  ")
        ttk.Label(f, text="Dosyaların nereye gideceği kurallar.json dosyasında yazılıdır. Not Defteri'nde "
                         "değiştirip kaydedin, sonra 'Kuralları yeniden yükle'ye basın (programı kapatmaya gerek yok).",
                  wraplength=900, justify="left").pack(anchor="w")
        b = ttk.Frame(f, padding=(0, 12))
        b.pack(anchor="w")
        ttk.Button(b, text="Not Defteri'nde aç", command=lambda: subprocess.Popen(["notepad.exe", str(T.KURAL_DOSYASI)])
                   ).pack(side="left")
        ttk.Button(b, text="Kuralları yeniden yükle", style="Ana.TButton", command=self.kurallari_yenile).pack(side="left", padx=8)
        ttk.Button(b, text="Kılavuzu aç", command=self.kilavuz).pack(side="left")
        self.kural_ozet = ttk.Label(f, text="", justify="left", wraplength=1000)
        self.kural_ozet.pack(anchor="w", pady=(8, 0))
        self._kural_ozeti()

    def _kural_ozeti(self):
        e = T.K["ebys"]
        satirlar = [f"• Bekleme süresi: {T.K['bekleme_sn'] // 60} dakika (kurallar.json → bekleme_sn)",
                    f"• Kökte kalan türler: {' '.join(T.K['kokte_birak_uzantilar'])}",
                    "• EBYS birimleri (sırayla denenir):"]
        satirlar += [f"     {r['klasor']}:  {', '.join(r['anahtarlar'])}" for r in e["kurallar"]]
        satirlar.append(f"     eşleşmezse → {e['eslesmezse']}")
        satirlar.append("• Kaynağa göre klasör: " + ", ".join(f"{k} → {v}" for k, v in T.K["kaynak_klasorleri"].items()))
        if T.KURAL_HATASI:
            satirlar.insert(0, "⚠ " + T.KURAL_HATASI)
        self.kural_ozet.configure(text="\n".join(satirlar))
        self.bekleme_lbl.configure(text=f"(yeni dosyalar {T.K['bekleme_sn'] // 60} dk kökte bekler)")

    def _sekme_gunluk(self):
        f = ttk.Frame(self.nb, padding=10)
        self.nb.add(f, text="  Günlük  ")
        self.log_txt = tk.Text(f, wrap="none", font=("Consolas", 10), relief="flat", background="#fafafa")
        ys = ttk.Scrollbar(f, orient="vertical", command=self.log_txt.yview)
        self.log_txt.configure(yscrollcommand=ys.set)
        self.log_txt.pack(side="left", fill="both", expand=True)
        ys.pack(side="right", fill="y")
        if T.METIN_LOG.exists():
            satirlar = T.METIN_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-300:]
            self.log_txt.insert("end", "\n".join(satirlar) + "\n")
        self.log_txt.configure(state="disabled")
        self.log_txt.see("end")

    # ================================================================ izleme (arka plan iş parçacığı)
    def _isci(self):
        while not self.kapaniyor:
            if self.izliyor.is_set() and not self.mesgul:
                try:
                    self.son_kontrol = time.time()
                    otomatik = self.mod_deger == "otomatik"
                    tasinan, yeni_onay = [], False
                    for p in self.izleyici.hazir_dosyalar():
                        if p.name in self.onay_bekleyen:
                            continue
                        durum = "hata"
                        try:
                            k = T.karar_hazirla(p, otomatik)
                            if otomatik:
                                durum, _ = T.karari_uygula(k, T.oturum_adi("izle"))
                                if durum == "tasindi":
                                    tasinan.append(k)
                                    T.yaz(T.karar_mesaji(k)[0])
                            else:
                                self.onay_bekleyen[p.name] = k
                                T.olay_yaz("Bekliyor", p.name, p, k["hedef"], "onayınızı bekliyor",
                                           k.get("kaynak_adi", ""), boyut=k.get("boyut", 0))
                                yeni_onay, durum = True, "bekliyor"
                        except Exception as ex:
                            try:
                                T.olay_yaz("Hata", p.name, p, "", str(ex), T.kaynak_etiketi(p))
                            except Exception:
                                pass
                            T.yaz(f"Hata: {p.name}: {ex}")
                        if durum != "bekliyor":
                            self.izleyici.islendi(p, durum)
                    if tasinan:
                        self.q.put(("tasindi", tasinan))
                    if yeni_onay:
                        self.q.put(("onay",))
                except Exception as ex:
                    T.yaz(f"İzleme hatası: {ex}")
            time.sleep(T.K.get("kontrol_araligi_sn", 3))

    def _durum_guncelle(self):
        acik = self.izliyor.is_set()
        self.durum_lbl.configure(text="● İzleme açık" if acik else "● İzleme kapalı", fg="white",
                                 bg="#16a34a" if acik else "#dc2626")
        self.izle_btn.configure(text="Duraklat" if acik else "Başlat")
        uyarilar = []
        if not acik:
            uyarilar.append("İzleme kapalı: yeni inen dosyalar düzenlenmiyor.")
        if T.KURAL_HATASI:
            uyarilar.append("Kurallar dosyasında hata var (Kurallar sekmesine bakın).")
        if uyarilar:
            self.uyari_lbl.configure(text="  ".join(uyarilar))
            self.uyari_btn.configure(text="Başlat" if not acik else "Kurallar",
                                     command=self.izlemeyi_baslat if not acik else lambda: self.nb.select(3))
            if not self.uyari.winfo_ismapped():
                self.uyari.pack(fill="x", padx=14, pady=(0, 6), before=self.nb)
        elif self.uyari.winfo_ismapped():
            self.uyari.pack_forget()
        if self.tepsi:
            self.tepsi.title = f"{UYG_ADI} — {'izleniyor' if acik else 'DURAKLATILDI'}"
            try:
                self.tepsi.update_menu()
            except Exception:
                pass

    def izlemeyi_baslat(self):
        if not self.izliyor.is_set():
            self.izliyor.set()
            T.yaz(f"İzleme başladı ({'otomatik' if self.mod_deger == 'otomatik' else 'onaylı'}, "
                  f"bekleme {T.K['bekleme_sn'] // 60} dk): {T.KOK}")
        self._durum_guncelle()

    def izleme_degistir(self):
        if self.izliyor.is_set():
            self.izliyor.clear()
            T.yaz("İzleme duraklatıldı.")
            self._durum_guncelle()
        else:
            self.izlemeyi_baslat()

    # ================================================================ onay penceresi (çoklu liste)
    def onay_penceresi(self):
        if not self.onay_bekleyen:
            if self.onay_pencere:
                self.onay_pencere.destroy()
                self.onay_pencere = None
            return
        if self.onay_pencere and self.onay_pencere.winfo_exists():
            self.onay_pencere.destroy()
        w = tk.Toplevel(self.root)
        self.onay_pencere = w
        w.title(f"{UYG_ADI}: yeni dosyalar")
        w.resizable(True, False)
        ttk.Label(w, text=f"{len(self.onay_bekleyen)} yeni dosya taşınmayı bekliyor:", style="Baslik.TLabel",
                  padding=(16, 12, 16, 6)).pack(anchor="w")
        govde = ttk.Frame(w, padding=(16, 0))
        govde.pack(fill="both")
        secimler, claude_secim = {}, {}
        for i, (ad, k) in enumerate(list(self.onay_bekleyen.items())[:25]):
            secimler[ad] = tk.BooleanVar(value=True)
            ttk.Checkbutton(govde, variable=secimler[ad]).grid(row=i, column=0, sticky="w")
            kaynak = k.get("kaynak_adi", "")
            gonderen = f", gönderen: {k['gonderen']}" if k.get("gonderen") else ""
            ttk.Label(govde, text=f"{ad}   ({kaynak}{gonderen})", wraplength=520).grid(row=i, column=1, sticky="w", pady=2)
            hedef_lbl = ttk.Label(govde, text="→ " + T.goster(k["hedef"]), foreground="#1d4ed8")
            hedef_lbl.grid(row=i, column=2, sticky="w", padx=10)
            ttk.Button(govde, text="Klasör değiştir…",
                       command=lambda a=ad, l=hedef_lbl: self._onay_klasor(a, l, w)).grid(row=i, column=3, padx=2)
            if k.get("sor") == "claude":
                claude_secim[ad] = tk.BooleanVar(value=bool(k.get("oneri_claude")))
                ttk.Checkbutton(govde, text="Claude üretti", variable=claude_secim[ad]).grid(row=i, column=4, padx=6)
        alt = ttk.Frame(w, padding=(16, 12))
        alt.pack(fill="x")

        def isle(eylem):
            for ad, var in secimler.items():
                if not var.get() or ad not in self.onay_bekleyen:
                    continue
                k = self.onay_bekleyen.pop(ad)
                p = T.KOK / ad
                if eylem == "birak":
                    if p.exists():
                        self.izleyici.birak(p)
                    continue
                if ad in claude_secim:
                    evet = claude_secim[ad].get()
                    k["claude_kopya"] = k.get("claude_kopya_aday") if evet else None
                    T.hafiza_kaydet(k["claude_kopya_aday"], evet)
                try:
                    durum, _ = T.karari_uygula(k, T.oturum_adi("onay"))
                except Exception as ex:
                    durum = "hata"
                    T.olay_yaz("Hata", ad, p, k["hedef"], str(ex), k.get("kaynak_adi", ""))
                if durum == "kullanimda":
                    self.onay_bekleyen[ad] = k       # açık: kapatınca yeniden sorulacak
                else:
                    self.izleyici.islendi(p, durum)
                    if durum == "tasindi":
                        T.yaz(T.karar_mesaji(k)[0])
            w.destroy()
            self.onay_pencere = None
            self.paneli_yenile()

        ttk.Button(alt, text="Seçilenleri taşı", style="Ana.TButton", command=lambda: isle("tasi")).pack(side="right", padx=3)
        ttk.Button(alt, text="Seçilenleri bırak", command=lambda: isle("birak")).pack(side="right", padx=3)
        ttk.Button(alt, text="Sonra sor", command=lambda: (w.destroy(), setattr(self, "onay_pencere", None))
                   ).pack(side="right", padx=3)
        ttk.Label(alt, text="Bırak: dosya yerinde kalır, bir daha sorulmaz.  Sonra sor: Bekleyenler sekmesinde durur.",
                  style="Soluk.TLabel").pack(side="left")
        w.bind("<Escape>", lambda e: (w.destroy(), setattr(self, "onay_pencere", None)))
        w.protocol("WM_DELETE_WINDOW", lambda: (w.destroy(), setattr(self, "onay_pencere", None)))
        w.update_idletasks()
        x = (w.winfo_screenwidth() - w.winfo_width()) // 2
        w.geometry(f"+{x}+{120}")
        self._gorev_cubugunu_yak(w)   # odak çalmadan dikkat çek: görev çubuğu simgesi yanıp söner

    def _gorev_cubugunu_yak(self, pencere):
        try:
            from ctypes import wintypes

            class FLASHWINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.UINT), ("hwnd", wintypes.HWND), ("dwFlags", wintypes.DWORD),
                            ("uCount", wintypes.UINT), ("dwTimeout", wintypes.DWORD)]
            hwnd = ctypes.windll.user32.GetParent(pencere.winfo_id())
            fi = FLASHWINFO(ctypes.sizeof(FLASHWINFO), hwnd, 0x2 | 0xC, 5, 0)   # tepsi + odak gelene kadar
            ctypes.windll.user32.FlashWindowEx(ctypes.byref(fi))
        except Exception:
            pass

    def _onay_klasor(self, ad, etiket, pencere):
        yeni = self.klasor_sec(f"{ad} nereye taşınsın?", parent=pencere)
        if yeni and ad in self.onay_bekleyen:
            self.onay_bekleyen[ad]["hedef"] = yeni
            self.onay_bekleyen[ad]["kural"] = "kullanıcı klasör seçti"
            etiket.configure(text="→ " + T.goster(yeni))

    def klasor_sec(self, baslik, parent=None):
        """Klasör seçme penceresi; İndirilenler içinden seçilmeli. Göreli yol döndürür."""
        d = filedialog.askdirectory(title=baslik, initialdir=str(T.KOK), mustexist=False, parent=parent or self.root)
        if not d:
            return None
        try:
            rel = Path(d).resolve().relative_to(T.KOK.resolve())
        except ValueError:
            messagebox.showwarning(UYG_ADI, "Lütfen İndirilenler klasörünün içinden bir klasör seçin.", parent=parent or self.root)
            return None
        if str(rel) in (".", ""):
            messagebox.showwarning(UYG_ADI, "İndirilenler'in kendisi seçilemez; bir alt klasör seçin.", parent=parent or self.root)
            return None
        return str(rel).replace("\\", "/")

    # ================================================================ panel verisi
    def _baslangic(self):
        gun = DONEMLER.get(self.donem.get())
        if gun is None:
            return None
        bugun = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return bugun - dt.timedelta(days=gun)

    def paneli_yenile(self):
        try:
            self._kartlar_ve_trafik()
            self._hareketler()
            self._bekleyenler()
            self._durum_guncelle()
        except Exception as ex:
            T.yaz(f"Panel yenilenemedi: {ex}")

    def _kartlar_ve_trafik(self):
        bugun = dt.datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        uc_gun = bugun - dt.timedelta(days=2)
        satirlar = T.olaylari_getir(baslangic=uc_gun, limit=20000)
        say = lambda *olaylar: sum(1 for s in satirlar if s["olay"] in olaylar)
        self.kart["İnen"].configure(text=str(say("İndi")))
        self.kart["Taşınan"].configure(text=str(sum(1 for s in satirlar if s["olay"] == "Taşındı" and not s["geri_alindi"])))
        self.kart["Bekleyen"].configure(text=str(len(self.izleyici.goruldu) + len(self.onay_bekleyen)))
        self.kart["Bırakılan"].configure(text=str(say("Bırakıldı")))
        self.kart["Kopya"].configure(text=str(say("Kopyaya ayrıldı", "Kopyalandı")))
        gunler = [bugun.date(), (bugun - dt.timedelta(days=1)).date(), uc_gun.date()]
        tablo = {}
        for s in satirlar:
            if s["olay"] not in ("Taşındı", "Kopyaya ayrıldı", "Kopyalandı") or s["geri_alindi"]:
                continue
            klasor = rel_goster(s["nereye"]).replace("İndirilenler\\", "")
            gun = dt.datetime.fromisoformat(s["zaman"]).date()
            if gun in gunler:
                tablo.setdefault(klasor, [0, 0, 0])[gunler.index(gun)] += 1
        tv = self.trafik_tv
        tv.delete(*tv.get_children())
        for klasor, sayi in sorted(tablo.items(), key=lambda x: -sum(x[1])):
            g = grup_bul(klasor)
            tv.insert("", "end", values=(klasor, *[n or "" for n in sayi]), tags=("g_" + g[0],) if g else ())

    def _hareketler(self):
        f = lambda v: None if v.get() in ("Tümü", "") else v.get()
        satirlar = T.olaylari_getir(baslangic=self._baslangic(), olay=f(self.f_olay), kaynak=f(self.f_kaynak),
                                    hedef=f(self.f_hedef), ara=self.f_ara.get().strip() or None)
        self.satirlar = satirlar
        tv = self.hareket_tv
        secili = set(tv.selection())
        ust = tv.yview()[0]
        tv.delete(*tv.get_children())
        for s in satirlar:
            nereden = rel_goster(s["nereden"])
            nereye = rel_goster(s["nereye"]) if s["nereye"] else ""
            yol = f"{nereden} → {nereye}" if nereye and nereye != nereden else nereden
            # Grup: dosyanın gittiği (geri alınanlarda: önceden gittiği) klasör
            g = grup_bul(nereden if s["olay"] == "Geri alındı" else nereye)
            if s["olay"] in DURUM_RENK and s["olay"] != "Geri alındı":
                etiketler = ("d_" + s["olay"],)          # Hata / Bekliyor / Bırakıldı / İndi kendi rengiyle
            elif g:
                etiketler = ("g_" + g[0],)
            else:
                etiketler = ()
            if s["geri_alindi"] or s["olay"] == "Geri alındı":
                etiketler = etiketler + ("soluk",)
            durum = {1: "geri alındı", 2: "bulunamadı"}.get(s["geri_alindi"], s["durum"])
            tv.insert("", "end", iid=str(s["id"]), tags=etiketler,
                      values=(dt.datetime.fromisoformat(s["zaman"]).strftime("%d.%m.%Y %H:%M"), g[1] if g else "",
                              s["olay"], s["dosya_adi"], s["kaynak_site"], yol, s["kural"], durum))
        tv.selection_set([i for i in secili if tv.exists(i)])
        tv.yview_moveto(ust)
        tasinan = sum(1 for s in satirlar if s["olay"] == "Taşındı" and not s["geri_alindi"])
        self.ozet_lbl.configure(text=f"{len(satirlar)} kayıt • {tasinan} taşıma")
        # filtre seçeneklerini güncelle
        tum = T.olaylari_getir(baslangic=self._baslangic(), limit=20000)
        self.kaynak_cb.configure(values=["Tümü"] + sorted({s["kaynak_site"] for s in tum if s["kaynak_site"]}))
        hedefler = {rel_goster(s["nereye"]).replace("İndirilenler\\", "") for s in tum
                    if s["olay"] in ("Taşındı", "Kopyaya ayrıldı", "Kopyalandı") and s["nereye"]}
        self.hedef_cb.configure(values=["Tümü"] + sorted(h for h in hedefler if h and not h.startswith("İndirilenler")))

    def _bekleyenler(self):
        tv = self.bekleyen_tv
        secili = set(tv.selection())
        tv.delete(*tv.get_children())
        for ad, k in self.onay_bekleyen.items():
            g = grup_bul(k["hedef"])
            tv.insert("", "end", iid="o|" + ad, tags=("d_Bekliyor",),
                      values=(ad, "⏳ Onayınızı bekliyor", T.goster(k["hedef"])))
        for ad, kalan in sorted(self.izleyici.bekleyenler()):
            if ad in self.onay_bekleyen:
                continue
            durum = "Şimdi işlenecek" if kalan == 0 else f"{kalan // 60} dk {kalan % 60:02d} sn sonra taşınacak"
            tv.insert("", "end", iid="b|" + ad, tags=("bekle",), values=(ad, "⏱ " + durum, "(taşıma anında belirlenecek)"))
        tv.selection_set([i for i in secili if tv.exists(i)])
        ytv = self.yoksay_tv
        ytv.delete(*ytv.get_children())
        for anahtar in sorted(T.yoksay_oku()):
            ad, _, boyut = anahtar.rpartition("|")
            try:
                b = f"{int(boyut) / 1024:,.0f} KB"
            except ValueError:
                b = boyut
            ytv.insert("", "end", iid=anahtar, values=(ad, b))
        if self.son_kontrol:
            self.kontrol_lbl.configure(text=f"Son kontrol: {dt.datetime.fromtimestamp(self.son_kontrol):%H:%M:%S}")

    def _oto_yenile(self):
        """Panel açıkken her 5 saniyede bir kendiliğinden yenilensin."""
        try:
            if self.root.state() != "withdrawn" and not self.mesgul:
                sekme = self.nb.select()
                if sekme in (str(self.panel_sekmesi), str(self.bekleyen_sekmesi)):
                    self.paneli_yenile()
                else:
                    self._durum_guncelle()
        except Exception:
            pass
        self.root.after(5000, self._oto_yenile)

    # ================================================================ panel işlemleri
    def _grup_suz(self, onek):
        """Lejanttaki bir renge tıklanınca listeyi o gruba süzer (None = tümü)."""
        self.f_hedef.set(onek or "Tümü")
        self.f_olay.set("Tümü")
        self.paneli_yenile()

    def _sag_tik(self, e):
        iid = self.hareket_tv.identify_row(e.y)
        if iid:
            if iid not in self.hareket_tv.selection():
                self.hareket_tv.selection_set(iid)
            self.sag_menu.tk_popup(e.x_root, e.y_root)

    def _secili_kayitlar(self):
        ids = [int(i) for i in self.hareket_tv.selection()]
        return [s for s in self.satirlar if s["id"] in ids]

    def satir_islem(self, ne):
        kayit = next(iter(self._secili_kayitlar()), None)
        if not kayit:
            return
        aday = [Path(kayit["nereye"]), Path(kayit["nereden"])] if kayit["nereye"] else [Path(kayit["nereden"])]
        yol = next((p for p in aday if p.suffix and p.exists()), None)
        if not yol:
            messagebox.showinfo(UYG_ADI, "Dosya kayıttaki yerinde bulunamadı (taşınmış ya da silinmiş olabilir).",
                                parent=self.root)
            return
        if ne == "ac":
            os.startfile(yol)
        else:
            subprocess.Popen(["explorer", "/select,", str(yol)])

    def secilenleri_geri_al(self):
        kayitlar = [s for s in self._secili_kayitlar()
                    if s["olay"] in ("Taşındı", "Kopyaya ayrıldı", "Kopyalandı") and not s["geri_alindi"]]
        if not kayitlar:
            messagebox.showinfo(UYG_ADI, "Geri alınabilecek bir taşıma satırı seçin (Taşındı / Kopyaya ayrıldı / "
                                         "Kopyalandı, henüz geri alınmamış).", parent=self.root)
            return
        if not messagebox.askyesno(UYG_ADI, f"{len(kayitlar)} işlem geri alınsın mı?\n\nDosyalar eski yerine "
                                            "(İndirilenler köküne) döner ve program onları bir daha taşımaz.",
                                   parent=self.root):
            return
        self._geri_al([s["id"] for s in kayitlar])

    def son_oturumu_geri_al(self):
        son = T.son_oturum()
        if not son:
            messagebox.showinfo(UYG_ADI, "Geri alınacak işlem yok.", parent=self.root)
            return
        idler = T.oturum_idleri(son)
        if messagebox.askyesno(UYG_ADI, f"Son oturum ({son}): {len(idler)} işlem geri alınsın mı?", parent=self.root):
            self._geri_al(idler)

    def _geri_al(self, idler):
        self.mesgul = True
        try:
            tamam, yok, mesaj = T.geri_al_kayitlar(idler)
            self.izleyici.yoksay_yenile()
        finally:
            self.mesgul = False
        self.paneli_yenile()
        messagebox.showinfo(UYG_ADI, mesaj, parent=self.root)

    def secileni_baska_klasore(self):
        kayitlar = [s for s in self._secili_kayitlar() if s["olay"] in ("Taşındı", "Kopyaya ayrıldı") and not s["geri_alindi"]]
        if not kayitlar:
            messagebox.showinfo(UYG_ADI, "Taşınmış bir dosya satırı seçin.", parent=self.root)
            return
        yeni = self.klasor_sec(f"{len(kayitlar)} dosya hangi klasöre taşınsın?")
        if not yeni:
            return
        sonuc = [T.baska_klasore_tasi(s["id"], yeni) for s in kayitlar]
        self.paneli_yenile()
        messagebox.showinfo(UYG_ADI, "\n".join(sonuc[:10]), parent=self.root)

    def _disa_satirlar(self, yol):
        with open(yol, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh, delimiter=";")
            w.writerow(["zaman", "olay", "dosya_adi", "kaynak_site", "ebys_birimi", "nereden", "nereye", "kural",
                        "boyut", "durum", "geri_alindi"])
            for s in self.satirlar:
                w.writerow([s["zaman"], s["olay"], s["dosya_adi"], s["kaynak_site"], s["ebys_birimi"], s["nereden"],
                            s["nereye"], s["kural"], s["boyut"], s["durum"], "evet" if s["geri_alindi"] else ""])

    def disa_aktar(self):
        yol = filedialog.asksaveasfilename(parent=self.root, title="Dışa aktar", defaultextension=".csv",
                                           initialfile=f"indirilenler_hareketleri_{dt.date.today():%Y%m%d}.csv",
                                           filetypes=[("Excel uyumlu CSV", "*.csv")])
        if yol:
            self._disa_satirlar(yol)
            messagebox.showinfo(UYG_ADI, f"{len(self.satirlar)} kayıt kaydedildi:\n{yol}", parent=self.root)

    def excelde_ac(self):
        """Asıl kayıt değil, bir kopyası açılır: Excel kilitlese bile program kayıt yazmaya devam eder."""
        yol = Path(tempfile.gettempdir()) / f"indirilenler_hareketleri_{dt.datetime.now():%Y%m%d_%H%M%S}.csv"
        self._disa_satirlar(yol)
        os.startfile(yol)

    # ---------------------------------------------------------------- bekleyen işlemleri
    def _secili_bekleyen(self):
        return list(self.bekleyen_tv.selection())

    def bekleyeni_simdi_tasi(self):
        secili = self._secili_bekleyen()
        if not secili:
            messagebox.showinfo(UYG_ADI, "Listeden bir dosya seçin.", parent=self.root)
            return
        onay = False
        for iid in secili:
            tur, ad = iid.split("|", 1)
            if tur == "o":
                onay = True
            else:
                self.izleyici.zorla.add(ad)
        if onay:
            self.onay_penceresi()
        T.yaz(f"{len(secili)} dosya beklemeden işlenecek.")

    def bekleyeni_birak(self):
        for iid in self._secili_bekleyen():
            tur, ad = iid.split("|", 1)
            self.onay_bekleyen.pop(ad, None)
            p = T.KOK / ad
            if p.exists():
                self.izleyici.birak(p)
        self.paneli_yenile()

    def yoksaydan_cikar(self):
        secili = set(self.yoksay_tv.selection())
        if not secili:
            return
        T.yoksay_yaz(T.yoksay_oku() - secili)
        self.izleyici.yoksay_yenile()
        T.yaz(f"{len(secili)} dosya tekrar takibe alındı (bekleme süresinden sonra taşınacak).")
        self.paneli_yenile()

    # ================================================================ tarama / toplu düzenleme
    def _kok_ozeti(self):
        if not self.kararlar:
            n = len(T.kok_dosyalari())
            self.tarama_lbl.configure(text=f"İndirilenler kökünde {n} dosya var (kurulum/arşiv hariç). "
                                           "Plan çıkarmak için 'Tara' (hiçbir şey taşınmaz).")

    def tara(self):
        if self.mesgul:
            return
        self.mesgul = True
        self.tara_btn.configure(state="disabled")
        self.uygula_btn.configure(state="disabled")
        self.tarama_lbl.configure(text="Taranıyor… (PDF'ler okunuyor, kopyalar karşılaştırılıyor)")

        def is_():
            try:
                kararlar = T.plan_olustur()
                for k in kararlar:
                    if k["sor"] == "claude" and k["oneri_claude"]:
                        k["claude_kopya"] = k["claude_kopya_aday"]
                T.plan_kaydet(kararlar)
                T.rapor_yaz(kararlar)
                self.q.put(("plan", kararlar))
            except Exception as ex:
                self.q.put(("hata", f"Tarama hatası: {ex}"))
        threading.Thread(target=is_, daemon=True).start()

    def tabloyu_doldur(self):
        tv = self.plan_tv
        tv.delete(*tv.get_children())
        for i, k in enumerate(self.kararlar):
            neden = k["kural"] + (f" — gönderen: {k['gonderen']}" if k["gonderen"] else "")
            if k["sor"] == "claude":
                neden = f"Claude üretimi mi? Öneri: {'Evet' if k['oneri_claude'] else 'Hayır'} ({k['ipucu']})"
            g = grup_bul(k["hedef"])
            etiket = ("soluk",) if k.get("atla") else (("d_Bekliyor",) if k["sor"] else (("g_" + g[0],) if g else ()))
            tv.insert("", "end", iid=str(i), tags=etiket, values=(
                "" if k.get("atla") else "✓", k.get("kaynak_adi") or T.kaynak_adi(k["kaynak"]), k["dosya"],
                T.goster(k["hedef"]), T.goster(k["claude_kopya"]) if k.get("claude_kopya") else "—", neden))
        dahil = sum(1 for k in self.kararlar if not k.get("atla"))
        sor = sum(1 for k in self.kararlar if k["sor"])
        kopya = sum(1 for k in self.kararlar if k["hedef"] == T.K["kopyalar_klasoru"])
        self.tarama_lbl.configure(text=f"{len(self.kararlar)} dosya • {dahil} dahil • {kopya} birebir kopya • "
                                       f"{sor} karar bekliyor (sarı) • Rapor: {T.RAPOR.name}")
        self.uygula_btn.configure(state="normal" if dahil else "disabled")

    def _secili_plan(self):
        sec = self.plan_tv.selection()
        if not sec:
            messagebox.showinfo(UYG_ADI, "Önce tablodan bir ya da daha fazla satır seçin.", parent=self.root)
        return [int(i) for i in sec]

    def hedef_degistir(self):
        idx = self._secili_plan()
        if not idx:
            return
        yeni = self.klasor_sec(f"{len(idx)} dosya için hedef klasör")
        if yeni:
            for i in idx:
                self.kararlar[i].update(hedef=yeni, kural="kullanıcı seçti")
            self.tabloyu_doldur()

    def claude_degistir(self):
        idx = self._secili_plan()
        for i in idx:
            k = self.kararlar[i]
            k["claude_kopya"] = None if k.get("claude_kopya") else (
                k.get("claude_kopya_aday") or f'{T.K["claude"]["klasor"]}/{T.konu_adi(Path(k["dosya"]).stem)}')
            if k["sor"] == "claude":
                k["sor"] = None
                k["kural"] += " — kullanıcı karar verdi"
        if idx:
            self.tabloyu_doldur()

    def konu_degistir(self):
        idx = [i for i in self._secili_plan() if self.kararlar[i].get("claude_kopya") or self.kararlar[i].get("claude_kopya_aday")]
        if not idx:
            return
        from tkinter import simpledialog
        mevcut = Path(self.kararlar[idx[0]].get("claude_kopya") or self.kararlar[idx[0]]["claude_kopya_aday"]).name
        yeni = simpledialog.askstring(UYG_ADI, "Claude_Artifacts konu klasörünün adı:", initialvalue=mevcut, parent=self.root)
        if yeni:
            yol = f'{T.K["claude"]["klasor"]}/{T.guvenli_klasor_adi(yeni)}'
            for i in idx:
                self.kararlar[i]["claude_kopya"] = yol
                self.kararlar[i]["claude_kopya_aday"] = yol
                self.kararlar[i]["sor"] = None
            self.tabloyu_doldur()

    def dahil_degistir(self):
        idx = self._secili_plan()
        for i in idx:
            self.kararlar[i]["atla"] = not self.kararlar[i].get("atla")
        if idx:
            self.tabloyu_doldur()

    def uygula(self):
        dahil = [k for k in self.kararlar if not k.get("atla")]
        if not dahil or self.mesgul:
            return
        if not messagebox.askyesno(UYG_ADI, f"{len(dahil)} dosya hedef klasörlerine taşınacak.\nHiçbir dosya "
                                            "silinmez; işlem panelden geri alınabilir.\n\nOnaylıyor musunuz?", parent=self.root):
            return
        for k in dahil:   # 'Claude mu üretti?' kararlarını hatırla
            if k.get("claude_kopya_aday") and (k.get("sor") == "claude" or "kullanıcı karar" in k["kural"]):
                T.hafiza_kaydet(k["claude_kopya_aday"], bool(k.get("claude_kopya")))
        self.mesgul = True
        self.tara_btn.configure(state="disabled")
        self.uygula_btn.configure(state="disabled")
        self.tarama_lbl.configure(text="Taşınıyor…")

        def is_():
            try:
                self.q.put(("uygulandi", T.kararlari_uygula(dahil, T.oturum_adi("duzenle"))))
            except Exception as ex:
                self.q.put(("hata", f"Taşıma hatası: {ex}"))
        threading.Thread(target=is_, daemon=True).start()

    # ================================================================ ayarlar
    def mod_degisti(self):
        self.mod_deger = self.mod.get()
        self.ayar["mod"] = self.mod_deger
        ayar_yaz(self.ayar)
        T.yaz("Mod: " + ("sormadan taşı" if self.mod_deger == "otomatik" else "her dosyada sor"))

    def baslangic_degisti(self):
        try:
            hedef, arg = baslangic_hedefi()
            T.yaz(T.baslangic_ayarla(self.baslangic.get(), hedef, arg))
        except Exception as ex:
            messagebox.showerror(UYG_ADI, f"Açılış ayarı değiştirilemedi:\n{ex}", parent=self.root)
            self.baslangic.set(T.baslangic_kayitli_mi())

    def kurallari_yenile(self):
        hata = T.kurallari_yukle()
        self._kural_ozeti()
        self._durum_guncelle()
        if hata:
            messagebox.showerror(UYG_ADI, hata + "\n\nÖnceki kurallar kullanılmaya devam ediyor.", parent=self.root)
        else:
            T.yaz("Kurallar yeniden yüklendi.")
            messagebox.showinfo(UYG_ADI, "Kurallar yeniden yüklendi.", parent=self.root)

    def kilavuz(self):
        for yol in (T.PROG / "BENIOKU.md", T.PAKET / "BENIOKU.md"):
            if yol.exists():
                os.startfile(yol)
                return

    # ================================================================ pencere / tepsi
    def gizle(self):
        if self.tepsi:
            self.root.withdraw()
            if not self.gizleme_bildirildi:
                T.bildir(UYG_ADI, "Arka planda çalışmaya devam ediyor. Saatin yanındaki simgeden açabilirsiniz.")
                self.gizleme_bildirildi = True
        else:
            self.root.iconify()

    def goster(self, sekme=None):
        # Odak çalınmaz: pencere yalnızca görünür olur; siz yazarken klavyenizi almaz.
        self.root.deiconify()
        if self.root.state() in ("iconic", "withdrawn"):
            self.root.state("zoomed")
        if sekme is not None:
            self.nb.select(sekme)
        self.paneli_yenile()

    def cikis(self):
        if not messagebox.askyesno(UYG_ADI, "Uygulama kapatılsın mı?\nİndirilenler klasörü artık izlenmeyecek."):
            return
        self.kapaniyor = True
        self.izliyor.clear()
        T.yaz("Uygulama kapatıldı.")
        if self.tepsi:
            self.tepsi.stop()
        self.root.destroy()

    def _tepsi_kur(self):
        try:
            import pystray
        except Exception:
            return
        menu = pystray.Menu(
            pystray.MenuItem("Paneli aç", lambda: self.q.put(("goster", self.panel_sekmesi)), default=True),
            pystray.MenuItem("Bekleyenler", lambda: self.q.put(("goster", self.bekleyen_sekmesi))),
            pystray.MenuItem("Şimdi tara (bekleyenleri hemen işle)", lambda: self.q.put(("simdi",))),
            pystray.MenuItem(lambda _: "Duraklat" if self.izliyor.is_set() else "Başlat",
                             lambda: self.q.put(("izle_degistir",))),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Çıkış", lambda: self.q.put(("cikis",))))
        self.tepsi = pystray.Icon("IndirilenlerTakip", simge_resmi(64), UYG_ADI, menu)
        self.tepsi.run_detached()
        T.BILDIRICI = lambda baslik, metin: self.tepsi.notify(metin, baslik)

    def _goster_istegi(self):
        if GOSTER_ISTEGI.exists():
            try:
                GOSTER_ISTEGI.unlink()
            except OSError:
                pass
            self.goster(self.panel_sekmesi)
        self.root.after(1000, self._goster_istegi)

    def _kuyruk(self):
        try:
            while True:
                olay = self.q.get_nowait()
                tur = olay[0]
                if tur == "log":
                    self.log_txt.configure(state="normal")
                    self.log_txt.insert("end", f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {olay[1]}\n")
                    self.log_txt.configure(state="disabled")
                    self.log_txt.see("end")
                elif tur == "tasindi":
                    liste = olay[1]
                    if len(liste) == 1:
                        k = liste[0]
                        T.bildir("İndirilenler düzenlendi",
                                 f"{k['dosya']} ({k.get('kaynak_adi', '')})\n→ {T.goster(k['hedef'])}")
                    else:
                        T.bildir(f"{len(liste)} dosya düzenlendi",
                                 "\n".join(f"{k['dosya']} → {T.goster(k['hedef'])}" for k in liste[:3])
                                 + ("\n…" if len(liste) > 3 else ""))
                    self.paneli_yenile()
                elif tur == "onay":
                    # Pencere kendiliğinden açılmaz (sizi engellemesin); tepsiden ya da Bekleyenler'den açarsınız
                    T.bildir("Yeni dosya onay bekliyor", f"{len(self.onay_bekleyen)} dosya için onayınız gerekiyor.\n"
                                                         "Tepsideki simge → Bekleyenler")
                    if self.onay_pencere and self.onay_pencere.winfo_exists():
                        self.onay_penceresi()   # zaten açtıysanız listeyi günceller
                    self.paneli_yenile()
                elif tur == "plan":
                    self.kararlar = olay[1]
                    self.mesgul = False
                    self.tara_btn.configure(state="normal")
                    self.tabloyu_doldur()
                elif tur == "uygulandi":
                    s = olay[1]
                    self.mesgul = False
                    self.kararlar = []
                    self.plan_tv.delete(*self.plan_tv.get_children())
                    self.tara_btn.configure(state="normal")
                    self._kok_ozeti()
                    self.paneli_yenile()
                    messagebox.showinfo(UYG_ADI, f"{s['tasindi']} dosya taşındı."
                                        + (f"\n{s['kullanimda']} dosya açık olduğu için atlandı." if s["kullanimda"] else "")
                                        + (f"\n{s['hata']} dosyada hata oldu (Panel → Olay: Hata)." if s["hata"] else ""),
                                        parent=self.root)
                elif tur == "hata":
                    self.mesgul = False
                    self.tara_btn.configure(state="normal")
                    messagebox.showerror(UYG_ADI, olay[1], parent=self.root)
                elif tur == "goster":
                    self.goster(olay[1])
                elif tur == "simdi":
                    for ad, _ in self.izleyici.bekleyenler():
                        self.izleyici.zorla.add(ad)
                    T.yaz("Bekleyen dosyalar hemen işlenecek.")
                    if self.onay_bekleyen:
                        self.onay_penceresi()
                elif tur == "izle_degistir":
                    self.izleme_degistir()
                elif tur == "cikis":
                    self.cikis()
        except queue.Empty:
            pass
        self.root.after(150, self._kuyruk)


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("IndirilenlerTakip")
    except Exception:
        pass
    if not T.tek_ornek_al():
        if "--arka-plan" not in sys.argv:
            GOSTER_ISTEGI.write_text("1", encoding="utf-8")   # çalışan pencere öne gelsin
        return
    Uygulama(arka_plan="--arka-plan" in sys.argv).root.mainloop()


if __name__ == "__main__":
    main()
