# -*- coding: utf-8 -*-
"""
İndirilenler Takip Programı — motor
===================================
Yalnızca İndirilenler klasörünün KÖK dizinindeki dosyalara bakar; alt klasörlere dokunmaz.

    python takip.py tara                 Hiçbir şeyi taşımaz; plan + tarama_raporu.md üretir
    python takip.py duzenle              Planı gösterir, sorar, onayla taşır
    python takip.py duzenle --plan plan.json --onayli
    python takip.py izle [--otomatik]    Konsolda yeni inenleri takip eder
    python takip.py geri-al              Henüz geri alınmamış son oturumu geri alır
    python takip.py panel                Takip menüsünü (uygulama penceresini) açar
    python takip.py kur | kaldir         Kısayollar + Windows açılışı kaydı

Hiçbir dosya silinmez. Kayıtlar: takip.db (SQLite, asıl kayıt) + islem_gunlugu.csv (yedek).
"""
import argparse
import base64
import contextlib
import csv
import ctypes
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import unicodedata
import zipfile
from pathlib import Path
from urllib.parse import urlparse


def _indirilenler_klasoru():
    """Windows'un kayıtlı İndirilenler klasörü (taşınmışsa da doğru yeri bulur)."""
    try:
        import uuid
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]
        u = uuid.UUID("{374DE290-123F-4565-9164-39C4925E467B}")
        g = GUID(u.fields[0], u.fields[1], u.fields[2], (ctypes.c_ubyte * 8)(*u.bytes[8:]))
        p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0 and p.value:
            yol = Path(p.value)
            ctypes.windll.ole32.CoTaskMemFree(p)
            return yol
    except Exception:
        pass
    return Path.home() / "Downloads"


KOK = _indirilenler_klasoru()                    # ...\Downloads
PROG = KOK / "_IndirilenlerTakip"                # ayarlar, kayıtlar, rapor burada
PROG.mkdir(exist_ok=True)
PAKET = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
KURAL_DOSYASI = PROG / "kurallar.json"
GUNLUK = PROG / "islem_gunlugu.csv"
DB = PROG / "takip.db"
RAPOR = PROG / "tarama_raporu.md"
PLAN = PROG / "plan.json"
YOKSAY = PROG / "yoksay.json"
HAFIZA = PROG / "hafiza.json"
METIN_LOG = PROG / "takip.log"
YAZ_DINLEYICILER = []   # arayüz günlük satırlarını buradan alır
BILDIRICI = None        # arayüz kendi tepsi simgesinden bildirim göstermek için ayarlar
_KILIT = threading.RLock()

for akis in (sys.stdout, sys.stderr):
    if akis is not None:
        try:
            akis.reconfigure(encoding="utf-8")
        except Exception:
            pass

# =============================================================== kurallar
K = {}
KURAL_HATASI = ""

VARSAYILANLAR = {
    "kontrol_araligi_sn": 3,
    "bekleme_sn": 300,
    "bildirim": True,
    "kokte_birak_uzantilar": [".exe", ".msi", ".msix", ".zip", ".rar", ".7z"],
    "kaynak_klasorleri": {"obs.balikesir.edu.tr": "Belgeler/OBS", "kalitedata.balikesir.edu.tr": "Belgeler/Kalite"},
    "kaynak_adlari": {},
}


def kurallari_yukle():
    """kurallar.json'u (yeniden) okur. Hata varsa eski kurallar korunur, mesaj döndürür."""
    global KURAL_HATASI
    if not KURAL_DOSYASI.exists():
        shutil.copy2(PAKET / "kurallar.json", KURAL_DOSYASI)
    try:
        yeni = json.loads(KURAL_DOSYASI.read_text(encoding="utf-8-sig"))
    except Exception as ex:
        KURAL_HATASI = f"kurallar.json okunamadı (yazım hatası olabilir): {ex}"
        if not K:  # ilk açılış: paketteki varsayılan kurallarla devam et
            K.update(json.loads((PAKET / "kurallar.json").read_text(encoding="utf-8")))
            for k, v in VARSAYILANLAR.items():
                K.setdefault(k, v)
        return KURAL_HATASI
    for k, v in VARSAYILANLAR.items():
        yeni.setdefault(k, v)
    K.clear()
    K.update(yeni)
    KURAL_HATASI = ""
    return ""


kurallari_yukle()


# =============================================================== yardımcılar
def yaz(msg):
    try:
        with open(METIN_LOG, "a", encoding="utf-8") as f:
            f.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}\n")
    except OSError:
        pass
    for dinleyici in YAZ_DINLEYICILER:
        try:
            dinleyici(msg)
        except Exception:
            pass
    if sys.stdout is not None:
        try:
            print(msg, flush=True)
        except Exception:
            pass


def norm(s):
    """Karşılaştırma için: Türkçe harfleri sadeleştir, küçült, - _ işaretlerini boşluk yap."""
    s = (s or "").replace("İ", "i").replace("I", "i").lower()
    s = s.translate(str.maketrans("ışğüöç", "isguoc"))
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r"[_\-–·]+", " ", s)
    return re.sub(r"\s+", " ", s)


def ascii_ad(s):
    """Klasör adları için Türkçe karakterleri ASCII'ye çevirir (büyük/küçük harfi korur)."""
    s = s.translate(str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU"))
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    s = re.sub(r'[<>:"/\\|?*–—·]', " ", s)
    return re.sub(r"\s+", " ", s).strip(" .")


AYRILMIS_ADLAR = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)$", re.I)


def guvenli_klasor_adi(ad, uzunluk=60):
    """Windows'un kabul etmediği adları (nul, con…) ve aşırı uzun adları düzeltir."""
    ad = ascii_ad(ad)[:uzunluk].strip(" .")
    if not ad:
        return "Genel"
    if AYRILMIS_ADLAR.match(ad.split()[0]):
        ad = "_" + ad
    return ad


def goster(rel):
    return (rel or "").replace("/", "\\")


def _zone_metni(path):
    try:
        with open(str(path) + ":Zone.Identifier", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return None


def kaynak_host(path):
    """Zone.Identifier'daki ReferrerUrl/HostUrl alan adlarını döndürür; kayıt yoksa ''."""
    txt = _zone_metni(path)
    if not txt:
        return ""
    hostlar = []
    for satir in txt.splitlines():
        if satir.startswith(("ReferrerUrl=", "HostUrl=")):
            h = urlparse(satir.split("=", 1)[1].strip()).netloc.lower()
            if h and h not in hostlar:
                hostlar.append(h)
    return " ".join(hostlar)


# Alan adı parçası -> okunur kaynak adı (sıra önemli: özel olan önce).
KAYNAK_ADLARI = [
    ("ebys.balikesir.edu.tr", "EBYS"), ("obs.balikesir.edu.tr", "OBS"), ("kalitedata.balikesir", "Kalite Veri"),
    ("bap.balikesir", "BAP"), ("baunwebapi.balikesir", "BAUN Web"), ("balikesir.edu.tr", "BAUN Web"),
    ("balikesiredutr.sharepoint.com", "BAUN SharePoint"), ("sharepoint.com", "SharePoint"),
    ("web.whatsapp.com", "WhatsApp"), ("claude.ai", "Claude"), ("claude.com", "Claude"),
    ("chatgpt.com", "ChatGPT"), ("notebook.google", "NotebookLM"), ("mail.google.com", "Gmail"),
    ("drive.usercontent.google.com", "Google Drive"), ("drive.google.com", "Google Drive"),
    ("docs.google.com", "Google Dokümanlar"), ("scholar.google", "Google Akademik"),
    ("svc.ms", "OneDrive"), ("onedrive", "OneDrive"), ("teams.microsoft.com", "Teams"),
    ("officeapps.live.com", "Office Online"), ("outlook", "Outlook"), ("mdpi.com", "MDPI"),
    ("sciencedirect", "ScienceDirect"), ("ieee.org", "IEEE"), ("springer", "Springer"),
    ("tubitak.gov.tr", "TÜBİTAK"), ("uyap.gov.tr", "UYAP"), ("sgk.gov.tr", "SGK"),
    ("hmb.gov.tr", "Hazine ve Maliye"), ("kaysis.gov.tr", "KAYSİS"), ("turkiye.gov.tr", "e-Devlet"),
    ("yok.gov.tr", "YÖK"), ("googlevideo.com", "YouTube"), ("youtube", "YouTube"),
    ("get.microsoft.com", "Microsoft Store"), ("microsoft.com", "Microsoft"),
]
YEREL = "Bilgisayarda üretildi"


def kaynak_adi(host):
    if not host:
        return YEREL
    for parca, ad in list(K.get("kaynak_adlari", {}).items()) + KAYNAK_ADLARI:
        if parca in host:
            return ad
    return host.split()[0].removeprefix("www.")


def kaynak_etiketi(path):
    """Dosyanın üzerindeki indirme kaydından okunur kaynak adı (taşınmış dosyada da çalışır)."""
    if _zone_metni(path) is None:
        return YEREL
    host = kaynak_host(path)
    # Adressiz kayıt: dosya bir uygulamanın "Kaydet" düğmesiyle kaydedilmiş (ör. Claude masaüstü).
    return kaynak_adi(host) if host else "Uygulamadan kaydedildi"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for blok in iter(lambda: f.read(1 << 20), b""):
            h.update(blok)
    return h.hexdigest()


def ilk_sayfa_metni(path):
    try:
        try:
            import pymupdf
        except ImportError:
            import fitz as pymupdf
        with pymupdf.open(str(path)) as doc:
            return doc[0].get_text() if doc.page_count else ""
    except Exception:
        pass
    try:
        from pypdf import PdfReader
        return PdfReader(str(path)).pages[0].extract_text() or ""
    except Exception:
        return ""


def meta_bilgisi(path):
    ext = path.suffix.lower()
    meta = {}
    try:
        if ext in (".docx", ".pptx", ".xlsx"):
            with zipfile.ZipFile(path) as z:
                ad = z.namelist()
                core = z.read("docProps/core.xml").decode("utf-8", "ignore") if "docProps/core.xml" in ad else ""
                app = z.read("docProps/app.xml").decode("utf-8", "ignore") if "docProps/app.xml" in ad else ""
            for k, rx, src in (("yazar", r"<dc:creator>(.*?)</dc:creator>", core),
                               ("son_duzenleyen", r"<cp:lastModifiedBy>(.*?)</cp:lastModifiedBy>", core),
                               ("uygulama", r"<Application>(.*?)</Application>", app)):
                m = re.search(rx, src, re.S)
                meta[k] = m.group(1).strip() if m else ""
        elif ext == ".pdf":
            from pypdf import PdfReader
            md = PdfReader(str(path)).metadata or {}
            meta = {"yazar": str(md.get("/Creator") or ""), "uygulama": str(md.get("/Producer") or "")}
    except Exception:
        pass
    return meta


def claude_ipucu(path):
    """Yerel dosyanın Claude üretimi olup olmadığına dair ipucu: (öneri_evet, açıklama)."""
    if path.suffix.lower() in (".mp4", ".html", ".md"):
        return True, "indirme kaydı yok; bu tür dosyaları genelde Claude üretiyor"
    meta = meta_bilgisi(path)
    alan = " | ".join(meta.values()).lower()
    imza = next((s for s in K["claude"]["ipucu_imzalari"] if s in alan), None)
    if imza:
        return True, f"meta veride '{imza}' imzası"
    if meta and not meta.get("yazar"):
        return True, "yazar alanı boş (programla üretilmiş)"
    if meta.get("yazar"):
        return False, f"yazar: {meta['yazar']}"
    return False, ""


# =============================================================== hafıza / yoksay
def _json_oku(yol, varsayilan):
    try:
        return json.loads(yol.read_text(encoding="utf-8"))
    except Exception:
        return varsayilan


def hafiza_oku():
    return _json_oku(HAFIZA, {})


def hafiza_kaydet(konu_yolu, evet):
    """'Claude mu üretti?' cevabını konu bazında hatırla (tarif madde 4)."""
    with _KILIT:
        h = hafiza_oku()
        h[konu_yolu] = bool(evet)
        HAFIZA.write_text(json.dumps(h, ensure_ascii=False, indent=1), encoding="utf-8")


def yoksay_anahtari(p):
    try:
        return f"{p.name}|{p.stat().st_size}"
    except OSError:
        return f"{p.name}|?"


def yoksay_oku():
    v = _json_oku(YOKSAY, [])
    return set(v) if isinstance(v, list) else set()


def yoksay_yaz(kume):
    with _KILIT:
        YOKSAY.write_text(json.dumps(sorted(kume), ensure_ascii=False, indent=1), encoding="utf-8")


# =============================================================== sınıflandırma
def alt_bilgi_blogu(metin):
    parcalar = []
    for m in re.finditer(r"Bilgi\s+i[çc]in\s*:", metin, re.I):
        parca = metin[m.start():m.start() + 600]
        son = re.search(r"Kep Adresi[^\n]*|\nT\.C\.|Say[ıiIİ]\s*:", parca)
        parcalar.append(parca[:son.end()] if son else parca[:350])
    return "\n".join(parcalar)


def gonderen_blogu(metin):
    parca = []
    m = re.search(r"Say[ıiIİ]\s*:", metin)
    if m:
        parca.append(metin[:m.start()])
    parca.append(alt_bilgi_blogu(metin))
    parca = [p for p in parca if p.strip()]
    if not parca:
        parca.append(re.split(r"Da[ğg][ıi]t[ıi]m\s*:", metin)[0])
    return "\n".join(parca)


def gonderen_adi(metin):
    m = re.search(r"Say[ıiIİ]\s*:", metin)
    if m:
        satirlar = [s.strip() for s in metin[:m.start()].splitlines() if s.strip()]
        for s in reversed(satirlar):
            if re.search(r"(Müdürlüğü|Başkanlığı|Dekanlığı|Rektörlüğü|Sekreterliği)$", s):
                return s
    m = re.search(r"Adres\s*:\s*([^\n]{3,60}?)(?:\s+\S*\d|\n|$)", metin)
    return m.group(1).strip() if m else ""


def ebys_sinifla(path):
    metin = ilk_sayfa_metni(path)
    adi = gonderen_adi(metin)
    for blok in (norm(adi + "\n" + alt_bilgi_blogu(metin)), norm(gonderen_blogu(metin))):
        for kural in K["ebys"]["kurallar"]:
            for anahtar in kural["anahtarlar"]:
                if norm(anahtar) in blok:
                    return kural["klasor"], anahtar, adi
    return K["ebys"]["eslesmezse"], "", adi


def tur_klasoru(path, host):
    ext = path.suffix.lower()
    for parca, klasor in K.get("kaynak_klasorleri", {}).items():
        if host and parca in host:
            return klasor, f"kaynak: {kaynak_adi(host)}"
    mk = K["makaleler"]
    if ext == ".pdf" and (any(k in host for k in mk["kaynaklar"])
                          or any(re.search(rx, path.name, re.I) for rx in mk["dosya_kaliplari"])):
        return mk["klasor"], "makale (kaynak/dosya adı)"
    for klasor, uzantilar in K["turler"].items():
        if ext in uzantilar:
            return klasor, f"dosya türü {ext}"
    return K["diger_klasoru"], f"tanımsız tür {ext or '(uzantısız)'}"


def konu_adi(stem):
    c = K["claude"]
    s = re.split(r"\s+[–—\-·|]\s+", stem)[0]
    s = re.sub(r"\(\d+\)", " ", s).replace("_", " ")
    kel = [w for w in s.split() if norm(w) not in c["atilacak_ekler"] and not re.fullmatch(r"v\d+", norm(w))]
    while len(kel) > 1 and re.fullmatch(r"\d{1,2}", kel[-1]):
        kel.pop()
    return guvenli_klasor_adi(" ".join(kel[:c["konu_kelime_sayisi"]]))


def mevcut_konular():
    d = KOK / K["claude"]["klasor"]
    try:
        return [p.name for p in d.iterdir() if p.is_dir()] if d.is_dir() else []
    except OSError:
        return []


def konu_esle(konu, konular):
    nk = norm(konu)
    for m in konular:
        nm = norm(m)
        if nk == nm or nk.startswith(nm + " ") or nm.startswith(nk + " "):
            return m
    konular.append(konu)
    return konu


def claude_kopya_yolu(path, konular):
    c = K["claude"]
    if any(re.search(rx, path.name, re.I) for rx in c["hesap_disa_aktarim_kaliplari"]):
        return f'{c["klasor"]}/{c["hesap_disa_aktarim_klasoru"]}'
    return f'{c["klasor"]}/{konu_esle(konu_adi(path.stem), konular)}'


def analiz(path, konular, hafiza=None):
    """Tek dosya için karar sözlüğü üretir (taşımaz)."""
    host = kaynak_host(path)
    ext = path.suffix.lower()
    try:
        boyut = path.stat().st_size
    except OSError:
        boyut = 0
    k = {"dosya": path.name, "kaynak": host or "", "kaynak_adi": kaynak_etiketi(path), "hedef": "",
         "claude_kopya": None, "kural": "", "gonderen": "", "sor": None, "ipucu": "", "oneri_claude": None,
         "atla": False, "boyut": boyut}
    e = K["ebys"]
    if e["kaynak"] in host:
        if ext in e["program_uzantilari"]:
            k.update(hedef="Programlar", kural="EBYS kaynaklı program")
            return k
        klasor, anahtar, gonderen = ebys_sinifla(path)
        k.update(hedef=f'{e["klasor"]}/{klasor}', gonderen=gonderen,
                 kural=f"EBYS; gönderen bloğunda '{anahtar}'" if anahtar else "EBYS; gönderen birim kurallarla eşleşmedi")
        return k   # tarif: eşleşmeyen EBYS belgeleri sormadan EBYS-Diger'e
    hedef, neden = tur_klasoru(path, host)
    k.update(hedef=hedef, kural=neden)
    if any(c in host for c in K["claude"]["kaynaklar"]):
        k["claude_kopya"] = claude_kopya_yolu(path, konular)
        k["kural"] = f"claude.ai kaynaklı → {goster(hedef)} + Claude_Artifacts kopyası"
    elif not host and ext in K["claude"]["sorulacak_uzantilar"]:
        evet, aciklama = claude_ipucu(path)
        aday = claude_kopya_yolu(path, konular)
        hafiza = hafiza_oku() if hafiza is None else hafiza
        if aday in hafiza:   # aynı konu için daha önce cevap verildi
            k["claude_kopya"] = aday if hafiza[aday] else None
            k["kural"] += f"; Claude cevabı hafızadan ({'evet' if hafiza[aday] else 'hayır'})"
        else:
            k.update(sor="claude", ipucu=aciklama, oneri_claude=evet)
        k["claude_kopya_aday"] = aday
    return k


# =============================================================== kopya tespiti
KOPYA_RX = re.compile(r"(\s\(\d+\)|_\d+)$")


def asil_sirasi(p):
    st = p.stat()
    return (bool(KOPYA_RX.search(p.stem)), st.st_mtime, len(p.name))


def kopyalari_bul(dosyalar):
    boyut = {}
    for p in dosyalar:
        boyut.setdefault(p.stat().st_size, []).append(p)
    sonuc = {}
    for grup in boyut.values():
        if len(grup) < 2:
            continue
        ozet = {}
        for p in sorted(grup, key=asil_sirasi):
            try:
                h = sha256(p)
            except OSError:
                continue
            if h in ozet:
                sonuc[p] = ozet[h]
            else:
                ozet[h] = p
    return sonuc


def hedefte_ayni_var(path, hedef_dir):
    if not hedef_dir.is_dir():
        return None
    try:
        boy = path.stat().st_size
        adaylar = [p for p in hedef_dir.iterdir() if p.is_file() and p.stat().st_size == boy]
        if not adaylar:
            return None
        h = sha256(path)
        return next((p for p in adaylar if sha256(p) == h), None)
    except OSError:
        return None


def atlanir_mi(p):
    a = K["atla"]
    ad = p.name.lower()
    return ad in a["dosyalar"] or p.suffix.lower() in a["uzantilar"] or any(ad.startswith(o) for o in a["on_ekler"])


def kokte_kalir_mi(p):
    """Kurulum dosyaları ve arşivler kökte kalır (kullanıcı kararı)."""
    return p.suffix.lower() in K.get("kokte_birak_uzantilar", [])


def kok_dosyalari(kokte_kalanlar_dahil=False):
    sonuc = []
    try:
        for p in KOK.iterdir():
            try:
                if p.is_file() and not atlanir_mi(p) and (kokte_kalanlar_dahil or not kokte_kalir_mi(p)):
                    sonuc.append(p)
            except OSError:
                continue
    except OSError:
        pass
    return sorted(sonuc, key=lambda p: p.name.lower())


# =============================================================== kayıt (SQLite + CSV yedek)
OLAYLAR = ["İndi", "Taşındı", "Kopyalandı", "Kopyaya ayrıldı", "Bırakıldı", "Bekliyor", "Geri alındı", "Hata"]
_DB_HAZIR = False


def db():
    global _DB_HAZIR
    con = sqlite3.connect(DB, timeout=15)
    con.row_factory = sqlite3.Row
    if not _DB_HAZIR:
        con.execute("""CREATE TABLE IF NOT EXISTS olaylar(
            id INTEGER PRIMARY KEY AUTOINCREMENT, zaman TEXT, olay TEXT, dosya_adi TEXT, kaynak_site TEXT,
            ebys_birimi TEXT, nereden TEXT, nereye TEXT, kural TEXT, boyut INTEGER, durum TEXT,
            oturum TEXT, geri_alindi INTEGER DEFAULT 0, bagli_id INTEGER)""")
        con.execute("CREATE INDEX IF NOT EXISTS ix_zaman ON olaylar(zaman)")
        con.commit()
        _DB_HAZIR = True
        if con.execute("SELECT COUNT(*) FROM olaylar").fetchone()[0] == 0 and GUNLUK.exists():
            _csv_aktar(con)
    return con


@contextlib.contextmanager
def baglanti():
    """Kayıt veritabanı bağlantısı: işlem bitince kaydeder ve kapatır."""
    con = db()
    try:
        yield con
        con.commit()
    finally:
        con.close()


DURUMLAR = {"Taşındı": "tamam", "Kopyalandı": "tamam", "Kopyaya ayrıldı": "tamam", "İndi": "tamam",
            "Bırakıldı": "bırakıldı", "Bekliyor": "bekliyor", "Geri alındı": "geri alındı", "Hata": "hata"}


def olay_yaz(olay, dosya_adi, nereden="", nereye="", kural="", kaynak_site="", ebys_birimi="",
             boyut=0, durum=None, oturum="", bagli_id=None, con=None):
    kapat = con is None
    con = con or db()
    try:
        cur = con.execute(
            "INSERT INTO olaylar(zaman,olay,dosya_adi,kaynak_site,ebys_birimi,nereden,nereye,kural,boyut,durum,oturum,bagli_id)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (dt.datetime.now().isoformat(sep=" ", timespec="seconds"), olay, dosya_adi, kaynak_site, ebys_birimi,
             str(nereden), str(nereye), kural, int(boyut or 0), durum or DURUMLAR.get(olay, ""), oturum, bagli_id))
        con.commit()
        rid = cur.lastrowid
    finally:
        if kapat:
            con.close()
    if olay in ("Taşındı", "Kopyalandı", "Kopyaya ayrıldı", "Geri alındı"):
        _csv_yedek(oturum, olay, nereden, nereye, kural)
    return rid


def _csv_yedek(oturum, olay, eski, yeni, kural):
    """CSV yalnızca yedek: Excel'de açık olsa bile taşıma etkilenmez."""
    islem = {"Taşındı": "tasi", "Kopyaya ayrıldı": "tasi", "Kopyalandı": "kopyala", "Geri alındı": "geri_al"}[olay]
    try:
        yeni_dosya = not GUNLUK.exists() or GUNLUK.stat().st_size == 0
        with open(GUNLUK, "a", encoding="utf-8-sig" if yeni_dosya else "utf-8", newline="") as f:
            w = csv.writer(f, delimiter=";")
            if yeni_dosya:
                w.writerow(["tarih", "oturum", "islem", "eski_yol", "yeni_yol", "kural"])
            w.writerow([dt.datetime.now().isoformat(sep=" ", timespec="seconds"), oturum, islem, str(eski), str(yeni), kural])
    except OSError:
        pass


def _csv_aktar(con):
    """Eski islem_gunlugu.csv kayıtlarını bir kez veritabanına aktarır (bozuk satırlara dayanıklı)."""
    try:
        ham = GUNLUK.read_bytes().replace(b"\x00", b"")
        try:
            metin = ham.decode("utf-8-sig")
        except UnicodeDecodeError:   # Excel'de Türkçe ANSI olarak kaydedilmişse
            metin = ham.decode("cp1254", errors="replace")
        import io
        satirlar = [s for s in csv.DictReader(io.StringIO(metin), delimiter=";") if s.get("tarih") and s.get("yeni_yol")]
    except Exception:
        return

    def iso(t):
        for bicim in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M", "%Y-%m-%d %H:%M"):
            try:
                return dt.datetime.strptime(t.strip(), bicim).isoformat(sep=" ", timespec="seconds")
            except ValueError:
                pass
        return None
    geri_alinan = {s["oturum"][len("geri-al-"):] for s in satirlar if (s.get("oturum") or "").startswith("geri-al-")}
    for s in satirlar:
        oturum = s.get("oturum") or ""
        eski, yeni = Path(s.get("eski_yol") or ""), Path(s["yeni_yol"])
        if oturum.startswith("geri-al-"):
            olay = "Geri alındı"
        elif s.get("islem") == "kopyala":
            olay = "Kopyalandı"
        elif s.get("islem") == "tasi":
            olay = "Kopyaya ayrıldı" if f"\\{K['kopyalar_klasoru']}\\" in str(yeni) else "Taşındı"
        else:
            continue
        kaynak = kaynak_etiketi(eski if olay == "Kopyalandı" else yeni) if (yeni.exists() or eski.exists()) else ""
        rel = _rel(yeni.parent)
        con.execute(
            "INSERT INTO olaylar(zaman,olay,dosya_adi,kaynak_site,ebys_birimi,nereden,nereye,kural,boyut,durum,oturum,geri_alindi)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (iso(s["tarih"]) or dt.datetime.now().isoformat(sep=" ", timespec="seconds"), olay, eski.name, kaynak, rel if rel.startswith("EBYS") else "", str(eski), str(yeni),
             s.get("kural") or "", 0, DURUMLAR[olay], oturum, 1 if oturum in geri_alinan else 0))
    con.commit()


def _rel(p):
    try:
        return str(Path(p).relative_to(KOK))
    except ValueError:
        return str(p)


def olaylari_getir(baslangic=None, olay=None, kaynak=None, hedef=None, ara=None, limit=3000):
    q, a = "SELECT * FROM olaylar WHERE 1=1", []
    if baslangic:
        q += " AND zaman >= ?"
        a.append(baslangic.isoformat(sep=" ", timespec="seconds"))
    if olay:
        q += " AND olay = ?"
        a.append(olay)
    if kaynak:
        q += " AND kaynak_site = ?"
        a.append(kaynak)
    if hedef:
        q += " AND nereye LIKE ?"
        a.append(f"%\\{hedef.replace('/', chr(92))}\\%")
    q += " ORDER BY id DESC"
    if not ara:
        q += " LIMIT ?"
        a.append(limit)
    with baglanti() as con:
        satirlar = [dict(r) for r in con.execute(q, a).fetchall()]
    if ara:   # Türkçe harf ve büyük/küçük duyarsız arama (İzin = izin, Ç = ç); _ joker değil
        n = norm(ara)
        satirlar = [s for s in satirlar if n in norm(s["dosya_adi"])][:limit]
    return satirlar


# =============================================================== taşıma / geri alma
def bos_ad(hedef):
    if not hedef.exists():
        return hedef
    i = 2
    while True:
        aday = hedef.with_name(f"{hedef.stem} ({i}){hedef.suffix}")
        if not aday.exists():
            return aday
        i += 1


def _ebys_birimi(rel):
    return rel.split("/")[-1] if rel.startswith(K["ebys"]["klasor"] + "/") else ""


def karari_uygula(k, oturum):
    """Tek kararı uygular. Döner: (durum, hedef_yolu)  durum: tasindi | yok | kullanimda | hata

    Yalnızca os.rename kullanılır (aynı disk): dosya açıksa HİÇBİR kopya bırakılmaz, sonra tekrar denenir.
    """
    src = KOK / k["dosya"]
    if not src.exists():
        return "yok", None
    hedef = k["hedef"]
    hedef_dir = KOK / hedef
    if hedef != K["kopyalar_klasoru"]:
        ikiz = hedefte_ayni_var(src, hedef_dir)
        if ikiz:
            k = dict(k, hedef=K["kopyalar_klasoru"], claude_kopya=None,
                     kural=f"birebir kopya (SHA-256) — {goster(hedef)}\\{ikiz.name} zaten var")
            hedef_dir = KOK / k["hedef"]
    if hedef_dir.exists() and not hedef_dir.is_dir():
        raise OSError(f"'{goster(k['hedef'])}' adında bir DOSYA var, klasör oluşturulamıyor")
    hedef_dir.mkdir(parents=True, exist_ok=True)
    dst = bos_ad(hedef_dir / src.name)
    boyut = k.get("boyut") or (src.stat().st_size if src.exists() else 0)
    try:
        os.rename(src, dst)
    except PermissionError:
        return "kullanimda", None
    olay = "Kopyaya ayrıldı" if k["hedef"] == K["kopyalar_klasoru"] else "Taşındı"
    try:
        tid = olay_yaz(olay, src.name, src, dst, k["kural"], k.get("kaynak_adi", ""), _ebys_birimi(k["hedef"]),
                       boyut, oturum=oturum)
    except Exception:
        os.rename(dst, src)   # kayıt yazılamadıysa taşımayı geri çevir: kayıtsız taşıma olmasın
        raise
    if k.get("claude_kopya"):
        try:
            cdir = KOK / k["claude_kopya"]
            cdir.mkdir(parents=True, exist_ok=True)
            if not hedefte_ayni_var(dst, cdir):
                cdst = bos_ad(cdir / dst.name)
                shutil.copy2(str(dst), str(cdst))
                z = _zone_metni(dst)
                if z is not None:
                    with open(str(cdst) + ":Zone.Identifier", "w", encoding="utf-8") as zo:
                        zo.write(z)
                olay_yaz("Kopyalandı", dst.name, dst, cdst, "Claude artifact kopyası", k.get("kaynak_adi", ""),
                         boyut=boyut, oturum=oturum, bagli_id=tid)
        except Exception as ex:
            olay_yaz("Hata", dst.name, dst, k["claude_kopya"], f"Claude kopyası oluşturulamadı: {ex}",
                     k.get("kaynak_adi", ""), oturum=oturum, bagli_id=tid)
    return "tasindi", dst


def oturum_adi(on_ek):
    return f"{on_ek}-{dt.datetime.now():%Y%m%d-%H%M%S}"


def _bos_klasorleri_sil(klasor):
    """Geri almadan sonra boş kalan klasörleri (İndirilenler'e kadar) kaldırır; dolu olana dokunmaz."""
    klasor = Path(klasor)
    while klasor != KOK and KOK in klasor.parents:
        try:
            klasor.rmdir()
        except OSError:
            return
        klasor = klasor.parent


def cope_gonder(path):
    """Programın oluşturduğu bir Claude kopyasını Geri Dönüşüm Kutusuna gönderir (geri yüklenebilir)."""
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]
    op = SHFILEOPSTRUCTW(None, 3, str(path) + "\0", None, 0x40 | 0x10 | 0x4 | 0x400, False, None, None)
    return ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op)) == 0


def geri_al_kayitlar(idler):
    """Seçilen kayıtları geri alır. Döner: (geri_alinan, bulunamayan, mesaj)."""
    with baglanti() as con:
        satirlar = [dict(r) for r in con.execute(
            f"SELECT * FROM olaylar WHERE id IN ({','.join('?' * len(idler))}) AND geri_alindi=0 "
            "AND olay IN ('Taşındı','Kopyaya ayrıldı','Kopyalandı') ORDER BY id DESC", list(idler)).fetchall()]
        # Taşınan dosyaya bağlı Claude kopyaları da birlikte geri alınsın
        tasimalar = [s["id"] for s in satirlar if s["olay"] != "Kopyalandı"]
        if tasimalar:
            ek = con.execute(f"SELECT * FROM olaylar WHERE bagli_id IN ({','.join('?' * len(tasimalar))}) "
                             "AND olay='Kopyalandı' AND geri_alindi=0", tasimalar).fetchall()
            mevcut = {s["id"] for s in satirlar}
            satirlar = [dict(r) for r in ek if r["id"] not in mevcut] + satirlar   # aynı kopya iki kez işlenmesin
    tamam, yok = 0, []
    yoksay = yoksay_oku()
    oturum = oturum_adi("geri-al")
    for s in satirlar:
        yeni, eski = Path(s["nereye"]), Path(s["nereden"])
        if not yeni.exists():
            yok.append(s["dosya_adi"])
            with baglanti() as con:   # 2 = bulunamadı: 'son oturum' bu kayıtta takılı kalmasın
                con.execute("UPDATE olaylar SET geri_alindi=2 WHERE id=?", (s["id"],))
            continue
        if s["olay"] == "Kopyalandı":
            if cope_gonder(yeni):
                with baglanti() as con:
                    con.execute("UPDATE olaylar SET geri_alindi=1 WHERE id=?", (s["id"],))
                olay_yaz("Geri alındı", yeni.name, yeni, "Geri Dönüşüm Kutusu", "Claude kopyası kaldırıldı",
                         s["kaynak_site"], oturum=oturum, bagli_id=s["id"])
                _bos_klasorleri_sil(yeni.parent)
            continue
        hedef = bos_ad(eski)
        try:
            os.rename(yeni, hedef)
        except OSError as ex:
            yok.append(f"{s['dosya_adi']} ({ex.strerror or ex})")
            continue
        with baglanti() as con:
            con.execute("UPDATE olaylar SET geri_alindi=1 WHERE id=?", (s["id"],))
        olay_yaz("Geri alındı", hedef.name, yeni, hedef, "kullanıcı geri aldı", s["kaynak_site"],
                 s["ebys_birimi"], s["boyut"], oturum=oturum, bagli_id=s["id"])
        if hedef.parent == KOK:
            yoksay.add(yoksay_anahtari(hedef))   # geri alınan dosya yeniden taşınmasın
        _bos_klasorleri_sil(yeni.parent)
        tamam += 1
    yoksay_yaz(yoksay)
    mesaj = f"{tamam} dosya eski yerine döndü."
    if yok:
        mesaj += f"\n{len(yok)} dosya bulunamadı (sonradan taşınmış/silinmiş/adı değişmiş): " + ", ".join(yok[:5])
    if tamam:
        mesaj += "\nGeri alınan dosyalar İndirilenler'de kalacak; program onları bir daha taşımayacak."
    yaz(mesaj.replace("\n", " "))
    return tamam, yok, mesaj


def son_oturum():
    """Henüz geri alınmamış işlemi olan son oturum."""
    with baglanti() as con:
        r = con.execute("SELECT oturum FROM olaylar WHERE geri_alindi=0 AND olay IN ('Taşındı','Kopyaya ayrıldı',"
                        "'Kopyalandı') AND oturum NOT LIKE 'geri-al%' ORDER BY id DESC LIMIT 1").fetchone()
    return r["oturum"] if r else None


def oturum_idleri(oturum):
    with baglanti() as con:
        return [r["id"] for r in con.execute("SELECT id FROM olaylar WHERE oturum=? AND geri_alindi=0 AND olay IN "
                                             "('Taşındı','Kopyaya ayrıldı','Kopyalandı')", (oturum,))]


def geri_al():
    son = son_oturum()
    if not son:
        return "Geri alınacak işlem yok."
    return f"'{son}' oturumu: " + geri_al_kayitlar(oturum_idleri(son))[2]


def baska_klasore_tasi(kayit_id, yeni_rel):
    """Paneldeki 'Başka klasöre taşı': taşınmış bir dosyayı yeni hedefe götürür."""
    with baglanti() as con:
        s = con.execute("SELECT * FROM olaylar WHERE id=?", (kayit_id,)).fetchone()
    if not s or s["olay"] not in ("Taşındı", "Kopyaya ayrıldı") or s["geri_alindi"]:
        return "Bu satır taşınabilir bir dosya kaydı değil."
    yer = Path(s["nereye"])
    if not yer.exists():
        return "Dosya artık kayıttaki yerinde değil."
    hedef_dir = KOK / yeni_rel
    if hedef_dir.exists() and not hedef_dir.is_dir():
        return f"'{goster(yeni_rel)}' adında bir dosya var; klasör olarak kullanılamaz."
    hedef_dir.mkdir(parents=True, exist_ok=True)
    dst = bos_ad(hedef_dir / yer.name)
    try:
        os.rename(yer, dst)
    except PermissionError:
        return "Dosya şu an açık; kapatıp tekrar deneyin."
    with baglanti() as con:
        con.execute("UPDATE olaylar SET geri_alindi=1 WHERE id=?", (kayit_id,))
    olay_yaz("Taşındı", yer.name, yer, dst, "kullanıcı başka klasöre taşıdı", s["kaynak_site"],
             _ebys_birimi(yeni_rel.replace("\\", "/")), s["boyut"], oturum=oturum_adi("elle"))
    _bos_klasorleri_sil(yer.parent)
    return f"{yer.name} → {goster(yeni_rel)}"


# =============================================================== bildirim
APPID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"


def bildir(baslik, metin):
    if not K.get("bildirim", True):
        return
    if BILDIRICI is not None:
        try:
            BILDIRICI(baslik, metin)
            return
        except Exception:
            pass
    from xml.sax.saxutils import escape
    xml = (f'<toast><visual><binding template="ToastGeneric"><text>{escape(baslik)}</text>'
           f'<text>{escape(metin)}</text></binding></visual></toast>')
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] > $null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument;"
          f"$x.LoadXml('{xml.replace(chr(39), chr(39) * 2)}');"
          "$t = [Windows.UI.Notifications.ToastNotification]::new($x);"
          f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APPID}').Show($t)")
    try:
        subprocess.Popen(["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                          base64.b64encode(ps.encode("utf-16-le")).decode()],
                         creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as ex:
        yaz(f"Bildirim gösterilemedi: {ex}")


# =============================================================== plan (toplu düzenleme)
def plan_olustur():
    dosyalar = kok_dosyalari()
    kopyalar = kopyalari_bul(dosyalar)
    konular = mevcut_konular()
    hafiza = hafiza_oku()
    kararlar = []
    for p in sorted(dosyalar, key=asil_sirasi):
        try:
            if p in kopyalar:
                kararlar.append({"dosya": p.name, "kaynak": kaynak_host(p), "kaynak_adi": kaynak_etiketi(p),
                                 "hedef": K["kopyalar_klasoru"], "claude_kopya": None,
                                 "kural": f"birebir kopya (SHA-256) — asıl: {kopyalar[p].name}", "gonderen": "",
                                 "sor": None, "ipucu": "", "oneri_claude": None, "atla": False,
                                 "boyut": p.stat().st_size})
            else:
                kararlar.append(analiz(p, konular, hafiza))
        except Exception as ex:
            yaz(f"Taranamadı: {p.name} ({ex})")
    kararlar.sort(key=lambda k: k["dosya"].lower())
    return kararlar


def plan_kaydet(kararlar):
    PLAN.write_text(json.dumps(kararlar, ensure_ascii=False, indent=1), encoding="utf-8")


def rapor_yaz(kararlar):
    simdi = dt.datetime.now().strftime("%d.%m.%Y %H:%M")
    gruplar = {}
    for k in kararlar:
        gruplar.setdefault(k["hedef"], []).append(k)
    sor_claude = [k for k in kararlar if k["sor"] == "claude"]
    kopya = [k for k in kararlar if k["hedef"] == K["kopyalar_klasoru"]]
    claude = [k for k in kararlar if k["claude_kopya"]]
    L = [f"# İndirilenler Tarama Raporu — {simdi}", "",
         f"Klasör: `{KOK}`  ", f"Kök dizindeki dosya: **{len(kararlar)}**  ",
         f"Birebir kopya (→ `_Kopyalar`): **{len(kopya)}**  ",
         f"Claude_Artifacts'a kopyalanacak: **{len(claude)}**  ",
         f"Sorulacak — Claude üretimi mi?: **{len(sor_claude)}**", "",
         "> Hiçbir dosya taşınmadı. Bu yalnızca plan.", "", "## Hedef klasörlere göre özet", "",
         "| Hedef klasör | Dosya |", "|---|---|"]
    sira = lambda r: (not r.startswith("EBYS"), r == K["kopyalar_klasoru"], r)
    for rel in sorted(gruplar, key=sira):
        L.append(f"| `{goster(rel)}` | {len(gruplar[rel])} |")
    for rel in sorted(gruplar, key=sira):
        L += ["", f"## {goster(rel)}", "", "| Dosya | Kaynak | Neden |", "|---|---|---|"]
        for k in gruplar[rel]:
            neden = k["kural"] + (f"; gönderen: {k['gonderen']}" if k["gonderen"] else "")
            if k["claude_kopya"]:
                neden += f"; kopya → `{goster(k['claude_kopya'])}`"
            if k["sor"] == "claude":
                neden += f"; **SORULACAK: Claude üretimi mi?** (öneri: {'Evet' if k['oneri_claude'] else 'Hayır'} — {k['ipucu']})"
            L.append(f"| {k['dosya']} | {k.get('kaynak_adi') or kaynak_adi(k['kaynak'])} | {neden} |")
    RAPOR.write_text("\n".join(L) + "\n", encoding="utf-8")


def kararlari_uygula(kararlar, oturum):
    """Toplu uygulama: bir dosyadaki hata diğerlerini durdurmaz."""
    sayac = {"tasindi": 0, "yok": 0, "kullanimda": 0, "hata": 0}
    for k in kararlar:
        if k.get("atla") or not k.get("hedef"):
            continue
        try:
            durum, dst = karari_uygula(k, oturum)
        except Exception as ex:
            durum, dst = "hata", None
            try:
                olay_yaz("Hata", k["dosya"], KOK / k["dosya"], k["hedef"], str(ex), k.get("kaynak_adi", ""), oturum=oturum)
            except Exception:
                pass
            yaz(f"HATA     {k['dosya']}: {ex}")
        sayac[durum] += 1
        if durum == "tasindi":
            yaz(f"TAŞINDI  {k['dosya']}  →  {_rel(dst)}" +
                (f"   (+ kopya {goster(k['claude_kopya'])})" if k.get("claude_kopya") else ""))
        elif durum == "kullanimda":
            yaz(f"ATLANDI  {k['dosya']} (dosya açık/kullanımda)")
    atlanan = sum(1 for k in kararlar if k.get("atla"))
    yaz(f"Bitti: {sayac['tasindi']} taşındı, {atlanan} onaylanmadı, {sayac['kullanimda']} kullanımda, "
        f"{sayac['hata']} hata, {sayac['yok']} artık yok. Oturum: {oturum}")
    return sayac


# =============================================================== izleme
_MUTEX = None


def tek_ornek_al():
    """Aynı anda yalnızca bir izleyici (konsol ya da uygulama) çalışsın. Alındıysa True."""
    global _MUTEX
    _MUTEX = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\IndirilenlerTakip")
    return ctypes.windll.kernel32.GetLastError() != 183


class Izleyici:
    """Kök dizini yoklar. Bir dosya 'hazır' sayılır: boyutu 2 kontrol boyunca değişmediyse, 0 bayt değilse
    ve ilk görüldüğünden beri bekleme süresi (varsayılan 5 dk) dolduysa. 'Şimdi taşı' beklemeyi atlar."""

    def __init__(self):
        self.goruldu = {}      # ad -> [boyut, mtime, ayni_sayisi, ilk_gorulme]
        self.zorla = set()     # beklemeden taşınacak adlar
        self.hatali = {}       # ad -> son hata zamanı (bekleme süresi kadar sonra tekrar denenir)
        self.kayitli = set()   # 'İndi'/'Bırakıldı' olayı yazılmış (ad|boyut)
        self.yoksay = yoksay_oku()

    def yoksay_yenile(self):
        self.yoksay = yoksay_oku()

    def hazir_dosyalar(self):
        simdi = time.time()
        bekleme = K.get("bekleme_sn", 300)
        hazir, mevcut = [], set()
        for p in kok_dosyalari(kokte_kalanlar_dahil=True):
            anahtar = yoksay_anahtari(p)
            if anahtar in self.yoksay:
                continue
            if kokte_kalir_mi(p):
                if anahtar not in self.kayitli:
                    self.kayitli.add(anahtar)
                    self._olay("Bırakıldı", p, "kurulum/arşiv dosyası: kökte kalır (kural)")
                continue
            mevcut.add(p.name)
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_size == 0:       # Firefox vb. yer tutucu: asıl dosya gelene kadar bekle
                continue
            onceki = self.goruldu.get(p.name)
            if onceki and onceki[:2] == [st.st_size, st.st_mtime]:
                onceki[2] += 1
            else:
                self.goruldu[p.name] = onceki = [st.st_size, st.st_mtime, 0, onceki[3] if onceki else simdi]
            if anahtar not in self.kayitli and onceki[2] >= 1:
                self.kayitli.add(anahtar)
                self._olay("İndi", p, "yeni dosya algılandı")
            if p.name in self.hatali and simdi - self.hatali[p.name] < bekleme:
                continue
            if onceki[2] >= 2 and (p.name in self.zorla or simdi - onceki[3] >= bekleme):
                hazir.append(p)
        for ad in list(self.goruldu):
            if ad not in mevcut:
                self.goruldu.pop(ad)
                self.zorla.discard(ad)
                self.hatali.pop(ad, None)
        return hazir

    def bekleyenler(self):
        """[(ad, kalan_saniye)] — panelin Bekleyenler sekmesi için."""
        simdi, bekleme = time.time(), K.get("bekleme_sn", 300)
        return [(ad, 0 if ad in self.zorla else max(0, int(bekleme - (simdi - v[3]))))
                for ad, v in list(self.goruldu.items())]

    def islendi(self, p, durum="tasindi"):
        if durum == "kullanimda":
            return            # dosya kapanınca bir sonraki turda yeniden denenir
        if durum == "hata":
            self.hatali[p.name] = time.time()
            return
        self.goruldu.pop(p.name, None)
        self.zorla.discard(p.name)
        self.hatali.pop(p.name, None)

    def birak(self, p):
        """'Bırak': dosya yerinde kalır ve bir daha sorulmaz."""
        self.yoksay.add(yoksay_anahtari(p))
        yoksay_yaz(self.yoksay)
        self.goruldu.pop(p.name, None)
        self._olay("Bırakıldı", p, "kullanıcı bıraktı (bir daha sorulmayacak)")

    def _olay(self, olay, p, kural):
        try:
            olay_yaz(olay, p.name, p, "", kural, kaynak_etiketi(p), boyut=p.stat().st_size)
        except Exception:
            pass


def karar_hazirla(p, otomatik):
    k = analiz(p, mevcut_konular())
    ikiz = hedefte_ayni_var(p, KOK / k["hedef"])
    if ikiz:
        k.update(hedef=K["kopyalar_klasoru"], claude_kopya=None, sor=None,
                 kural=f"birebir kopya (SHA-256) — {goster(k['hedef'])}\\{ikiz.name} zaten var")
    if k["sor"] == "claude" and otomatik:
        k["claude_kopya"] = k["claude_kopya_aday"] if k["oneri_claude"] else None
    return k


def karar_mesaji(k):
    kaynak = k.get("kaynak_adi") or kaynak_adi(k["kaynak"])
    detay = f"kaynak: {kaynak}" + (f", gönderen: {k['gonderen']}" if k["gonderen"] else "")
    kopya = f" (+ kopya: {goster(k['claude_kopya'])})" if k.get("claude_kopya") else ""
    return f"Yeni dosya: {k['dosya']} ({detay}) → {goster(k['hedef'])}{kopya}", kopya


# =============================================================== konsol etkileşimi
def sor(soru, secenekler="eh", varsayilan="e"):
    while True:
        try:
            c = input(soru).strip().lower()
        except EOFError:
            return varsayilan
        c = c[:1] if c else varsayilan
        if c in secenekler:
            return c
        print(f"  Lütfen şunlardan birini yazın: {', '.join(secenekler.upper())}")


def claude_gruplarini_sor(kararlar):
    gruplar = {}
    for k in kararlar:
        if k["sor"] == "claude":
            gruplar.setdefault(k["claude_kopya_aday"], []).append(k)
    for aday, liste in gruplar.items():
        oneri = "e" if any(k["oneri_claude"] for k in liste) else "h"
        print(f"\nKonu: {goster(aday)}")
        for k in liste:
            print(f"   • {k['dosya']}   [{k['ipucu']}]")
        c = sor(f"Claude tarafından mı üretildi? [E]vet / [H]ayır / [K]onu adını değiştir (Enter={oneri.upper()}): ",
                "ehk", oneri)
        if c == "k":
            yeni = guvenli_klasor_adi(input("  Yeni konu adı: ")) or Path(aday).name
            aday = f'{K["claude"]["klasor"]}/{yeni}'
            c = "e"
        hafiza_kaydet(aday, c == "e")
        for k in liste:
            k["claude_kopya"] = aday if c == "e" else None


def grup_onayi(kararlar):
    gruplar = {}
    for k in kararlar:
        gruplar.setdefault(k["hedef"], []).append(k)
    for rel in sorted(gruplar, key=lambda r: (not r.startswith("EBYS"), r)):
        liste = gruplar[rel]
        print(f"\n{goster(rel)} klasörüne {len(liste)} dosya taşıyorum:")
        for k in liste:
            ek = f"   (+ kopya: {goster(k['claude_kopya'])})" if k.get("claude_kopya") else ""
            print(f"   • {k['dosya']}{ek}")
        c = sor("Onaylıyor musun? [E]vet / [H]ayır / [T]ek tek sor / [D]eğiştir: ", "ehtd", "e")
        if c == "h":
            for k in liste:
                k["atla"] = True
        elif c == "d":
            yeni = input("  Yeni hedef klasör (ör. Belgeler\\Ozel): ").strip().strip("\\/")
            for k in liste:
                k["hedef"] = yeni.replace("\\", "/") or rel
        elif c == "t":
            for k in liste:
                cc = sor(f"   {k['dosya']} → {goster(rel)}? [E/h/d]: ", "ehd", "e")
                if cc == "h":
                    k["atla"] = True
                elif cc == "d":
                    k["hedef"] = input("     Yeni hedef klasör: ").strip().strip("\\/").replace("\\", "/") or rel


# =============================================================== komutlar
def komut_tara(_a):
    print("Taranıyor…")
    kararlar = plan_olustur()
    plan_kaydet(kararlar)
    rapor_yaz(kararlar)
    gruplar = {}
    for k in kararlar:
        gruplar[k["hedef"]] = gruplar.get(k["hedef"], 0) + 1
    print(f"\n{len(kararlar)} dosya incelendi. Hiçbir şey taşınmadı.\n")
    for rel in sorted(gruplar, key=lambda r: (not r.startswith("EBYS"), r)):
        print(f"  {goster(rel):32} {gruplar[rel]:4}")
    print(f"\nRapor: {RAPOR}\nPlan : {PLAN}")


def komut_duzenle(a):
    if a.plan:
        kararlar = json.loads(Path(a.plan).read_text(encoding="utf-8"))
        if not a.onayli:
            grup_onayi(kararlar)
    else:
        print("Taranıyor…")
        kararlar = plan_olustur()
        claude_gruplarini_sor(kararlar)
        grup_onayi(kararlar)
    kararlari_uygula(kararlar, oturum_adi("duzenle"))


def komut_izle(a):
    if not tek_ornek_al():
        yaz("İzleme zaten çalışıyor (konsol ya da uygulama); ikinci kopya kapatıldı.")
        return
    izleyici = Izleyici()
    yaz(f"İzleme başladı ({'otomatik' if a.otomatik else 'onaylı'}, bekleme {K['bekleme_sn']} sn): {KOK}")
    while True:
        try:
            for p in izleyici.hazir_dosyalar():
                durum = "hata"
                try:
                    k = karar_hazirla(p, a.otomatik)
                    if not a.otomatik:
                        mesaj, _ = karar_mesaji(k)
                        c = sor(f"\n{mesaj}  [T]aşı / [B]ırak / [D]eğiştir: ", "tbd", "t")
                        if c == "b":
                            izleyici.birak(p)
                            continue
                        if c == "d":
                            k["hedef"] = input("  Yeni hedef: ").strip().strip("\\/").replace("\\", "/") or k["hedef"]
                    durum, _ = karari_uygula(k, oturum_adi("izle"))
                    if durum == "tasindi":
                        yaz(karar_mesaji(k)[0])
                except Exception as ex:
                    olay_yaz("Hata", p.name, p, "", str(ex))
                    yaz(f"Hata: {p.name}: {ex}")
                izleyici.islendi(p, durum)
            time.sleep(K["kontrol_araligi_sn"])
        except KeyboardInterrupt:
            yaz("İzleme durduruldu.")
            return


def baslangic_lnk():
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData/Roaming"))) / \
        "Microsoft/Windows/Start Menu/Programs/Startup/IndirilenlerTakip.lnk"


def kisayol_olustur(lnk, hedef, arguman="", calisma=None, aciklama="İndirilenler Takip", simge=None):
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
          f"$s.TargetPath='{hedef}';$s.Arguments='{arguman}';"
          f"$s.WorkingDirectory='{calisma or Path(hedef).parent}';$s.Description='{aciklama}';"
          + (f"$s.IconLocation='{simge}';" if simge else "") + "$s.Save()")
    subprocess.check_call(["powershell", "-NoProfile", "-Command", ps], creationflags=0x08000000)


def baslangic_kayitli_mi():
    return baslangic_lnk().exists()


def baslangic_ayarla(acik, hedef=None, arguman=None):
    lnk = baslangic_lnk()
    if not acik:
        if lnk.exists():
            lnk.unlink()
        return "Açılış kaydı kaldırıldı."
    if hedef is None:
        hedef = Path(sys.executable).with_name("pythonw.exe")
        arguman = f'"{PAKET / "uygulama.py"}" --arka-plan'
    kisayol_olustur(lnk, hedef, arguman or "")
    return f"Windows açılışında başlayacak: {lnk}"


def main():
    ap = argparse.ArgumentParser(description="İndirilenler klasörünü takip edip düzenler.")
    alt = ap.add_subparsers(dest="komut", required=True)
    alt.add_parser("tara", help="sadece rapor, hiçbir şey taşımaz")
    d = alt.add_parser("duzenle", help="planı gösterir, onayla taşır")
    d.add_argument("--plan")
    d.add_argument("--onayli", action="store_true")
    i = alt.add_parser("izle", help="konsolda yeni inenleri takip eder")
    i.add_argument("--otomatik", action="store_true")
    alt.add_parser("geri-al", help="henüz geri alınmamış son oturumu geri alır")
    alt.add_parser("panel", help="takip menüsünü açar")
    alt.add_parser("kur", help="kısayollar + Windows açılışı")
    alt.add_parser("kaldir", help="kısayolları ve açılış kaydını kaldırır")
    a = ap.parse_args()
    if KURAL_HATASI:
        print("UYARI:", KURAL_HATASI)
    if a.komut == "panel":
        import uygulama
        uygulama.main()
    elif a.komut in ("kur", "kaldir"):
        import kur
        sys.argv = ["kur.py"] + (["kaldir"] if a.komut == "kaldir" else [])
        kur.main()
    elif a.komut == "geri-al":
        print(geri_al())
    else:
        {"tara": komut_tara, "duzenle": komut_duzenle, "izle": komut_izle}[a.komut](a)


if __name__ == "__main__":
    main()
