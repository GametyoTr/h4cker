# GhostShell

Android için yatay ekranlı yerel ağ durumu ve kamera önizleme aracı.

- Yatay, bölmeli arayüz; tarama durumu ve okunabilir işlem günlüğü.
- Kullanıcı izni alındıktan sonra cihazın kendi kamerasını açıp kapatma.
- Yerel ağdaki cihazlar için ping/port durumu, ağ geçidi kontrolü ve JSON raporu.
- Tarama yalnızca kullanıcının bağlı olduğu yerel `/24` ağ aralığında çalışır.

Uygulama ağda bulunan IP kameraları otomatik açmaz. Yalnızca izin verilen yerel
kamera önizlemesi sunar; ağ taraması kamera görüntüsüne erişim sağlamaz.
