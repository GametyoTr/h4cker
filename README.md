# İstanbul Sokakları

İstanbul'dan ilham alan özgün bir 3D mobil açık dünya oyun prototipi. Godot 4.8 ile
oluşturulmuştur; şehir, araçlar, karakterler ve arayüz ilk sürümde motorun yerleşik
3D şekilleriyle üretildiğinden ayrıca asset indirmeden çalışır.

## Oynanış

- **Ana menü:** Yeni oyun, devam et, çok oyunculu bilgilendirmesi, garaj, ayarlar ve çıkış.
- **Şehir:** Gün batımı ışığı, kıyı yolu, kurgusal mahalleler, tarihi siluetler ve hareketli trafik.
- **Karakter:** Üç başlangıç karakterinden birini seç; yaya dolaş, koşu hamlesi kullan.
- **Araç:** Aracın yanına gidip `ETKİLEŞ` ile bin; aynı düğmeyle in. Joystick/WASD ile sür,
  araçtayken `DASH / KORNA` düğmesi kornayı çalar.
- **Görev:** İşaretli hedefe git ve etkileşim düğmesiyle tamamla. Görev ödülü ve konum yerel
  kayda yazılır.
- **Telefon / duraklatma:** Harita, görev, envanter, telefon ve kayıt ekranları.
- **Kontroller:** Android'de sol sanal joystick ve sağ aksiyon düğmeleri; masaüstünde WASD,
  ok tuşları, `E` (etkileşim) ve `Esc` (duraklat).

Bu, küçük ve oynanabilir bir ilk prototiptir; çevrimiçi çok oyunculu, ses tasarımı,
gerçekçi araç fiziği ve büyük ölçekli içerik henüz dahil değildir.

## Masaüstünde çalıştırma

Godot **4.8 stable** ile `project.godot` dosyasını aç ve `F6`/`F5` ile çalıştır.

## Android APK

`export_presets.cfg` içinde Android ARM64 debug APK ayarı bulunur. Android export için
Godot 4.8 export templates, JDK 17 ve Android SDK/NDK gereklidir:

```sh
godot --headless --editor --path . --quit
godot --headless --path . --export-debug Android bin/istanbul-sokaklari.apk
```

GitHub Actions, `main` dalına gönderimde veya elle çalıştırıldığında APK'yi oluşturup
`istanbul-sokaklari-apk` adlı artefakt olarak yükler. Minimum Android API 28 olarak
ayarlanmıştır. APK boyutu ve gerçek cihaz performansı build tamamlanınca ölçülmelidir;
cihazda doğrulanmayan işlevler doğrulanmış olarak sunulmamalıdır.
