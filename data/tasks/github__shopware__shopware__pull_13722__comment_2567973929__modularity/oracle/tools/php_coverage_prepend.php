<?php

declare(strict_types=1);

$target = realpath((string) getenv('ORACLE_TARGET'));
$output = (string) getenv('ORACLE_COVERAGE_JSON');

if ($target !== false && $output !== '' && function_exists('xdebug_start_code_coverage')) {
    xdebug_start_code_coverage(XDEBUG_CC_UNUSED | XDEBUG_CC_DEAD_CODE);
    register_shutdown_function(static function () use ($target, $output): void {
        $coverage = xdebug_get_code_coverage();
        $covered = [];
        foreach (($coverage[$target] ?? []) as $line => $hits) {
            if ($hits > 0) {
                $covered[] = (int) $line;
            }
        }
        sort($covered);
        if (!is_dir(dirname($output))) {
            mkdir(dirname($output), 0777, true);
        }
        file_put_contents(
            $output,
            json_encode(
                [
                    'target' => $target,
                    'covered_lines' => $covered,
                    'coverage_backend' => 'xdebug',
                ],
                JSON_THROW_ON_ERROR
            )
        );
    });
}
