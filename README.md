# Labibah — ejen posting automatik ahmadsabri.org

Labibah membuat posting **3 kali sehari (7:00 pagi, 1:00 tengah hari, 7:00 malam waktu Malaysia)**
ke **Threads dan Instagram**, menggilirkan label:

Hadis → Akhlak → Kepimpinan → Psikologi → Budaya Organisasi → Komunikasi → (ulang)

Satu pusingan penuh = 2 hari. Setiap posting = tajuk + ringkasan pembukaan artikel + pautan.

| Platform | Kandungan | Gambar |
|---|---|---|
| Threads | Tajuk + ringkasan (≤500 aksara) + pautan + hashtag | Pratonton pautan |
| Instagram | Tajuk + ringkasan panjang + pautan + hashtag | Poster asal artikel; jika tiada, kad gambar dijana automatik |

Artikel yang sudah diposting direkodkan dalam `state.json` supaya tidak berulang
(termasuk artikel yang ada beberapa label). Bila semua artikel satu label habis, pusingan baharu bermula.

---

## Langkah pemasangan (sekali sahaja, ~30–45 minit)

### 1. Repositori GitHub
1. Log masuk / daftar di github.com.
2. Cipta repositori baharu, contoh `labibah` (Public atau Private — kedua-duanya boleh;
   kad gambar sandaran untuk Instagram hanya boleh dibaca jika repo **Public**).
3. Muat naik semua fail dalam folder ini (termasuk folder `.github/workflows`).
4. **Settings → Actions → General → Workflow permissions → Read and write permissions.**

### 2. Threads (Meta)
1. developers.facebook.com → **Create App** → pilih use case **"Access the Threads API"**.
2. Tambah kebenaran `threads_basic` dan `threads_content_publish`.
3. Tambah akaun Threads anda sebagai **Threads Tester** dan terima jemputan dalam aplikasi Threads
   (Settings → Account → Website permissions).
4. Jana **long-lived access token** (Use cases → Customize → Settings → User Token Generator).
5. GitHub repo → **Settings → Secrets and variables → Actions → New secret**:
   - `THREADS_ACCESS_TOKEN` = token tadi
   - `THREADS_USER_ID` = (pilihan) ID pengguna Threads; kosongkan untuk guna `me`

### 3. Instagram
Akaun mesti **Professional (Business atau Creator)**.
1. Dalam app Meta yang sama (atau baharu) → use case **"Manage messaging & content on Instagram"**
   (Instagram API with Instagram Login).
2. Kebenaran: `instagram_business_basic`, `instagram_business_content_publish`.
3. Tambah akaun IG sebagai tester → **Generate token** → tukar kepada long-lived token.
4. Secrets: `IG_ACCESS_TOKEN`, dan `IG_USER_ID` (ID akaun IG; kosongkan untuk `me`).

### 4. Perbaharui token Meta secara automatik (disyorkan)
Token Threads & Instagram tamat dalam 60 hari. Workflow `refresh-tokens.yml` memperbaharuinya
setiap 1hb & 15hb. Ia perlukan secret `GH_PAT`:
github.com/settings/personal-access-tokens → Fine-grained token → hanya repo `labibah` →
Repository permissions → **Secrets: Read and write**.

### 5. Uji
Tab **Actions → Labibah autopost → Run workflow** (biarkan *Dry-run* bertanda) → semak log teks yang dijana.
Bila puas hati, jalankan sekali lagi dengan *Dry-run* tidak bertanda untuk posting sebenar.
Selepas itu Labibah berjalan sendiri 3 kali sehari.

---

## Kawalan
- **Hentikan sementara:** Actions → Labibah autopost → `···` → Disable workflow.
- **Matikan satu platform:** Variables → `DISABLE_THREADS` / `DISABLE_INSTAGRAM` = `1`
  — atau padam secret platform itu; platform tanpa token akan dilangkau.
- **Sejarah posting:** `state.json` → bahagian `log`.
- **Ubah giliran / hashtag:** `LABELS` dan `HASHTAGS` di awal `labibah.py`.

## Nota
- Jadual GitHub Actions boleh lewat beberapa minit pada waktu sibuk; jadual ditetapkan 5 minit awal.
- Jika satu platform gagal, platform lain tetap diposting; ralat dicatat dalam log.
- Ringkasan diambil dari ayat-ayat pembukaan artikel (tiada AI), jadi ia sentiasa dalam kata-kata penulis sendiri.
