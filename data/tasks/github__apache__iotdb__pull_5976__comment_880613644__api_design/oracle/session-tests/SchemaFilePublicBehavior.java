package org.apache.iotdb.db.metadata.mtree.schemafile;

import org.apache.iotdb.db.conf.IoTDBDescriptor;
import org.apache.iotdb.db.metadata.mnode.IMNode;
import org.apache.iotdb.db.metadata.mnode.IStorageGroupMNode;
import org.apache.iotdb.db.metadata.mnode.StorageGroupEntityMNode;
import org.apache.iotdb.db.metadata.mtree.store.disk.schemafile.ISchemaFile;
import org.apache.iotdb.db.metadata.mtree.store.disk.schemafile.SchemaFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.Comparator;

public final class SchemaFilePublicBehavior {
  public static void main(String[] args) throws Exception {
    Path schemaDir = Paths.get("/workspace/.oracle/iotdb-schemafile-data");
    if (Files.exists(schemaDir)) {
      try (java.util.stream.Stream<Path> paths = Files.walk(schemaDir)) {
        paths.sorted(Comparator.reverseOrder()).forEach(SchemaFilePublicBehavior::delete);
      }
    }
    Files.createDirectories(schemaDir);
    IoTDBDescriptor.getInstance().getConfig().setSchemaDir(schemaDir.toString());

    ISchemaFile created = SchemaFile.initSchemaFile("root.oracle", 73);
    IStorageGroupMNode storageGroup =
        new StorageGroupEntityMNode(null, "oracle", 123456789L);
    check(created.updateStorageGroupNode(storageGroup), "storage group update was rejected");
    created.close();

    ISchemaFile reopened = SchemaFile.loadSchemaFile("root.oracle", 73);
    IMNode restored = reopened.init();
    check("oracle".equals(restored.getName()), "storage group name was not persisted");
    check(restored.isStorageGroup(), "restored node is not a storage group");
    check(restored.isEntity(), "storage group entity flag was not persisted");
    check(
        restored.getAsStorageGroupMNode().getDataTTL() == 123456789L,
        "storage group TTL was not persisted");
    reopened.close();
  }

  private static void check(boolean condition, String message) {
    if (!condition) {
      throw new AssertionError(message);
    }
  }

  private static void delete(Path path) {
    try {
      Files.delete(path);
    } catch (java.io.IOException error) {
      throw new RuntimeException(error);
    }
  }
}
