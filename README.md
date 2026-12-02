# 3D Karakter Model Build App

Android (WebView + three.js) uygulaması. `model.glb` karakterini gösterir.

- Sol: 3D sahne (sürükle = döndür, iki parmak = yakınlaştır)
- Sağ: **Özellikler** (ten, saç, gömlek, pantolon, ayakkabı rengi, boy)
- Alt: **Hareket** (Yürü, Koş, Otur) — aynı butona tekrar basınca boşta

Modeli değiştirmek için: `app/src/main/assets/www/model.glb`

APK: GitHub → Actions → "Build Debug APK" → Artifacts → `CharacterBuilder-debug-apk`

## Model araci
`tools/fix_model.py girdi.glb cikti.glb` → tek kok kemik (`Root`) ekler.
`SMOOTH=1` ile deneysel yumusak skinning (mesh'te eklem halkasi yoksa ucgenleri gerer).
Orijinal model: `tools/model_original.glb`
