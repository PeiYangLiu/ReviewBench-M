import io.delta.kernel.internal.files.ParsedLogData;
import io.delta.kernel.utils.FileStatus;

public final class ParsedLogDataBehavior {
  public static void main(String[] args) {
    assertFile(
        "file:/table/_delta_log/00000000000000000007.json", 7L, 123L, 456L);
    assertFile(
        "file:/table/_delta_log/00000000000000000008.checkpoint.parquet",
        8L,
        234L,
        567L);
    assertFile(
        "file:/table/_delta_log/00000000000000000009.crc", 9L, 345L, 678L);

    boolean rejected = false;
    try {
      ParsedLogData.forFileStatus(
          FileStatus.of("file:/table/_delta_log/not-a-log-file.txt"));
    } catch (IllegalArgumentException expected) {
      rejected = true;
    }
    require(rejected, "unknown log files must be rejected");
  }

  private static void assertFile(
      String path, long version, long size, long modificationTime) {
    FileStatus status = FileStatus.of(path, size, modificationTime);
    ParsedLogData parsed = ParsedLogData.forFileStatus(status);
    require(parsed.version == version, "parsed version");
    require(parsed.isFile(), "file-backed data");
    require(!parsed.isInline(), "not inline data");
    require(parsed.getFileStatus().equals(status), "file status round-trip");
    require(parsed.toString().contains("version=" + version), "readable version");
  }

  private static void require(boolean condition, String message) {
    if (!condition) {
      throw new AssertionError(message);
    }
  }
}
