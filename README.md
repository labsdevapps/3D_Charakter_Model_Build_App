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
- **Sağ:** Özellikler paneli (Boy, El pozu: Rahat / Yumruk / Açık)
- **Alt:** Hareket (Yürü, Koş, Otur; tekrar basınca boşta)

## Model kalite hedefleri (kontrol listesi)

**İskelet ve hiyerarşi**
- [x] Tek kök kemik (`Root → Hips`)
- [x] El ve parmak kemikleri: her elde 20 kemik, 3 boğumlu parmaklar (aşağıda)
- [x] Ayak parmağı kemikleri: her ayakta 19 kemik, 5 parmak (aşağıda)
- [x] Kuru kafa + çene eklemi: `Head → Skull → Jaw → JawTip` (konuşma/çene animasyonu için, aşağıda)
- [x] Gövde kemikleri: 24 omur, 12 çift kaburga, kıkırdaklar, göğüs kemiği (aşağıda)
- [x] Kalça kemikleri: sakrum, kuyruk sokumu, iki kalça kemiği (aşağıda)
- [ ] Kol ve bacak kemikleri gerçek kemik meshi olarak (şu an ince çubuk, bkz. Sıradakiler)
- [x] Pivot ayak tabanında, ölçek/rotasyon uygulanmış, +Y yukarı, +Z ileri
- [ ] Mixamo/Humanoid uyumlu kemik isimleri (retarget için)
- [ ] T veya A bind pose (şu an kollar aşağı sarkık)
- [x] Bone socket (El, Kafa) ile nesne bağlama mümkün

**Skinning ve mesh**
- [x] Vertex başına en fazla 4 kemik etkisi
- [x] Parmak eklemlerinde yumuşak skinning (knuckle / PIP / DIP geçişleri)
- [x] Ayakkabı burnunda top eğilmesi (ayak parmakları 1. kemiğine yumuşak geçiş)
- [ ] Vücut eklemlerinde yumuşak skinning (eklemlerde yeterli kenar halkası olan mesh gerekir)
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

1. **İskelet** (devam ediyor): kafa, parmaklar, gövde ve kalça tamam; kollar ve bacaklar sırada (aşağıdaki **Sıradakiler**)
2. **Baz gövde:** kıyafetsiz nötr manken, eklem çevresinde halkalar, yumuşak skinning, T/A pose
3. **Elbise katmanları:** bedene oturan ayrı parçalar, aç/kapa
4. **Eksik animasyonlar:** Jump, Crouch, Turn, Interact, Hasar, Death
5. **Model doğrulama ekranı:** yukarıdaki listeyi uygulama içinde otomatik kontrol et
6. **Özelleştirme:** beden oranları, renkler, saç ve kıyafet çeşitleri
7. **Dışa aktarma:** seçimlerle `.glb` kaydet
8. **Yayın:** ikon, imza, release APK

## El ve parmak kemikleri

Her elde 20 kemik, doğrudan `Hand_L` / `Hand_R` altında (Mixamo gibi metakarpal kemiği yok):

```
Hand_L
 ├─ Thumb1_L  → Thumb2_L  → Thumb3_L  → ThumbTip_L      (CMC → MCP → IP → uç)
 ├─ Index1_L  → Index2_L  → Index3_L  → IndexTip_L      (MCP → PIP → DIP → uç)
 ├─ Middle…_L   Ring…_L   Pinky…_L                       (aynı yapı)
Hand_R  (aynı, ayna)
```

- Toplam 58 kemik (18 vücut + 40 el). `…Tip` kemikleri ağırlıksızdır; son boğumun yönünü/boyunu belirler,
  Blender/Unity'ye aktarımda son kemiğin kuyruğu olur, yüzük/eldiven gibi nesneler için bağlama noktasıdır.
- Eklem noktaları elle yazılmadı: araç, el mesh'indeki parmak tüplerinin halkalarından okur.
- Eğilme: kemiğin yerel **Z ekseni** (bind rotasyonları birimdir, vücut iskeletiyle aynı kural). Sol el −Z, sağ el +Z yönünde kıvrılır.
- Skinning: knuckle, PIP ve DIP bölgelerinde iki kemik arasında smoothstep geçiş; tırnaklar son boğuma bağlı.
  Vertex başına en fazla 2 kemik, ağırlık toplamı tam 1.
- Doğrulama: Khronos glTF Validator 0 hata; dinlenme pozunda mesh sapması < 1e-6 m; three.js ile bağımsız
  CPU skinning sonuçları birebir aynı; sol/sağ el simetrik.

Modeli yeniden üretmek (Termux'ta repo kökünden):

```
sh tools/build_model.sh     # model_original.glb → Root → parmaklar → ayak parmakları → kuru kafa/çene → gövde → kalça → model.glb
                            # (numpy gerekir; Termux: pkg install python-numpy)
```

## Ayak parmağı kemikleri

Her ayakta 19 kemik, doğrudan `Foot_L` / `Foot_R` altında (ToeBase yok):

```
Foot_L
 ├─ BigToe1_L    → BigToe2_L    → BigToeTip_L                    (MCP → IP → uç)
 ├─ SecondToe1_L → SecondToe2_L → SecondToe3_L → SecondToeTip_L  (MCP → PIP → DIP → uç)
 ├─ ThirdToe…_L   FourthToe…_L   LittleToe…_L                    (aynı yapı)
Foot_R  (aynı, ayna)
```

- Toplam 96 kemik (18 vücut + 40 el + 38 ayak). Başparmakta 2 falanks, diğerlerinde 3 (anatomik); `…Tip` ağırlıksız uç kemiğidir.
- Modelde çıplak ayak yok, ayaklar yalnızca ayakkabı mesh'i. Eklem yerleri bu yüzden mesh'ten okunmaz,
  ayakkabı burnuna (z = 0.09..0.21) göre sabit ölçülerle `tools/add_toes.py` içinde tanımlıdır.
- Skinning: ayakkabının ön kısmı (top çizgisi z ≈ 0.10) iki komsu parmağın **1. kemiğine** yumuşak geçişle bağlıdır
  (vertex başına en fazla 3 kemik: Foot + 2 parmak). 2./3. falanks mesh'e ağırlık taşımaz (ayakkabı burnu sert kapaktır);
  çıplak ayak mesh'i gelince parmak başına ağırlık eklenir.
- Ayakkabının düz yüzleri (6 dörtgen / ayak) eğilebilsin diye 3 kez 1→4 bölünür (ortak orta noktalar, çatlak yok).
- Eğilme: kemiğin yerel **X ekseni**; + değer aşağı kıvırır, − değer yukarı kaldırır (iki ayak aynı işaret).
- Arayüz: sağ panelde **Ayak parmakları** (Rahat / Yukarı / Kıvır) test düğmeleri.

## Kuru kafa ve çene eklemi

Kafatası ve alt çene görünür bir kuru kafa olarak modele eklendi; çene gerçek bir eklemle açılıp kapanır.
İleride karakteri konuşturmak için hazırlandı.

```
Head
 └─ Skull            kafatası merkezi (kafatası + üst diş buna bağlı)
     └─ Jaw          çene eklemi (TMJ) — alt çene + alt diş %100 buna bağlı
         └─ JawTip   çene ucu (çene kemiğinin kuyruğu / nesne bağlama noktası)
```

- Toplam 99 kemik (96 + 3). Bind pozunda rotasyonlar birimdir, diğer kemiklerle aynı kural.
- **Çene açılması:** `Jaw` kemiğinin yerel **X ekseni**, + değer çeneyi açar (doğal aralık 0..25°). Çene kemiği sert bağlıdır
  (yumuşak skinning yok); dudak/yanak gibi yumuşak doku henüz yok, çünkü gövde şablonunda çıplak kafa mesh'i yok.
- Mesh: 4 parça (kafatası, üst diş, alt çene, alt diş), `bone` / `teeth` malzemeleriyle; toplam ≈ 56 bin üçgen.
  `tools/make_skull.py` (SDF + marching cubes, scikit-image ister) mesh'i `tools/skull_parts.npz`'ye yazar;
  `tools/add_skull.py` bunu kemiklere bağlar (yalnız numpy ister).
- Arayüz: kuru kafa iskeletin parçasıdır, **İskelet** katmanıyla birlikte açılıp kapanır. Tüm kemikler (kafatası, çene, omurga, kol,
  bacak, el, ayak) aynı kemik rengiyle çizilir. Sağ panelde **Çene** (Kapalı / Açık / Konuş + kaydırıcı).
  Konuş düğmesi sadece çene eklemini test eder (hece ritmiyle açıp kapar), ses senkronu henüz yok.

## Gövde kemikleri

Omurga, kaburga kafesi ve göğüs kemiği gerçek kemik meshi olarak eklendi. **Yeni kemik (bone) eklenmedi**: mesh mevcut
`Hips / Spine / Chest / Neck / Head` kemiklerine skinlenir, böylece Yürü, Koş, Otur animasyonları aynen çalışır.

- **Omurga (24 omur):** C1 atlas (halka + yan kütleler), C2 aksis (gövde + dens), C3–C7, T1–T12, L1–L5. Her omurda gövde, omur kemeri,
  dikensi çıkıntı ve enine çıkıntılar var; sırt kifozu, boyun ve bel lordozu omurga hattında modellenmiştir.
- **Kaburgalar (12 çift):** omur başı ve boynundan başlayıp elips yayıyla öne doğru iner. 1–7 kıkırdakla göğüs kemiğine, 8–10 kıkırdakla
  bir üstteki kıkırdağa (kaburga yayı), 11–12 serbest uçludur.
- **Göğüs kemiği:** manubrium, gövde ve ksifoid tek levha (loft); öne doğru eğik (z 0.074 … 0.092).
- **Skinning (sert, yumuşak geçişsiz):** her omur tek parça sert kemiktir; ağırlığı yüksekliğine göre iki komşu kemik arasında
  (Hips – Spine – Chest – Neck – Head) doğrusal değişir, omurga gövdeyle birlikte kıvrılır ama omur şekli bozulmaz.
  Kaburga, kıkırdak ve göğüs kemiği %100 `Chest`.
- Mesh ≈ 30,7 bin vertex / 56,9 bin üçgen, `bone` malzemesi (kuru kafayla aynı renk). `tools/add_torso.py` yalnız numpy ister;
  `add_skull.py`'den **sonra** çalışmalıdır. `--check` bayrağı gövdeyi gömlek şablonuna karşı ölçer (PC'de hızlı, telefonda çok yavaş, varsayılan kapalı).

## Kalça kemikleri

- **Sakrum + kuyruk sokumu:** L5'in altına oturan üçgen sakrum (yan kanatçıklar ve arkada sakral çıkıntılar) ve kıvrılan koksiks.
- **Kalça kemikleri (sağ/sol ayna):** iliyum kanadı (kalça çukuruna doğru daralan yelpaze), kalça eklemi çukuru (asetabulum),
  kasık ve oturma kemikleri, aralarında obturator deliği; ortada kasık birleşimi.
- Hepsi %100 `Hips` kemiğine bağlı (tek sert parça; bacaklar pelvis çukurunda döner). Çukur merkezi `UpperLeg` ekleminin üstünde (x = ±0.095, y = 0.95).
- ≈ 5,1 bin vertex / 9,1 bin üçgen. `tools/add_pelvis.py`, `add_torso.py`'den sonra çalışır.
- Stilize ama tanınır bir pelvis; anatomik birebir değil.

## Arayüzde gövde ve kalça

Gövde ve kalça artık mesh olarak göründüğü için `Hips`, `Spine`, `Chest`, `Neck` kemiklerinin küreleri ve bunları birbirine bağlayan
çubuklar (ayrıca `Hips → UpperLeg`) çizilmez. Kol, bacak ve parmaklar mesh'e kadar ince çubuk ve küre olarak gösterilir.

## Sıradakiler (iskelet)

Sıra, görünür etkisine göre. Her tur bir zip, Termux'ta test, sonra push.

| # | Adım | İçerik | Durum |
|---|---|---|---|
| 1 | Gövde | omurlar, kaburga kafesi, göğüs kemiği | ✅ Tamam |
| 2 | Kalça | sakrum, kuyruk sokumu, kalça kemikleri | ✅ Tamam |
| 3 | **Kollar** | köprücük, kürek kemiği, humerus (pazı), radius + ulna (ön kol), bilek kemikleri, el tarağı (metakarpal) | ⏭ Sıradaki |
| 4 | Bacaklar | femur (uyluk), diz kapağı, tibia + fibula (kaval/baldır), bilek kemikleri, ayak tarağı (metatars) | ⬜ |
| 5 | Parmaklar | şu anki ince çubukları gerçek falanks kemiklerine çevirmek (el + ayak) | ⬜ |
| 6 | Son rötuş | kemik uçlarını şişkin eklem başlarına benzetmek, oran ve renk ayarı, gövde oranlarını (kaburga kafesi biraz üçgen duruyor) düzeltmek | ⬜ |

Tasarım kararları (3–6 için):

- Yöntem aynı: kodla şekil üretme (numpy), her kemik `bone` malzemesiyle, mevcut kemiklere skinlenir.
- Mevcut animasyonlar bozulmasın diye **yeni kemikler eskilerin altına** eklenir (örn. `LowerArm` altında radius/ulna).
  Radius ve ulna dönüş yönünde birlikte hareket eder.
- Köprücük ve kürek kemiği `Chest`'e, humerus `UpperArm`'a, ön kol kemikleri `LowerArm`'a, el tarağı `Hand`'e bağlanır.
- Sonuç stilize ama tanınır bir iskelet olur; çizimdeki anatomik ayrıntıların hepsi birebir olmaz.

## Şu anki durum

Mevcut `model.glb` bir **başlangıç şablonu**dur: kafa/eller ten mesh'i, gövde-bacak-ayak giysi parçaları. Çıplak gövde yoktur; **Beden** düğmesi bu yüzden nötr gri manken olarak gösterir. Gerçek baz gövde, iskelet bittikten sonra (Yol haritası 2. madde) üretilecek.

## Proje yapısı

```
app/src/main/assets/www/index.html   Arayüz ve sahne (three.js)
app/src/main/assets/www/model.glb    Karakter modeli
app/src/main/assets/www/lib/         Gömülü three.js (çevrimdışı)
app/src/main/java/.../MainActivity   WebView (WebViewAssetLoader)
tools/fix_model.py                   GLB aracı (tek kök kemik; SMOOTH=1 deneysel)
tools/add_fingers.py                 GLB aracı (el/parmak kemikleri + skinning)
tools/add_toes.py                    GLB aracı (ayak parmağı kemikleri + ayakkabı skinning)
tools/add_skull.py                    GLB aracı (kuru kafa + çene kemikleri, skull_parts.npz'yi bağlar)
tools/add_torso.py                   GLB aracı (omurga, kaburga, kıkırdak, göğüs kemiği; mevcut kemiklere skinler)
tools/add_pelvis.py                  GLB aracı (sakrum, kuyruk sokumu, kalça kemikleri; %100 Hips)
tools/make_skull.py                  Kuru kafa mesh'ini üretir (isteğe bağlı, scikit-image ister)
tools/skull_parts.npz                Hazır kuru kafa mesh'i
tools/build_model.sh                 Hepsini sırayla çalıştırır, model.glb üretir
tools/model_original.glb             Orijinal şablon model
.github/workflows/build.yml          Debug APK derleme
```

## APK üretimi

GitHub → **Actions** → *Build Debug APK* → **Artifacts** → `CharacterBuilder-debug-apk`

Her `main` push'unda otomatik çalışır.
