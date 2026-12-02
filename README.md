# 3D Character Forge

> **Nihai hedef:** Gerçekçi bir **3D Character Forge**, yani telefonda çalışan, kemik tabanlı (rigged) gerçekçi insan karakterleri üreten, özelleştiren, animasyonlayan ve oyun motorlarına uyumlu `.glb` olarak dışa aktaran bir karakter üretim aracı.

Şu an: Android (WebView + three.js) uygulaması. GitHub Actions ile debug APK üretilir.

---

## Vizyon

Tek bir akış:

**İskelet → Beden → Elbise → Animasyon → Dışa aktarma**

| Katman | Amaç |
|---|---|
| **İskelet** | Standart, tek kökenli, retarget'e uygun kemik yapısı |
| **Beden** | Kıyafetsiz, nötr, gerçekçi oranlı baz gövde (manken); boy, omuz, kol/bacak gibi oran ayarları |
| **Elbise** | Bedenin üstüne ayrı katmanlar olarak giyilen parçalar (gömlek, pantolon, ayakkabı, ...) |
| **Animasyon** | Idle, Walk, Run, Sit, Jump, Crouch, Turn, Interact, Hasar, Death |
| **Çıktı** | Seçimlerle birlikte özelleştirilmiş `.glb` dışa aktarma |

## Ekran düzeni

- **Sol:** katman düğmeleri (İskelet / Beden / Elbise), bağımsız açılıp kapanır
- **Orta:** 3D sahne (sürükle = döndür, iki parmak = yakınlaştır)
- **Sağ:** Özellikler paneli (şimdilik Boy)
- **Alt:** Hareket (Yürü, Koş, Otur; tekrar basınca boşta)

## Model kalite hedefleri (kontrol listesi)

**İskelet ve hiyerarşi**
- [x] Tek kök kemik (`Root → Hips`)
- [x] Pivot ayak tabanında, ölçek/rotasyon uygulanmış, +Y yukarı, +Z ileri
- [ ] Mixamo/Humanoid uyumlu kemik isimleri (retarget için)
- [ ] T veya A bind pose (şu an kollar aşağı sarkık)
- [x] Bone socket (El, Kafa) ile nesne bağlama mümkün

**Skinning ve mesh**
- [x] Vertex başına en fazla 4 kemik etkisi
- [ ] Yumuşak skinning (eklemlerde yeterli kenar halkası olan mesh gerekir)
- [ ] Gerçek, kıyafetsiz baz gövde mesh'i (şu an gövde/bacak/ayak yalnızca giysi parçası)
- [ ] Morph target (yüz ifadeleri)
- [x] Frustum culling güvenliği

**Animasyon seti**
- [x] Idle, Walk, Run
- [~] Sit (şu an kodla üretiliyor, GLB içinde değil)
- [ ] Jump (başlangıç / havada / iniş), Crouch, Turn
- [ ] Interact / Pick Up, Use / Eat / Drink, Attack / Push / Hit
- [ ] Take Damage, Death (LoopOnce + clampWhenFinished)

**Çalışma zamanı**
- [x] In-place animasyon, geçişlerde crossfade
- [ ] Katmanlı animasyon (alt/üst vücut ayrı)
- [ ] LookAt, Foot IK
- [ ] Skeleton clone ile çoklu karakter

**Materyal ve performans**
- [x] PBR materyaller, gölge uyumu
- [ ] Tek mesh + tek texture atlas (draw call optimizasyonu)

## Yol haritası

1. **İskelet** ✔ görünür ve animasyonla birlikte test edilebilir
2. **Baz gövde:** kıyafetsiz nötr manken, eklem çevresinde halkalar, yumuşak skinning, T/A pose
3. **Elbise katmanları:** bedene oturan ayrı parçalar, aç/kapa
4. **Eksik animasyonlar:** Jump, Crouch, Turn, Interact, Hasar, Death
5. **Model doğrulama ekranı:** yukarıdaki listeyi uygulama içinde otomatik kontrol et
6. **Özelleştirme:** beden oranları, renkler, saç ve kıyafet çeşitleri
7. **Dışa aktarma:** seçimlerle `.glb` kaydet
8. **Yayın:** ikon, imza, release APK

## Şu anki durum

Mevcut `model.glb` bir **başlangıç şablonu**dur: kafa/eller ten mesh'i, gövde-bacak-ayak giysi parçaları. Çıplak gövde yoktur; **Beden** düğmesi bu yüzden nötr gri manken olarak gösterir. Gerçek baz gövde 2. adımda üretilecek.

## Proje yapısı

```
app/src/main/assets/www/index.html   Arayüz ve sahne (three.js)
app/src/main/assets/www/model.glb    Karakter modeli
app/src/main/assets/www/lib/         Gömülü three.js (çevrimdışı)
app/src/main/java/.../MainActivity   WebView (WebViewAssetLoader)
tools/fix_model.py                   GLB aracı (tek kök kemik; SMOOTH=1 deneysel)
tools/model_original.glb             Orijinal şablon model
.github/workflows/build.yml          Debug APK derleme
```

## APK üretimi

GitHub → **Actions** → *Build Debug APK* → **Artifacts** → `CharacterBuilder-debug-apk`

Her `main` push'unda otomatik çalışır.
