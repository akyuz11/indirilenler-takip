# İndirilenler Takip

Windows 11 için **İndirilenler klasörünü izleyip düzenleyen** küçük bir masaüstü uygulaması.

Yeni inen dosyaları nereden indiklerine ve türlerine göre alt klasörlere yerleştirir:
- **EBYS'den inen resmî yazılar:** PDF'in antetinden gönderen birim okunur ve yazı birime göre klasörlenir.
- **claude.ai'den inen dosyalar:** Önce tür klasörüne taşınır, ayrıca konu başlığına göre `Claude_Artifacts` altına bir kopyası konur.
- **WhatsApp, Gmail, Drive, OBS, makale siteleri vb.:** Dosyanın türüne ya da kaynağına göre klasörlenir.

Hiçbir dosya silinmez. Birebir aynı kopyalar `_Kopyalar` klasörüne ayrılır. Her işlem kaydedilir ve geri alınabilir.

## Özellikler
- **Kaynak tespiti:** Windows'un indirilen dosyaya eklediği `Zone.Identifier` kaydından dosyanın nereden indiği okunur (EBYS, WhatsApp, Claude, Gmail…).
- **Kurallar** tek bir dosyada (`kurallar.json`) durur; kod değiştirmeden düzenlenebilir.
- **Bekleme süresi:** Yeni dosya önce 5 dakika kökte bekler. Bu sürede dosyayı açabilirsiniz; dosya açık kaldıkça taşınmaz.
- **Kökte kalanlar:** Kurulum dosyaları (.exe/.msi) ve arşivler (.zip/.rar/.7z) taşınmaz.
- **Panel (takip menüsü):** Son 3 günün özeti ve günlük trafik tablosu. Hareket listesi gidilen klasöre göre renklenir; kaynağa, hedefe, olaya ve dosya adına göre süzülebilir. Satıra sağ tıklayınca açma, başka klasöre taşıma ve geri alma menüsü çıkar. Bekleyen dosyalar ayrı bir sekmede görünür; liste dışa aktarılabilir.
- **Arka planda çalışma:** Program sistem tepsisinde çalışır, pencere kendiliğinden öne gelmez. İstenirse Windows açılışında başlar.
- **Kayıt:** Asıl kayıt SQLite veritabanında (`takip.db`) tutulur, ayrıca CSV olarak yedeklenir.

## Kurulum
Gerekenler: Windows 10/11 ve Python 3.12.

```powershell
pip install -r requirements.txt
python kur.py          # masaüstü + Başlat menüsü kısayolu, Windows açılışı kaydı
```

Ardından masaüstündeki **İndirilenler Takip** kısayolunu çalıştırın.

İlk çalıştırmada `İndirilenler\_IndirilenlerTakip\` klasörü oluşturulur. Varsayılan `kurallar.json` dosyası buraya kopyalanır; kayıtlar ve ayarlar da burada tutulur.

> **Not:** Windows'ta "Akıllı Uygulama Denetimi" açıksa, imzasız `.exe` dosyaları engellenir. Bu yüzden uygulama, imzalı `pythonw.exe` ile kısayol üzerinden çalıştırılır. `derle.ps1` tek dosyalık bir `.exe` üretir, ancak bu dosyanın çalışması için kod imzalama sertifikası gerekir.

## Komut satırı (isteğe bağlı)
```
python takip.py tara        # sadece rapor üretir, hiçbir şey taşımaz
python takip.py duzenle     # planı gösterir, onay alarak taşır
python takip.py izle        # konsolda takip eder
python takip.py geri-al     # henüz geri alınmamış son oturumu geri alır
python takip.py panel       # paneli açar
python takip.py kur | kaldir
```

## Uyarlama
EBYS kuralları Balıkesir Üniversitesi birimlerine göre ayarlanmıştır. Kendi kurumunuz için `kurallar.json` dosyasındaki `ebys` bölümünü değiştirin: EBYS adresini, birim adlarını ve klasör adlarını kendi kurumunuza göre yazın.

Ayrıntılı kullanım kılavuzu (Türkçe): [BENIOKU.md](BENIOKU.md)

## Dosyalar
| Dosya | Görevi |
|---|---|
| `uygulama.py` | Panel (tkinter) ve sistem tepsisi simgesi (pystray) |
| `takip.py` | Taşıma motoru: sınıflandırma, taşıma, kayıt, geri alma ve komut satırı |
| `kurallar.json` | Varsayılan kurallar |
| `kur.py` | Kısayollar ve Windows açılışı kaydı |
| `derle.ps1` | İsteğe bağlı PyInstaller `.exe` derlemesi |
