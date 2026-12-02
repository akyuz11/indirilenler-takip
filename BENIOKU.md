# İndirilenler Takip: Kullanım Kılavuzu

Program yalnızca **İndirilenler** klasörünün kök dizinine yeni gelen dosyalarla ilgilenir. Bu dosyaları türüne ve nereden indiklerine göre alt klasörlere yerleştirir. Var olan alt klasörlerinize dokunmaz. **Hiçbir dosyayı silmez.**

---

## 1. Günlük kullanım

- Program arka planda çalışır. Saatin yanında mavi bir **⬇ simgesi** olarak durur. Pencere kendiliğinden açılmaz, sizi engellemez.
- **Paneli açmak için:** tepsideki simgeye tıklayın ya da masaüstündeki **İndirilenler Takip** kısayolunu çift tıklayın.
- Simge görünmüyorsa saatin yanındaki **^** okuna tıklayın. Simgeyi sürükleyip görev çubuğuna bırakırsanız hep görünür kalır.
- **Pencereyi kapatmak programı kapatmaz.** Program arka planda izlemeye devam eder. Tamamen kapatmak için tepsi simgesine sağ tıklayın ve **Çıkış**'ı seçin.
- Program Windows açılışında kendiliğinden başlar. Bunu panelin üstündeki **"Windows açılışında başlat"** kutusundan kapatabilirsiniz.

### Yeni bir dosya inince ne olur?
1. Dosya **5 dakika** İndirilenler kökünde bekler. Bu sürede açabilir, bakabilir, kullanabilirsiniz.
2. Süre dolunca dosya klasörüne taşınır ve sağ altta bir bildirim görünür.
3. Dosya o sırada açıksa (Word, Acrobat vb.) program bekler, dosyayı kapattığınızda taşır.
4. **Kurulum dosyaları (.exe .msi) ve arşivler (.zip .rar .7z) hiç taşınmaz**, kökte kalır.

Panelin üstünde iki mod vardır:
- **Sormadan taşı, bildirim göster** (şu anki ayar)
- **Her dosyada bana sor:** Dosya taşınmadan önce onayınızı bekler. Bildirim gelir. Onay listesini tepsi simgesi → **Bekleyenler** → **Onay penceresini aç** ile açarsınız. Bu pencerede şunları seçebilirsiniz:
  - **Taşı**
  - **Klasör değiştir**
  - **Bırak:** dosya yerinde kalır, bir daha sorulmaz.
  - **Sonra sor:** dosya Bekleyenler'de kalır.

---

## 2. Dosyalar nereye gider?

| Dosya | Gittiği yer |
|---|---|
| EBYS'den inen resmî yazılar | `EBYS\EBYS-EEM-Bolum`, `EBYS-FBE`, `EBYS_AltinolukMYO`, `EBYS-Rektorluk`. Birim tanınmazsa `EBYS-Diger` |
| claude.ai'den inenler | Türüne göre klasöre taşınır. Ayrıca `Claude_Artifacts\<Konu>` altına bir kopyası konur |
| OBS'den inenler | `Belgeler\OBS` |
| Kalite Veri sisteminden inenler | `Belgeler\Kalite` |
| Makale siteleri (MDPI, ScienceDirect…) | `Makaleler` |
| Diğerleri | Türüne göre: `Belgeler`, `Sunumlar`, `Tablolar`, `Resimler`, `Videolar`, `Web_Sayfalari`, `Diger` |
| Birebir aynı içerikli kopyalar | `_Kopyalar` (silinmez) |

- WhatsApp'tan gelenler ayrı bir klasöre değil, türlerine göre klasörlenir.
- Hedefte aynı adlı ama farklı içerikli bir dosya varsa üzerine yazılmaz, yeni dosyanın adına ` (2)` eklenir.
- **EBYS belgelerinin birimi** PDF'in ilk sayfasındaki antetten ve "Bilgi için / Adres / e-Posta" bölümünden okunur.
- **İndirme kaydı olmayan** (bilgisayarda üretilmiş) sunum, belge, video ve web dosyaları için program "Claude mu üretti?" sorusuna bir öneri yapar. Verdiğiniz cevabı aynı konudaki sonraki dosyalar için hatırlar.

---

## 3. Panel (takip menüsü)

### Panel sekmesi
- **Renkli kartlar (son 3 gün):** inen, taşınan, bekleyen, bırakılan ve kopya dosya sayıları.
- **Günlük trafik:** Bugün, dün ve önceki gün hangi klasöre kaç dosya gittiği.
- **Hareket listesi:** Her satır, dosyanın gittiği yerin rengini taşır.

| Renk | Anlamı |
|---|---|
| Mavi | EBYS |
| Mor | Claude |
| Turuncu | Sunum |
| Turkuaz | Belge |
| Yeşil | Tablo |
| Pembe | Resim |
| Eflatun | Video |
| Lacivert | Makale |
| Gri | Kopya |
| **Sarı** | Bekliyor |
| **Kırmızı** | Hata |
| Soluk | Geri alınmış |

- **Süzme:** Listenin üstündeki renkli etiketlere tıklayınca liste o gruba süzülür. Ayrıca şunlara göre de süzebilirsiniz:
  - Dönem (Bugün / Son 3 gün / Son 7 gün / Son 30 gün / Tümü)
  - Hedef
  - Kaynak (EBYS, WhatsApp, Claude, Gmail…)
  - Olay
  - **Ara** kutusu (dosya adı; Türkçe harfler fark etmez)
- **Bir satıra sağ tıklayınca:**
  - Dosyayı aç
  - Bulunduğu klasörü aç
  - Başka klasöre taşı
  - Bu işlemi geri al
  - Çift tıklamak dosyayı açar.
- **Dışa aktar / Excel'de aç:** Görünen listeyi Excel uyumlu bir CSV dosyası olarak kaydeder ya da açar.

### Diğer sekmeler
- **Bekleyenler:** 5 dakikalık süresini bekleyen dosyalar ve onayınızı bekleyenler burada görünür. Bu dosyaları **Şimdi taşı** ile hemen taşıyabilir, **Bırak** ile yerinde bırakabilirsiniz. Alttaki listede "bırakılan" dosyalar durur; **Tekrar takibe al** ile onları yeniden programa teslim edebilirsiniz.
- **Tarama ve Düzenleme:** İndirilenler kökünü toplu olarak düzenlemek içindir.
  1. **Tara**'ya basın. Hiçbir şey taşınmaz, sadece bir plan çıkar.
  2. Satırları gözden geçirin. Hedef klasörü, Claude kopyasını ve konu adını değiştirebilirsiniz.
  3. **Dahil olanları taşı**'ya basın.
- **Kurallar:** Kural dosyasını Not Defteri'nde açar. Değişiklikten sonra **Kuralları yeniden yükle**'ye basmanız yeterlidir, programı kapatmanıza gerek yoktur. Kural dosyasında bir yazım hatası varsa üstte kırmızı bir uyarı görünür ve eski kurallar kullanılmaya devam eder.
- **Günlük:** Programın yaptığı işlerin metin kaydı.

---

## 4. Geri alma

- **Seçilenleri geri al:** Listede bir ya da birkaç satır seçip bu düğmeye basın, ya da satıra sağ tıklayın → **Bu işlemi geri al**.
- **Son oturumu geri al:** Henüz geri alınmamış en son işlemi geri alır. Tekrar bastığınızda bir öncekine geçer.
- **Geri alınan dosya ne olur?** İndirilenler köküne döner ve program onu **bir daha taşımaz**. Tekrar taşınmasını isterseniz Bekleyenler → **Tekrar takibe al**.
- **Claude kopyaları:** Geri alırken programın oluşturduğu Claude kopyaları Geri Dönüşüm Kutusu'na gönderilir, oradan geri yüklenebilir.
- **Bulunamayan dosyalar:** Sonradan yerini ya da adını değiştirdiğiniz dosyalar geri alınamaz. Program bunları mesajda ayrıca belirtir.

---

## 5. Kuralları değiştirmek (`kurallar.json`)

Panel → **Kurallar** → **Not Defteri'nde aç**. Değiştirip kaydettikten sonra **Kuralları yeniden yükle**'ye basın.

| Ayar | Ne işe yarar |
|---|---|
| `bekleme_sn` | Yeni dosyanın taşınmadan önce kökte bekleyeceği süre, saniye cinsinden (300 = 5 dakika) |
| `kokte_birak_uzantilar` | Hiç taşınmayacak dosya türleri |
| `kaynak_klasorleri` | Belirli bir siteden gelenlerin gideceği özel klasör. Örnek: `"obs.balikesir.edu.tr": "Belgeler/OBS"` |
| `kaynak_adlari` | Panelde görünecek kaynak adı. Örnek: `"waveshare.com": "Waveshare"` |
| `turler` | Hangi uzantının hangi klasöre gideceği |
| `bildirim` | Bildirimleri açar (`true`) ya da kapatır (`false`) |

### Yeni bir EBYS birimi eklemek
`ebys` → `kurallar` listesine bir satır ekleyin. **Sıra önemlidir:** Program kuralları yukarıdan aşağıya dener ve ilk eşleşeni kullanır.

```json
{"klasor": "EBYS-SindirgiMYO", "anahtarlar": ["Sındırgı Meslek Yüksekokulu", "sindirgi@"]}
```

- Anahtar olarak belgenin antetinde ya da "Bilgi için" bölümünde geçen birim adını veya e-posta adresini kullanın.
- Türkçe karakter ve büyük/küçük harf fark etmez.
- Virgüllere dikkat edin: listede her satırın sonunda virgül olur, sonuncusunda olmaz.

---

## 6. Dosyalar nerede?

| Ne | Nerede |
|---|---|
| Program | `Belgeler\Claude Prjeler\Bilgisayar-dosyalama` (`uygulama.py`, `takip.py`, `kur.py`) |
| Ayarlar ve kayıtlar | `İndirilenler\_IndirilenlerTakip` |

`_IndirilenlerTakip` klasöründeki dosyalar:

| Dosya | İçeriği |
|---|---|
| `kurallar.json` | Kurallar |
| `takip.db` | Bütün olayların asıl kaydı (inen, taşınan, bırakılan, hata…) |
| `islem_gunlugu.csv` | Yedek kayıt (Excel ile açılabilir) |
| `takip.log` | Metin günlüğü |
| `hafiza.json` | "Claude mu üretti?" cevaplarınız |
| `yoksay.json` | "Bırak" dediğiniz dosyalar |
| `tarama_raporu.md`, `plan.json` | Son toplu taramanın raporu |

---

## 7. Sorun olursa

- **Simge kayboldu, program çalışmıyor:** Masaüstündeki kısayolu çift tıklayın.
- **Kısayollar bozuldu:** Bilgisayara yeni bir Python sürümü kurup eskisini kaldırdıysanız kısayollar bozulabilir. Program klasöründe şu komutu çalıştırın: `python kur.py`
- **Kısayolları ve açılış kaydını kaldırmak:** `python kur.py kaldir`
- **Komut satırından kullanım (isteğe bağlı):**
  - `python takip.py tara`
  - `python takip.py geri-al`
  - `python takip.py panel`
  - `python takip.py kur`
  - `python takip.py kaldir`
