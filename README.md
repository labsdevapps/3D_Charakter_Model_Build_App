# 3D Character Forge

> **Nihai hedef:** Telefonda çalışan, kemik tabanlı (rigged) gerçekçi insan karakterleri gösteren, animasyonlayan ve oyun motorlarına uyumlu `.glb` olarak dışa aktaran bir karakter aracı.

Şu an: Android (WebView + three.js) uygulaması. GitHub Actions ile debug APK üretilir.

---

## Şu anki durum

- **Modeller:** Erkek ve kadın, kemikli (skinned) tam vücut modeli (`body_models/male_animated.glb`, `female_animated.glb`).
- **Hareketler:** 83 hareketlik kütüphane (Idle, Walk, Run, Sit, Jump, Crouch, Turn, Wave, Death vb.). Uygulamada kategoriye göre listelenir; oynat/duraklat, döngü ve hız (0,25x–2x) ayarı vardır.
- **Dışa aktarma:** Seçili model, 83 hareketiyle birlikte `.glb` olarak kaydedilir (`erkek/kadın_animated.glb`).
- **Arayüz:** Sürükle = döndür, iki parmak = yakınlaştır, "Kamerayı sıfırla" düğmesi.

## Animasyonlar nasıl üretiliyor?

Hareketler `tools/character.glb` içindeki kaynak iskelette (Hips, Spine, UpperArm_L … gibi adlar, kollar aşağıda, bacaklar dikey) tutulur. Modeller ise farklı bir iskelet kullanır (MakeHuman: `root`, `spine01–05`, `upperarm01.L` …, A-pose). `tools/retarget_anims.py` bu ikisini bağlar:

1. **Duruş hizalama:** Modelin A-pose'u kaynağın duruşuna getirilir (kollar, bacaklar, eller, ayaklar). Bu yapılmazsa her hareketin üstüne "zombi kolları" biner.
2. **Retarget:** 83 klibin dönüş (rotation) ve kalça konumu (translation) kanalları hedef kemiklere aktarılır. Gövde, boyun ve uzuvlarda dönüş ağırlıklarla kemikler arasında paylaştırılır.
3. **Küçültme:** Gereksiz anahtar kareler atılır, ağırlıklar (WEIGHTS) ve UV'ler küçük veri tipine çevrilir, kullanılmayan veri silinir. Dosya başına ≈ 5 MB.

Çalıştırmak (repo kökünden, yalnızca standart Python ister):

```
python3 tools/retarget_anims.py
```

Girdi: `tools/character.glb` (hareketler) ve `tools/body_models/male.glb`, `female.glb` (çıplak modeller). Çıktı: `app/src/main/assets/www/body_models/*_animated.glb`. GitHub Actions her derlemede bu adımı otomatik çalıştırır.

Bilinen sınırlar:
- Parmaklar ve ayak parmakları animasyonlanmaz, duruşta kalır.
- Yere yakın hareketler (Crawl, Prone, KneelWalk) kaynak animasyonda eğilme olarak yazılmış; yere yatmaz.
- Hareketler yerinde (in-place) oynar.

## Proje yapısı

```
app/src/main/assets/www/index.html           Arayüz, sahne ve hareket oynatıcı (three.js)
app/src/main/assets/www/body_models/         male_animated.glb, female_animated.glb (uygulamanın yüklediği modeller)
app/src/main/assets/www/lib/                 Gömülü three.js (çevrimdışı)
app/src/main/java/.../MainActivity           WebView (WebViewAssetLoader)
tools/retarget_anims.py                      Hareketleri modellere aktarır (yukarıya bak)
tools/character.glb                          Hareket kaynağı (83 klip)
tools/body_models/                           Çıplak model kaynakları (male.glb, female.glb) ve SOURCES.txt
.github/workflows/build.yml                  Retarget + debug APK derleme
```

`tools/` altındaki diğer betikler (`fix_model.py`, `add_fingers.py`, `add_toes.py`, `build_model.sh` vb.) eski iskelet-modeli hattına aittir ve artık kullanılmaz.

## APK üretimi

GitHub → **Actions** → *Build Debug APK* → **Artifacts** → `CharacterBuilder-debug-apk`

Her `main` push'unda otomatik çalışır.

## Yol haritası

- [x] Erkek / kadın model ve 83 hareket
- [x] Dinlenme duruşu hizalama (A-pose → kaynak iskelet)
- [x] Hareketli `.glb` dışa aktarma
- [ ] Parmak ve ayak parmağı animasyonları
- [ ] Yere yatma hareketleri (Crawl, Prone) için yeniden yazılmış animasyonlar
- [ ] Kişiselleştirme (saç, kıyafet, cilt) ve model özelleştirme
- [ ] Yayın: ikon, imza, release APK
