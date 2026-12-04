<?php

declare(strict_types=1);

require __DIR__ . '/vendor/autoload.php';

use PrivateBin\Data\Filesystem;

$directory = __DIR__ . '/.oracle-privatebin-data';
$ids = ['0123456789abcdef'];
$model = new Filesystem(['dir' => $directory]);

foreach ($ids as $id) {
    if (!$model->create($id, ['data' => 'ciphertext', 'meta' => ['expire_date' => time() + 3600]])) {
        throw new RuntimeException("failed to create paste {$id}");
    }
}

$actual = $model->getAllPastes();
sort($actual);
$expected = $ids;
sort($expected);
if ($actual !== $expected) {
    throw new RuntimeException(
        'unexpected paste inventory: ' . json_encode($actual, JSON_THROW_ON_ERROR)
    );
}

foreach ($ids as $id) {
    $model->delete($id);
}

$iterator = new RecursiveIteratorIterator(
    new RecursiveDirectoryIterator($directory, FilesystemIterator::SKIP_DOTS),
    RecursiveIteratorIterator::CHILD_FIRST
);
foreach ($iterator as $path) {
    $path->isDir() ? rmdir($path->getPathname()) : unlink($path->getPathname());
}
if (is_dir($directory)) {
    rmdir($directory);
}

echo "ORACLE_PASS tests=1 assertions=3\n";
