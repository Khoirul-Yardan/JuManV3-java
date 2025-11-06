# PBO (Pemrograman Berorientasi Objek) di JuManV3

Dokumen ini menjelaskan konsep PBO yang dipakai (atau relevan) di proyek JuManV3, contoh kode yang diambil/diadaptasi dari kode proyek, dan perbandingan jelas: "Jika dipakai — kenapa" vs "Jika tidak dipakai — kenapa (trade-off)". Ditujukan untuk developer yang ingin memahami arsitektur dan keputusan desain terkait OOP.

---

## Ringkasan singkat

Project JuManV3 menggunakan struktur berlapis: UI (FXML + Controllers) terpisah dari `core` (auth, crypto, file, backup). Secara umum terlihat penerapan:

- Enkapsulasi: ya (CryptoService, FileManager, AuthManager)
- Abstraksi: ya (CryptoService, BackupService sebagai API tingkat tinggi)
- Komposisi: ya (controllers memegang instance service)
- Pewarisan/Polimorfisme: minim (lebih mengandalkan komposisi)
- Prinsip SOLID: sebagian diterapkan; DIP & O/C dapat ditingkatkan lewat interface/DI

Dokumen ini menjabarkan tiap konsep dan memberikan contoh kode serta rekomendasi.

---

## 1) Enkapsulasi

Deskripsi singkat:
Menjaga detail implementasi (state, algoritma, I/O) tersembunyi di dalam kelas dan hanya mengekspos method yang diperlukan.

Contoh di JuManV3:
- `CryptoService` — method publik `encrypt` / `decrypt` sementara detail IV, tag, dan format file disembunyikan.
- `FileManager` — method seperti `storeEncrypted`, `decryptToTemp` tanpa mengekspos byte-stream handling.

Jika dipakai — kenapa:
- Memudahkan perubahan implementasi (mis. mengganti algoritma) tanpa merusak pemanggil.
- Meningkatkan keamanan: tidak mengekspos detail sensitif (IV/kunci) ke UI.

Jika tidak dipakai — kenapa (trade-off):
- Caller harus menangani detail low-level, meningkatkan potensi bug dan duplikasi kode.
- Namun, pada kasus tertentu caller mungkin butuh kontrol low-level (mis. custom header backup), sehingga enkapsulasi harus menyediakan opsi konfigurasi.

Rekomendasi:
- Pertahankan enkapsulasi; jika butuh kontrol, tambahkan parameter/overload atau callback.

Contoh (disederhanakan, diambil dari kode):

```java
// CryptoService.java (disederhanakan)
public class CryptoService {
    public byte[] encrypt(byte[] plain, SecretKey key) throws GeneralSecurityException {
        // detail IV/GCM/internal tidak dipublikasi
        ...
    }
    public byte[] decrypt(byte[] cipher, SecretKey key) throws GeneralSecurityException {
        ...
    }
}

// FileManager.java (menggunakan CryptoService)
public class FileManager {
    private final CryptoService crypto;
    public FileManager(CryptoService crypto) { this.crypto = crypto; }

    public String storeEncrypted(File src, SecretKey key) throws IOException {
        byte[] data = Files.readAllBytes(src.toPath());
        byte[] enc = crypto.encrypt(data, key);
        Files.write(Path.of("storage", "..."), enc);
        return "stored-filename";
    }
}
```

---

## 2) Abstraksi

Deskripsi singkat:
Menyediakan API ber-level tinggi (mis. "createEncryptedBackup") yang menyamarkan detil implementasi (zip, enkripsi) dari caller.

Contoh di JuManV3:
- `BackupService.createEncryptedBackup(SecretKey)` membuat backup terenkripsi tanpa caller perlu tahu detail zip/encrypt.

Jika dipakai — kenapa:
- Mempercepat pengembangan dan mengurangi kesalahan penggunaan API low-level.

Jika tidak dipakai — kenapa:
- Memberi kebebasan untuk kustomisasi penuh tetapi menambah beban pada pengembang (lebih banyak kode boilerplate / potensi bug).

Rekomendasi:
- Sediakan abstraksi plus opsi konfigurasi (mis. compression level, include/exclude). Jika butuh kontrol penuh, expose advanced API.

---

## 3) Komposisi (has-a) vs Pewarisan (is-a)

Deskripsi singkat:
Komposisi berarti objek memiliki dependensi lain (mis. controller memiliki instance service). Pewarisan berarti subclassing.

Status di JuManV3:
- Umumnya menggunakan komposisi: controllers memegang `AuthManager`, `FileManager`, `BackupService`.
- Pewarisan/minim: tidak banyak class yang extends/overrides behavior.

Jika memakai komposisi — kenapa:
- Lebih fleksibel, mudah mock untuk unit-test, lebih aman untuk reuse.

Jika memakai pewarisan berlebihan — kenapa tidak disarankan:
- Bisa menyebabkan hierarki kacau dan membuat perubahan sulit.

Rekomendasi:
- Pertahankan komposisi. Jika ingin substitusi implementasi, tambahkan interface dan gunakan dependency injection (DI) sederhana.

Contoh refactor kecil (saran): Constructor injection pada controller

```java
public class MainController {
    private final FileManager fileManager;
    public MainController(FileManager fileManager) {
        this.fileManager = fileManager;
    }
}
```

Jika diterapkan:
- Keuntungan: mudah unit-test (pass mock FileManager), mudah swap impl.
- Kekurangan: perlu wiring (di `JuManApp`) untuk membuat instance dan menyuntikkan dependensi.

---

## 4) Prinsip SOLID (ringkasan dan penerapan)

- Single Responsibility (SRP): beberapa kelas sudah mematuhi (CryptoService, FileManager). `AuthManager` gabungan tugas — rekomendasi: pisahkan `AuthStorage`.
- Open/Closed (O/C): tambahkan interface agar layanan dapat diperluas tanpa ubah kode klien.
- Liskov Substitution (LSP): jika menambahkan subclass, pastikan kontrak tidak dilanggar.
- Interface Segregation (ISP): buat interface spesifik jika class memiliki banyak fitur berbeda.
- Dependency Inversion (DIP): saat ini concrete class dipakai langsung — tambah interface dan gunakan DI sederhana.

Perbandingan praktis (Jika dipakai vs tidak):

- Jika menerapkan DIP (interfaces + DI):
  - Pro: testable, fleksibel untuk ganti implementasi
  - Kontra: sedikit boilerplate (interfaces, wiring)

- Jika tidak menerapkan DIP:
  - Pro: cepat implementasi
  - Kontra: sulit testing, sulit mengubah implementasi di masa depan

Rekomendasi prioritas:
1. Tambah `ICryptoService` + buat `CryptoServiceAesGcm` implementasinya
2. Ubah `FileManager`/`BackupService` agar bergantung pada interface
3. Uji dengan unit test (mocking)

---

## 5) Polimorfisme

Catatan:
- Saat ini minim; gunakan interface/abstract class untuk mendukung multiple implementations (mis. `CryptoServiceSoftware` vs `CryptoServiceHardware`).

Jika dipakai:
- Memudahkan penggantian implementasi (mis. pindah ke HSM) tanpa ubah kode aplikasi.

Jika tidak dipakai:
- Lebih sederhana, tapi mengunci implementasi.

---

## 6) Separation of Concerns (SoC)

Deskripsi singkat:
- UI (FXML+Controller) harus sekadar orchestration; core package menangani logic.

Status di JuManV3:
- Sudah ada pemisahan awal antara `ui` dan `core` packages. Pastikan controller tidak melakukan heavy-lifting.

Jika SoC diterapkan konsisten:
- Lebih mudah maintenance, bisa ganti UI tanpa ubah core.

Jika tidak:
- Codebase sulit di-scale dan diuji.

Rekomendasi:
- Keluarkan validasi/logic bisnis dari controller ke service; controller hanya ambil input dan panggil service.

---

## 7) Resource management & error handling

Rekomendasi praktis:
- Semua I/O gunakan try-with-resources.
- Tangani exception di service dan kembalikan error object atau exception yang meaningful ke UI.
- Tambahkan central logging (slf4j) untuk core services.

---

## Contoh kode tambahan: Interface `ICryptoService` dan DTO `FileMetadata`

```java
// ICryptoService.java (contoh interface sederhana)
public interface ICryptoService {
    byte[] encrypt(byte[] plain, SecretKey key) throws GeneralSecurityException;
    byte[] decrypt(byte[] cipher, SecretKey key) throws GeneralSecurityException;
}

// FileMetadata.java (DTO untuk menyimpan metadata file, rekomendasi ketimbang encode di filename)
public class FileMetadata {
    private final String id;
    private final String originalName;
    private final String storedName;
    private final Instant createdAt;

    public FileMetadata(String id, String originalName, String storedName, Instant createdAt) {
        this.id = id;
        this.originalName = originalName;
        this.storedName = storedName;
        this.createdAt = createdAt;
    }
    // getters...
}
```

Jika memakai DTO seperti `FileMetadata`, operasi listing UI jadi lebih mudah: tampilkan `originalName` dan gunakan `storedName` untuk operasi delete/export.

---

## Kesimpulan dan langkah selanjutnya

Ringkas:
- JuManV3 sudah menerapkan banyak prinsip OOP dasar (enkapsulasi, komposisi, abstraksi) dan separation of concerns di level package.
- Untuk meningkatkan kualitas kode lebih lanjut, saya rekomendasikan menambahkan interface untuk layanan inti, memisahkan responsibility penyimpanan dari kebijakan (AuthStorage), dan menerapkan constructor injection untuk meningkatkan testability.

Langkah yang bisa saya lakukan berikutnya (opsional):
1. Buat `ICryptoService` dan `CryptoServiceAesGcm` sebagai contoh implementasi beserta perubahan kecil pada `FileManager` (refactor).  
2. Buat `docs/PBO.md` ini (sudah dibuat).  
3. Tambah contoh unit-test JUnit untuk `FileManager` round-trip.

Jika Anda setuju, saya bisa langsung membuat PR-style patch untuk langkah 1 (interface + refactor contoh) dan test minimal.

---

Dokumen dibuat pada: 2025-11-06
