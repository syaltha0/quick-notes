<p align="center">
  <img src="assets/banner-tr.png" alt="Quick Notes. Kısayola bas, yaz, Enter'la." width="100%">
</p>

<p align="center">
  <a href="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml"><img src="https://github.com/syaltha0/quick-notes/actions/workflows/checks.yml/badge.svg" alt="Denetimler"></a>
  <img src="https://img.shields.io/badge/Windows%20%7C%20Linux-23694f" alt="Windows ve Linux">
  <a href="LICENSE"><img src="https://img.shields.io/badge/lisans-MIT-23694f" alt="MIT lisansı"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>Türkçe</b></p>

Quick Notes, sen **Ctrl+Alt+N**'ye basana kadar arka planda bekler. Küçük bir pencere açılır, aklındakini yazıp **Enter**'a basarsın, pencere kaybolur. Yazdığın, zaten kullandığın bir notun sonuna eklenmiştir.

Notların düz Markdown dosyaları olarak kalır. Quick Notes yalnızca ekleme yapar. Nextcloud, Obsidian ya da başka bir düzenleyici kullanmaya devam edebilirsin.

> [!NOTE]
> 0.9 bir ön sürüm. Henüz indirilebilir paket yok, uygulamayı [kaynak koddan çalıştırman](#kurulum) gerekiyor.

## Neler yapar?

- **Doğru nota ekler.** Kayıtlar varsayılan notuna gider. **Ctrl+K** ile başka bir not seçebilir, yeni bir ad yazarak not oluşturabilirsin. **Ctrl+1** ile **Ctrl+9** arası son notlara geçer.
- **Senin düzenine uyar.** Nextcloud, Syncthing veya başka bir uygulamanın eşitlediği klasöre kaydeder. İstersen masaüstü istemcisi olmadan Nextcloud Notes API'sine bağlanır.
- **Çevrimdışı da çalışır.** Nextcloud'a ulaşılamazsa kayıtlar cihazında bekler, bağlantı gelince sırayla gönderilir.
- **Hatayı geri alır.** **Ctrl+Shift+Z** son kaydı nottan çıkarıp pencereye geri getirir. Kaydetmediğin metin, uygulama yeniden başlasa da kaybolmaz.
- **İstediğin biçimde kaydeder.** Düz metin, madde ya da onay kutusu seç, dilersen saati ekle. Varsayılan notunun adını `Günlük/{tarih}` yaparsan her gün yeni bir not açılır.
- **Türkçe ve İngilizce konuşur.** Sistem dilini izler, istersen dili sen seçersin.

<table>
  <tr>
    <td width="42%"><img src="assets/picker-tr.png" alt="Arama kutusu ve son notlarla not seçici"></td>
    <td><img src="assets/entries-tr.png" alt="Onay kutusu ve saat örneğiyle kayıt ayarları"></td>
  </tr>
</table>

## Kendine göre ayarla

On bir temadan, altı vurgu renginden veya kendi renginden birini seç. Yazı tipini, pencerenin boyutunu, konumunu, köşelerini ve opaklığını değiştir. Seçtiğin renkle yazı zor okunacaksa uygulama rengi kendisi dengeler.

<img src="assets/themes.png" alt="Not penceresi Kâğıt, Gökyüzü, Gül, Orman, Mürdüm ve Yüksek kontrast temalarında">

## Herkes için erişilebilir

- Her şey klavyeyle yapılır, odak halkası hep görünür.
- Adlar, durumlar ve durum mesajları ekran okuyuculara aktarılır.
- Bütün temalardaki yazılar WCAG AA kontrast düzeyini karşılar. İki yüksek kontrast teması sistem ayarını izleyebilir.
- Arayüz %75'ten %250'ye ölçeklenir. Windows'ta animasyonlar kapalıysa uygulama da animasyon göstermez.
- Otomatik testler bütün pencereleri iki dilde ve 320×480'den 3840×2120'ye 15 ekran boyutunda dener.

## Kurulum

### Windows

[Git](https://git-scm.com/) ve [uv](https://docs.astral.sh/uv/getting-started/installation/) gerekiyor.

```sh
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
uv run main.py
```

Python olmadan çalışan bir klasör için `uv run build_windows.py` komutunu çalıştırıp `dist\QuickNotes\QuickNotes.exe` dosyasını aç.

### CachyOS ve Arch Linux

```sh
sudo pacman -S --needed git pyside6 libsecret
git clone https://github.com/syaltha0/quick-notes
cd quick-notes
python install_linux.py
```

Uygulama yalnızca senin kullanıcın için kurulur. Uygulama menüsünden **Quick Notes**'u aç. KDE Plasma'da **Sistem Ayarları → Klavye → Kısayollar** bölümünde **Ctrl+Alt+N** atanmış mı diye bak, yoksa ekle. Başka masaüstlerinde `python ~/.local/share/quick-notes/main.py` komutuna bir tuş ata.

Kaldırmak için `python install_linux.py --uninstall` komutunu çalıştır. Notların ve ayarların yerinde kalır.

### Diğer Linux dağıtımları

Python 3.11 ve PySide6 6.9 ya da daha yenilerini kurup aynı adımları izle. Nextcloud API için `secret-tool` ve kilidi açık bir parola kasası da gerekir.

## Nextcloud'a bağlan

Nextcloud masaüstü istemcisi notlarını zaten eşitliyorsa **Ayarlar → Notlar** bölümünden o klasörü seç. Başka bir şey gerekmez.

İstemci olmadan bağlanmak için:

1. Nextcloud sunucunda **Notes** uygulamasını aç.
2. **Kişisel ayarlar → Güvenlik** bölümünden bir uygulama parolası oluştur.
3. Quick Notes'ta **Ayarlar → Notlar → Nextcloud API** bölümüne sunucu adresini, kullanıcı adını ve uygulama parolasını gir.

Quick Notes yazmadan önce notun sürümünü denetler. Not bu arada başka bir cihazda değiştiyse üzerine yazmaz, metnin pencerede kalır.

## Kısayollar

| Tuş | İşlev |
| --- | --- |
| **Ctrl+Alt+N** | Pencereyi her yerden açar |
| **Enter** veya **Ctrl+S** | Kaydedip gizler |
| **Shift+Enter** | Yeni satıra geçer, listeyi sürdürür |
| **Esc** | Metni koruyarak gizler |
| **Ctrl+K** | Not seçer ya da oluşturur |
| **Ctrl+1** … **Ctrl+9** | Son notlara geçer |
| **Ctrl+Shift+Z** | Son kaydı geri alır |
| **Ctrl+B**, **Ctrl+I**, **Ctrl+L** | Kalın, italik, onay kutusu |
| **Ctrl+Artı**, **Ctrl+Eksi**, **Ctrl+0** | Yazı boyutu |
| **Ctrl+O** | Notlarını açar |
| **Ctrl+,** | Ayarlar |

Açma kısayolunu değiştirebilirsin. Enter'ı yeni satır için kullanmak istersen kaydetme tuşunu **Ctrl+Enter** yap.

## Komut satırı

```sh
uv run main.py --add "Süt al"
uv run main.py --add "Teslim tarihini sor" --note "İş/Toplantı"
uv run main.py --settings
uv run main.py --quit
```

`--add`, metni açık olan uygulamaya verir. Uygulama kapalıysa önce arka planda başlatır.

## Gizlilik ve güvenlik

Quick Notes'ta hesap, telemetri veya reklam yok. Yalnızca adresini girdiğin Nextcloud sunucusuna, doğrulanmış HTTPS üzerinden bağlanır.

Uygulama parolan ayar dosyasına yazılmaz. Windows Kimlik Bilgisi Yöneticisi'nde veya Linux'taki parola kasanda saklanır. Ayarlar, taslaklar ve bağlantı bekleyen kayıtlar `%LOCALAPPDATA%\Quick Notes` ya da `~/.local/share/Quick Notes` içinde şifrelenmeden durur. Taslakları kapatabilirsin.

Güvenlik sorunlarını lütfen [özel olarak](SECURITY.md) bildir.

## Katkıda bulun

Hata bildirimlerine, fikirlere ve çevirilere açığız. Projeyi kurmayı ve yeni dil eklemeyi [CONTRIBUTING.md](CONTRIBUTING.md) anlatıyor.

## Lisans

[MIT](LICENSE)
