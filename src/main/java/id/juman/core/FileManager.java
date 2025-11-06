
package id.juman.core;

import javax.crypto.SecretKey;
import java.io.File;
import java.io.IOException;
import java.nio.file.*;
import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

public class FileManager {
    private final Path storageDir;

    public FileManager(Path dataDir) throws IOException {
        this.storageDir = dataDir.resolve("storage");
        if (!Files.exists(storageDir)) Files.createDirectories(storageDir);
    }

    public String storeEncrypted(File input, SecretKey key) throws Exception {
        String id = UUID.randomUUID().toString();
        // include original filename in stored filename for easier export (sanitized)
        String orig = input.getName().replaceAll("[^A-Za-z0-9._-]", "_");
        File out = storageDir.resolve(id + "__" + orig + ".jmn").toFile();
        CryptoService.encryptFile(input, out, key);
        // best-effort delete original
        try { Files.deleteIfExists(input.toPath()); } catch (Exception e) {}
        return out.getName();
    }

    public File decryptToTemp(String storedFilename, SecretKey key) throws Exception {
        Path p = storageDir.resolve(storedFilename);
        if (!Files.exists(p)) throw new IOException("Stored file not found");
        // try to preserve original extension so OS can pick correct default app
        String orig = storedFilename;
        int idx = storedFilename.indexOf("__");
        String ext = "";
        if (idx >= 0) {
            orig = storedFilename.substring(idx + 2);
            if (orig.endsWith(".jmn")) orig = orig.substring(0, orig.length()-4);
        }
        int dot = orig.lastIndexOf('.');
        if (dot >= 0) ext = orig.substring(dot + 1);
        File tmp;
        if (!ext.isEmpty()) {
            tmp = Files.createTempFile("juman_", "." + ext).toFile();
        } else {
            tmp = Files.createTempFile("juman_", ".dec").toFile();
        }
        CryptoService.decryptFile(p.toFile(), tmp, key);
        tmp.deleteOnExit();
        return tmp;
    }

    /** Decrypt a stored file to a given destination file. */
    public void decryptTo(File destination, String storedFilename, SecretKey key) throws Exception {
        Path p = storageDir.resolve(storedFilename);
        if (!Files.exists(p)) throw new IOException("Stored file not found");
        CryptoService.decryptFile(p.toFile(), destination, key);
    }

    public List<String> listStored() throws IOException {
        List<String> out = new ArrayList<>();
        if (Files.exists(storageDir)) {
            try (DirectoryStream<Path> ds = Files.newDirectoryStream(storageDir, "*.jmn")) {
                for (Path p : ds) out.add(p.getFileName().toString());
            }
        }
        return out;
    }

    public Path getStorageDir(){ return storageDir; }
}
