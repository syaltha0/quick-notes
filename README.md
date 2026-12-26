# Quick Note

Windows ve CachyOS için Türkçe hızlı not kutusu. Bir kısayolla yazmaya başla, Enter ile kaydet. Yeni metin seçtiğin notun sonuna eklenir. İki kayıt arasında bir boş satır kalır.

## Kullanım

- **Ctrl+Alt+N** pencereyi açar. Windows'ta kısayolu ayarlardan, Linux'ta masaüstü ortamından değiştirebilirsin.
- **Ctrl+K** veya sol alttaki not adı, klasördeki notları listeler. Adı yazıp ok tuşları ve Enter ile seç. **Seçimi varsayılan yap** kapalıysa kayıt sonrası önceki varsayılana dönülür.
- **Enter** kaydeder ve kutuyu gizler. **Shift+Enter** yeni satır açar. Ayarlardan kaydetme tuşunu **Ctrl+Enter** yapabilirsin. **Ctrl+S** de kaydeder.
- **Esc** veya çarpı taslağı gizler. Sonraki açılışta yazmaya devam edebilirsin. Metni silip Esc ile boş taslağı kaldırabilirsin.
- **Ayarlar → Genel → Notun başına ekle** her kaydın üstüne saati veya tarih ve saati yazar. Başlangıçta kapalıdır.
- **Ctrl+,** ayarları açar. **Ctrl+O** yerel klasörü veya tarayıcıda Nextcloud Notes'u açar. **Ctrl+Q** uygulamadan çıkar. Tepsi simgesine sağ tıklayarak da bu işlemlere ulaşabilirsin.

## Masaüstü istemcisi olmadan Nextcloud

1. Sunucuda Nextcloud Notes etkin olmalı. Nextcloud web arayüzünde **Kişisel ayarlar → Güvenlik** bölümünden Quick Note için ayrı bir uygulama parolası oluştur.
2. Quick Note içinde **Ayarlar → Notlar → Nextcloud API** yolunu aç. HTTPS sunucu adresini, kullanıcı adını ve uygulama parolasını gir. Alt dizin kullanıyorsan onu da ekle. Örneğin `https://bulut.ornek.com/nextcloud` yazabilirsin.
3. **Bağlantıyı sına** ile not listesini getir. Varsayılan notu seç veya adını yazıp **Uygula** düğmesine bas. Eksik not ilk kayıtta oluşturulur. **Ctrl+K** ile sunucudan başka bir not seçebilirsin.

Bu modda bağlantı gerekir. Windows Kimlik Bilgisi Yöneticisi veya Linux'ta Secret Service parolayı tutar. Parola ayar dosyasına yazılmaz. Kayıtlı hesabı yeniden kullanmak için parola alanını boş bırak. Erişimi iptal etmek için Nextcloud'daki uygulama parolasını sil.

Uygulama [Nextcloud Notes API](https://github.com/nextcloud/notes/blob/main/docs/api/v1.md) üzerinden hedef notu okuyup sürümünü denetleyerek günceller. API 1.2 veya üstü gerekir. Çakışmada veya kesintide metin kutuda kalır. Kayıt doğrulanamadıysa tekrar göndermeden önce sunucuyu kontrol et. Uygulama kendiliğinden tekrar göndermez.

## Yerel klasör ve diğer eşitleme istemcileri

İlk kayıt için varsayılan dosya `Hızlı Notlar.md`. Uygulama önce ev dizinindeki `Nextcloud/Notlar` klasörünü arar. Nextcloud dizini var ama Notlar yoksa `Nextcloud/Notes`, Nextcloud dizini de yoksa `Quick Notes` kullanılır.

**Ayarlar → Notlar → Yerel klasör** bölümünde eşitlenen klasörü ve varsayılan notu seç. Yeni bir not için adını yaz. Uzantı yazmazsan uygulama `.md` ekler. Alt klasörlerdeki UTF-8 biçimli `.md`, `.txt`, `.markdown` ve `.note` dosyaları listelenir. Klasör değiştirmek önceki notları taşımaz.

Quick Note dosyayı bilgisayarda kaydeder. Sunucuya yüklemeyi Nextcloud veya seçtiğin eşitleme istemcisi yapar. Quick Note parola istemez. Nextcloud Notes uygulamasında görünmesi için aynı not klasörünü ve desteklenen dosya uzantısını seç. Çevrimdışı kullanım için not klasörünü cihazda her zaman kullanılabilir yap. Aynı notu iki cihazda eşitleme tamamlanmadan düzenlemek çakışma oluşturabilir. Kayıt hatasında metin kutuda kalır.

Taslak ve ayarlar bu cihazda düz metin olarak saklanır. Windows'ta `%LOCALAPPDATA%\Quick Note`, Linux'ta varsayılan olarak `~/.local/share/Quick Note` kullanılır. Ayarlardan taslak kaydını kapatabilirsin.

## Windows

Paketin tamamını aynı klasörde tutup `QuickNote.exe` dosyasını aç. Oturum açılışında otomatik çalışması için **Ayarlar → Genel → Oturum açıldığında arka planda başlat** seçeneğini işaretle. Paketi taşımadan önce bu seçeneği kapat. Yeni konumunda tekrar açabilirsin.

## CachyOS

Arşivi çıkardıktan sonra dosyaların olduğu klasörde şu komutları çalıştır.

```sh
sudo pacman -S --needed pyside6 libsecret
python install_linux.py
```

Kurucu uygulamayı kullanıcı dizinindeki `~/.local/share/quick-note` altına kopyalar, uygulama menüsüne Quick Note ekler ve varsa `XDG_DATA_HOME` değerini kullanır. Kurucuyu normal kullanıcı olarak çalıştır. API modu için `secret-tool` ve açık bir Secret Service uyumlu parola kasası gerekir. Yerel klasör modunda parola kasası gerekmez.

KDE Plasma'da **Sistem Ayarları → Klavye → Kısayollar** bölümünde Quick Note için **Ctrl+Alt+N** atamasını kontrol et. Listede yoksa **Yeni ekle → Uygulama** ile Quick Note'u seçip kısayolu ata. Diğer masaüstlerinde aynı başlatıcıya veya `python3 "$HOME/.local/share/quick-note/main.py"` komutuna bir kısayol ata. Wayland'da pencerenin konumunu ve odağı masaüstü yönetir. Kısayol uygulama kapalıysa başlatır, açıksa var olan pencereyi çağırır.

## Geliştirme

Python 3.11 veya üstü ve uv ile proje kökünde çalıştır.

```sh
uv sync --locked
uv run main.py
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run ty check
```

Windows paketi için `uv run build_windows.py` komutu `dist/QuickNote` dizinini yeniden oluşturur. Önce çalışan paketi tepsi menüsünden kapat.
